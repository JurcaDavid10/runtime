"""Reversible addition-case selection for parameterized ECC curves."""

from dataclasses import dataclass

from qiskit import QuantumCircuit

from ecc_parameterized_point_encoding import PointEncoding
from ecc_point_encoding import ECAdditionCase


@dataclass(frozen=True)
class CaseSelectionLayout:
    """Register layout for parameterized ECC addition-case selection."""

    encoding: PointEncoding

    def __post_init__(self):
        if not isinstance(self.encoding, PointEncoding):
            raise TypeError("Expected a PointEncoding")

    @property
    def field_bits(self):
        return self.encoding.coordinate_bits

    @property
    def point_bits(self):
        return self.encoding.point_bits

    @property
    def p_offset(self):
        return 0

    @property
    def q_offset(self):
        return self.point_bits

    @property
    def case_offset(self):
        return 2 * self.point_bits

    @property
    def case_bits(self):
        return len(ECAdditionCase)

    @property
    def work_offset(self):
        return self.case_offset + self.case_bits

    @property
    def x_equal(self):
        return self.work_offset

    @property
    def y_equal(self):
        return self.work_offset + 1

    @property
    def y_zero(self):
        return self.work_offset + 2

    @property
    def num_qubits(self):
        return self.work_offset + 3


def _toggle_if(circuit, conditions, target):
    """XOR a target with positive/negative control conjunction."""

    controls = [qubit for qubit, _ in conditions]

    zero_controls = [
        qubit
        for qubit, value in conditions
        if value == 0
    ]

    for qubit in zero_controls:
        circuit.x(qubit)

    if not controls:
        circuit.x(target)
    elif len(controls) == 1:
        circuit.cx(controls[0], target)
    elif len(controls) == 2:
        circuit.ccx(controls[0], controls[1], target)
    else:
        circuit.mcx(controls, target)

    for qubit in reversed(zero_controls):
        circuit.x(qubit)


def _toggle_equal(circuit, left, right, target):
    """XOR a target with register equality, restoring both inputs."""

    if len(left) != len(right):
        raise ValueError("Register widths must match")

    pairs = list(zip(left, right))

    for first, second in pairs:
        circuit.cx(first, second)

    _toggle_if(
        circuit,
        [(qubit, 0) for qubit in right],
        target,
    )

    for first, second in reversed(pairs):
        circuit.cx(first, second)


def build_ec_case_selector(curve) -> QuantumCircuit:
    """Build coherent addition-case selection for valid ECC points.

    Register contract:

        |P, Q, S, 0>
            ->
        |P, Q, S XOR case(P, Q), 0>

    P and Q must contain valid canonical point encodings.

    The circuit preserves both input registers and restores
    its three temporary predicates to zero.
    """

    encoding = PointEncoding(curve)
    layout = CaseSelectionLayout(encoding)

    n = layout.field_bits

    circuit = QuantumCircuit(
        layout.num_qubits,
        name="ec_case_selector",
    )

    px = list(range(
        layout.p_offset,
        layout.p_offset + n,
    ))

    py = list(range(
        layout.p_offset + n,
        layout.p_offset + 2 * n,
    ))

    qx = list(range(
        layout.q_offset,
        layout.q_offset + n,
    ))

    qy = list(range(
        layout.q_offset + n,
        layout.q_offset + 2 * n,
    ))

    p_inf = layout.p_offset + 2 * n
    q_inf = layout.q_offset + 2 * n

    finite = [
        (p_inf, 0),
        (q_inf, 0),
    ]

    y_zero_controls = [
        (qubit, 0) for qubit in py
    ]

    # Compute temporary predicates.

    _toggle_equal(
        circuit, px, qx, layout.x_equal
    )

    _toggle_equal(
        circuit, py, qy, layout.y_equal
    )

    _toggle_if(
        circuit, y_zero_controls, layout.y_zero
    )

    def mark(case, conditions):
        _toggle_if(
            circuit,
            conditions,
            layout.case_offset + int(case),
        )

    # Infinity branches.

    mark(
        ECAdditionCase.BOTH_INFINITY,
        [(p_inf, 1), (q_inf, 1)],
    )

    mark(
        ECAdditionCase.LEFT_INFINITY,
        [(p_inf, 1), (q_inf, 0)],
    )

    mark(
        ECAdditionCase.RIGHT_INFINITY,
        [(p_inf, 0), (q_inf, 1)],
    )

    # General addition: distinct x coordinates.

    mark(
        ECAdditionCase.GENERAL_ADD,
        finite + [(layout.x_equal, 0)],
    )

    # Equal x and unequal y: inverse points.

    mark(
        ECAdditionCase.INVERSE_OR_ZERO_DOUBLE,
        finite + [
            (layout.x_equal, 1),
            (layout.y_equal, 0),
        ],
    )

    # Equal points with y = 0.

    mark(
        ECAdditionCase.INVERSE_OR_ZERO_DOUBLE,
        finite + [
            (layout.x_equal, 1),
            (layout.y_equal, 1),
            (layout.y_zero, 1),
        ],
    )

    # Ordinary point doubling.

    mark(
        ECAdditionCase.DOUBLE,
        finite + [
            (layout.x_equal, 1),
            (layout.y_equal, 1),
            (layout.y_zero, 0),
        ],
    )

    # Uncompute temporary predicates in reverse order.

    _toggle_if(
        circuit, y_zero_controls, layout.y_zero
    )

    _toggle_equal(
        circuit, py, qy, layout.y_equal
    )

    _toggle_equal(
        circuit, px, qx, layout.x_equal
    )

    return circuit