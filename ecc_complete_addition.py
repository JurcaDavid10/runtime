"""Complete reversible elliptic-curve addition for the modulo-17 curve."""

from qiskit import QuantumCircuit

from ecc_point_encoding import (
    FIELD_BITS,
    INFINITY_BIT,
    POINT_BITS,
    ECAdditionCase,
)

from ecc_case_selection import (
    CASE_BITS,
    build_ec_case_selector_17,
)

from ecc_point_addition import (
    build_ec_point_adder_17,
    build_optimized_ec_point_adder_17,
)

from ecc_point_doubling import (
    build_ec_point_doubler_17,
    build_optimized_ec_point_doubler_17,
)


COORDINATE_BITS = 2 * FIELD_BITS

P_OFFSET = 0
Q_OFFSET = POINT_BITS
OUTPUT_OFFSET = 2 * POINT_BITS
CASE_OFFSET = 3 * POINT_BITS

CANDIDATE_OFFSET = CASE_OFFSET + CASE_BITS
WORK_OFFSET = CANDIDATE_OFFSET + COORDINATE_BITS

DATA_QUBITS = CASE_OFFSET


def _controlled_copy(circuit, control, source, target):
    """Conditionally XOR source into target."""
    for source_qubit, target_qubit in zip(source, target):
        circuit.ccx(
            control,
            source_qubit,
            target_qubit,
        )


def _apply_selected_formula(
    circuit,
    formula,
    mapping,
    control,
    candidate,
    output,
):
    """Compute a candidate, conditionally copy it, then uncompute."""
    circuit.compose(
        formula,
        qubits=mapping,
        inplace=True,
    )

    _controlled_copy(
        circuit,
        control,
        candidate,
        output,
    )

    circuit.compose(
        formula.inverse(),
        qubits=mapping,
        inplace=True,
    )


def _build_complete_point_adder(
    addition_builder,
    doubling_builder,
    name,
):
    """Build a coherent EC group-law XOR oracle for valid input points."""
    adder = addition_builder()
    doubler = doubling_builder()
    selector = build_ec_case_selector_17()

    addition_work = (
        adder.num_qubits - 3 * COORDINATE_BITS
    )

    doubling_work = (
        doubler.num_qubits - 2 * COORDINATE_BITS
    )

    selector_work = (
        selector.num_qubits - 2 * POINT_BITS - CASE_BITS
    )

    workspace_size = max(
        addition_work,
        doubling_work,
        selector_work,
    )

    circuit = QuantumCircuit(
        WORK_OFFSET + workspace_size,
        name=name,
    )

    p = list(range(P_OFFSET, P_OFFSET + POINT_BITS))
    q = list(range(Q_OFFSET, Q_OFFSET + POINT_BITS))

    output = list(range(
        OUTPUT_OFFSET,
        OUTPUT_OFFSET + POINT_BITS,
    ))

    cases = list(range(
        CASE_OFFSET,
        CASE_OFFSET + CASE_BITS,
    ))

    candidate = list(range(
        CANDIDATE_OFFSET,
        CANDIDATE_OFFSET + COORDINATE_BITS,
    ))

    workspace = list(range(
        WORK_OFFSET,
        WORK_OFFSET + workspace_size,
    ))

    p_coordinates = p[:COORDINATE_BITS]
    q_coordinates = q[:COORDINATE_BITS]
    output_coordinates = output[:COORDINATE_BITS]

    def case_flag(case):
        return cases[int(case)]

    # Compute the coherent one-hot case flags.
    selector_mapping = (
        p
        + q
        + cases
        + workspace[:selector_work]
    )

    circuit.compose(
        selector,
        qubits=selector_mapping,
        inplace=True,
    )

    # General affine point addition.
    addition_mapping = (
        p_coordinates
        + q_coordinates
        + candidate
        + workspace[:addition_work]
    )

    _apply_selected_formula(
        circuit,
        adder,
        addition_mapping,
        case_flag(ECAdditionCase.GENERAL_ADD),
        candidate,
        output_coordinates,
    )

    # Affine point doubling, reusing the same workspace.
    doubling_mapping = (
        p_coordinates
        + candidate
        + workspace[:doubling_work]
    )

    _apply_selected_formula(
        circuit,
        doubler,
        doubling_mapping,
        case_flag(ECAdditionCase.DOUBLE),
        candidate,
        output_coordinates,
    )

    # Infinity + Q = Q.
    _controlled_copy(
        circuit,
        case_flag(ECAdditionCase.LEFT_INFINITY),
        q,
        output,
    )

    # P + infinity = P.
    _controlled_copy(
        circuit,
        case_flag(ECAdditionCase.RIGHT_INFINITY),
        p,
        output,
    )

    # Inverse points or zero-y doubling produce infinity.
    circuit.cx(
        case_flag(ECAdditionCase.INVERSE_OR_ZERO_DOUBLE),
        output[INFINITY_BIT],
    )

    # Infinity + infinity = infinity.
    circuit.cx(
        case_flag(ECAdditionCase.BOTH_INFINITY),
        output[INFINITY_BIT],
    )

    # Clear all case-selection flags and temporary predicates.
    circuit.compose(
        selector.inverse(),
        qubits=selector_mapping,
        inplace=True,
    )

    return circuit


def build_complete_ec_point_adder_17() -> QuantumCircuit:
    """Complete ECC point addition using baseline arithmetic."""
    return _build_complete_point_adder(
        build_ec_point_adder_17,
        build_ec_point_doubler_17,
        "complete_ec_adder_17",
    )


def build_optimized_complete_ec_point_adder_17() -> QuantumCircuit:
    """Complete ECC point addition using RCCX-based arithmetic."""
    return _build_complete_point_adder(
        build_optimized_ec_point_adder_17,
        build_optimized_ec_point_doubler_17,
        "optimized_complete_ec_adder_17",
    )
