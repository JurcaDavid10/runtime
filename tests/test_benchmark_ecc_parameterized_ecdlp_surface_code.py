import json
import math

from collections import Counter

import pytest

from benchmark_ecc_parameterized_ecdlp_surface_code import (
    PHYSICAL_OPTIONAL_FIELDS,
    collect_resources,
    load_verified_inputs,
    validate_logical_input,
    write_resource_artifacts,
    sha256_file,
)


@pytest.fixture(scope="module")
def inputs():
    return load_verified_inputs()


@pytest.fixture(scope="module")
def datasets(inputs):
    logical, _ = inputs

    return collect_resources(logical)


def test_logical_input_coverage(datasets):
    rows = datasets["logical_inputs"]

    assert len(rows) == 4128

    assert {
        row["physical_input_status"]
        for row in rows
    } == {"READY"}


def test_physical_scenario_coverage(datasets):
    rows = datasets["physical_scenarios"]

    assert len(rows) == 20640

    assert len({
        row["job_id"]
        for row in rows
    }) == 20640

    assert Counter(
        row["status"] for row in rows
    ) == {
        "OK": 12900,
        "INFEASIBLE": 7740,
    }

    expected = {
        "magic_1e-07": 0,
        "magic_1e-09": 1458,
        "magic_1e-10": 3216,
        "magic_1e-11": 4098,
        "magic_1e-12": 4128,
    }

    for scenario, count in expected.items():
        assert sum(
            row["scenario_id"] == scenario
            and row["status"] == "OK"
            for row in rows
        ) == count


def test_source_provenance(datasets):
    index = {
        row["job_id"]: row
        for row in datasets["logical_inputs"]
    }

    for row in datasets["physical_scenarios"]:
        logical = index[row["logical_job_id"]]

        assert row["logical_source_row_sha256"] == (
            logical["logical_source_row_sha256"]
        )

        for field in (
            "logical_qubits",
            "t_count",
            "clifford_count",
            "t_depth_lower_bound",
            "t_depth_upper_bound",
        ):
            assert row[field] == logical[field]


def test_independent_physical_accounting(datasets):
    for row in datasets["physical_scenarios"]:
        if row["status"] != "OK":
            continue

        distance = row["code_distance"]

        assert distance % 2 == 1

        assert 3 <= distance <= row["max_distance"]

        factories = min(
            row["factories"],
            row["t_count"],
        )

        batches = (
            row["t_count"] + factories - 1
        ) // factories

        data_patches = (
            row["logical_qubits"]
            * (1 + row["extra_data_patches_per_qubit"])
        )

        factory_patches = (
            factories * row["factory_patches"]
        )

        patches = (
            data_patches + factory_patches + factories
        )

        base_cycles = (
            row["t_count"]
            + row["clifford_count"]
            + batches * row["factory_steps"]
        )

        cycles = base_cycles * distance

        magic_error = (
            row["t_count"] * row["residual_magic_error"]
        )

        logical_error = (
            row["prefactor"]
            * (
                row["physical_error_rate"]
                / row["threshold"]
            ) ** ((distance + 1) / 2)
        )

        bound = (
            patches * cycles * logical_error
            + magic_error
        )

        assert row["total_patches"] == patches

        assert row["total_physical_qubits"] == (
            patches * (2 * distance ** 2 - 1)
        )

        assert row["total_cycles"] == cycles

        assert row["modeled_failure_union_bound"] == (
            pytest.approx(bound)
        )

        assert bound <= row["failure_budget"]

        assert row["serial_runtime_s"] == pytest.approx(
            cycles * row["cycle_time_us"] * 1e-6
        )

        if distance > 3:
            d = distance - 2

            previous_bound = (
                patches
                * base_cycles
                * d
                * row["prefactor"]
                * (
                    row["physical_error_rate"]
                    / row["threshold"]
                ) ** ((d + 1) / 2)
                + magic_error
            )

            assert previous_bound > row["failure_budget"]


def test_infeasible_scenarios(datasets):
    rows = datasets["physical_scenarios"]

    for row in rows:
        if row["status"] != "INFEASIBLE":
            continue

        assert row["reason_code"] == (
            "magic_budget_exhausted"
        )

        assert (
            row["magic_failure_union_term"]
            >= row["failure_budget"]
        )

        assert all(
            row[field] is None
            for field in PHYSICAL_OPTIONAL_FIELDS
        )


def test_largest_configuration(datasets):
    row = max(
        (
            row
            for row in datasets["physical_scenarios"]
            if row["scenario_id"] == "magic_1e-12"
        ),
        key=lambda row: row["t_count"],
    )

    assert row["t_count"] == 1483980246

    assert row["status"] == "OK"

    assert row["code_distance"] == 31

    assert row["total_physical_qubits"] == 1137232

    assert math.isclose(
        row["serial_runtime_s"] / 3600,
        62.68960606527777,
    )


def test_reject_modified_logical_input(inputs):
    logical, _ = inputs

    row = {
        **logical[0],
        "status": "estimated",
        "magic_states": logical[0]["t_count"] + 1,
    }

    with pytest.raises(
        ValueError,
        match="Magic-state demand mismatch",
    ):
        validate_logical_input(row)


def test_artifact_integrity_and_reproducibility(
    inputs,
    datasets,
    tmp_path,
):
    _, provenance = inputs

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    assert len(manifest["output_sha256"]) == 4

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

    repeated = write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    assert repeated == manifest
