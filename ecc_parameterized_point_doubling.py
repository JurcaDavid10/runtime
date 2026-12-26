"""Parameterized reversible elliptic curve point doubling."""

from dataclasses import dataclass

from qiskit import QuantumCircuit, QuantumRegister

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
    _toggle,
    _controlled_modular_constant_add,
)

from parameterized_modular_products import (
    build_modular_multiplier,
    build_modular_squarer,
)

from parameterized_modular_inversion import (
    build_modular_inverter,
    select_exponentiation_plan,
)


@dataclass(frozen=True)
class PointDoublingLayout:
    """Register layout for parameterized point doubling."""

    encoding: PointEncoding
    architecture: str = "exact_mcx"
    schedule: str = "factorized"

    def __post_init__(self):
        if not isinstance(self.encoding, PointEncoding):
            raise TypeError("Expected a PointEncoding")

        if self.architecture not in ARCHITECTURES:
            raise ValueError(
                f"Unsupported architecture: {self.architecture}"
            )

        select_exponentiation_plan(
            self.encoding.curve.p - 2,
            self.schedule,
        )

    @property
    def field_bits(self):
        return self.encoding.coordinate_bits

    @property
    def point_bits(self):
        return self.encoding.point_bits

    @property
    def input_offset(self):
        return 0

    @property
    def output_offset(self):
        return self.point_bits

    @property
    def workspace_offset(self):
        return 2 * self.point_bits

    @property
    def addition_chain(self):
        return select_exponentiation_plan(
            self.encoding.curve.p - 2,
            self.schedule,
        )

    @property
    def history_bits(self):
        return (
            self.field_bits
            * len(self.addition_chain)
        )

    @property
    def arithmetic_workspace_bits(self):
        return 7 * self.field_bits

    @property
    def work_bits(self):
        if self.architecture == "clean_rccx":
            return self.field_bits + 3

        return 0

    @property
    def num_qubits(self):
        return (
            self.workspace_offset
            + self.arithmetic_workspace_bits
            + self.history_bits
            + 4
            + 1
            + self.work_bits
        )


def _accumulate_scaled(
    circuit,
    source,
    target,
    coefficient,
    modulus,
    wrap,
    work=None,
):
    """Accumulate a classical multiple of a quantum register.

    target <- target + coefficient*source mod p

    Requires a valid target residue and a clean workspace.
    """

    for i, source_bit in enumerate(source):
        constant = (
            coefficient * (1 << i)
        ) % modulus

        _controlled_modular_constant_add(
            circuit,
            target,
            constant,
            modulus,
            wrap,
            enables=(source_bit,),
            work=work,
        )


def build_ec_point_doubler(
    curve,
    architecture="exact_mcx",
    schedule="factorized",
) -> QuantumCircuit:
    """Build a coherent parameterized ECC point doubler.

    Register contract:

        |P, R, 0>
            ->
        |P, R XOR encode(2P), 0>

    P must contain a valid canonical point encoding.

    Exceptional points, including infinity and finite points
    with y = 0, produce canonical infinity.

    Arithmetic subcircuits remain hierarchical.
    """

    encoding = PointEncoding(curve)

    layout = PointDoublingLayout(
        encoding,
        architecture,
        schedule,
    )

    n = layout.field_bits
    modulus = curve.p

    # ---------------------------------------------------------
    # Input and output registers.
    # ---------------------------------------------------------

    x = QuantumRegister(n, "x")
    y = QuantumRegister(n, "y")
    infinity = QuantumRegister(1, "infinity")

    out_x = QuantumRegister(n, "out_x")
    out_y = QuantumRegister(n, "out_y")
    out_infinity = QuantumRegister(
        1, "out_infinity"
    )

    # ---------------------------------------------------------
    # Arithmetic workspace.
    # ---------------------------------------------------------

    temporary = QuantumRegister(n, "temporary")

    numerator = QuantumRegister(n, "numerator")
    denominator = QuantumRegister(n, "denominator")

    reciprocal = QuantumRegister(n, "reciprocal")
    slope = QuantumRegister(n, "slope")

    result_x = QuantumRegister(n, "result_x")
    result_y = QuantumRegister(n, "result_y")

    history = QuantumRegister(
        layout.history_bits,
        "history",
    )

    flags = QuantumRegister(4, "flags")

    exceptional = QuantumRegister(
        1,
        "exceptional",
    )

    registers = [
        x,
        y,
        infinity,
        out_x,
        out_y,
        out_infinity,
        temporary,
        numerator,
        denominator,
        reciprocal,
        slope,
        result_x,
        result_y,
        history,
        flags,
        exceptional,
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
        name=(
            f"ec_point_double_{modulus}_"
            f"{architecture}_{schedule}"
        ),
    )

    # ---------------------------------------------------------
    # Construct reusable arithmetic components.
    # ---------------------------------------------------------

    squarer = build_modular_squarer(
        modulus,
        architecture,
    ).to_gate()

    inverse_squarer = squarer.inverse()

    multiplier = build_modular_multiplier(
        modulus,
        architecture,
    ).to_gate()

    inverter = build_modular_inverter(
        modulus,
        architecture,
        schedule,
        flatten=False,
    ).to_gate()

    shared_work = (
        list(work)
        if work is not None
        else []
    )

    square_work = shared_work[:n + 2]

    square_flags = list(flags[:3])

    multiplier_flags = list(flags)

    wrap = flags[3]

    compute = QuantumCircuit(
        *registers,
        name="compute_affine_double",
    )

    def apply_square(
        source,
        destination,
        inverse=False,
    ):
        operation = (
            inverse_squarer
            if inverse
            else squarer
        )

        compute.append(
            operation,
            (
                list(source)
                + list(destination)
                + square_flags
                + square_work
            ),
        )

    def apply_multiply(
        first,
        second,
        destination,
    ):
        compute.append(
            multiplier,
            (
                list(first)
                + list(second)
                + list(destination)
                + multiplier_flags
                + shared_work
            ),
        )

    def add_scaled(
        source,
        destination,
        coefficient,
    ):
        _accumulate_scaled(
            compute,
            source,
            destination,
            coefficient,
            modulus,
            wrap,
            work=work,
        )

    # ---------------------------------------------------------
    # Compute numerator = 3*x^2 + a.
    # ---------------------------------------------------------

    apply_square(
        x,
        temporary,
    )

    add_scaled(
        temporary,
        numerator,
        3,
    )

    _controlled_modular_constant_add(
        compute,
        numerator,
        curve.a,
        modulus,
        wrap,
        work=work,
    )

    # Restore the temporary x^2 register.
    # It will be reused later for x - result_x.

    apply_square(
        x,
        temporary,
        inverse=True,
    )

    # ---------------------------------------------------------
    # Compute denominator = 2*y.
    # ---------------------------------------------------------

    add_scaled(
        y,
        denominator,
        2,
    )

    # ---------------------------------------------------------
    # Compute reciprocal = denominator^{-1}.
    # ---------------------------------------------------------

    compute.append(
        inverter,
        (
            list(denominator)
            + list(reciprocal)
            + list(history)
            + list(flags)
            + shared_work
        ),
    )

    # ---------------------------------------------------------
    # Compute slope = numerator * reciprocal.
    # ---------------------------------------------------------

    apply_multiply(
        numerator,
        reciprocal,
        slope,
    )

    # ---------------------------------------------------------
    # Compute result_x = slope^2 - 2*x.
    # ---------------------------------------------------------

    apply_square(
        slope,
        result_x,
    )

    add_scaled(
        x,
        result_x,
        -2,
    )

    # ---------------------------------------------------------
    # Compute temporary = x - result_x.
    # ---------------------------------------------------------

    add_scaled(
        x,
        temporary,
        1,
    )

    add_scaled(
        result_x,
        temporary,
        -1,
    )

    # ---------------------------------------------------------
    # Compute result_y = slope*temporary - y.
    # ---------------------------------------------------------

    apply_multiply(
        slope,
        temporary,
        result_y,
    )

    add_scaled(
        y,
        result_y,
        -1,
    )

    # ---------------------------------------------------------
    # Execute the arithmetic computation.
    # ---------------------------------------------------------

    circuit.compose(
        compute,
        inplace=True,
    )

    # ---------------------------------------------------------
    # Mark exceptional inputs.
    #
    # exceptional = infinity OR (y == 0)
    # ---------------------------------------------------------

    exceptional_controls = (
        [infinity[0]]
        + list(y)
    )

    exceptional_required = (
        [0]
        + [0] * n
    )

    circuit.cx(
        infinity[0],
        exceptional[0],
    )

    _toggle(
        circuit,
        exceptional_controls,
        exceptional[0],
        required=exceptional_required,
        work=work,
    )

    # ---------------------------------------------------------
    # XOR canonical infinity for exceptional inputs.
    # ---------------------------------------------------------

    circuit.cx(
        exceptional[0],
        out_infinity[0],
    )

    # ---------------------------------------------------------
    # XOR the affine result for ordinary finite inputs.
    # ---------------------------------------------------------

    circuit.x(exceptional[0])

    for source, target in zip(
        result_x,
        out_x,
    ):
        circuit.ccx(
            exceptional[0],
            source,
            target,
        )

    for source, target in zip(
        result_y,
        out_y,
    ):
        circuit.ccx(
            exceptional[0],
            source,
            target,
        )

    circuit.x(exceptional[0])

    # ---------------------------------------------------------
    # Uncompute the exceptional predicate.
    # ---------------------------------------------------------

    _toggle(
        circuit,
        exceptional_controls,
        exceptional[0],
        required=exceptional_required,
        work=work,
    )

    circuit.cx(
        infinity[0],
        exceptional[0],
    )

    # ---------------------------------------------------------
    # Uncompute the entire affine arithmetic computation.
    # ---------------------------------------------------------

    circuit.compose(
        compute.inverse(),
        inplace=True,
    )

    circuit.metadata = {
        "operation": "ecc_point_doubling",
        "construction": "affine_compute_copy_uncompute",
        "modulus": modulus,
        "curve_a": curve.a,
        "curve_b": curve.b,
        "field_bits": n,
        "point_bits": layout.point_bits,
        "architecture": architecture,
        "inversion_schedule": schedule,
        "history_bits": layout.history_bits,
        "target_semantics": "xor",
        "hierarchical": True,
        "requires_valid_input": True,
        "requires_clean_workspace": True,
        "exceptional_output": "canonical_infinity",
    }

    return circuit