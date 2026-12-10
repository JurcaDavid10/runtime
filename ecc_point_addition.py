
"""Reversible affine EC point-addition kernels over F17.

Implements the distinct-x affine addition formula.

Equal-x inputs are not interpreted as elliptic-curve
group addition. The point at infinity is not encoded
by this initial kernel.
"""

from qiskit import QuantumCircuit

from modular_arithmetic import (
    build_modular_adder_17,
)
from modular_arithmetic_optimized import (
    build_optimized_modular_adder_17,
)
from modular_subtraction import (
    build_modular_subtractor_17,
    build_optimized_modular_subtractor_17,
)
from modular_multiplication import (
    build_modular_multiplier_17,
    build_optimized_modular_multiplier_17,
)
from modular_squaring import (
    build_dedicated_squarer_17,
    build_optimized_dedicated_squarer_17,
)
from modular_inversion import (
    build_dedicated_inverter_17,
    build_optimized_dedicated_inverter_17,
)


MODULUS = 17
NUM_BITS = 5

DATA_QUBITS = 30
INTERMEDIATE_QUBITS = 20


# ============================================================
# REVERSIBLE POINT-ADDITION KERNEL
# ============================================================

def _build_point_adder(
    adder: QuantumCircuit,
    subtractor: QuantumCircuit,
    multiplier: QuantumCircuit,
    squarer: QuantumCircuit,
    inverter: QuantumCircuit,
    name: str,
) -> QuantumCircuit:

    add_scratch_size = (
        adder.num_qubits - 2 * NUM_BITS
    )

    sub_scratch_size = (
        subtractor.num_qubits - 2 * NUM_BITS
    )

    mul_scratch_size = (
        multiplier.num_qubits - 3 * NUM_BITS
    )

    square_scratch_size = (
        squarer.num_qubits - 2 * NUM_BITS
    )

    inv_scratch_size = (
        inverter.num_qubits - 2 * NUM_BITS
    )

    workspace_size = max(
        add_scratch_size,
        sub_scratch_size,
        mul_scratch_size,
        square_scratch_size,
        inv_scratch_size,
    )

    total_qubits = (
        DATA_QUBITS
        + INTERMEDIATE_QUBITS
        + workspace_size
    )

    circuit = QuantumCircuit(
        total_qubits,
        name=name,
    )

    # Input point P.
    x1 = list(range(0, 5))
    y1 = list(range(5, 10))

    # Input point Q.
    x2 = list(range(10, 15))
    y2 = list(range(15, 20))

    # External output registers.
    out_x = list(range(20, 25))
    out_y = list(range(25, 30))

    # Reusable intermediate registers.
    w1 = list(range(30, 35))
    w2 = list(range(35, 40))
    w3 = list(range(40, 45))

    slope = list(range(45, 50))

    # Shared clean arithmetic workspace.
    workspace = list(
        range(50, total_qubits)
    )

    add_scratch = workspace[:add_scratch_size]
    sub_scratch = workspace[:sub_scratch_size]
    mul_scratch = workspace[:mul_scratch_size]
    square_scratch = workspace[:square_scratch_size]
    inv_scratch = workspace[:inv_scratch_size]

    # ========================================================
    # STAGE 1 - COMPUTE SLOPE PREPARATION
    # ========================================================

    preparation = QuantumCircuit(
        total_qubits,
        name="slope_preparation",
    )

    # W1 = x2 - x1.
    preparation.compose(
        adder,
        qubits=x2 + w1 + add_scratch,
        inplace=True,
    )

    preparation.compose(
        subtractor,
        qubits=x1 + w1 + sub_scratch,
        inplace=True,
    )

    # W2 = y2 - y1.
    preparation.compose(
        adder,
        qubits=y2 + w2 + add_scratch,
        inplace=True,
    )

    preparation.compose(
        subtractor,
        qubits=y1 + w2 + sub_scratch,
        inplace=True,
    )

    # W3 = inverse(W1).
    preparation.compose(
        inverter,
        qubits=w1 + w3 + inv_scratch,
        inplace=True,
    )

    # ========================================================
    # STAGE 2 - COMPUTE SLOPE AND CLEAN PREPARATION
    # ========================================================

    slope_computation = QuantumCircuit(
        total_qubits,
        name="compute_slope",
    )

    slope_computation.compose(
        preparation,
        inplace=True,
    )

    # Lambda = W2 * W3.
    slope_computation.compose(
        multiplier,
        qubits=w2 + w3 + slope + mul_scratch,
        inplace=True,
    )

    # Clear W1, W2 and W3 while retaining Lambda.
    slope_computation.compose(
        preparation.inverse(),
        inplace=True,
    )

    circuit.compose(
        slope_computation,
        inplace=True,
    )

    # ========================================================
    # STAGE 3 - COMPUTE OUTPUT COORDINATES
    # ========================================================

    coordinates = QuantumCircuit(
        total_qubits,
        name="compute_coordinates",
    )

    # W1 = Lambda^2.
    coordinates.compose(
        squarer,
        qubits=slope + w1 + square_scratch,
        inplace=True,
    )

    # W1 = Lambda^2 - x1 - x2 = x3.
    coordinates.compose(
        subtractor,
        qubits=x1 + w1 + sub_scratch,
        inplace=True,
    )

    coordinates.compose(
        subtractor,
        qubits=x2 + w1 + sub_scratch,
        inplace=True,
    )

    # W2 = x1 - x3.
    coordinates.compose(
        adder,
        qubits=x1 + w2 + add_scratch,
        inplace=True,
    )

    coordinates.compose(
        subtractor,
        qubits=w1 + w2 + sub_scratch,
        inplace=True,
    )

    # W3 = Lambda * (x1 - x3).
    coordinates.compose(
        multiplier,
        qubits=slope + w2 + w3 + mul_scratch,
        inplace=True,
    )

    # W3 = Lambda * (x1 - x3) - y1 = y3.
    coordinates.compose(
        subtractor,
        qubits=y1 + w3 + sub_scratch,
        inplace=True,
    )

    circuit.compose(
        coordinates,
        inplace=True,
    )

    # ========================================================
    # STAGE 4 - XOR RESULT INTO EXTERNAL OUTPUT
    # ========================================================

    for index in range(NUM_BITS):

        circuit.cx(w1[index], out_x[index])
        circuit.cx(w3[index], out_y[index])

    # ========================================================
    # STAGE 5 - UNCOMPUTE ALL INTERMEDIATE REGISTERS
    # ========================================================

    circuit.compose(
        coordinates.inverse(),
        inplace=True,
    )

    circuit.compose(
        slope_computation.inverse(),
        inplace=True,
    )

    return circuit


# ============================================================
# PUBLIC CIRCUIT BUILDERS
# ============================================================

def build_ec_point_adder_17() -> QuantumCircuit:

    return _build_point_adder(
        adder=build_modular_adder_17(),
        subtractor=build_modular_subtractor_17(),
        multiplier=build_modular_multiplier_17(),
        squarer=build_dedicated_squarer_17(),
        inverter=build_dedicated_inverter_17(),
        name="ec_point_adder_17",
    )


def build_optimized_ec_point_adder_17() -> QuantumCircuit:

    return _build_point_adder(
        adder=build_optimized_modular_adder_17(),
        subtractor=build_optimized_modular_subtractor_17(),
        multiplier=build_optimized_modular_multiplier_17(),
        squarer=build_optimized_dedicated_squarer_17(),
        inverter=build_optimized_dedicated_inverter_17(),
        name="optimized_ec_point_adder_17",
    )


# ============================================================
# RESOURCE INSPECTION
# ============================================================

if __name__ == "__main__":

    print("=" * 72)
    print("QARW - QUANTUM EC POINT ADDITION")
    print("=" * 72)

    builders = {
        "Baseline":
            build_ec_point_adder_17,

        "Optimized RCCX":
            build_optimized_ec_point_adder_17,
    }

    for name, builder in builders.items():

        circuit = builder()

        print(f"\nArchitecture: {name}")
        print(f"Qubits: {circuit.num_qubits}")
        print(f"Source depth: {circuit.depth()}")
        print(f"Source operations: {circuit.size()}")
        print(f"Gate counts: {dict(circuit.count_ops())}")
