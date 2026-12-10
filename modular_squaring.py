
"""Reversible modulo-17 quantum modular squaring circuits."""

from qiskit import QuantumCircuit
from qiskit.circuit.library import MCXGate

from modular_arithmetic import (
    build_modular_adder_17,
)
from modular_arithmetic_optimized import (
    build_optimized_modular_adder_17,
)
from modular_multiplication import (
    build_modular_multiplier_17,
    build_optimized_modular_multiplier_17,
)


MODULUS = 17
NUM_BITS = 5
REGISTER_SIZE = 2**NUM_BITS


# ============================================================
# MULTIPLICATION-BASED SQUARING
# ============================================================

def _build_multiplier_based_squarer(
    multiplier: QuantumCircuit,
    name: str,
) -> QuantumCircuit:

    circuit = QuantumCircuit(
        multiplier.num_qubits,
        name=name,
    )

    # External register layout:
    # A | C | Auxiliary operand | Multiplier workspace

    a = list(range(0, 5))
    c = list(range(5, 10))
    b = list(range(10, 15))

    workspace = list(
        range(15, multiplier.num_qubits)
    )

    # Coherently compute auxiliary operand B = A.
    for index in range(NUM_BITS):
        circuit.cx(a[index], b[index])

    # Reuse the existing modular multiplier.
    circuit.compose(
        multiplier,
        qubits=a + b + c + workspace,
        inplace=True,
    )

    # Restore auxiliary operand B to zero.
    for index in reversed(range(NUM_BITS)):
        circuit.cx(a[index], b[index])

    return circuit


def build_multiplier_based_squarer_17() -> QuantumCircuit:

    return _build_multiplier_based_squarer(
        build_modular_multiplier_17(),
        "multiplier_based_squarer_17",
    )


def build_optimized_multiplier_based_squarer_17() -> QuantumCircuit:

    return _build_multiplier_based_squarer(
        build_optimized_modular_multiplier_17(),
        "optimized_multiplier_based_squarer_17",
    )


# ============================================================
# REVERSIBLE MODULAR SQUARE LOOKUP
# ============================================================

def build_square_lookup_17() -> QuantumCircuit:
    """Implement |a,w> -> |a,w XOR f(a)>.

    f(a) = a^2 mod 17 for valid field elements.
    f(a) = 0 for invalid encodings.
    """

    circuit = QuantumCircuit(
        2 * NUM_BITS,
        name="square_lookup_17",
    )

    a = list(range(0, 5))
    workspace = list(range(5, 10))

    for value in range(MODULUS):

        square = (value * value) % MODULUS

        for bit in range(NUM_BITS):

            if square & (1 << bit):

                gate = MCXGate(
                    NUM_BITS,
                    ctrl_state=value,
                )

                circuit.append(
                    gate,
                    a + [workspace[bit]],
                )

    return circuit


# ============================================================
# DEDICATED MODULAR SQUARING
# ============================================================

def _build_dedicated_squarer(
    adder: QuantumCircuit,
    name: str,
) -> QuantumCircuit:

    total_qubits = (
        adder.num_qubits + NUM_BITS
    )

    circuit = QuantumCircuit(
        total_qubits,
        name=name,
    )

    # External register layout:
    # A | C | Square workspace | Adder ancillas

    a = list(range(0, 5))
    c = list(range(5, 10))
    workspace = list(range(10, 15))

    ancillas = list(
        range(15, total_qubits)
    )

    square_lookup = build_square_lookup_17()

    # Compute workspace = A^2 mod 17.
    circuit.compose(
        square_lookup,
        qubits=a + workspace,
        inplace=True,
    )

    # Accumulate the modular square.
    circuit.compose(
        adder,
        qubits=workspace + c + ancillas,
        inplace=True,
    )

    # Uncompute the square workspace.
    circuit.compose(
        square_lookup.inverse(),
        qubits=a + workspace,
        inplace=True,
    )

    return circuit


def build_dedicated_squarer_17() -> QuantumCircuit:

    return _build_dedicated_squarer(
        build_modular_adder_17(),
        "dedicated_squarer_17",
    )


def build_optimized_dedicated_squarer_17() -> QuantumCircuit:

    return _build_dedicated_squarer(
        build_optimized_modular_adder_17(),
        "optimized_dedicated_squarer_17",
    )


# ============================================================
# RESOURCE INSPECTION
# ============================================================

if __name__ == "__main__":

    print("=" * 72)
    print("QARW - QUANTUM MODULAR SQUARING")
    print("=" * 72)

    builders = {
        "Square lookup":
            build_square_lookup_17,

        "Multiplier-based baseline":
            build_multiplier_based_squarer_17,

        "Multiplier-based RCCX":
            build_optimized_multiplier_based_squarer_17,

        "Dedicated baseline":
            build_dedicated_squarer_17,

        "Dedicated RCCX":
            build_optimized_dedicated_squarer_17,
    }

    for name, builder in builders.items():

        circuit = builder()

        print(f"\nArchitecture: {name}")
        print(f"Qubits: {circuit.num_qubits}")
        print(f"Source depth: {circuit.depth()}")
        print(f"Source operations: {circuit.size()}")
        print(f"Gate counts: {dict(circuit.count_ops())}")
