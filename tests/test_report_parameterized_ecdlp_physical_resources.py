import csv
import hashlib
import json

import pytest
from PIL import Image

from report_parameterized_ecdlp_physical_resources import (
    ROOT,
    load_verified_inputs,
    collect_analysis,
    export_datasets,
    build_summary,
    write_report_artifacts,
)


EXPECTED_COUNTS = {
    "adjacent_field_comparisons": 384,
    "comparison_summary": 117,
    "factory_choice_summary": 7,
    "factory_choices": 432,
    "field_scaling_summary": 9,
    "full_width_scaling": 432,
    "matched_comparisons_cycle_time_us": 7776,
    "matched_comparisons_epsilon_per_rotation": 2752,
    "matched_comparisons_factories": 2160,
    "matched_comparisons_physical_error_rate": 7776,
    "matched_comparisons_residual_magic_error": 7776,
    "physical_pareto_fronts": 3542,
    "physical_pareto_groups": 1114,
    "physical_pareto_summary": 4,
    "recovery_transitions": 13,
}

FIGURES = {
    "cycle_duration_sensitivity.png",
    "factory_resource_tradeoffs.png",
    "joint_physical_pareto.png",
    "optimal_factory_selection.png",
    "physical_error_sensitivity.png",
    "physical_precision_tradeoffs.png",
    "physical_qubit_scaling.png",
    "physical_recovery_runtime_scaling.png",
    "recovery_certification_coverage.png",
}

REPORT = "parameterized_ecdlp_physical_report.md"


def read_json(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def resources():
    datasets, provenance = load_verified_inputs()
    analysis = collect_analysis(datasets)

    return datasets, analysis, provenance


@pytest.fixture(scope="module")
def artifacts(resources, tmp_path_factory):
    datasets, analysis, provenance = resources

    directory = tmp_path_factory.mktemp(
        "physical_reports"
    )

    manifest = write_report_artifacts(
        datasets,
        analysis,
        provenance,
        directory,
    )

    return directory, manifest


def test_analytical_coverage(resources):
    datasets, analysis, _ = resources

    assert {
        name: len(rows)
        for name, rows in datasets.items()
    } == {
        "reference_recovery": 20640,
        "factory_recovery": 2592,
        "hardware_recovery": 11664,
    }

    assert len(analysis) == 11

    exported = export_datasets(analysis)

    assert {
        name: len(rows)
        for name, rows in exported.items()
    } == EXPECTED_COUNTS

    assert len(exported) == 15

    assert sum(EXPECTED_COUNTS.values()) == 34294


def test_summary_accounting(resources):
    datasets, analysis, _ = resources

    summary = build_summary(
        datasets,
        analysis,
    )

    assert summary["source_configuration_count"] == 34896

    assert summary["recovery_status_counts"] == {
        "CERTIFIED": 24004,
        "NO_LOGICAL_CERTIFICATE": 1910,
        "PHYSICALLY_INFEASIBLE": 8982,
    }

    assert summary["increased_shot_bound_count"] == 6312
    assert summary["analytical_record_count"] == 34294
    assert summary["same_width_comparison_count"] == 96


def test_artifact_coverage(artifacts):
    directory, manifest = artifacts

    expected = {
        f"{name}.{extension}"
        for name in EXPECTED_COUNTS
        for extension in ("csv", "json")
    }

    expected.update(FIGURES)

    expected.update({
        REPORT,
        "summary_metrics.json",
    })

    assert len(expected) == 41

    assert set(manifest["output_sha256"]) == expected

    assert set(manifest["visualizations"]) == FIGURES

    assert manifest["analytical_record_count"] == 34294
    assert manifest["exported_dataset_count"] == 15

    assert {
        path.name
        for path in directory.iterdir()
        if path.is_file()
    } == expected | {"report_manifest.json"}

    assert read_json(
        directory / "report_manifest.json"
    ) == manifest


def test_manifest_integrity(artifacts):
    directory, manifest = artifacts

    for section in (
        "source_sha256",
        "input_sha256",
        "output_sha256",
    ):
        assert manifest[section]

        for filename, expected in manifest[section].items():

            path = (
                directory / filename
                if section == "output_sha256"
                else ROOT / filename
            )

            assert path.is_file(), filename

            assert digest(path) == expected, filename


def test_dataset_serialization(resources, artifacts):
    _, analysis, _ = resources
    directory, _ = artifacts

    exported = export_datasets(analysis)

    for name, expected in exported.items():

        rows = read_json(
            directory / f"{name}.json"
        )

        assert rows == expected
        assert len(rows) == EXPECTED_COUNTS[name]

        with (directory / f"{name}.csv").open(
            newline=""
        ) as handle:

            reader = csv.DictReader(handle)

            count = 0

            for original, serialized in zip(rows, reader):

                for key in reader.fieldnames:

                    expected_value = original.get(key)
                    actual_value = serialized[key]

                    if expected_value is None:

                        assert actual_value in (
                            "",
                            "null",
                        ), (name, key)

                    elif isinstance(
                        expected_value,
                        (dict, list, bool, int, float),
                    ):

                        assert (
                            json.loads(actual_value)
                            == expected_value
                        ), (name, key)

                    else:

                        assert (
                            actual_value == str(expected_value)
                        ), (name, key)

                count += 1

            assert count == len(rows)

            assert next(reader, None) is None


def test_figures_and_scientific_report(artifacts):
    directory, _ = artifacts

    report = (
        directory / REPORT
    ).read_text()

    for filename in FIGURES:

        path = directory / filename

        assert path.stat().st_size > 10000

        with Image.open(path) as figure:
            assert figure.format == "PNG"
            assert figure.width >= 1000
            assert figure.height >= 800

            figure.verify()

        assert f"]({filename})" in report

    assert (
        "No production-scale elliptic curve resource extrapolation"
        in report
    )

    assert (
        "they are not an asymptotic scaling law"
        in report
    )


def test_full_report_reproducibility(
    resources,
    artifacts,
    tmp_path,
):
    datasets, analysis, provenance = resources
    original_directory, original = artifacts

    repeated = write_report_artifacts(
        datasets,
        analysis,
        provenance,
        tmp_path,
    )

    assert repeated == original

    for filename, expected in original["output_sha256"].items():

        assert digest(
            original_directory / filename
        ) == expected

        assert digest(
            tmp_path / filename
        ) == expected

    assert read_json(
        tmp_path / "report_manifest.json"
    ) == original
