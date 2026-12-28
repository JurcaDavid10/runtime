import hashlib
import struct

import pytest

from consolidate_ecc_ecdlp_literature import json_bytes

from ecc_ecdlp_literature_visualizations import (
    FIGURE_CAPTIONS,
    reported_point,
)

from report_ecc_ecdlp_literature import (
    MANIFEST_NAME,
    build_verified_report,
    publish_report,
)


@pytest.fixture(scope="module")
def snapshot():
    return build_verified_report()


def test_bound_not_rendered_as_point():
    assert reported_point({
        "relation": "lt",
        "normalized_values": [{
            "numerator": "100",
            "denominator": "1",
        }],
    }) is None


def test_point_value_preserves_fraction():
    assert reported_point({
        "relation": "approx",
        "normalized_values": [{
            "numerator": "15",
            "denominator": "2",
        }],
    }) == 7.5


def test_complete_report_artifact_coverage(snapshot):
    payloads, manifest = snapshot

    assert len(payloads) == 26
    assert len(manifest["output_sha256"]) == 25
    assert len(manifest["visualizations"]) == 9
    assert len(manifest["summary"]["dataset_counts"]) == 7


def test_valid_png_dimensions(snapshot):
    payloads, _ = snapshot

    for filename in FIGURE_CAPTIONS:
        image = payloads[filename]

        assert image[:8] == b"\x89PNG\r\n\x1a\n"

        width, height = struct.unpack(">II", image[16:24])

        assert width >= 1000
        assert height >= 500


def test_all_visualizations_linked_in_report(snapshot):
    payloads, _ = snapshot

    report = payloads[
        "consolidated_scientific_report.md"
    ].decode()

    for filename in FIGURE_CAPTIONS:
        assert f"({filename})" in report


def test_verified_report_artifact_hashes(snapshot):
    payloads, manifest = snapshot

    for name, expected in manifest["output_sha256"].items():
        assert hashlib.sha256(
            payloads[name]
        ).hexdigest() == expected


def test_verified_report_snapshot_digest(snapshot):
    _, manifest = snapshot

    body = dict(manifest)
    expected = body.pop("snapshot_sha256")

    assert hashlib.sha256(
        json_bytes(body)
    ).hexdigest() == expected


def test_report_reproducibility(snapshot):
    first_payloads, first_manifest = snapshot

    second_payloads, second_manifest = build_verified_report()

    assert first_manifest == second_manifest
    assert first_payloads == second_payloads


def test_report_publication_idempotence(tmp_path, snapshot):
    payloads, _ = snapshot

    assert publish_report(tmp_path, payloads) == {
        "written": 26,
        "unchanged": 0,
    }

    times = {
        path.name: path.stat().st_mtime_ns
        for path in tmp_path.iterdir()
    }

    assert publish_report(tmp_path, payloads) == {
        "written": 0,
        "unchanged": 26,
    }

    assert times == {
        path.name: path.stat().st_mtime_ns
        for path in tmp_path.iterdir()
    }


def test_report_read_only_verification(tmp_path, snapshot):
    payloads, _ = snapshot

    publish_report(tmp_path, payloads)

    assert publish_report(
        tmp_path, payloads, verify_only=True
    ) == {
        "written": 0,
        "unchanged": 26,
    }


def test_tampered_visualization_rejected(tmp_path, snapshot):
    payloads, _ = snapshot

    publish_report(tmp_path, payloads)

    (
        tmp_path / "literature_source_coverage.png"
    ).write_bytes(b"tampered")

    with pytest.raises(ValueError, match="Artifact mismatch"):
        publish_report(
            tmp_path, payloads, verify_only=True
        )


def test_missing_manifest_rejected(tmp_path, snapshot):
    payloads, _ = snapshot

    publish_report(tmp_path, payloads)

    (tmp_path / MANIFEST_NAME).unlink()

    with pytest.raises(ValueError, match="Artifact mismatch"):
        publish_report(
            tmp_path, payloads, verify_only=True
        )


def test_scientific_restrictions_retained(snapshot):
    _, manifest = snapshot

    summary = manifest["summary"]

    assert summary["controlled_physical_contrast_count"] == 4
    assert summary["cross_source_rankings_calculated"] == 0
    assert summary["production_scale_predictions_calculated"] == 0
