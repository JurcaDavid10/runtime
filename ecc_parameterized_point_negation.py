"""Arithmetic-based reversible ECC point negation."""

from dataclasses import dataclass

from qiskit import QuantumCircuit

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
    _add_constant,
    _toggle_less_than,
)


@dataclass(frozen=True)
class PointNegationLayout:
    """Point, optional control, flag and clean workspace."""

    encoding: PointEncoding
    architecture: str = "exact_mcx"
    controlled: bool = False

    def __post_init__(self):
        if not isinstance(self.encoding, PointEncoding):
            raise TypeError("Expected a PointEncoding")

        if self.architecture not in ARCHITECTURES:
            raise ValueError(
                f"Unsupported architecture: {self.architecture}"
            )

        if type(self.controlled) is not bool:
            raise TypeError("controlled must be boolean")

    @property
    def field_bits(self):
        return self.encoding.coordinate_bits

    @property
    def point_bits(self):
        return self.encoding.point_bits

    @property
    def control_offset(self):
        if self.controlled:
            return self.point_bits

        return None

    @property
    def flag_offset(self):
        return self.point_bits + int(self.controlled)

    @property
    def work_offset(self):
        return self.flag_offset + 1

    @property
    def work_bits(self):
        if self.architecture == "clean_rccx":
            return self.field_bits

        return 0

    @property
    def num_qubits(self):
        return self.work_offset + self.work_bits


def build_ec_point_negator(
    curve,
    architecture="exact_mcx",
    *,
    controlled=False,
) -> QuantumCircuit:
    """Negate a point in place with clean ancillary registers.

    If controlled, the external control follows the point.

    The arithmetic extension preserves:
    - x coordinates;
    - infinity flags;
    - zero y coordinates;
    - invalid y coordinates.

    All ancillary registers must initially contain zero.
    """

    encoding = PointEncoding(curve)

    layout = PointNegationLayout(
        encoding,
        architecture,
        controlled,
    )

    n = layout.field_bits

    circuit = QuantumCircuit(
        layout.num_qubits,
        name=(
            f"{'controlled_' if controlled else ''}"
            f"ec_negation_{curve.p}_{architecture}"
        ),
    )

    y = tuple(range(n, 2 * n))

    infinity = 2 * n

    active = layout.flag_offset

    work = (
        tuple(range(
            layout.work_offset,
            layout.num_qubits,
        ))
        if architecture == "clean_rccx"
        else None
    )

    # Temporarily convert the infinity flag into a
    # positive finite-point enable.
    circuit.x(infinity)

    enables = (infinity,)

    if controlled:
        enables += (layout.control_offset,)

    def toggle_active():
        # active ^= enabled AND (0 < y < p)
        #
        # Since p > 1, the XOR of these two comparisons
        # selects precisely the nonzero valid residues.

        _toggle_less_than(
            circuit,
            y,
            curve.p,
            active,
            enables=enables,
            work=work,
        )

        _toggle_less_than(
            circuit,
            y,
            1,
            active,
            enables=enables,
            work=work,
        )

    toggle_active()

    # Compute bitwise complement when active.
    for qubit in y:
        circuit.cx(active, qubit)

    # ~y + (p + 1) = p - y modulo 2**n.
    _add_constant(
        circuit,
        y,
        curve.p + 1,
        enables=(active,),
        work=work,
    )

    # The predicate is invariant under the transformation.
    toggle_active()

    # Restore the original infinity flag.
    circuit.x(infinity)

    circuit.metadata = {
        "operation": "ecc_point_negation",
        "construction": "controlled_arithmetic_reflection",
        "modulus": curve.p,
        "curve_a": curve.a,
        "curve_b": curve.b,
        "field_bits": n,
        "architecture": architecture,
        "controlled": controlled,
        "requires_clean_workspace": True,
    }

    return circuit


def build_controlled_ec_point_negator(
    curve,
    architecture="exact_mcx",
) -> QuantumCircuit:
    """Conditionally negate a parameterized ECC point."""

    return build_ec_point_negator(
        curve,
        architecture,
        controlled=True,
    )