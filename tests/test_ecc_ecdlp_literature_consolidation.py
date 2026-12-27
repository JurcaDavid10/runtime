"""Tests for deterministic ECDLP literature consolidation."""

import csv
import hashlib
import io
import json

from decimal import Decimal
from fractions import Fraction

import pytest

from consolidate_ecc_ecdlp_literature import (
    DEFAULT_OBSERVATIONS,
    DEFAULT_REGISTRY,
    CONSOLIDATION_ARTIFACT_NAMES,
    IMPLEMENTATION_FILES,
    MANIFEST_FILENAME,
    artifact_payloads,
    build_consolidated_dataset,
    build_snapshot_payloads,
    json_bytes,
    publish_artifacts,
    sha256_file,
    verify_snapshot,
)

from ecc_ecdlp_literature_observations import load_observations

from ecc_ecdlp_literature_registry_v2 import load_registry_v2


@pytest.fixture(scope="module")
def consolidated():
    return build_consolidated_dataset()


@pytest.fixture(scope="module")
def payloads(consolidated):
    return build_snapshot_payloads(consolidated)


def test_all_original_observations_preserved(consolidated):
    original = load_observations()

    expected = {
        item["observation_id"]: item
        for item in original["observations"]
    }

    actual = {
        record["observation"]["observation_id"]: record["observation"]
        for record in consolidated["records"]
    }

    assert len(actual) == len(consolidated["records"])
    assert actual == expected


def test_exact_rational_normalization(consolidated):
    for record in consolidated["records"]:
        observation = record["observation"]
        normalized = record["normalized"]

        reported = observation["reported_value"]

        factor = normalized["conversion_factor"]

        multiplier = Fraction(
            int(factor["numerator"]),
            int(factor["denominator"]),
        )

        assert multiplier > 0

        assert len(reported["values"]) == len(normalized["values"])

        for raw, converted in zip(
            reported["values"],
            normalized["values"],
        ):
            actual = Fraction(
                int(converted["numerator"]),
                int(converted["denominator"]),
            )

            assert actual == (
                Fraction(Decimal(raw)) * multiplier
            )

        assert reported["relation"] == normalized["relation"]


def test_all_registered_sources_covered(consolidated):
    registry = load_registry_v2()

    expected = {
        source["source_id"]
        for source in registry["sources"]
    }

    actual = {
        source["source_id"]
        for source in consolidated["source_coverage"]
    }

    assert actual == expected

    for source in consolidated["source_coverage"]:
        if source["observation_count"] == 0:
            assert (
                source["observation_coverage_status"]
                == "no_observations"
            )

        assert (
            source["logical_count"] + source["physical_count"]
            == source["observation_count"]
        )

        assert (
            source["source_reviewed_count"] + source["pending_count"]
            == source["observation_count"]
        )


def test_summary_counts_and_comparison_policy(consolidated):
    summary = consolidated["summary_metrics"]

    count = len(consolidated["records"])

    assert summary["total_observations"] == count
    assert summary["normalized_observations"] == count

    assert sum(summary["metric_counts"].values()) == count
    assert sum(summary["scope_counts"].values()) == count
    assert sum(summary["value_kind_counts"].values()) == count

    assert sum(summary["source_counts"].values()) == count
    assert sum(summary["resource_level_counts"].values()) == count

    assert summary["comparison_performed"] is False


def test_observation_csv_preserves_provenance(consolidated):
    artifacts = artifact_payloads(consolidated)

    rows = list(csv.DictReader(io.StringIO(
        artifacts["normalized_observations.csv"].decode("utf-8")
    )))

    records = {
        item["observation"]["observation_id"]: item
        for item in consolidated["records"]
    }

    assert len(rows) == len(records)

    for row in rows:
        record = records[row["observation_id"]]

        original = record["observation"]
        normalized = record["normalized"]

        for field in (
            "context",
            "reported_value",
            "evidence",
            "assumptions",
            "notes",
        ):
            assert json.loads(row[f"{field}_json"]) == original[field]

        assert (
            json.loads(row["normalized_values_json"])
            == normalized["values"]
        )

        assert (
            json.loads(row["conversion_factor_json"])
            == normalized["conversion_factor"]
        )


def test_source_coverage_csv(consolidated):
    artifacts = artifact_payloads(consolidated)

    rows = list(csv.DictReader(io.StringIO(
        artifacts["source_coverage.csv"].decode("utf-8")
    )))

    expected = {
        item["source_id"]: item
        for item in consolidated["source_coverage"]
    }

    assert len(rows) == len(expected)

    for row in rows:
        source = expected[row["source_id"]]

        assert int(row["observation_count"]) == source["observation_count"]

        assert (
            json.loads(row["metric_counts_json"])
            == source["metric_counts"]
        )


def test_manifest_input_and_implementation_hashes(payloads):
    manifest = json.loads(payloads[MANIFEST_FILENAME])

    assert manifest["input_sha256"]["registry"] == sha256_file(
        DEFAULT_REGISTRY
    )

    assert manifest["input_sha256"]["observations"] == sha256_file(
        DEFAULT_OBSERVATIONS
    )

    assert manifest["input_sha256"]["legacy_registry"] == sha256_file(
        DEFAULT_REGISTRY.with_name("sources.json")
    )

    assert set(manifest["implementation_sha256"]) == set(
        IMPLEMENTATION_FILES
    )

    assert all(
        len(digest) == 64
        for digest in manifest["implementation_sha256"].values()
    )


def test_manifest_artifact_hashes_and_snapshot(payloads):
    manifest = json.loads(payloads[MANIFEST_FILENAME])

    assert set(manifest["output_sha256"]) == (
        CONSOLIDATION_ARTIFACT_NAMES
    )

    assert set(manifest["output_bytes"]) == (
        CONSOLIDATION_ARTIFACT_NAMES
    )

    for name, digest in manifest["output_sha256"].items():
        assert hashlib.sha256(payloads[name]).hexdigest() == digest

        assert manifest["output_bytes"][name] == len(payloads[name])

    unsigned = dict(manifest)

    snapshot = unsigned.pop("snapshot_sha256")

    assert hashlib.sha256(
        json_bytes(unsigned)
    ).hexdigest() == snapshot


def test_deterministic_generation(consolidated, payloads):
    repeated = build_consolidated_dataset()

    assert repeated == consolidated
    assert build_snapshot_payloads(repeated) == payloads

    assert len(payloads) == 6


def test_idempotent_publication_and_read_only_verification(
    tmp_path,
    payloads,
):
    directory = tmp_path / "consolidated"

    assert publish_artifacts(directory, payloads) == {
        "written": 6,
        "unchanged": 0,
    }

    original_times = {
        path.name: path.stat().st_mtime_ns
        for path in directory.iterdir()
    }

    assert publish_artifacts(directory, payloads) == {
        "written": 0,
        "unchanged": 6,
    }

    assert publish_artifacts(
        directory,
        payloads,
        verify_only=True,
    ) == {
        "written": 0,
        "unchanged": 6,
    }

    assert verify_snapshot(directory) == json.loads(
        payloads[MANIFEST_FILENAME]
    )

    assert {
        path.name: path.stat().st_mtime_ns
        for path in directory.iterdir()
    } == original_times


def test_modified_artifact_rejected(tmp_path, payloads):
    publish_artifacts(tmp_path, payloads)

    path = tmp_path / "summary_metrics.json"

    path.write_bytes(path.read_bytes() + b"\n")

    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_snapshot(tmp_path)

    with pytest.raises(ValueError, match="Artifact mismatch"):
        publish_artifacts(
            tmp_path,
            payloads,
            verify_only=True,
        )


def test_missing_artifact_rejected(tmp_path, payloads):
    publish_artifacts(tmp_path, payloads)

    (tmp_path / "source_coverage.csv").unlink()

    with pytest.raises(ValueError, match="Missing artifact"):
        verify_snapshot(tmp_path)


def test_modified_manifest_snapshot_rejected(tmp_path, payloads):
    publish_artifacts(tmp_path, payloads)

    manifest = json.loads(payloads[MANIFEST_FILENAME])

    manifest["snapshot_sha256"] = "0" * 64

    (tmp_path / MANIFEST_FILENAME).write_bytes(
        json_bytes(manifest)
    )

    with pytest.raises(ValueError, match="Snapshot SHA-256 mismatch"):
        verify_snapshot(tmp_path)


def test_unexpected_manifest_artifact_rejected(tmp_path, payloads):
    publish_artifacts(tmp_path, payloads)

    manifest = json.loads(payloads[MANIFEST_FILENAME])

    manifest["output_sha256"]["unexpected.csv"] = "0" * 64
    manifest["output_bytes"]["unexpected.csv"] = 0

    (tmp_path / MANIFEST_FILENAME).write_bytes(
        json_bytes(manifest)
    )

    with pytest.raises(ValueError, match="Unexpected manifest artifact"):
        verify_snapshot(tmp_path)
