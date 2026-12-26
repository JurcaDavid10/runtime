"""Arithmetic-based reversible validity checks for ECC points."""

from dataclasses import dataclass

from qiskit import QuantumCircuit, QuantumRegister

from ecc_parameterized_point_encoding import PointEncoding

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
    _toggle,
    _toggle_less_than,
    _controlled_modular_constant_add,
)

from parameterized_modular_products import (
    build_modular_multiplier,
    build_modular_squarer,
)


@dataclass(frozen=True)
class PointValidityLayout:
    """Register layout for the reversible point-validity oracle."""

    encoding: PointEncoding
    architecture: str = "exact_mcx"

    def __post_init__(self):
        if not isinstance(self.encoding, PointEncoding):
            raise TypeError("Expected a PointEncoding")

        if self.architecture not in ARCHITECTURES:
            raise ValueError(
                f"Unsupported architecture: {self.architecture}"
            )

    @property
    def field_bits(self):
        return self.encoding.coordinate_bits

    @property
    def point_bits(self):
        return self.encoding.point_bits

    @property
    def infinity_index(self):
        return 2 * self.field_bits

    @property
    def validity_index(self):
        return self.point_bits

    @property
    def workspace_offset(self):
        return self.validity_index + 1

    @property
    def x_square_offset(self):
        return self.workspace_offset

    @property
    def residual_offset(self):
        return self.x_square_offset + self.field_bits

    @property
    def range_flags_offset(self):
        return self.residual_offset + self.field_bits

    @property
    def arithmetic_flags_offset(self):
        return self.range_flags_offset + 2

    @property
    def work_offset(self):
        return self.arithmetic_flags_offset + 4

    @property
    def work_bits(self):
        if self.architecture == "clean_rccx":
            return self.field_bits + 3

        return 0

    @property
    def num_qubits(self):
        return self.work_offset + self.work_bits


def build_ec_point_validity(
    curve,
    architecture="exact_mcx",
) -> QuantumCircuit:
    """Build an arithmetic-based reversible point-validity oracle.

    Register contract:

        |P, v, 0>
            ->
        |P, v XOR valid(P), 0>

    All encoded point values are supported, including invalid
    coordinates and noncanonical infinity representations.

    Finite points are accepted iff:

        x < p
        y < p
        x^3 + a*x + b - y^2 = 0 mod p

    Infinity is accepted iff its encoding is canonical.
    """

    encoding = PointEncoding(curve)

    layout = PointValidityLayout(
        encoding,
        architecture,
    )

    n = layout.field_bits
    modulus = curve.p

    x = QuantumRegister(n, "x")
    y = QuantumRegister(n, "y")
    infinity = QuantumRegister(1, "infinity")
    validity = QuantumRegister(1, "validity")

    x_square = QuantumRegister(n, "x_square")
    residual = QuantumRegister(n, "residual")

    range_flags = QuantumRegister(2, "range_flags")
    arithmetic_flags = QuantumRegister(
        4, "arithmetic_flags"
    )

    registers = [
        x,
        y,
        infinity,
        validity,
        x_square,
        residual,
        range_flags,
        arithmetic_flags,
    ]

    work = None

    if architecture == "clean_rccx":
        work_register = QuantumRegister(
            layout.work_bits,
            "work",
        )

        registers.append(work_register)
        work = tuple(work_register)

    circuit = QuantumCircuit(
        *registers,
        name=f"ec_point_validity_{modulus}_{architecture}",
    )

    valid_x, valid_y = range_flags

    # ---------------------------------------------------------
    # Canonical infinity branch.
    # ---------------------------------------------------------

    # Temporarily use the range flags as zero predicates.

    _toggle(
        circuit,
        x,
        valid_x,
        required=(0,) * n,
        work=work,
    )

    _toggle(
        circuit,
        y,
        valid_y,
        required=(0,) * n,
        work=work,
    )

    # Infinity is valid only when both coordinates are zero.

    _toggle(
        circuit,
        (infinity[0], valid_x, valid_y),
        validity[0],
        work=work,
    )

    # Restore the temporary zero predicates.

    _toggle(
        circuit,
        y,
        valid_y,
        required=(0,) * n,
        work=work,
    )

    _toggle(
        circuit,
        x,
        valid_x,
        required=(0,) * n,
        work=work,
    )

    # ---------------------------------------------------------
    # Finite-point arithmetic computation.
    # ---------------------------------------------------------

    compute = QuantumCircuit(
        *registers,
        name="compute_curve_residual",
    )

    _toggle_less_than(
        compute,
        x,
        modulus,
        valid_x,
        work=work,
    )

    _toggle_less_than(
        compute,
        y,
        modulus,
        valid_y,
        work=work,
    )

    squarer = build_modular_squarer(
        modulus,
        architecture,
    )

    multiplier = build_modular_multiplier(
        modulus,
        architecture,
    )

    square_work = (
        list(work[:n + 2])
        if work is not None
        else []
    )

    multiplier_work = (
        list(work)
        if work is not None
        else []
    )

    square_flags = list(arithmetic_flags[:3])

    # x_square <- x^2 mod p

    compute.compose(
        squarer,
        qubits=(
            list(x)
            + list(x_square)
            + square_flags
            + square_work
        ),
        inplace=True,
    )

    # residual <- x*x_square mod p = x^3 mod p

    compute.compose(
        multiplier,
        qubits=(
            list(x)
            + list(x_square)
            + list(residual)
            + list(arithmetic_flags)
            + multiplier_work
        ),
        inplace=True,
    )

    # residual <- residual + a*x mod p
    #
    # a*x = sum_i x_i * (a*2^i) mod p.
    #
    # Use constant multiplication without introducing
    # a separate full-width coefficient register.

    wrap = arithmetic_flags[3]

    for i in range(n):
        constant = (
            curve.a * (1 << i)
        ) % modulus

        _controlled_modular_constant_add(
            compute,
            residual,
            constant,
            modulus,
            wrap,
            enables=(valid_x, x[i]),
            work=work,
        )

    # residual <- residual + b mod p

    _controlled_modular_constant_add(
        compute,
        residual,
        curve.b,
        modulus,
        wrap,
        work=work,
    )

    # residual <- residual - y^2 mod p
    #
    # The inverse square accumulator performs modular
    # subtraction of the square while preserving y.

    compute.compose(
        squarer.inverse(),
        qubits=(
            list(y)
            + list(residual)
            + square_flags
            + square_work
        ),
        inplace=True,
    )

    # Compute the coordinate predicates and residual.

    circuit.compose(
        compute,
        inplace=True,
    )

    # ---------------------------------------------------------
    # Accept a valid finite point.
    # ---------------------------------------------------------

    controls = (
        [infinity[0], valid_x, valid_y]
        + list(residual)
    )

    required = (
        [0, 1, 1]
        + [0] * n
    )

    _toggle(
        circuit,
        controls,
        validity[0],
        required=required,
        work=work,
    )

    # ---------------------------------------------------------
    # Uncompute the complete arithmetic computation.
    # ---------------------------------------------------------

    circuit.compose(
        compute.inverse(),
        inplace=True,
    )

    circuit.metadata = {
        "operation": "ecc_point_validity",
        "construction": "arithmetic_compute_mark_uncompute",
        "modulus": modulus,
        "curve_a": curve.a,
        "curve_b": curve.b,
        "field_bits": n,
        "architecture": architecture,
        "point_bits": layout.point_bits,
        "validity_index": layout.validity_index,
        "requires_clean_workspace": True,
        "invalid_encodings_supported": True,
        "lookup_based": False,
    }

    return circuit