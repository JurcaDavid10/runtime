"""Independent validation of physical sensitivity benchmarks."""

import csv
import json
import math

from collections import Counter, defaultdict
from dataclasses import asdict

import pytest

from benchmark_ecc_parameterized_ecdlp_physical_sensitivity import (
    FACTORY_SCENARIOS,
    HARDWARE_SCENARIOS,
    FACTORY_ANCHOR,
    load_verified_inputs,
    select_full_width,
    collect_resources,
    validate_reference_anchor,
    write_resource_artifacts,
    sha256_file,
)


@pytest.fixture(scope="module")
def resources():

    logical, anchors, provenance = (
        load_verified_inputs()
    )

    datasets = collect_resources(
        logical,
        anchors,
    )

    return logical, anchors, provenance, datasets


def close(actual, expected):

    assert math.isclose(
        actual,
        expected,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )


def test_configuration_coverage(resources):

    logical, anchors, _, datasets = resources

    assert len(logical) == 432
    assert len(anchors) == 432

    assert len(FACTORY_SCENARIOS) == 6
    assert len(HARDWARE_SCENARIOS) == 27

    expected_ids = {
        row["job_id"]
        for row in logical
    }

    for name, scenarios in (
        ("factory_tradeoffs", FACTORY_SCENARIOS),
        ("hardware_sensitivity", HARDWARE_SCENARIOS),
    ):

        rows = datasets[name]

        actual = {
            (row["logical_job_id"], row["scenario_id"])
            for row in rows
        }

        expected = {
            (job_id, scenario_id)
            for job_id in expected_ids
            for scenario_id in scenarios
        }

        assert actual == expected
        assert len(rows) == len(expected)


def test_assumptions_and_logical_provenance(resources):

    logical, _, _, datasets = resources

    indexed = {
        row["job_id"]: row
        for row in logical
    }

    for name, scenarios in (
        ("factory_tradeoffs", FACTORY_SCENARIOS),
        ("hardware_sensitivity", HARDWARE_SCENARIOS),
    ):

        for row in datasets[name]:

            source = indexed[row["logical_job_id"]]

            assumptions = asdict(
                scenarios[row["scenario_id"]]
            )

            for field, value in assumptions.items():
                assert row[field] == value

            for field in (
                "logical_qubits",
                "t_count",
                "clifford_count",
                "t_depth_lower_bound",
                "t_depth_upper_bound",
                "logical_source_row_sha256",
            ):

                assert row[field] == source[field]


def test_independent_physical_accounting(resources):

    _, _, _, datasets = resources

    for rows in datasets.values():

        for row in rows:

            if row["status"] != "OK":
                continue

            q = row["logical_qubits"]
            t = row["t_count"]
            c = row["clifford_count"]
            d = row["code_distance"]

            f = min(row["factories"], t)

            batches = (t + f - 1) // f

            data = q * (
                1 + row["extra_data_patches_per_qubit"]
            )

            factory = f * row["factory_patches"]
            buffer = f

            patches = data + factory + buffer

            gate_cycles = (t + c) * d

            factory_cycles = (
                batches * row["factory_steps"] * d
            )

            cycles = gate_cycles + factory_cycles

            per_patch = 2 * d * d - 1

            p_logical = row["prefactor"] * (
                row["physical_error_rate"]
                / row["threshold"]
            ) ** ((d + 1) / 2)

            magic_failure = (
                t * row["residual_magic_error"]
            )

            patch_failure = (
                patches * cycles * p_logical
            )

            combined = patch_failure + magic_failure

            assert row["active_factories"] == f
            assert row["factory_batches"] == batches

            assert row["data_patches"] == data
            assert row["factory_reserved_patches"] == factory
            assert row["buffer_patches"] == buffer
            assert row["total_patches"] == patches

            assert row["gate_cycles"] == gate_cycles
            assert row["factory_cycles"] == factory_cycles
            assert row["total_cycles"] == cycles

            assert row["physical_qubits_per_patch"] == per_patch
            assert row["data_physical_qubits"] == data * per_patch

            assert (
                row["factory_physical_qubits"]
                == factory * per_patch
            )

            assert (
                row["buffer_physical_qubits"]
                == buffer * per_patch
            )

            assert (
                row["total_physical_qubits"]
                == patches * per_patch
            )

            close(
                row["logical_error_per_patch_cycle"],
                p_logical,
            )

            close(
                row["magic_failure_union_term"],
                magic_failure,
            )

            close(
                row["patch_failure_union_term"],
                patch_failure,
            )

            close(
                row["modeled_failure_union_bound"],
                combined,
            )

            close(
                row["serial_runtime_s"],
                cycles * row["cycle_time_us"] * 1e-6,
            )

            assert combined <= row["failure_budget"]

            assert 3 <= d <= row["max_distance"]
            assert d % 2 == 1

            # Verify that no smaller supported odd
            # code distance satisfies the failure budget.
            for smaller in range(3, d, 2):

                smaller_cycles = (
                    t + c
                    + batches * row["factory_steps"]
                ) * smaller

                smaller_error = row["prefactor"] * (
                    row["physical_error_rate"]
                    / row["threshold"]
                ) ** ((smaller + 1) / 2)

                smaller_bound = (
                    patches
                    * smaller_cycles
                    * smaller_error
                    + magic_failure
                )

                assert (
                    smaller_bound > row["failure_budget"]
                )


def test_infeasibility_diagnostics(resources):

    _, _, _, datasets = resources

    assert Counter(
        row["status"]
        for row in datasets["factory_tradeoffs"]
    ) == {"OK": 2592}

    assert Counter(
        row["status"]
        for row in datasets["hardware_sensitivity"]
    ) == {
        "OK": 10422,
        "INFEASIBLE": 1242,
    }

    for row in datasets["hardware_sensitivity"]:

        residual = (
            row["t_count"]
            * row["residual_magic_error"]
        )

        close(
            row["magic_failure_union_term"],
            residual,
        )

        if row["status"] == "INFEASIBLE":

            assert row["reason_code"] == (
                "magic_budget_exhausted"
            )

            assert residual >= row["failure_budget"]

            for field in (
                "code_distance",
                "total_physical_qubits",
                "serial_runtime_s",
            ):

                assert row[field] is None


def test_factory_batch_scaling(resources):

    _, _, _, datasets = resources

    groups = defaultdict(list)

    for row in datasets["factory_tradeoffs"]:

        groups[row["logical_job_id"]].append(row)

    assert len(groups) == 432

    for rows in groups.values():

        ordered = sorted(
            rows,
            key=lambda row: row["factories"],
        )

        assert [
            row["factories"]
            for row in ordered
        ] == [1, 2, 4, 8, 16, 32]

        for previous, current in zip(
            ordered,
            ordered[1:],
        ):

            assert (
                current["factory_batches"]
                <= previous["factory_batches"]
            )

            assert (
                current["factory_reserved_patches"]
                >= previous["factory_reserved_patches"]
            )


def test_cycle_time_scaling(resources):

    _, _, _, datasets = resources

    groups = defaultdict(list)

    for row in datasets["hardware_sensitivity"]:

        key = (
            row["logical_job_id"],
            row["physical_error_rate"],
            row["residual_magic_error"],
        )

        groups[key].append(row)

    assert len(groups) == 3888

    variable_fields = {
        "job_id",
        "scenario_id",
        "cycle_time_us",
        "serial_runtime_s",
        "idealized_t_layer_time_lower_bound_s",
        "idealized_t_layer_time_upper_bound_s",
    }

    for rows in groups.values():

        ordered = sorted(
            rows,
            key=lambda row: row["cycle_time_us"],
        )

        assert [
            row["cycle_time_us"]
            for row in ordered
        ] == [0.1, 1.0, 10.0]

        baseline = ordered[1]

        for row in ordered:

            for key, value in baseline.items():

                if key not in variable_fields:
                    assert row[key] == value

            if row["status"] == "OK":

                ratio = (
                    row["cycle_time_us"]
                    / baseline["cycle_time_us"]
                )

                for field in (
                    "serial_runtime_s",
                    "idealized_t_layer_time_lower_bound_s",
                    "idealized_t_layer_time_upper_bound_s",
                ):

                    close(
                        row[field],
                        baseline[field] * ratio,
                    )


def test_physical_error_sensitivity(resources):

    _, _, _, datasets = resources

    groups = defaultdict(list)

    for row in datasets["hardware_sensitivity"]:

        key = (
            row["logical_job_id"],
            row["cycle_time_us"],
            row["residual_magic_error"],
        )

        groups[key].append(row)

    assert len(groups) == 3888

    for rows in groups.values():

        ordered = sorted(
            rows,
            key=lambda row: row["physical_error_rate"],
        )

        assert [
            row["physical_error_rate"]
            for row in ordered
        ] == [1e-4, 1e-3, 3e-3]

        assert len({
            row["status"]
            for row in ordered
        }) == 1

        if ordered[0]["status"] == "OK":

            distances = [
                row["code_distance"]
                for row in ordered
            ]

            assert distances == sorted(distances)

            qubits = [
                row["total_physical_qubits"]
                for row in ordered
            ]

            assert qubits == sorted(qubits)


def test_reject_modified_reference_anchor(resources):

    _, anchors, _, datasets = resources

    modified = [
        dict(row)
        for row in datasets["factory_tradeoffs"]
        if row["scenario_id"] == FACTORY_ANCHOR
    ]

    modified[0]["total_physical_qubits"] += 1

    with pytest.raises(
        ValueError,
        match="Reference scenario mismatch",
    ):

        validate_reference_anchor(
            modified,
            anchors,
            FACTORY_ANCHOR,
        )


def test_reject_duplicate_full_width_configuration(resources):

    logical, _, _, _ = resources

    with pytest.raises(
        ValueError,
        match="Duplicate logical configuration IDs",
    ):

        select_full_width(
            logical + [logical[0]]
        )


def test_artifact_integrity_and_reproducibility(
    resources,
    tmp_path,
):

    _, _, provenance, datasets = resources

    first = tmp_path / "first"
    second = tmp_path / "second"

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        first,
    )

    repeated = write_resource_artifacts(
        datasets,
        provenance,
        second,
    )

    assert manifest == repeated

    assert manifest["dataset_counts"] == {
        "factory_tradeoffs": 2592,
        "hardware_sensitivity": 11664,
    }

    assert manifest["reference_anchor_check_count"] == 864
    assert len(manifest["output_sha256"]) == 4

    for filename, expected in manifest[
        "output_sha256"
    ].items():

        assert sha256_file(first / filename) == expected
        assert sha256_file(second / filename) == expected

    assert (
        first / "experiment_manifest.json"
    ).read_bytes() == (
        second / "experiment_manifest.json"
    ).read_bytes()

    for name, expected in datasets.items():

        actual = json.loads(
            (first / f"{name}.json").read_text()
        )

        assert actual == expected

        with (
            first / f"{name}.csv"
        ).open(newline="") as handle:

            csv_rows = list(csv.DictReader(handle))

        assert len(csv_rows) == len(expected)

        assert [
            row["job_id"]
            for row in csv_rows
        ] == [
            row["job_id"]
            for row in expected
        ]
