"""Validation of ECDLP Fourier recovery comparative reports."""

import shutil

import pytest

from report_ecc_parameterized_ecdlp_fourier import (
    DEFAULT_SOURCE_DIRECTORY,
    EXPECTED_COUNTS,
    FIGURES,
    build_analysis,
    load_verified_resources,
    read_json,
    sha256_file,
    write_report,
)


@pytest.fixture(scope="module")
def resources():
    return load_verified_resources()


@pytest.fixture(scope="module")
def analysis(resources):
    datasets, _ = resources

    return build_analysis(datasets)


def test_verified_source_resources(resources):
    datasets, provenance = resources

    assert {
        name: len(rows)
        for name, rows in datasets.items()
    } == EXPECTED_COUNTS

    assert len(
        provenance["source_sha256"]
    ) == 36

    assert len(
        provenance["input_sha256"]
    ) == 53


def test_recovery_comparisons(analysis):
    rows = analysis["recovery"]

    assert len(rows) == 9

    indexed = {
        row["modulus"]: row
        for row in rows
    }

    for row in rows:

        assert row[
            "extended_verified_probability"
        ] > row[
            "full_verified_probability"
        ]

        assert row[
            "ideal_verified_probability"
        ] == pytest.approx(
            (
                row["subgroup_order"] - 1
            ) / row["subgroup_order"],
            abs=1e-12,
        )

    assert indexed[5][
        "full_verified_probability"
    ] == pytest.approx(
        0.53602654,
        abs=1e-8,
    )

    assert indexed[257][
        "extended_verified_probability"
    ] == pytest.approx(
        0.89848653,
        abs=1e-8,
    )


def test_global_measured_resources(analysis):
    summary = analysis["summary"]

    assert summary[
        "total_dataset_records"
    ] == 1293

    assert summary["minimum_qubits"] == 61

    assert summary["maximum_qubits"] == 272

    assert summary[
        "maximum_measured_source_operations"
    ] == 231702291

    assert summary[
        "maximum_measured_source_depth_upper_bound"
    ] == 213625672

    assert len(
        analysis["full_width"]
    ) == 36


def test_extended_width_cost_tradeoffs(analysis):
    summary = analysis["summary"]

    assert summary[
        "curves_with_recovery_improvement"
    ] == 9

    assert summary[
        "curves_with_lower_expected_source_cost"
    ] == [61, 127, 251]

    assert summary[
        "curves_with_lower_99_percent_source_cost"
    ] == [
        11,
        17,
        31,
        61,
        127,
        251,
    ]

    expected_best = summary[
        "best_expected_cost_tradeoff"
    ]

    budget_best = summary[
        "best_99_percent_cost_tradeoff"
    ]

    assert expected_best["modulus"] == 251

    assert budget_best["modulus"] == 251

    assert expected_best[
        "expected_source_operation_change_percent"
    ] == pytest.approx(
        -11.4730,
        abs=0.0001,
    )

    assert budget_best[
        "source_operation_change_99_percent"
    ] == pytest.approx(
        -32.5,
        abs=0.0001,
    )


def test_sampling_convergence_summary(analysis):
    summary = analysis["summary"]

    assert summary[
        "total_sampling_runs"
    ] == 360

    assert summary[
        "sampling_runs_at_least_10"
    ] == 270

    assert summary[
        "recovered_sampling_runs_at_least_10"
    ] == 270

    assert len(
        analysis["sampling"]
    ) == 4

    for row in analysis["sampling"]:

        assert row["trial_count"] == 90

        assert row["total_shots"] == (
            row["shots"] * 90
        )

        if row["shots"] >= 10:

            assert row["successful_runs"] == 90

            assert row[
                "observed_run_recovery_probability"
            ] == 1.0


def test_composite_policy_results(analysis):
    rows = analysis["summary"][
        "composite_policy_resources"
    ]

    indexed = {
        (
            row["domain_kind"],
            row["recovery_policy"],
        ): row
        for row in rows
    }

    restricted = indexed[
        (
            "exact_subgroup_binary",
            "unit_only",
        )
    ]

    generalized = indexed[
        (
            "exact_subgroup_binary",
            "solve_congruence",
        )
    ]

    assert restricted[
        "verified_candidate_probability"
    ] == pytest.approx(0.5)

    assert generalized[
        "verified_candidate_probability"
    ] == pytest.approx(0.875)

    assert restricted[
        "expected_verifications_per_sample"
    ] == pytest.approx(0.5)

    assert generalized[
        "expected_verifications_per_sample"
    ] == pytest.approx(1.5)


def test_reject_modified_source_artifact(
    tmp_path,
):
    directory = tmp_path / "source"

    shutil.copytree(
        DEFAULT_SOURCE_DIRECTORY,
        directory,
    )

    path = directory / (
        "fourier_recovery_resources.json"
    )

    with path.open("ab") as handle:
        handle.write(b"\n")

    with pytest.raises(
        ValueError,
        match="SHA-256 mismatch",
    ):
        load_verified_resources(
            directory
        )


def test_report_integrity_and_reproducibility(
    tmp_path,
):
    manifest = write_report(
        DEFAULT_SOURCE_DIRECTORY,
        tmp_path,
    )

    assert manifest[
        "schema_version"
    ] == 1

    assert manifest[
        "figure_count"
    ] == 8

    assert manifest[
        "full_width_configuration_count"
    ] == 36

    assert len(
        manifest["source_sha256"]
    ) == 36

    assert len(
        manifest["input_sha256"]
    ) == 53

    assert len(
        manifest["output_sha256"]
    ) == 16

    for filename, expected in manifest[
        "output_sha256"
    ].items():

        path = tmp_path / filename

        assert sha256_file(path) == expected

        if filename.endswith(".csv"):

            assert b"\r\n" not in (
                path.read_bytes()
            )

    for filename in FIGURES:

        path = tmp_path / filename

        assert path.read_bytes().startswith(
            b"\x89PNG\r\n\x1a\n"
        )

        assert path.stat().st_size > 1000

    assert len(
        read_json(
            tmp_path
            / "curve_recovery_comparisons.json"
        )
    ) == 9

    assert len(
        read_json(
            tmp_path
            / "selected_width_tradeoffs.json"
        )
    ) == 9

    report = (
        tmp_path
        / "parameterized_ecdlp_fourier_recovery_report.md"
    ).read_text()

    assert "## Limitations" in report

    assert "No direct extrapolation" in report

    before = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
        if path.is_file()
    }

    write_report(
        DEFAULT_SOURCE_DIRECTORY,
        tmp_path,
    )

    after = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
        if path.is_file()
    }

    assert before == after
