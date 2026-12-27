import json
import struct

from ecc_parameterized_ecdlp_logical_visualizations import (
    PLOT_FILES,
)

import pytest

from report_parameterized_ecdlp_logical_resources import (
    load_verified_resources,
    collect_report_datasets,
    build_summary,
    render_report,
    write_report_artifacts,
    sha256_file,
)


@pytest.fixture(scope="module")
def inputs():
    return load_verified_resources()


@pytest.fixture(scope="module")
def datasets(inputs):
    logical, _ = inputs

    return collect_report_datasets(logical)


def test_consolidated_dataset_coverage(datasets):
    assert {
        name: len(rows)
        for name, rows in datasets.items()
    } == {
        "matched_comparisons": 8256,
        "comparison_summary": 8,
        "full_width_scaling": 432,
        "adjacent_field_scaling": 384,
        "same_width_comparisons": 912,
        "precision_tradeoffs": 4128,
        "precision_choices": 1376,
        "pareto_frontiers": 301,
        "pareto_group_summary": 172,
    }


def test_summary_metrics(inputs, datasets):
    logical, _ = inputs

    summary = build_summary(
        logical,
        datasets,
    )

    assert summary["logical_configuration_count"] == 4128

    assert summary["resource_ranges"][
        "logical_qubits"
    ]["maximum"] == 279

    assert summary["resource_ranges"][
        "t_count"
    ]["maximum"] == 1483980246

    assert summary["pareto_summary"][
        "single_execution"
    ]["frontier_configuration_count"] == 516

    assert summary["pareto_summary"][
        "certified_recovery_99"
    ]["frontier_configuration_count"] == 190

    assert len(
        summary["representative_full_width_scaling"]
    ) == 9

    assert len(
        summary["representative_precision_example"]
    ) == 3


def test_report_contents(inputs, datasets):
    logical, _ = inputs

    report = render_report(
        build_summary(logical, datasets)
    )

    for heading in (
        "Experimental coverage",
        "Matched optimization comparisons",
        "Representative full-width scaling",
        "Same-width cross-field comparisons",
        "Precision and recovery-cost analysis",
        "Pareto analysis",
        "Methodological limitations",
    ):
        assert heading in report

    assert "4,128" in report
    assert "8,256" in report
    assert "1,483,980,246" in report

    for filename in PLOT_FILES:
        assert filename in report

    assert "Architecture and lowering interactions" in report
    assert "Nondominated optimization policies" in report


def test_report_artifact_integrity(
    inputs,
    datasets,
    tmp_path,
):
    logical, provenance = inputs

    manifest = write_report_artifacts(
        logical,
        datasets,
        provenance,
        tmp_path,
    )

    assert len(manifest["output_sha256"]) == 29

    for filename in PLOT_FILES:
        assert filename in manifest["output_sha256"]

        data = (tmp_path / filename).read_bytes()

        assert data[:8] == bytes.fromhex("89504e470d0a1a0a")

        width, height = struct.unpack(
            ">II",
            data[16:24],
        )

        assert width >= 800
        assert height >= 500

    for filename, expected in manifest[
        "output_sha256"
    ].items():
        assert sha256_file(
            tmp_path / filename
        ) == expected

    for name, rows in datasets.items():
        actual = json.loads(
            (tmp_path / f"{name}.json").read_text()
        )

        assert actual == rows

    repeated = write_report_artifacts(
        logical,
        datasets,
        provenance,
        tmp_path,
    )

    assert repeated == manifest
