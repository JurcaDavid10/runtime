import hashlib
import json

import pytest

from consolidate_ecc_ecdlp_literature import json_bytes

from analyze_ecc_ecdlp_literature_physical import (
    MANIFEST_NAME,
    build_verified_snapshot,
    csv_payload,
    publish_snapshot,
    validate_confidence_accounting,
)


@pytest.fixture(scope="module")
def snapshot():
    return build_verified_snapshot()


def test_artifact_coverage(snapshot):
    payloads, manifest = snapshot

    assert len(payloads) == 12
    assert len(manifest["output_sha256"]) == 11

    assert manifest["dataset_counts"] == {
        "physical_profiles": 57,
        "physical_pairwise_assessments": 1233,
        "controlled_physical_contrasts": 4,
        "qarw_physical_source_comparisons": 4,
    }


def test_output_hash_integrity(snapshot):
    payloads, manifest = snapshot

    for filename, expected in manifest[
        "output_sha256"
    ].items():
        assert hashlib.sha256(
            payloads[filename]
        ).hexdigest() == expected


def test_snapshot_digest(snapshot):
    _, manifest = snapshot

    body = dict(manifest)
    expected = body.pop("snapshot_sha256")

    assert hashlib.sha256(
        json_bytes(body)
    ).hexdigest() == expected


def test_deterministic_snapshot(snapshot):
    first_payloads, first_manifest = snapshot
    second_payloads, second_manifest = build_verified_snapshot()

    assert first_payloads == second_payloads
    assert first_manifest == second_manifest


def test_publication_idempotence(tmp_path, snapshot):
    payloads, _ = snapshot

    first = publish_snapshot(tmp_path, payloads)

    assert first == {
        "written": 12,
        "unchanged": 0,
    }

    original_times = {
        path.name: path.stat().st_mtime_ns
        for path in tmp_path.iterdir()
    }

    second = publish_snapshot(tmp_path, payloads)

    assert second == {
        "written": 0,
        "unchanged": 12,
    }

    assert original_times == {
        path.name: path.stat().st_mtime_ns
        for path in tmp_path.iterdir()
    }


def test_verify_only_is_read_only(tmp_path, snapshot):
    payloads, _ = snapshot

    publish_snapshot(tmp_path, payloads)

    original_times = {
        path.name: path.stat().st_mtime_ns
        for path in tmp_path.iterdir()
    }

    result = publish_snapshot(
        tmp_path,
        payloads,
        verify_only=True,
    )

    assert result == {
        "written": 0,
        "unchanged": 12,
    }

    assert original_times == {
        path.name: path.stat().st_mtime_ns
        for path in tmp_path.iterdir()
    }


def test_tampered_artifact_rejected(tmp_path, snapshot):
    payloads, _ = snapshot

    publish_snapshot(tmp_path, payloads)

    path = tmp_path / "physical_profiles.json"
    path.write_text("tampered")

    with pytest.raises(ValueError, match="Artifact mismatch"):
        publish_snapshot(
            tmp_path,
            payloads,
            verify_only=True,
        )


def test_missing_manifest_rejected(tmp_path, snapshot):
    payloads, _ = snapshot

    publish_snapshot(tmp_path, payloads)

    (tmp_path / MANIFEST_NAME).unlink()

    with pytest.raises(ValueError, match="Artifact mismatch"):
        publish_snapshot(
            tmp_path,
            payloads,
            verify_only=True,
        )


def test_unexpected_artifact_rejected(tmp_path):
    (tmp_path / "unexpected.json").write_text("{}")

    with pytest.raises(ValueError, match="Unexpected"):
        publish_snapshot(tmp_path, {"expected.json": b"{}"})


def test_nested_csv_serialization():
    rows = [{
        "assumptions": {"known": None},
        "verified": True,
    }]

    result = csv_payload(rows).decode()

    assert "null" in result
    assert "true" in result


def test_insufficient_recovery_confidence_rejected():
    record = {
        "physical_recovery_probability_lower_bound": 0.5,
        "physical_shots_99_percent_upper_bound": 2,
    }

    with pytest.raises(ValueError, match="confidence"):
        validate_confidence_accounting([record], 0.99)


def test_real_recovery_confidence_coverage(snapshot):
    _, manifest = snapshot

    assert manifest["summary"][
        "verified_recovery_confidence_records"
    ] == 432


def test_scientific_restrictions_preserved(snapshot):
    payloads, _ = snapshot

    summary = json.loads(
        payloads["physical_comparison_summary.json"]
    )

    literature = summary["physical_literature"]
    qarw = summary["qarw_comparison"]

    assert literature["numerical_comparison_count"] == 4
    assert literature["cross_source_rankings_calculated"] == 0

    assert qarw["numerical_comparisons_calculated"] == 0
    assert qarw["cross_source_rankings_calculated"] == 0
    assert qarw["production_scale_predictions_calculated"] == 0
