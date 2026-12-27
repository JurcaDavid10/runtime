"""Tests for verified Clifford-T gate resource calibration."""

import pytest

from qiskit import QuantumCircuit

from qiskit.circuit.library import RCCXGate

from benchmark_fault_tolerant import (
    POLICIES,
    lower_controlled_x,
    estimate_fault_tolerant_resources,
)

from ecc_parameterized_gate_accounting import (
    gate_signature,
    analyze_arity_hierarchy,
)

from ecc_parameterized_logical_resources import (
    calibrate_gate_signature,
    calibrate_gate_library,
    index_calibrations,
    estimate_histogram_logical_resources,
    write_calibration_artifacts,
    load_verified_calibration,
    sha256_file,
)


@pytest.fixture(scope="module")
def calibrations():

    return calibrate_gate_library(
        max_controls=6
    )


# ============================================================
# FIXED GATE RESOURCE CALIBRATION
# ============================================================

def test_calibrated_primitive_costs(
    calibrations,
):
    indexed = index_calibrations(
        calibrations
    )

    expected_t_counts = {
        "x": 0,
        "cx": 0,
        "ccx": 7,
        "rccx": 4,
        "rccx_dg": 4,
    }

    for policy in POLICIES:

        for name, expected in (
            expected_t_counts.items()
        ):

            row = indexed[
                (
                    policy,
                    gate_signature(name),
                )
            ]

            assert row["t_count"] == expected

            assert row["magic_states"] == expected

            assert row[
                "lowering_extra_qubits"
            ] == 0

            assert row[
                "lowering_validation_scope"
            ] == (
                "exhaustive_basis_and_relative_phase"
            )


# ============================================================
# MULTI-CONTROLLED GATE POLICY CALIBRATION
# ============================================================

def test_mcx_policy_calibration(
    calibrations,
):
    indexed = index_calibrations(
        calibrations
    )

    for controls in range(
        3,
        7,
    ):
        signature = gate_signature(
            "mcx",
            controls,
        )

        exact = indexed[
            (
                "ccx_chain",
                signature,
            )
        ]

        relative = indexed[
            (
                "rccx_chain",
                signature,
            )
        ]

        assert exact[
            "lowering_extra_qubits"
        ] == controls - 2

        assert relative[
            "lowering_extra_qubits"
        ] == controls - 2

        assert (
            relative["t_count"]
            < exact["t_count"]
        )

        assert exact[
            "lowering_validation_samples"
        ] == 2 ** (
            controls + 1
        )

        assert relative[
            "lowering_validation_samples"
        ] == 2 ** (
            controls + 1
        )


def test_large_control_signature():
    signature = gate_signature(
        "mcx",
        24,
    )

    for policy in POLICIES:

        row = calibrate_gate_signature(
            signature,
            policy,
        )

        assert row["num_controls"] == 24

        assert row["source_qubits"] == 25

        assert row[
            "lowering_extra_qubits"
        ] == 22

        assert row[
            "logical_qubits"
        ] == 47

        assert row["t_count"] > 0

        assert row[
            "lowering_validation_scope"
        ] == (
            "sampled_basis_and_relative_phase"
        )

        assert row[
            "lowering_validation_samples"
        ] >= 96


# ============================================================
# DIRECT VERSUS COMPOSITIONAL LOGICAL RESOURCES
# ============================================================

@pytest.mark.parametrize(
    "policy",
    POLICIES,
)
def test_compositional_logical_estimation(
    calibrations,
    policy,
):
    circuit = QuantumCircuit(6)

    circuit.x(0)

    circuit.cx(0, 1)

    circuit.ccx(0, 1, 2)

    circuit.mcx(
        [0, 1, 2],
        3,
    )

    circuit.rccx(
        1,
        2,
        3,
    )

    circuit.mcx(
        [0, 1, 2, 3, 4],
        5,
    )

    circuit.append(
        RCCXGate().inverse(),
        [1, 2, 3],
    )

    accounting = analyze_arity_hierarchy(
        circuit
    )

    derived = (
        estimate_histogram_logical_resources(
            accounting.signature_counts,
            calibrations,
            policy,
            circuit.num_qubits,
        )
    )

    lowered = lower_controlled_x(
        circuit,
        policy,
    )

    direct = (
        estimate_fault_tolerant_resources(
            lowered
        )
    )

    assert derived["logical_qubits"] == (
        direct.logical_qubits
    )

    assert derived["t_count"] == (
        direct.t_count
    )

    assert derived["clifford_count"] == (
        direct.clifford_count
    )

    assert derived["magic_states"] == (
        direct.magic_states
    )

    assert derived["gate_counts"] == (
        direct.gate_counts
    )

    assert derived["t_depth"] is None

    assert (
        derived["t_depth_lower_bound"]
        <= direct.t_depth
        <= derived["t_depth_upper_bound"]
    )


# ============================================================
# INTEGRITY-VERIFIED CALIBRATION ARTIFACTS
# ============================================================

def test_calibration_integrity(
    calibrations,
    tmp_path,
):
    manifest = write_calibration_artifacts(
        calibrations,
        tmp_path,
    )

    assert manifest[
        "configuration_count"
    ] == 18

    assert manifest[
        "maximum_controls"
    ] == 6

    assert len(
        manifest["source_sha256"]
    ) == 6

    assert len(
        manifest["output_sha256"]
    ) == 2

    loaded, loaded_manifest = (
        load_verified_calibration(
            tmp_path
        )
    )

    assert loaded == calibrations

    assert loaded_manifest == manifest

    before = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
        if path.is_file()
    }

    write_calibration_artifacts(
        calibrations,
        tmp_path,
    )

    after = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
        if path.is_file()
    }

    assert before == after

    path = (
        tmp_path / "gate_calibration.json"
    )

    with path.open("ab") as handle:
        handle.write(b"\n")

    with pytest.raises(
        ValueError,
        match="SHA-256 mismatch",
    ):
        load_verified_calibration(
            tmp_path
        )


# ============================================================
# INVALID AND EMPTY RESOURCE CONFIGURATIONS
# ============================================================

def test_invalid_calibration_configuration(
    calibrations,
):
    with pytest.raises(ValueError):

        calibrate_gate_library(
            max_controls=2
        )

    with pytest.raises(ValueError):

        calibrate_gate_library(
            max_controls=25
        )

    with pytest.raises(
        ValueError,
        match="Missing gate calibration",
    ):
        estimate_histogram_logical_resources(
            {
                gate_signature(
                    "mcx",
                    8,
                ): 10
            },
            calibrations,
            "ccx_chain",
            10,
        )

    with pytest.raises(
        ValueError,
        match="Unsupported MCX lowering policy",
    ):
        estimate_histogram_logical_resources(
            {},
            calibrations,
            "unknown_policy",
            10,
        )


def test_empty_logical_histogram(
    calibrations,
):
    result = (
        estimate_histogram_logical_resources(
            {},
            calibrations,
            "ccx_chain",
            10,
        )
    )

    assert result["source_operations"] == 0

    assert result["logical_qubits"] == 10

    assert result["lowering_extra_qubits"] == 0

    assert result["t_count"] == 0

    assert result["t_depth_lower_bound"] == 0

    assert result["t_depth_upper_bound"] == 0

    assert result["gate_counts"] == {}