import copy
import json

from pathlib import Path

import pytest

from report_ecc_ecdlp_resources import (
    FIGURES,
    load_snapshot,
    make_summary,
    percent_reduction,
    run_report,
    validate_sampling,
)

from consolidate_ecc_ecdlp_resources import sha256_file


ROOT = Path(__file__).resolve().parents[1] / "benchmark_outputs"


@pytest.fixture(scope="module")
def study():
    return load_snapshot(ROOT)


def test_snapshot_coverage(study):

    assert len(study["source"]) == 10
    assert len(study["compiler"]) == 20
    assert len(study["logical"]) == 60
    assert len(study["sampling"]["runs"]) == 15


def test_percent_reduction():

    assert percent_reduction(100, 75) == 25
    assert percent_reduction(100, 110) == -10


def test_invalid_reduction_denominator():

    with pytest.raises(ValueError):

        percent_reduction(0, 1)


def test_sampling_reference_agreement(study):

    probabilities = validate_sampling(study["sampling"])

    assert sum(probabilities.values()) == pytest.approx(1.0)

    assert probabilities["verified"] == pytest.approx(
        0.7569571754746114
    )


def test_invalid_sampling_counts_rejected(study):

    report = copy.deepcopy(study["sampling"])

    report["runs"][0]["verified_count"] += 1

    with pytest.raises(ValueError):

        validate_sampling(report)


def test_invalid_sampling_probability_rejected(study):

    report = copy.deepcopy(study["sampling"])

    report["runs"][0][
        "verified_candidate_probability"
    ] = 0.99

    with pytest.raises(ValueError):

        validate_sampling(report)


def test_incomplete_sampling_matrix_rejected(study):

    report = copy.deepcopy(study["sampling"])

    report["runs"].pop()

    with pytest.raises(ValueError):

        validate_sampling(report)


def test_duplicate_sampling_configuration_rejected(study):

    report = copy.deepcopy(study["sampling"])

    report["runs"].append(
        copy.deepcopy(report["runs"][0])
    )

    with pytest.raises(ValueError):

        validate_sampling(report)


def test_sampling_summary(study):

    summary = make_summary(study)

    assert summary["sampling_runs"] == 15
    assert summary["sampling_total_shots"] == 55500
    assert summary["sampling_verified_recoveries"] == 15

    assert len(summary["sampling_summary"]) == 3

    assert all(
        row["verified_recoveries"] == row["runs"]
        for row in summary["sampling_summary"]
    )


def test_compiler_and_logical_coverage(study):

    summary = make_summary(study)

    assert summary["compiler_status_counts"] == {
        "composed_measured_components": 6,
        "composed_l0_extrapolation": 6,
        "unmeasured_no_prediction": 8,
    }

    assert summary["logical_status_counts"] == {
        "validated": 48,
        "unmet_precision": 12,
    }


@pytest.mark.parametrize(
    "epsilon,baseline,optimized",
    [
        (1e-2, 18431478, 12189558),
        (1e-3, 18510714, 12268794),
    ],
)
def test_full_width_summary(
    study, epsilon, baseline, optimized
):

    summary = make_summary(study)

    comparison = next(
        row for row in summary[
            "full_width_principal_comparisons"
        ]
        if row["epsilon_per_rotation"] == epsilon
    )

    assert comparison["baseline"]["logical_qubits"] == 87

    assert (
        comparison["optimized_rccx"]["logical_qubits"]
        == 90
    )

    assert comparison["baseline"]["t_count"] == baseline

    assert (
        comparison["optimized_rccx"]["t_count"]
        == optimized
    )

    assert comparison["reduction_percent"]["t_count"] == (
        pytest.approx(
            100 * (baseline - optimized) / baseline
        )
    )


def test_report_generation_and_integrity(tmp_path):

    output = tmp_path / "report"

    manifest = run_report(ROOT, output)

    assert set(manifest["output_sha256"]) == {
        *FIGURES,
        "summary_metrics.json",
    }

    for name in FIGURES:

        path = output / name

        assert path.stat().st_size > 1000

        assert path.read_bytes().startswith(
            b"\x89PNG\r\n\x1a\n"
        )

    for name, expected in manifest["output_sha256"].items():

        assert sha256_file(output / name) == expected

    for name, expected in manifest["input_sha256"].items():

        assert sha256_file(ROOT / name) == expected

    saved = json.loads(
        (output / "report_manifest.json").read_text()
    )

    assert saved == manifest


def test_existing_report_directory_rejected(tmp_path):

    with pytest.raises(FileExistsError):

        run_report(ROOT, tmp_path)
