"""Tests for reproducible parameterized double-scalar resource reports."""

import json
import shutil

import pytest

from report_ecc_parameterized_double_scalar_resources import (
    FIGURES,
    SOURCE_DIRECTORY,
    build_summary,
    fixed_width_resources,
    full_width_resources,
    generate_report,
    load_verified_source,
    sha256_file,
)


@pytest.fixture(scope="module")
def source():
    return load_verified_source()


def test_source_integrity(source):
    datasets, manifest, input_hashes = source

    assert manifest["configuration_count"] == 896

    assert manifest["comparison_count"] == 1792

    assert len(manifest["source_sha256"]) == 26

    assert len(input_hashes) == 31

    assert len(
        datasets["double_scalar_resources"]
    ) == 896

    assert len(
        datasets["stage_policy_comparisons"]
    ) == 448

    assert len(
        datasets["double_scalar_composition_comparisons"]
    ) == 448

    assert len(
        datasets["workspace_comparisons"]
    ) == 896


def test_full_width_selection(source):
    datasets, _, _ = source

    rows = full_width_resources(
        datasets["double_scalar_resources"]
    )

    assert len(rows) == 40

    for row in rows:
        assert row["base_case"] == "same_subgroup"

        assert row["stage_policy"] == "skip_identity"

        assert row["k_bits"] == row["full_k_width"]

        assert row["ell_bits"] == row["full_ell_width"]

    assert len({
        (
            row["modulus"],
            row["curve_a"],
            row["curve_b"],
        )
        for row in rows
    }) == 10


def test_fixed_width_selection(source):
    datasets, _, _ = source

    rows = fixed_width_resources(
        datasets["double_scalar_resources"],
        width=4,
    )

    assert len(rows) == 40

    for row in rows:
        assert row["base_case"] == "same_subgroup"

        assert row["stage_policy"] == "dense"

        assert row["k_bits"] == 4

        assert row["ell_bits"] == 4

        assert row["active_stages"] == 8


def test_summary_metrics(source):
    datasets, _, _ = source

    summary = build_summary(datasets)

    assert summary["configuration_count"] == 896

    assert summary["comparison_count"] == 1792

    assert summary["curve_count"] == 10

    assert summary["minimum_qubits"] == 61

    assert summary["maximum_qubits"] == 272

    assert (
        summary["maximum_source_operations"]
        == 231702130
    )

    assert summary["minimum_workspace_qubits_saved"] == 52

    assert summary["maximum_workspace_qubits_saved"] == 233

    assert (
        summary["maximum_workspace_reduction_percent"]
        == pytest.approx(47.90286975717439)
    )

    assert (
        summary["maximum_identity_stage_reduction_percent"]
        == pytest.approx(93.75059429100291)
    )

    assert (
        summary["maximum_composition_reduction_percent"]
        == pytest.approx(49.994039758479445)
    )

    best_workspace = summary["best_workspace_comparison"]

    assert best_workspace[
        "separate_workspace_num_qubits"
    ] == 453

    assert best_workspace[
        "shared_workspace_num_qubits"
    ] == 236

    assert best_workspace["qubits_saved"] == 217

    best_policy = summary["best_identity_stage_comparison"]

    assert best_policy["stages_saved"] == 15

    assert best_policy[
        "source_operations_saved"
    ] == 295785


def test_largest_field_resources(source):
    datasets, _, _ = source

    summary = build_summary(datasets)

    rows = summary[
        "largest_field_full_width_resources"
    ]

    assert len(rows) == 4

    expected = {
        ("exact_mcx", "candidate_copy"): (
            258,
            479,
            221,
            42236180,
            31344920,
        ),
        ("exact_mcx", "controlled_copy"): (
            239,
            441,
            202,
            21128444,
            15675992,
        ),
        ("clean_rccx", "candidate_copy"): (
            270,
            503,
            233,
            208531916,
            192263084,
        ),
        ("clean_rccx", "controlled_copy"): (
            251,
            465,
            214,
            104278436,
            96137036,
        ),
    }

    for row in rows:
        assert row["modulus"] == 257

        assert row["k_bits"] == 9

        assert row["ell_bits"] == 9

        assert row["base_g_order"] == 269

        assert row["base_q_order"] == 269

        key = (
            row["architecture"],
            row["composition"],
        )

        assert (
            row["num_qubits"],
            row["separate_workspace_num_qubits"],
            row["workspace_qubits_saved"],
            row["expanded_source_operations"],
            row["expanded_source_depth_upper_bound"],
        ) == expected[key]


def test_reject_modified_source(tmp_path):
    original_manifest = (
        SOURCE_DIRECTORY
        / "experiment_manifest.json"
    )

    manifest = json.loads(
        original_manifest.read_text()
    )

    shutil.copyfile(
        original_manifest,
        tmp_path / original_manifest.name,
    )

    for filename in manifest["output_sha256"]:
        shutil.copyfile(
            SOURCE_DIRECTORY / filename,
            tmp_path / filename,
        )

    modified = (
        tmp_path / "double_scalar_resources.json"
    )

    modified.write_bytes(
        modified.read_bytes() + b"\n"
    )

    with pytest.raises(
        ValueError,
        match="SHA-256 mismatch",
    ):
        load_verified_source(tmp_path)


def test_report_artifacts_and_reproducibility(tmp_path):
    manifest = generate_report(tmp_path)

    assert manifest["configuration_count"] == 896

    assert manifest["comparison_count"] == 1792

    assert manifest["figure_count"] == 7

    assert len(manifest["source_sha256"]) == 28

    assert len(manifest["input_sha256"]) == 31

    assert len(manifest["output_sha256"]) == 13

    for filename, expected in (
        manifest["output_sha256"].items()
    ):
        path = tmp_path / filename

        assert path.is_file()

        assert path.stat().st_size > 0

        assert sha256_file(path) == expected

    for filename in FIGURES:
        path = tmp_path / filename

        assert path.read_bytes().startswith(
            b"\x89PNG\r\n\x1a\n"
        )

    report = tmp_path / (
        "parameterized_double_scalar_resource_report.md"
    )

    assert report.read_text().endswith("\n")

    assert not report.read_text().endswith("\n\n")

    before = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
    }

    generate_report(tmp_path)

    after = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
    }

    assert before == after