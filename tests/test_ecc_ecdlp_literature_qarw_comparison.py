"""Tests for QARW versus published ECDLP methodology comparison."""

import copy
import csv
import hashlib
import io
import json

from collections import Counter

import pytest

from compare_qarw_ecdlp_literature import (
    DEFAULT_OUTPUT,
    DEFAULT_TRADEOFFS,
    QARW_ROOT,
    QARW_METRICS,
    build_qarw_summary,
    build_source_comparisons,
    build_comparison,
    build_artifacts,
    build_verified_comparison,
    load_verified_qarw_inputs,
    verify_qarw_output_manifest,
)

from consolidate_ecc_ecdlp_literature import (
    json_bytes,
    publish_artifacts,
    sha256_file,
)

from ecc_ecdlp_literature_registry_v2 import (
    load_registry_v2,
)


@pytest.fixture(scope="module")
def qarw_inputs():
    return load_verified_qarw_inputs()


@pytest.fixture(scope="module")
def profiles():
    return json.loads(
        (
            DEFAULT_TRADEOFFS / "resource_profiles.json"
        ).read_text()
    )["profiles"]


@pytest.fixture(scope="module")
def registry():
    return load_registry_v2()


@pytest.fixture(scope="module")
def analysis():
    return build_verified_comparison()


@pytest.fixture(scope="module")
def payloads(analysis):
    return build_artifacts(analysis)


def test_full_width_configuration_regression(
    qarw_inputs,
    analysis,
):
    records = qarw_inputs["records"]

    expected = {
        record["job_id"]
        for record in qarw_inputs["full_width_records"]
    }

    actual = {
        record["job_id"]
        for record in records
        if (
            record["k_bits"]
            == record["ell_bits"]
            == record["full_scalar_width"]
        )
    }

    assert all(
        type(record["full_scalar_width"]) is int
        for record in records
    )

    assert actual == expected

    assert (
        analysis["qarw"]["full_width_configuration_count"]
        == len(expected)
    )

    # Regression: a positive scalar width is not a
    # Boolean full-width indicator.
    assert sum(
        bool(record["full_scalar_width"])
        for record in records
    ) != len(expected)


def test_qarw_resource_ranges_and_coverage(
    qarw_inputs,
    analysis,
):
    records = qarw_inputs["records"]
    summary = analysis["qarw"]

    assert summary["configuration_count"] == len(records)

    assert summary["resource_status_counts"] == dict(
        Counter(record["status"] for record in records)
    )

    assert summary["finite_conservative_bound_count"] == sum(
        bool(record["finite_conservative_shot_bound"])
        for record in records
    )

    for metric in QARW_METRICS:
        values = [record[metric] for record in records]

        assert summary["resource_ranges"][metric] == {
            "minimum": min(values),
            "maximum": max(values),
        }


def test_duplicate_qarw_job_is_rejected(qarw_inputs):
    record = qarw_inputs["records"][0]

    with pytest.raises(
        ValueError,
        match="Duplicate QARW job",
    ):
        build_qarw_summary([record, record])


def test_invalid_qarw_field_width_is_rejected(
    qarw_inputs,
):
    record = dict(qarw_inputs["records"][0])

    record["field_bits"] += 1

    with pytest.raises(
        ValueError,
        match="field-width mismatch",
    ):
        build_qarw_summary([record])


def test_invalid_depth_bounds_are_rejected(qarw_inputs):
    record = dict(qarw_inputs["records"][0])

    record["t_depth_lower_bound"] = (
        record["t_depth_upper_bound"] + 1
    )

    with pytest.raises(
        ValueError,
        match="Invalid QARW depth bounds",
    ):
        build_qarw_summary([record])


def test_literature_source_and_observation_coverage(
    analysis,
    profiles,
    registry,
):
    registered = {
        source["source_id"]: source
        for source in registry["sources"]
    }

    expected = {
        record["observation"]["observation_id"]
        for profile in profiles
        for record in profile["records"]
    }

    actual = []

    for row in analysis["sources"]:
        source = registered[row["source_id"]]

        assert row["edition_identifier"] == (
            source["edition"]["identifier"]
        )

        assert row["source_url"] == source["edition"]["url"]

        actual.extend(row["observation_ids"])

    assert len(actual) == len(set(actual))
    assert set(actual) == expected

    assert analysis["summary"]["literature_profile_count"] == (
        len(profiles)
    )


def test_shared_metric_labels_are_not_depth_equivalence(
    profiles,
    analysis,
):
    counts = Counter(
        record["observation"]["context"]["metric_id"]
        for profile in profiles
        for record in profile["records"]
    )

    summary = analysis["summary"]

    assert summary["shared_metric_label_observation_count"] == (
        counts["logical_qubits"]
        + counts["t_count"]
        + counts["clifford_count"]
    )

    assert summary["t_depth_related_observation_count"] == (
        counts["t_depth"]
    )

    for row in analysis["sources"]:
        assert "t_depth" not in row["shared_metric_labels"]
        assert "toffoli_count" not in row["shared_metric_labels"]


def test_field_domain_and_unknown_width_accounting(
    profiles,
    analysis,
):
    domains = {
        ("prime", width)
        for width in analysis["qarw"]["field_bits"]
    }

    contexts = [
        record["observation"]["context"]
        for profile in profiles
        for record in profile["records"]
    ]

    assert analysis["summary"][
        "known_domain_overlap_observation_count"
    ] == sum(
        (context["field_type"], context["field_bits"])
        in domains
        for context in contexts
    )

    assert analysis["summary"][
        "unknown_field_width_observation_count"
    ] == sum(
        context["field_bits"] is None
        for context in contexts
    )


def test_synthetic_shared_field_domain_remains_contextual(
    profiles,
    registry,
    analysis,
):
    profile = copy.deepcopy(profiles[0])

    width = analysis["qarw"]["field_bits"][0]

    profile["field_type"] = "prime"
    profile["field_bits"] = width

    for record in profile["records"]:
        record["observation"]["context"]["field_type"] = (
            "prime"
        )

        record["observation"]["context"]["field_bits"] = (
            width
        )

    rows = build_source_comparisons(
        analysis["qarw"],
        [profile],
        registry,
    )

    assert len(rows) == 1

    assert rows[0][
        "known_domain_overlap_observation_count"
    ] == len(profile["records"])

    assert rows[0]["comparison_status"] == "contextual_only"

    assert rows[0]["numerical_comparison_allowed"] is False


def test_numerical_comparisons_and_predictions_disabled(
    analysis,
):
    summary = analysis["summary"]

    assert summary["numerical_comparisons_calculated"] == 0
    assert summary["cross_source_rankings_calculated"] == 0
    assert summary["production_scale_predictions_calculated"] == 0

    assert analysis["qarw"][
        "production_scale_extrapolation"
    ] is False

    for row in analysis["sources"]:
        assert row["comparison_status"] == "contextual_only"
        assert row["numerical_comparison_allowed"] is False
        assert row["numerical_comparison_performed"] is False


def test_duplicate_literature_observation_is_rejected(
    profiles,
    registry,
    analysis,
):
    with pytest.raises(
        ValueError,
        match="Duplicate literature observations",
    ):
        build_source_comparisons(
            analysis["qarw"],
            [profiles[0], profiles[0]],
            registry,
        )


def test_deterministic_input_order(
    qarw_inputs,
    profiles,
    registry,
    analysis,
):
    repeated = build_comparison(
        list(reversed(qarw_inputs["records"])),
        list(reversed(profiles)),
        registry,
        analysis["input_provenance"],
    )

    assert repeated == analysis

    assert build_artifacts(repeated) == build_artifacts(
        analysis
    )


def test_csv_preserves_source_comparison_fields(
    analysis,
    payloads,
):
    rows = list(csv.DictReader(io.StringIO(
        payloads["methodology_comparison.csv"].decode("utf-8")
    )))

    expected = {
        row["source_id"]: row
        for row in analysis["sources"]
    }

    assert len(rows) == len(expected)

    for row in rows:
        source = expected[row["source_id"]]

        assert int(row["observation_count"]) == (
            source["observation_count"]
        )

        assert int(row["profile_count"]) == (
            source["profile_count"]
        )

        assert row["comparison_status"] == (
            source["comparison_status"]
        )

        for field in (
            "known_field_widths",
            "field_types",
            "shared_metric_labels",
            "restriction_reasons",
        ):
            assert json.loads(row[field]) == source[field]


def test_manifest_verifies_input_and_output_digests(
    payloads,
    analysis,
):
    manifest = json.loads(
        payloads["comparison_manifest.json"]
    )

    assert manifest["input_provenance"] == (
        analysis["input_provenance"]
    )

    assert manifest["input_provenance"][
        "literature_tradeoff_manifest_sha256"
    ] == sha256_file(
        DEFAULT_TRADEOFFS / "tradeoff_manifest.json"
    )

    for directory, provenance in manifest[
        "input_provenance"
    ]["qarw_manifests"].items():
        root = QARW_ROOT / directory

        assert sha256_file(
            root / provenance["manifest_path"]
        ) == provenance["manifest_sha256"]

        for filename, expected in provenance[
            "verified_output_sha256"
        ].items():
            assert sha256_file(root / filename) == expected

    names = set(payloads) - {"comparison_manifest.json"}

    assert set(manifest["output_sha256"]) == names
    assert set(manifest["output_bytes"]) == names

    for name in names:
        assert hashlib.sha256(payloads[name]).hexdigest() == (
            manifest["output_sha256"][name]
        )

        assert len(payloads[name]) == (
            manifest["output_bytes"][name]
        )

    snapshot = manifest.pop("snapshot_sha256")

    assert hashlib.sha256(
        json_bytes(manifest)
    ).hexdigest() == snapshot


def test_tampered_qarw_output_is_rejected(tmp_path):
    artifact = tmp_path / "resources.json"

    artifact.write_bytes(b"[]\n")

    manifest = {
        "output_sha256": {
            artifact.name: sha256_file(artifact)
        }
    }

    (
        tmp_path / "experiment_manifest.json"
    ).write_bytes(json_bytes(manifest))

    verify_qarw_output_manifest(
        tmp_path,
        {artifact.name},
    )

    artifact.write_bytes(b"[1]\n")

    with pytest.raises(
        ValueError,
        match="QARW output hash mismatch",
    ):
        verify_qarw_output_manifest(
            tmp_path,
            {artifact.name},
        )


def test_published_snapshot_matches_rebuilt_artifacts(
    payloads,
):
    for name, expected in payloads.items():
        path = DEFAULT_OUTPUT / name

        assert path.is_file()
        assert path.read_bytes() == expected


def test_publication_is_idempotent(tmp_path, payloads):
    initial = publish_artifacts(tmp_path, payloads)

    assert initial["written"] == len(payloads)

    repeated = publish_artifacts(tmp_path, payloads)

    assert repeated["written"] == 0
    assert repeated["unchanged"] == len(payloads)

    verified = publish_artifacts(
        tmp_path,
        payloads,
        verify_only=True,
    )

    assert verified["written"] == 0
    assert verified["unchanged"] == len(payloads)
