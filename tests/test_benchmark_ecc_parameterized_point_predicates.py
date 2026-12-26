"""Integrity tests for ECC point-predicate source benchmarks."""

import csv
import json

from ecc_parameterized_reference import (
    PrimeFieldCurve,
)

from benchmark_ecc_parameterized_point_predicates import (
    benchmark_curves,
    collect_source_resources,
    sha256_file,
    write_resource_artifacts,
)


def test_benchmark_curve_selection():
    curves = benchmark_curves()

    assert len(curves) == 10

    assert len(set(curves)) == 10

    assert PrimeFieldCurve(7, 1, 0) in curves


def test_source_resource_measurement():
    curve = PrimeFieldCurve(5, 2, 1)

    rows = collect_source_resources(
        [curve]
    )

    assert len(rows) == 3

    by_configuration = {
        (
            row["operation"],
            row["architecture"],
        ): row
        for row in rows
    }

    selector = by_configuration[
        ("case_selection", "exact_mcx")
    ]

    exact = by_configuration[
        ("point_validity", "exact_mcx")
    ]

    rccx = by_configuration[
        ("point_validity", "clean_rccx")
    ]

    assert selector["num_qubits"] == 23
    assert selector["workspace_qubits"] == 3

    assert exact["num_qubits"] == 20
    assert rccx["num_qubits"] == 26

    for row in rows:
        assert row["modulus"] == 5

        assert row["source_size"] > 0
        assert row["source_depth"] > 0

        assert row["source_size"] == sum(
            row["operation_counts"].values()
        )

        assert row["num_qubits"] == (
            row["data_qubits"]
            + row["workspace_qubits"]
        )

        assert (
            row["resource_scope"]
            == "direct_source_count"
        )


def test_artifact_integrity_and_reproducibility(
    tmp_path,
):
    rows = collect_source_resources(
        [PrimeFieldCurve(5, 2, 1)]
    )

    manifest = write_resource_artifacts(
        rows,
        tmp_path,
    )

    assert manifest["configuration_count"] == 3

    json_path = (
        tmp_path / "source_resources.json"
    )

    csv_path = (
        tmp_path / "source_resources.csv"
    )

    manifest_path = (
        tmp_path / "experiment_manifest.json"
    )

    parsed = json.loads(
        json_path.read_text()
    )

    assert parsed == rows
    assert b"\r\n" not in csv_path.read_bytes()
    with csv_path.open(
        newline="",
        encoding="utf-8",
    ) as handle:
        csv_rows = list(
            csv.DictReader(handle)
        )

    assert len(csv_rows) == len(rows)

    for csv_row, json_row in zip(
        csv_rows,
        rows,
    ):
        assert int(
            csv_row["num_qubits"]
        ) == json_row["num_qubits"]

        assert int(
            csv_row["source_size"]
        ) == json_row["source_size"]

        assert json.loads(
            csv_row["operation_counts"]
        ) == json_row["operation_counts"]

    for filename, expected_hash in (
        manifest["output_sha256"].items()
    ):
        assert (
            sha256_file(tmp_path / filename)
            == expected_hash
        )

    # Rewriting the same measurements must reproduce
    # identical artifacts.

    files = [
        json_path,
        csv_path,
        manifest_path,
    ]

    before = {
        path.name: sha256_file(path)
        for path in files
    }

    write_resource_artifacts(
        rows,
        tmp_path,
    )

    after = {
        path.name: sha256_file(path)
        for path in files
    }

    assert before == after