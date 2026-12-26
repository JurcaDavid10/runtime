"""Tests for reproducible pre-Fourier ECDLP resource reports."""

import shutil

import pytest

from report_ecc_parameterized_ecdlp_resources import (
    DEFAULT_SOURCE_DIRECTORY,
    FIGURES,
    MODULI,
    build_analysis,
    domain_ratio,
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
    rows, comparisons, _ = resources

    return build_analysis(rows, comparisons)


def test_verified_source_resources(resources):
    rows, comparisons, provenance = resources

    assert len(rows) == 688

    assert len(comparisons) == 3

    assert sum(
        len(dataset)
        for dataset in comparisons.values()
    ) == 760

    assert len(provenance["source_sha256"]) == 29

    assert len(provenance["input_sha256"]) == 40

    assert sorted({
        row["modulus"]
        for row in rows
    }) == list(MODULI)


def test_comparative_resource_selections(analysis):
    full = analysis["full_width"]
    fixed = analysis["fixed_width"]

    assert len(full) == 36
    assert len(fixed) == 36

    for row in full:
        assert row["stage_policy"] == "skip_identity"

        assert (
            row["k_bits"]
            == row["ell_bits"]
            == row["full_scalar_width"]
        )

        assert domain_ratio(row) >= 1.0

    for row in fixed:
        assert row["stage_policy"] == "dense"

        assert row["k_bits"] == 4
        assert row["ell_bits"] == 4


def test_verified_summary_metrics(analysis):
    summary = analysis["summary"]

    assert summary["configuration_count"] == 688
    assert summary["comparison_count"] == 760

    assert summary["minimum_qubits"] == 61
    assert summary["maximum_qubits"] == 272

    assert (
        summary["maximum_source_operations"]
        == 231702151
    )

    assert (
        summary["maximum_source_depth_upper_bound"]
        == 213625651
    )

    assert summary[
        "maximum_composition_reduction_percent"
    ] == pytest.approx(
        49.994033,
        abs=0.000001,
    )

    assert (
        summary["minimum_preparation_percent"] > 0
    )


def test_full_width_reference_results(analysis):
    indexed = {
        (
            row["modulus"],
            row["architecture"],
            row["composition"],
        ): row
        for row in analysis["full_width"]
    }

    expected = {
        (17, "exact_mcx", "candidate_copy"): (
            125, 2255279, 1500089,
        ),
        (17, "exact_mcx", "controlled_copy"): (
            114, 1131239, 751449,
        ),
        (17, "clean_rccx", "candidate_copy"): (
            133, 7283479, 6096109,
        ),
        (17, "clean_rccx", "controlled_copy"): (
            122, 3645839, 3049869,
        ),
        (257, "exact_mcx", "candidate_copy"): (
            258, 42236199, 31344921,
        ),
        (257, "exact_mcx", "controlled_copy"): (
            239, 21128463, 15675993,
        ),
        (257, "clean_rccx", "candidate_copy"): (
            270, 208531935, 192263085,
        ),
        (257, "clean_rccx", "controlled_copy"): (
            251, 104278455, 96137037,
        ),
    }

    for key, values in expected.items():
        row = indexed[key]

        assert (
            row["num_qubits"],
            row["expanded_source_operations"],
            row["expanded_source_depth_upper_bound"],
        ) == values


def test_stage_policy_and_composition_optimization(
    analysis,
):
    summary = analysis["summary"]

    stage_policy = summary[
        "stage_policy_equivalence"
    ]

    assert stage_policy["verified_pairs"] == 344

    assert (
        stage_policy["all_resource_metrics_equal"]
        is True
    )

    assert (
        stage_policy[
            "maximum_source_operation_reduction_percent"
        ] == 0.0
    )

    savings = analysis["full_savings"]

    assert len(savings) == 18

    for row in savings:
        assert row["qubits_saved"] > 0

        assert row["source_operations_saved"] > 0

        assert (
            0
            < row["source_operation_reduction_percent"]
            < 100
        )

        if row["modulus"] == 257:
            assert row["qubits_saved"] == 19


def test_extended_width_costs(analysis):
    rows = analysis["extension"]

    assert len(rows) == 36

    for row in rows:
        assert row["qubits_added"] == 2

        assert row["binary_domain_multiplier"] == 4.0

        assert (
            row["extended_k_bits"]
            == row["full_k_bits"] + 1
        )

        assert (
            row["extended_ell_bits"]
            == row["full_ell_bits"] + 1
        )

        assert row["source_operations_added"] > 0

        assert (
            row["source_operation_increase_percent"]
            > 0
        )


def test_reject_modified_source_artifact(tmp_path):
    directory = tmp_path / "source"

    shutil.copytree(
        DEFAULT_SOURCE_DIRECTORY,
        directory,
    )

    path = directory / "pre_fourier_resources.json"

    with path.open("ab") as handle:
        handle.write(b"\n")

    with pytest.raises(
        ValueError,
        match="SHA-256 mismatch",
    ):
        load_verified_resources(directory)


def test_report_artifact_integrity_and_reproducibility(
    tmp_path,
):
    manifest = write_report(
        DEFAULT_SOURCE_DIRECTORY,
        tmp_path,
    )

    assert manifest["schema_version"] == 1

    assert manifest["configuration_count"] == 688

    assert manifest["comparison_count"] == 760

    assert manifest["figure_count"] == 7

    assert len(manifest["source_sha256"]) == 29

    assert len(manifest["input_sha256"]) == 40

    assert len(manifest["output_sha256"]) == 13

    for filename, expected in manifest[
        "output_sha256"
    ].items():
        path = tmp_path / filename

        assert path.is_file()

        assert sha256_file(path) == expected

        if filename.endswith(".csv"):
            assert b"\r\n" not in path.read_bytes()

    for filename in FIGURES:
        path = tmp_path / filename

        assert path.read_bytes().startswith(
            b"\x89PNG\r\n\x1a\n"
        )

        assert path.stat().st_size > 1000

    assert len(
        read_json(
            tmp_path / "full_width_resources.json"
        )
    ) == 36

    assert len(
        read_json(
            tmp_path / "fixed_width_resources.json"
        )
    ) == 36

    report = (
        tmp_path
        / "parameterized_ecdlp_resource_report.md"
    ).read_text()

    assert "## Limitations" in report
    assert "No discrete logarithm recovery" in report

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