"""Coherent reversible ECC addition-case selection for valid mod-17 points."""

from qiskit import QuantumCircuit

from ecc_point_encoding import (
    FIELD_BITS,
    INFINITY_BIT,
    POINT_BITS,
    ECAdditionCase,
)

P_OFFSET = 0
Q_OFFSET = POINT_BITS
CASE_OFFSET = 2 * POINT_BITS
CASE_BITS = len(ECAdditionCase)
WORK_OFFSET = CASE_OFFSET + CASE_BITS

X_EQUAL = WORK_OFFSET
Y_EQUAL = WORK_OFFSET + 1
Y_ZERO = WORK_OFFSET + 2
NUM_QUBITS = WORK_OFFSET + 3


def _toggle_if(circuit, conditions, target):
    """XOR target with the conjunction of positive/negative controls."""
    controls = [qubit for qubit, _ in conditions]
    zero_controls = [
        qubit for qubit, value in conditions if value == 0
    ]

    for qubit in zero_controls:
        circuit.x(qubit)

    if len(controls) == 1:
        circuit.cx(controls[0], target)
    elif len(controls) == 2:
        circuit.ccx(controls[0], controls[1], target)
    else:
        circuit.mcx(controls, target)

    for qubit in reversed(zero_controls):
        circuit.x(qubit)


def _toggle_equal(circuit, left, right, target):
    """XOR target with left == right, restoring both registers."""
    for a, b in zip(left, right):
        circuit.cx(a, b)

    _toggle_if(
        circuit,
        [(qubit, 0) for qubit in right],
        target,
    )

    for a, b in reversed(list(zip(left, right))):
        circuit.cx(a, b)


def build_ec_case_selector_17() -> QuantumCircuit:
    """Map |P,Q,S,0> to |P,Q,S XOR case(P,Q),0> coherently."""
    circuit = QuantumCircuit(NUM_QUBITS, name="ec_case_selector_17")

    px = list(range(P_OFFSET, P_OFFSET + FIELD_BITS))
    py = list(range(P_OFFSET + FIELD_BITS, P_OFFSET + 2 * FIELD_BITS))
    qx = list(range(Q_OFFSET, Q_OFFSET + FIELD_BITS))
    qy = list(range(Q_OFFSET + FIELD_BITS, Q_OFFSET + 2 * FIELD_BITS))

    p_inf = P_OFFSET + INFINITY_BIT
    q_inf = Q_OFFSET + INFINITY_BIT
    finite = [(p_inf, 0), (q_inf, 0)]
    y_zero_controls = [(qubit, 0) for qubit in py]

    # Compute temporary predicates.
    _toggle_equal(circuit, px, qx, X_EQUAL)
    _toggle_equal(circuit, py, qy, Y_EQUAL)
    _toggle_if(circuit, y_zero_controls, Y_ZERO)

    def mark(case, conditions):
        _toggle_if(circuit, conditions, CASE_OFFSET + int(case))

    # Infinity branches.
    mark(ECAdditionCase.BOTH_INFINITY, [(p_inf, 1), (q_inf, 1)])
    mark(ECAdditionCase.LEFT_INFINITY, [(p_inf, 1), (q_inf, 0)])
    mark(ECAdditionCase.RIGHT_INFINITY, [(p_inf, 0), (q_inf, 1)])

    # Distinct finite points with distinct x coordinates.
    mark(ECAdditionCase.GENERAL_ADD, finite + [(X_EQUAL, 0)])

    # On a valid curve, equal x and unequal y means inverse points.
    mark(
        ECAdditionCase.INVERSE_OR_ZERO_DOUBLE,
        finite + [(X_EQUAL, 1), (Y_EQUAL, 0)],
    )

    # Equal points with y = 0 also sum to infinity.
    mark(
        ECAdditionCase.INVERSE_OR_ZERO_DOUBLE,
        finite + [(X_EQUAL, 1), (Y_EQUAL, 1), (Y_ZERO, 1)],
    )

    # Ordinary point doubling.
    mark(
        ECAdditionCase.DOUBLE,
        finite + [(X_EQUAL, 1), (Y_EQUAL, 1), (Y_ZERO, 0)],
    )

    # Uncompute predicates in reverse order.
    _toggle_if(circuit, y_zero_controls, Y_ZERO)
    _toggle_equal(circuit, py, qy, Y_EQUAL)
    _toggle_equal(circuit, px, qx, X_EQUAL)

    return circuit
