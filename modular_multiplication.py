
"""Reversible modulo-17 quantum multiplication circuits."""

from qiskit import QuantumCircuit
from qiskit.circuit.library import MCXGate

from modular_arithmetic import (
    build_modular_adder_17,
)
from modular_arithmetic_optimized import (
    build_optimized_modular_adder_17,
)


MODULUS = 17
NUM_BITS = 5
REGISTER_SIZE = 2**NUM_BITS


# ============================================================
# REVERSIBLE MODULAR DOUBLING
# ============================================================

def _adjacent_basis_swap(
    circuit: QuantumCircuit,
    first: int,
    second: int,
):
    """Swap basis states differing in exactly one bit."""

    difference = first ^ second

    if difference.bit_count() != 1:
        raise ValueError(
            "Basis states must differ in exactly one bit."
        )

    target = difference.bit_length() - 1

    controls = [
        bit for bit in range(NUM_BITS)
        if bit != target
    ]

    control_state = sum(
        ((first >> bit) & 1) << index
        for index, bit in enumerate(controls)
    )

    gate = MCXGate(
        len(controls),
        ctrl_state=control_state,
    )

    circuit.append(
        gate,
        controls + [target],
    )


def _basis_swap(
    circuit: QuantumCircuit,
    first: int,
    second: int,
):
    """Swap arbitrary basis states using a Gray-code path."""

    if first == second:
        return

    path = [first]

    for bit in range(NUM_BITS):
        if (first ^ second) & (1 << bit):
            path.append(
                path[-1] ^ (1 << bit)
            )

    edges = list(zip(path, path[1:]))

    for left, right in edges:
        _adjacent_basis_swap(
            circuit,
            left,
            right,
        )

    for left, right in reversed(edges[:-1]):
        _adjacent_basis_swap(
            circuit,
            left,
            right,
        )


def build_modular_doubler_17() -> QuantumCircuit:
    """Implement |a> -> |2a mod 17>.

    Invalid encodings 17-31 remain unchanged.
    """

    circuit = QuantumCircuit(
        NUM_BITS,
        name="modular_doubler_17",
    )

    visited = set()

    for start in range(MODULUS):

        if start in visited:
            continue

        cycle = []
        value = start

        while value not in visited:

            visited.add(value)
            cycle.append(value)

            value = (2 * value) % MODULUS

        for value in cycle[1:]:
            _basis_swap(
                circuit,
                cycle[0],
                value,
            )

    return circuit


# ============================================================
# REVERSIBLE MODULAR MULTIPLICATION
# ============================================================

def _build_multiplier(
    adder: QuantumCircuit,
    name: str,
) -> QuantumCircuit:

    ancilla_count = (
        adder.num_qubits - 2 * NUM_BITS
    )

    if ancilla_count < 0:
        raise ValueError(
            "Invalid modular adder width."
        )

    total_qubits = (
        4 * NUM_BITS + ancilla_count
    )

    circuit = QuantumCircuit(
        total_qubits,
        name=name,
    )

    # Register layout.
    a = list(range(0, 5))
    b = list(range(5, 10))
    c = list(range(10, 15))
    workspace = list(range(15, 20))

    ancillas = list(
        range(20, total_qubits)
    )

    doubler = build_modular_doubler_17()
    inverse_doubler = doubler.inverse()

    # Shift-and-add multiplication.
    for bit in range(NUM_BITS):

        # Compute workspace = b_i * a.
        for index in range(NUM_BITS):
            circuit.ccx(
                b[bit],
                a[index],
                workspace[index],
            )

        # Add the weighted operand.
        circuit.compose(
            adder,
            qubits=workspace + c + ancillas,
            inplace=True,
        )

        # Uncompute the temporary workspace.
        for index in reversed(range(NUM_BITS)):
            circuit.ccx(
                b[bit],
                a[index],
                workspace[index],
            )

        # Advance to the next weighted operand.
        if bit < NUM_BITS - 1:
            circuit.compose(
                doubler,
                qubits=a,
                inplace=True,
            )

    # Restore the original operand A.
    for _ in range(NUM_BITS - 1):
        circuit.compose(
            inverse_doubler,
            qubits=a,
            inplace=True,
        )

    return circuit


def build_modular_multiplier_17() -> QuantumCircuit:
    """Baseline modulo-17 multiply-accumulate."""

    return _build_multiplier(
        build_modular_adder_17(),
        "modular_multiplier_17",
    )


def build_optimized_modular_multiplier_17() -> QuantumCircuit:
    """RCCX-based modulo-17 multiply-accumulate."""

    return _build_multiplier(
        build_optimized_modular_adder_17(),
        "optimized_modular_multiplier_17",
    )


# ============================================================
# RESOURCE INSPECTION
# ============================================================

if __name__ == "__main__":

    print("=" * 60)
    print("QARW - QUANTUM MODULAR MULTIPLICATION")
    print("=" * 60)

    builders = {
        "Modular doubling":
            build_modular_doubler_17,

        "Baseline multiplication":
            build_modular_multiplier_17,

        "Optimized RCCX multiplication":
            build_optimized_modular_multiplier_17,
    }

    for name, builder in builders.items():

        circuit = builder()

        print(f"\nArchitecture: {name}")
        print(f"Qubits: {circuit.num_qubits}")
        print(f"Source depth: {circuit.depth()}")
        print(f"Source operations: {circuit.size()}")
        print(f"Gate counts: {dict(circuit.count_ops())}")
