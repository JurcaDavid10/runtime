"""Reversible in-place ECC point translation modulo 17."""

from qiskit import QuantumCircuit

from ecc_reference import MODULUS

from ecc_point_encoding import FIELD_BITS, POINT_BITS

from ecc_complete_addition import (
    P_OFFSET,
    Q_OFFSET,
    OUTPUT_OFFSET,
    build_complete_ec_point_adder_17,
    build_optimized_complete_ec_point_adder_17,
)


def _swap_adjacent_states(circuit, qubits, left, right):
    """Exchange two basis states differing in exactly one bit."""

    difference = left ^ right

    if difference == 0 or difference & (difference - 1):
        raise ValueError("States must differ in exactly one bit.")

    target_index = difference.bit_length() - 1

    controls = [
        qubit
        for i, qubit in enumerate(qubits)
        if i != target_index
    ]

    zero_controls = [
        qubit
        for i, qubit in enumerate(qubits)
        if i != target_index and not ((left >> i) & 1)
    ]

    for qubit in zero_controls:
        circuit.x(qubit)

    circuit.mcx(controls, qubits[target_index])

    for qubit in reversed(zero_controls):
        circuit.x(qubit)


def _swap_basis_states(circuit, qubits, left, right):
    """Exchange two basis states using a Gray-code path."""

    if left == right:
        return

    path = [left]
    current = left

    for i in range(len(qubits)):
        if (left ^ right) & (1 << i):
            current ^= 1 << i
            path.append(current)

    edges = list(zip(path, path[1:]))

    for a, b in edges:
        _swap_adjacent_states(circuit, qubits, a, b)

    for a, b in reversed(edges[:-1]):
        _swap_adjacent_states(circuit, qubits, a, b)


def build_ec_point_negator_17() -> QuantumCircuit:
    """Map canonical points P to -P without ancillary qubits.

    Valid y coordinates are mapped to -y modulo 17.
    Coordinates outside the field are unchanged.
    Canonical infinity is preserved.
    """

    circuit = QuantumCircuit(
        POINT_BITS,
        name="ec_point_negator_17",
    )

    y = list(range(FIELD_BITS, 2 * FIELD_BITS))

    for value in range(1, MODULUS):

        negative = (-value) % MODULUS

        # Perform each disjoint transposition exactly once.
        if value < negative:
            _swap_basis_states(
                circuit,
                y,
                value,
                negative,
            )

    return circuit


def _build_point_translator(adder_builder, name):
    """Transform |P,Q,0,0> to |P+Q,Q,0,0>.

    Both input points must have canonical encodings.
    The temporary point and arithmetic workspace must
    initially contain zero.
    """

    adder = adder_builder()
    negator = build_ec_point_negator_17()

    circuit = QuantumCircuit(
        adder.num_qubits,
        name=name,
    )

    p = list(range(
        P_OFFSET,
        P_OFFSET + POINT_BITS,
    ))

    q = list(range(
        Q_OFFSET,
        Q_OFFSET + POINT_BITS,
    ))

    temporary = list(range(
        OUTPUT_OFFSET,
        OUTPUT_OFFSET + POINT_BITS,
    ))

    # Compute P + Q into the temporary point register.
    circuit.compose(
        adder,
        inplace=True,
    )

    # Move the result into the original P register.
    for p_qubit, temporary_qubit in zip(p, temporary):
        circuit.swap(p_qubit, temporary_qubit)

    # Replace Q temporarily with -Q.
    circuit.compose(
        negator,
        qubits=q,
        inplace=True,
    )

    # Erase the original P:
    # (P + Q) + (-Q) = P.
    circuit.compose(
        adder.inverse(),
        inplace=True,
    )

    # Restore Q.
    circuit.compose(
        negator.inverse(),
        qubits=q,
        inplace=True,
    )

    return circuit


def build_ec_point_translator_17() -> QuantumCircuit:
    """In-place ECC translation using baseline arithmetic."""

    return _build_point_translator(
        build_complete_ec_point_adder_17,
        "ec_point_translator_17",
    )


def build_optimized_ec_point_translator_17() -> QuantumCircuit:
    """In-place ECC translation using RCCX arithmetic."""

    return _build_point_translator(
        build_optimized_complete_ec_point_adder_17,
        "optimized_ec_point_translator_17",
    )
