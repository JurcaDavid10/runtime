
"""Reversible modulo-17 quantum modular inversion circuits."""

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
from modular_squaring import (
    build_dedicated_squarer_17,
    build_optimized_dedicated_squarer_17,
)


MODULUS = 17
NUM_BITS = 5
REGISTER_SIZE = 2**NUM_BITS


# ============================================================
# ARITHMETIC-BASED MODULAR INVERSION
# ============================================================

def _build_arithmetic_inverter(
    squarer: QuantumCircuit,
    multiplier: QuantumCircuit,
    name: str,
) -> QuantumCircuit:
    """Compute a^15 mod 17 using reversible arithmetic."""

    square_workspace = (
        squarer.num_qubits - 2 * NUM_BITS
    )

    multiply_workspace = (
        multiplier.num_qubits - 3 * NUM_BITS
    )

    workspace_size = max(
        square_workspace,
        multiply_workspace,
    )

    total_qubits = (
        6 * NUM_BITS + workspace_size
    )

    circuit = QuantumCircuit(
        total_qubits,
        name=name,
    )

    # External data registers.
    a = list(range(0, 5))
    c = list(range(5, 10))

    # Intermediate power registers.
    a2 = list(range(10, 15))
    a3 = list(range(15, 20))
    a6 = list(range(20, 25))
    a12 = list(range(25, 30))

    # Shared clean arithmetic workspace.
    workspace = list(
        range(30, total_qubits)
    )

    square_scratch = workspace[:square_workspace]

    multiply_scratch = workspace[:multiply_workspace]

    # Record the intermediate computation steps
    # so they can be reversed exactly.

    computations = [
        (
            squarer,
            a + a2 + square_scratch,
        ),
        (
            multiplier,
            a + a2 + a3 + multiply_scratch,
        ),
        (
            squarer,
            a3 + a6 + square_scratch,
        ),
        (
            squarer,
            a6 + a12 + square_scratch,
        ),
    ]

    # Compute a^2, a^3, a^6 and a^12.
    for operation, qubits in computations:

        circuit.compose(
            operation,
            qubits=qubits,
            inplace=True,
        )

    # Accumulate a^15 = a^12 * a^3 into C.
    circuit.compose(
        multiplier,
        qubits=(
            a12 + a3 + c + multiply_scratch
        ),
        inplace=True,
    )

    # Uncompute all intermediate powers.
    for operation, qubits in reversed(computations):

        circuit.compose(
            operation.inverse(),
            qubits=qubits,
            inplace=True,
        )

    return circuit


def build_arithmetic_inverter_17() -> QuantumCircuit:

    return _build_arithmetic_inverter(
        build_dedicated_squarer_17(),
        build_modular_multiplier_17(),
        "arithmetic_inverter_17",
    )


def build_optimized_arithmetic_inverter_17() -> QuantumCircuit:

    return _build_arithmetic_inverter(
        build_optimized_dedicated_squarer_17(),
        build_optimized_modular_multiplier_17(),
        "optimized_arithmetic_inverter_17",
    )


# ============================================================
# REVERSIBLE MODULAR INVERSE LOOKUP
# ============================================================

def build_inverse_lookup_17() -> QuantumCircuit:
    """Implement |a,w> -> |a,w XOR f(a)>.

    f(a) = inverse(a) mod 17 for a in 1..16.
    f(a) = 0 for zero and invalid encodings.
    """

    circuit = QuantumCircuit(
        2 * NUM_BITS,
        name="inverse_lookup_17",
    )

    a = list(range(0, 5))
    workspace = list(range(5, 10))

    for value in range(1, MODULUS):

        inverse = pow(value, -1, MODULUS)

        for bit in range(NUM_BITS):

            if inverse & (1 << bit):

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
# DEDICATED MODULAR INVERSION
# ============================================================

def _build_dedicated_inverter(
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

    # Register layout:
    # A | C | Inverse workspace | Adder ancillas

    a = list(range(0, 5))
    c = list(range(5, 10))
    workspace = list(range(10, 15))

    ancillas = list(
        range(15, total_qubits)
    )

    lookup = build_inverse_lookup_17()

    # Compute modular inverse.
    circuit.compose(
        lookup,
        qubits=a + workspace,
        inplace=True,
    )

    # Accumulate the inverse into C.
    circuit.compose(
        adder,
        qubits=workspace + c + ancillas,
        inplace=True,
    )

    # Restore the inverse workspace to zero.
    circuit.compose(
        lookup.inverse(),
        qubits=a + workspace,
        inplace=True,
    )

    return circuit


def build_dedicated_inverter_17() -> QuantumCircuit:

    return _build_dedicated_inverter(
        build_modular_adder_17(),
        "dedicated_inverter_17",
    )


def build_optimized_dedicated_inverter_17() -> QuantumCircuit:

    return _build_dedicated_inverter(
        build_optimized_modular_adder_17(),
        "optimized_dedicated_inverter_17",
    )


# ============================================================
# RESOURCE INSPECTION
# ============================================================

if __name__ == "__main__":

    print("=" * 72)
    print("QARW - QUANTUM MODULAR INVERSION")
    print("=" * 72)

    builders = {
        "Inverse lookup":
            build_inverse_lookup_17,

        "Arithmetic baseline":
            build_arithmetic_inverter_17,

        "Arithmetic RCCX":
            build_optimized_arithmetic_inverter_17,

        "Dedicated baseline":
            build_dedicated_inverter_17,

        "Dedicated RCCX":
            build_optimized_dedicated_inverter_17,
    }

    for name, builder in builders.items():

        circuit = builder()

        print(f"\nArchitecture: {name}")
        print(f"Qubits: {circuit.num_qubits}")
        print(f"Source depth: {circuit.depth()}")
        print(f"Source operations: {circuit.size()}")
        print(f"Gate counts: {dict(circuit.count_ops())}")
