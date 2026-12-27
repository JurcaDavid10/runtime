"""Tests for verified parameterized ECC addition logical resources."""

import json

from collections import Counter

import pytest

from qiskit import QuantumCircuit

from ecc_parameterized_reference import (
    PrimeFieldCurve,
)

from ecc_parameterized_gate_accounting import (
    gate_signature,
    counts_from_records,
    collapse_operation_counts,
)

from benchmark_ecc_parameterized_addition_logical import (
    POLICIES,
    DATASETS,
    accounting_marker,
    account_marked_circuit,
    collect_resources,
    derive_inversion_counts,
    sha256_file,
    write_resource_artifacts,
)


@pytest.fixture(scope="module")
def small_study():

    return collect_resources(
        [PrimeFieldCurve(5, 2, 1)],
        verify_small=True,
    )


def test_arithmetic_configuration_coverage(
    small_study,
):
    datasets, _ = small_study

    arity = datasets["arity_resources"]
    logical = datasets["logical_resources"]

    assert len(arity) == 8
    assert len(logical) == 16

    assert {
        row["operation"]
        for row in arity
    } == {
        "general_addition",
        "point_doubling",
        "complete_addition",
    }

    assert sum(
        row["direct_arity_verified"]
        for row in arity
    ) == 4

    assert all(
        row["previous_source_counts_verified"]
        for row in arity
    )


def test_signature_accounting(
    small_study,
):
    datasets, _ = small_study

    for row in datasets["arity_resources"]:

        counts = counts_from_records(
            row["signature_counts"]
        )

        assert sum(counts.values()) == (
            row["source_operations"]
        )

        assert dict(
            collapse_operation_counts(counts)
        ) == row["source_operation_counts"]

        assert max(
            signature.num_controls
            for signature in counts
        ) == row["maximum_controls"]


def test_logical_accounting(
    small_study,
):
    datasets, _ = small_study

    arity = {
        row["job_id"]: row
        for row in datasets["arity_resources"]
    }

    for row in datasets["logical_resources"]:

        source = arity[
            row["arity_job_id"]
        ]

        assert row["source_qubits"] == (
            source["source_qubits"]
        )

        assert row["source_operations"] == (
            source["source_operations"]
        )

        assert row["logical_qubits"] >= (
            row["source_qubits"]
        )

        assert row["magic_states"] == (
            row["t_count"]
        )

        assert (
            0
            <= row["t_depth_lower_bound"]
            <= row["t_depth_upper_bound"]
            <= row["t_count"]
        )

        assert row["t_depth"] is None

        assert row["mcx_policy"] in POLICIES


@pytest.mark.parametrize(
    "architecture,composition,policy,qubits,t_count",
    [
        (
            "exact_mcx",
            "candidate_copy",
            "ccx_chain",
            72,
            212835,
        ),
        (
            "exact_mcx",
            "candidate_copy",
            "rccx_chain",
            72,
            140415,
        ),
        (
            "exact_mcx",
            "controlled_copy",
            "ccx_chain",
            65,
            106855,
        ),
        (
            "exact_mcx",
            "controlled_copy",
            "rccx_chain",
            65,
            70519,
        ),
        (
            "clean_rccx",
            "candidate_copy",
            "ccx_chain",
            75,
            140595,
        ),
        (
            "clean_rccx",
            "candidate_copy",
            "rccx_chain",
            75,
            140415,
        ),
        (
            "clean_rccx",
            "controlled_copy",
            "ccx_chain",
            68,
            70735,
        ),
        (
            "clean_rccx",
            "controlled_copy",
            "rccx_chain",
            68,
            70519,
        ),
    ],
)
def test_verified_complete_addition_logical_resources(
    small_study,
    architecture,
    composition,
    policy,
    qubits,
    t_count,
):
    datasets, _ = small_study

    row = next(
        row
        for row in datasets["logical_resources"]
        if (
            row["operation"] == "complete_addition"
            and row["architecture"] == architecture
            and row["composition"] == composition
            and row["mcx_policy"] == policy
        )
    )

    assert row["logical_qubits"] == qubits
    assert row["t_count"] == t_count


def test_accounting_marker_inverse():

    original = {
        gate_signature("x"): 2,
        gate_signature("rccx"): 3,
        gate_signature("rccx_dg"): 1,
    }

    marker = accounting_marker(
        "qarw_test_marker",
        3,
    ).to_gate()

    circuit = QuantumCircuit(3)

    circuit.append(
        marker,
        [0, 1, 2],
    )

    circuit.append(
        marker.inverse(),
        [0, 1, 2],
    )

    counts = account_marked_circuit(
        circuit,
        {
            "qarw_test_marker": original,
        },
    )

    assert counts == Counter({
        gate_signature("x"): 4,
        gate_signature("rccx"): 4,
        gate_signature("rccx_dg"): 4,
    })


def test_inversion_compute_uncompute():

    square = {
        gate_signature("rccx"): 2,
    }

    multiply = {
        gate_signature("ccx"): 3,
    }

    counts, plan = derive_inversion_counts(
        5,
        square,
        multiply,
    )

    assert len(plan) == 2

    assert counts == Counter({
        gate_signature("rccx"): 2,
        gate_signature("rccx_dg"): 2,
        gate_signature("ccx"): 6,
        gate_signature("cx"): 3,
    })


def test_artifact_integrity_and_reproducibility(
    tmp_path,
    small_study,
):
    datasets, provenance = small_study

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    assert manifest["configuration_counts"] == {
        "arity_resources": 8,
        "logical_resources": 16,
    }

    assert manifest["direct_arity_check_count"] == 4

    assert manifest["maximum_observed_controls"] == 8

    assert len(
        manifest["output_sha256"]
    ) == 4

    for name, expected in (
        manifest["output_sha256"].items()
    ):
        path = tmp_path / name

        assert path.exists()
        assert sha256_file(path) == expected

        if path.suffix == ".csv":
            assert b"\r\n" not in path.read_bytes()

    for name in DATASETS:

        loaded = json.loads(
            (tmp_path / f"{name}.json").read_text()
        )

        assert loaded == datasets[name]

    before = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
    }

    write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    after = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
    }

    assert before == after