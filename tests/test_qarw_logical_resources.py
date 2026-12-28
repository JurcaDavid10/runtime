import json
import math

import pytest

from qiskit import QuantumCircuit
from qiskit.circuit import Gate, Parameter

from q8s.runtime.qarw import (
    LogicalResourceConfig,
    LogicalResourceResult,
    estimate_logical_resources,
)

from q8s.runtime.qprov.fault_tolerant_resources import (
    CLIFFORD_GATES,
    T_GATES,
    estimate_fault_tolerant_resources,
)


def test_default_configuration():
    configuration = LogicalResourceConfig()

    assert configuration.max_decomposition_levels == 32

    assert configuration.to_dict() == {
        "max_decomposition_levels": 32,
    }


@pytest.mark.parametrize(
    "value",
    [
        0,
        -1,
        129,
        True,
        False,
        1.5,
        "32",
        None,
    ],
)
def test_invalid_decomposition_limits(value):
    with pytest.raises(ValueError):
        LogicalResourceConfig(
            max_decomposition_levels=value,
        )


@pytest.mark.parametrize("value", [1, 32, 128])
def test_valid_decomposition_limits(value):
    configuration = LogicalResourceConfig(
        max_decomposition_levels=value,
    )

    assert configuration.max_decomposition_levels == value


def test_invalid_circuit_type():
    with pytest.raises(TypeError, match="QuantumCircuit"):
        estimate_logical_resources("not a circuit")


def test_invalid_configuration_type():
    with pytest.raises(
        TypeError,
        match="LogicalResourceConfig",
    ):
        estimate_logical_resources(
            QuantumCircuit(1),
            configuration={"max_decomposition_levels": 32},
        )


def test_zero_qubit_circuit_rejected():
    with pytest.raises(
        ValueError,
        match="at least one qubit",
    ):
        estimate_logical_resources(
            QuantumCircuit(),
        )


def test_empty_allocated_circuit():
    circuit = QuantumCircuit(3)

    result = estimate_logical_resources(circuit)

    assert result.resources.logical_qubits == 3
    assert result.resources.t_count == 0
    assert result.resources.t_depth == 0
    assert result.resources.clifford_count == 0
    assert result.resources.magic_states == 0
    assert result.resources.gate_counts == {}


def test_clifford_only_circuit():
    circuit = QuantumCircuit(2)

    circuit.h(0)
    circuit.s(1)
    circuit.cx(0, 1)

    result = estimate_logical_resources(circuit)

    assert result.resources.logical_qubits == 2
    assert result.resources.t_count == 0
    assert result.resources.t_depth == 0
    assert result.resources.clifford_count == 3
    assert result.resources.magic_states == 0


def test_dependency_aware_t_depth():
    circuit = QuantumCircuit(2)

    circuit.t(0)
    circuit.t(1)
    circuit.cx(0, 1)
    circuit.t(0)
    circuit.tdg(1)

    result = estimate_logical_resources(circuit)

    assert result.resources.t_count == 4
    assert result.resources.t_depth == 2
    assert result.resources.clifford_count == 1
    assert result.resources.magic_states == 4


def test_barrier_synchronizes_t_layers():
    circuit = QuantumCircuit(2)

    circuit.t(0)
    circuit.t(0)
    circuit.barrier(0, 1)
    circuit.t(1)

    result = estimate_logical_resources(circuit)

    assert result.resources.t_count == 3
    assert result.resources.t_depth == 3
    assert "barrier" not in result.resources.gate_counts


@pytest.mark.parametrize(
    "gate_name",
    sorted(CLIFFORD_GATES | T_GATES),
)
def test_standard_primitive_gate_support(gate_name):
    circuit = QuantumCircuit(2)

    two_qubit_gates = {
        "cx",
        "cy",
        "cz",
        "swap",
        "ecr",
        "dcx",
    }

    gate_method = getattr(circuit, gate_name)

    if gate_name in two_qubit_gates:
        gate_method(0, 1)
    else:
        gate_method(0)

    result = estimate_logical_resources(circuit)

    assert result.resources.gate_counts == {
        gate_name: 1,
    }

    assert result.resources == (
        estimate_fault_tolerant_resources(circuit)
    )


@pytest.mark.parametrize(
    "gate_name,expected_t_count",
    [
        ("ccx", 7),
        ("rccx", 4),
    ],
)
def test_exact_recursive_decomposition(
    gate_name,
    expected_t_count,
):
    circuit = QuantumCircuit(3)

    getattr(circuit, gate_name)(0, 1, 2)

    result = estimate_logical_resources(circuit)

    assert result.resources.t_count == expected_t_count

    assert result.resources == (
        estimate_fault_tolerant_resources(circuit)
    )


def test_composite_gate_support():
    definition = QuantumCircuit(
        2,
        name="logical_composite",
    )

    definition.h(0)
    definition.t(0)
    definition.cx(0, 1)
    definition.tdg(1)

    circuit = QuantumCircuit(2)

    circuit.append(
        definition.to_gate(),
        [0, 1],
    )

    result = estimate_logical_resources(circuit)

    assert result.resources.t_count == 2
    assert result.resources.clifford_count == 2

    assert result.resources == (
        estimate_fault_tolerant_resources(circuit)
    )


def test_composite_instruction_support():
    definition = QuantumCircuit(
        1,
        name="logical_instruction",
    )

    definition.h(0)
    definition.t(0)

    circuit = QuantumCircuit(1)

    circuit.append(
        definition.to_instruction(),
        [0],
    )

    result = estimate_logical_resources(circuit)

    assert result.resources.t_count == 1
    assert result.resources.clifford_count == 1


@pytest.mark.parametrize(
    "gate_name",
    ["rx", "ry", "rz", "p"],
)
def test_rotation_rejected_even_for_fixed_angle(gate_name):
    circuit = QuantumCircuit(1)

    getattr(circuit, gate_name)(
        math.pi / 4,
        0,
    )

    with pytest.raises(
        ValueError,
        match="Clifford\\+T",
    ):
        estimate_logical_resources(circuit)


def test_unsupported_u_gate():
    circuit = QuantumCircuit(1)

    circuit.u(0.1, 0.2, 0.3, 0)

    with pytest.raises(
        ValueError,
        match="Clifford\\+T",
    ):
        estimate_logical_resources(circuit)


def test_unbound_parameters_rejected():
    circuit = QuantumCircuit(1)

    circuit.rz(Parameter("theta"), 0)

    with pytest.raises(
        ValueError,
        match="unbound parameters",
    ):
        estimate_logical_resources(circuit)


def test_measurement_rejected():
    circuit = QuantumCircuit(1, 1)

    circuit.h(0)
    circuit.measure(0, 0)

    with pytest.raises(
        ValueError,
        match="Classical-bit",
    ):
        estimate_logical_resources(circuit)


def test_classical_control_rejected():
    circuit = QuantumCircuit(1, 1)

    with circuit.if_test(
        (circuit.clbits[0], True)
    ):
        circuit.t(0)

    with pytest.raises(ValueError):
        estimate_logical_resources(circuit)


def test_reset_rejected():
    circuit = QuantumCircuit(1)

    circuit.reset(0)

    with pytest.raises(
        ValueError,
        match="reset",
    ):
        estimate_logical_resources(circuit)


def test_delay_rejected():
    circuit = QuantumCircuit(1)

    circuit.delay(10, 0)

    with pytest.raises(
        ValueError,
        match="delay",
    ):
        estimate_logical_resources(circuit)


def test_unused_classical_register_allowed():
    circuit = QuantumCircuit(1, 2)

    circuit.t(0)

    result = estimate_logical_resources(circuit)

    assert result.input_metrics["num_clbits"] == 2
    assert result.resources.t_count == 1


def test_unknown_opaque_gate_rejected():
    circuit = QuantumCircuit(1)

    circuit.append(
        Gate("opaque_custom_gate", 1, []),
        [0],
    )

    with pytest.raises(
        ValueError,
        match="no usable exact",
    ):
        estimate_logical_resources(circuit)


@pytest.mark.parametrize(
    "name",
    ["t", "h", "x", "barrier"],
)
def test_reserved_gate_name_collision_rejected(name):
    circuit = QuantumCircuit(1)

    circuit.append(
        Gate(name, 1, []),
        [0],
    )

    with pytest.raises(
        ValueError,
        match="standard Qiskit",
    ):
        estimate_logical_resources(circuit)


def test_nested_gate_name_collision_rejected():
    inner = QuantumCircuit(
        1,
        name="custom_composite",
    )

    inner.append(
        Gate("t", 1, []),
        [0],
    )

    circuit = QuantumCircuit(1)

    circuit.append(
        inner.to_gate(),
        [0],
    )

    with pytest.raises(
        ValueError,
        match="standard Qiskit",
    ):
        estimate_logical_resources(circuit)


def test_decomposition_limit_enforced():
    inner = QuantumCircuit(
        1,
        name="inner_gate",
    )

    inner.t(0)

    outer = QuantumCircuit(
        1,
        name="outer_gate",
    )

    outer.append(
        inner.to_gate(),
        [0],
    )

    circuit = QuantumCircuit(1)

    circuit.append(
        outer.to_gate(),
        [0],
    )

    with pytest.raises(
        ValueError,
        match="Decomposition limit",
    ):
        estimate_logical_resources(
            circuit,
            LogicalResourceConfig(
                max_decomposition_levels=1,
            ),
        )


def test_source_circuit_preserved():
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.ccx(0, 1, 2)
    circuit.tdg(2)

    original = circuit.copy()

    estimate_logical_resources(circuit)

    assert circuit == original

    assert dict(circuit.count_ops()) == (
        dict(original.count_ops())
    )


def test_global_phase_not_counted_as_gate():
    circuit = QuantumCircuit(1)

    circuit.t(0)

    original_result = estimate_logical_resources(
        circuit,
    )

    circuit.global_phase = 0.73

    shifted_result = estimate_logical_resources(
        circuit,
    )

    assert original_result.resources == (
        shifted_result.resources
    )


def test_result_schema_and_scope():
    circuit = QuantumCircuit(2)

    circuit.h(0)
    circuit.t(1)

    result = estimate_logical_resources(circuit)

    assert isinstance(
        result,
        LogicalResourceResult,
    )

    payload = result.to_dict()

    assert payload["schema_version"] == 1

    assert payload["resource_level"] == "logical"

    assert payload["circuit_scope"] == "provided_circuit"

    assert payload["resources"]["t_count"] == 1

    assert payload["input_metrics"] == {
        "num_qubits": 2,
        "num_clbits": 0,
        "operation_count": 2,
        "operation_counts": {
            "h": 1,
            "t": 1,
        },
    }

    methodology = payload["methodology"]

    assert methodology["execution_performed"] is False
    assert methodology["transpilation_performed"] is False
    assert methodology["approximation_performed"] is False

    assert (
        methodology["physical_estimation_performed"]
        is False
    )


def test_result_json_round_trip():
    circuit = QuantumCircuit(2)

    circuit.h(0)
    circuit.t(1)

    result = estimate_logical_resources(circuit)

    assert json.loads(result.to_json()) == (
        result.to_dict()
    )


def test_deterministic_serialization():
    circuit = QuantumCircuit(3)

    circuit.ccx(0, 1, 2)
    circuit.t(2)

    first = estimate_logical_resources(circuit)
    second = estimate_logical_resources(circuit)

    assert first.to_json() == second.to_json()


def test_export_detached_from_result():
    circuit = QuantumCircuit(1)

    circuit.t(0)

    result = estimate_logical_resources(circuit)

    exported = result.to_dict()

    exported["resources"]["gate_counts"]["t"] = 100

    exported["input_metrics"][
        "operation_counts"
    ]["t"] = 100

    assert result.resources.gate_counts["t"] == 1

    assert (
        result.input_metrics["operation_counts"]["t"]
        == 1
    )
