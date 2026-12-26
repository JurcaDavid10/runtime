"""Parameterized reversible affine ECC point-addition kernel."""

from dataclasses import dataclass

from qiskit import QuantumCircuit, QuantumRegister

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_point_doubling import (
    _accumulate_scaled,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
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
class PointAdditionLayout:
    """Register layout for the coordinate-only affine adder."""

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
    def coordinate_pair_bits(self):
        return 2 * self.field_bits

    @property
    def p_offset(self):
        return 0

    @property
    def q_offset(self):
        return self.coordinate_pair_bits

    @property
    def output_offset(self):
        return 2 * self.coordinate_pair_bits

    @property
    def workspace_offset(self):
        return 3 * self.coordinate_pair_bits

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
        return 5 * self.field_bits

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
            + self.work_bits
        )


def build_ec_point_adder(
    curve,
    architecture="exact_mcx",
    schedule="factorized",
) -> QuantumCircuit:
    """Build a hierarchical reversible affine addition kernel.

    Coordinate-register contract:

        |x1,y1,x2,y2,R,0>
            ->
        |x1,y1,x2,y2,R XOR affine_sum,0>

    All input coordinates must be valid field residues.

    The output represents EC group addition when both
    input points are finite, valid, and have distinct
    x-coordinates.

    For equal-x inputs, the zero-inverse convention
    defines a reversible affine formula extension.

    Infinity and other exceptional cases must be handled
    by a complete addition wrapper.
    """

    encoding = PointEncoding(curve)

    layout = PointAdditionLayout(
        encoding,
        architecture,
        schedule,
    )

    n = layout.field_bits
    modulus = curve.p

    # ---------------------------------------------------------
    # Input and output registers.
    # ---------------------------------------------------------

    px = QuantumRegister(n, "px")
    py = QuantumRegister(n, "py")

    qx = QuantumRegister(n, "qx")
    qy = QuantumRegister(n, "qy")

    out_x = QuantumRegister(n, "out_x")
    out_y = QuantumRegister(n, "out_y")

    # ---------------------------------------------------------
    # Reusable arithmetic registers.
    # ---------------------------------------------------------

    denominator_delta = QuantumRegister(
        n,
        "denominator_delta",
    )

    numerator_result_x = QuantumRegister(
        n,
        "numerator_result_x",
    )

    reciprocal = QuantumRegister(
        n,
        "reciprocal",
    )

    slope = QuantumRegister(
        n,
        "slope",
    )

    result_y = QuantumRegister(
        n,
        "result_y",
    )

    history = QuantumRegister(
        layout.history_bits,
        "history",
    )

    flags = QuantumRegister(
        4,
        "flags",
    )

    registers = [
        px,
        py,
        qx,
        qy,
        out_x,
        out_y,
        denominator_delta,
        numerator_result_x,
        reciprocal,
        slope,
        result_y,
        history,
        flags,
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
            f"ec_point_add_{modulus}_"
            f"{architecture}_{schedule}"
        ),
    )

    # ---------------------------------------------------------
    # Construct hierarchical arithmetic components.
    # ---------------------------------------------------------

    squarer = build_modular_squarer(
        modulus,
        architecture,
    ).to_gate()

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
        name="compute_affine_addition",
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
            copy=False,
        )

    # ---------------------------------------------------------
    # Compute denominator = x2 - x1.
    # ---------------------------------------------------------

    add_scaled(
        qx,
        denominator_delta,
        1,
    )

    add_scaled(
        px,
        denominator_delta,
        -1,
    )

    # ---------------------------------------------------------
    # Compute numerator = y2 - y1.
    # ---------------------------------------------------------

    add_scaled(
        qy,
        numerator_result_x,
        1,
    )

    add_scaled(
        py,
        numerator_result_x,
        -1,
    )

    # ---------------------------------------------------------
    # Compute reciprocal = denominator^{-1}.
    # ---------------------------------------------------------

    compute.append(
        inverter,
        (
            list(denominator_delta)
            + list(reciprocal)
            + list(history)
            + list(flags)
            + shared_work
        ),
        copy=False,
    )

    # ---------------------------------------------------------
    # Compute slope = numerator * reciprocal.
    # ---------------------------------------------------------

    apply_multiply(
        numerator_result_x,
        reciprocal,
        slope,
    )

    # ---------------------------------------------------------
    # Clear denominator and numerator.
    #
    # Retain reciprocal and slope to avoid recomputing
    # modular inversion.
    # ---------------------------------------------------------

    add_scaled(
        px,
        denominator_delta,
        1,
    )

    add_scaled(
        qx,
        denominator_delta,
        -1,
    )

    add_scaled(
        py,
        numerator_result_x,
        1,
    )

    add_scaled(
        qy,
        numerator_result_x,
        -1,
    )

    # ---------------------------------------------------------
    # Reuse numerator register for result_x.
    #
    # result_x = slope^2 - x1 - x2.
    # ---------------------------------------------------------

    compute.append(
        squarer,
        (
            list(slope)
            + list(numerator_result_x)
            + square_flags
            + square_work
        ),
        copy=False,
    )

    add_scaled(
        px,
        numerator_result_x,
        -1,
    )

    add_scaled(
        qx,
        numerator_result_x,
        -1,
    )

    # ---------------------------------------------------------
    # Reuse denominator register for delta.
    #
    # delta = x1 - result_x.
    # ---------------------------------------------------------

    add_scaled(
        px,
        denominator_delta,
        1,
    )

    add_scaled(
        numerator_result_x,
        denominator_delta,
        -1,
    )

    # ---------------------------------------------------------
    # Compute result_y = slope*delta - y1.
    # ---------------------------------------------------------

    apply_multiply(
        slope,
        denominator_delta,
        result_y,
    )

    add_scaled(
        py,
        result_y,
        -1,
    )

    # ---------------------------------------------------------
    # Compute the affine addition result.
    # ---------------------------------------------------------

    # Construct reusable inverses once rather than
    # recursively inverting the complete arithmetic circuit.
    #
    # The modular inverter is self-inverse because it uses
    # compute-copy-uncompute with an involutory XOR copy.
    inverse_components = {
        squarer.name: squarer.inverse(),
        multiplier.name: multiplier.inverse(),
        inverter.name: inverter,
    }

    # Prepare the reverse instruction sequence before the
    # no-copy composition transfers operation references.
    inverse_plan = []

    for instruction in reversed(compute.data):
        operation = instruction.operation

        inverse_operation = inverse_components.get(
            operation.name
        )

        if inverse_operation is None:
            inverse_operation = operation.inverse()

        inverse_plan.append((
            inverse_operation,
            tuple(instruction.qubits),
            tuple(instruction.clbits),
        ))

    compute_phase = compute.global_phase

    circuit.compose(
        compute,
        inplace=True,
        copy=False,
    )

    # ---------------------------------------------------------
    # XOR both coordinates into the independent output.
    # ---------------------------------------------------------

    for source, target in zip(
        numerator_result_x,
        out_x,
    ):
        circuit.cx(
            source,
            target,
        )

    for source, target in zip(
        result_y,
        out_y,
    ):
        circuit.cx(
            source,
            target,
        )

    # ---------------------------------------------------------
    # Restore the complete arithmetic workspace.
    # ---------------------------------------------------------

    for operation, qubits, clbits in inverse_plan:
        circuit.append(
            operation,
            list(qubits),
            list(clbits),
            copy=False,
        )

    # Match the global phase of the original inverse
    # computation.
    circuit.global_phase -= compute_phase

    circuit.metadata = {
        "operation": "ecc_point_addition",
        "construction": "affine_compute_copy_uncompute",
        "modulus": modulus,
        "curve_a": curve.a,
        "curve_b": curve.b,
        "field_bits": n,
        "architecture": architecture,
        "inversion_schedule": schedule,
        "history_bits": layout.history_bits,
        "hierarchical": True,
        "target_semantics": "xor",
        "requires_valid_field_coordinates": True,
        "group_law_domain": "finite_valid_distinct_x",
        "equal_x_behavior": "zero_inverse_extension",
        "requires_clean_workspace": True,
    }

    return circuit
