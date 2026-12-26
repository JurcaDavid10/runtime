"""Tests for reproducible parameterized scalar resource reports."""

import json
import shutil

import pytest

from report_ecc_parameterized_scalar_resources import (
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

    assert manifest["configuration_count"] == 592

    assert manifest["comparison_count"] == 472

    assert len(manifest["source_sha256"]) == 24

    assert len(input_hashes) == 22

    assert len(datasets["negation_resources"]) == 40

    assert len(datasets["translation_resources"]) == 80

    assert len(datasets["scalar_resources"]) == 472


def test_full_width_selection(source):
    datasets, _, _ = source

    rows = full_width_resources(
        datasets["scalar_resources"]
    )

    assert len(rows) == 40

    for row in rows:
        assert row["base_case"] == "max_order"

        assert row["stage_policy"] == "skip_identity"

        assert (
            row["scalar_bits"]
            == row["full_scalar_width"]
        )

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
        datasets["scalar_resources"],
        width=4,
    )

    assert len(rows) == 40

    for row in rows:
        assert row["base_case"] == "max_order"

        assert row["stage_policy"] == "dense"

        assert row["scalar_bits"] == 4

        assert row["active_stages"] == 4


def test_summary_metrics(source):
    datasets, _, _ = source

    summary = build_summary(datasets)

    assert summary["resource_configuration_count"] == 592

    assert summary["comparison_count"] == 472

    assert summary["curve_count"] == 10

    assert summary["minimum_qubits"] == 60

    assert summary["maximum_qubits"] == 262

    assert (
        summary["maximum_source_operations"]
        == 115851062
    )

    assert (
        summary["minimum_composition_qubits_saved"]
        == 7
    )

    assert (
        summary["maximum_composition_qubits_saved"]
        == 19
    )

    assert (
        summary["maximum_identity_stage_reduction_percent"]
        == pytest.approx(87.50110935023771)
    )

    assert (
        summary["maximum_composition_reduction_percent"]
        == pytest.approx(49.99404838922827)
    )

    best = summary["best_identity_stage_comparison"]

    assert best["base_order"] == 2

    assert best["stages_saved"] == 7

    assert best["source_operations_saved"] == 138033


def test_largest_field_resources(source):
    datasets, _, _ = source

    summary = build_summary(datasets)

    rows = summary[
        "largest_field_full_width_resources"
    ]

    assert len(rows) == 4

    expected = {
        ("exact_mcx", "candidate_copy"): (
            249,
            21118085,
            15672455,
        ),
        ("exact_mcx", "controlled_copy"): (
            230,
            10564217,
            7837991,
        ),
        ("clean_rccx", "candidate_copy"): (
            261,
            104265953,
            96131537,
        ),
        ("clean_rccx", "controlled_copy"): (
            242,
            52139213,
            48068513,
        ),
    }

    for row in rows:
        assert row["modulus"] == 257

        assert row["scalar_bits"] == 9

        assert row["base_order"] == 269

        key = (
            row["architecture"],
            row["composition"],
        )

        assert (
            row["num_qubits"],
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

    modified = tmp_path / "scalar_resources.json"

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

    assert manifest["configuration_count"] == 592

    assert manifest["comparison_count"] == 472

    assert manifest["figure_count"] == 6

    assert len(manifest["source_sha256"]) == 25

    assert len(manifest["input_sha256"]) == 22

    assert len(manifest["output_sha256"]) == 12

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