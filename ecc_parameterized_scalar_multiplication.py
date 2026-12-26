"""Parameterized reversible fixed-base ECC scalar multiplication."""

from dataclasses import dataclass

from qiskit import QuantumCircuit

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
    require_integer,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_point_translation import (
    PointTranslationLayout,
    build_controlled_ec_point_translator,
)


STAGE_POLICIES = (
    "dense",
    "skip_identity",
)


@dataclass(frozen=True)
class ScalarMultiplicationLayout:
    """Shared translation workspace and scalar register."""

    encoding: PointEncoding
    scalar_bits: int
    architecture: str = "exact_mcx"
    schedule: str = "factorized"
    composition: str = "controlled_copy"

    def __post_init__(self):
        if not isinstance(self.encoding, PointEncoding):
            raise TypeError("Expected a PointEncoding")

        require_integer(
            self.scalar_bits,
            "scalar_bits",
        )

        if self.scalar_bits < 1:
            raise ValueError(
                "Scalar width must be positive"
            )

        # Validate the selected translation configuration.
        self.translation_layout

    @property
    def translation_layout(self):
        return PointTranslationLayout(
            self.encoding,
            self.architecture,
            self.schedule,
            self.composition,
            controlled=True,
        )

    @property
    def point_bits(self):
        return self.encoding.point_bits

    @property
    def accumulator_offset(self):
        return self.translation_layout.p_offset

    @property
    def addend_offset(self):
        return self.translation_layout.q_offset

    @property
    def temporary_offset(self):
        return self.translation_layout.temporary_offset

    @property
    def workspace_offset(self):
        return self.translation_layout.workspace_offset

    @property
    def arithmetic_width(self):
        return self.translation_layout.arithmetic_width

    @property
    def scalar_offset(self):
        return self.arithmetic_width

    @property
    def scalar_qubits(self):
        return tuple(range(
            self.scalar_offset,
            self.scalar_offset + self.scalar_bits,
        ))

    @property
    def num_qubits(self):
        return (
            self.arithmetic_width
            + self.scalar_bits
        )


def resolve_scalar_width(
    curve,
    base_point,
    scalar_bits=None,
):
    """Select an unsigned scalar width."""

    if not isinstance(curve, PrimeFieldCurve):
        raise TypeError("Expected a PrimeFieldCurve")

    curve.require_point(base_point)

    if scalar_bits is None:
        order = (
            1
            if base_point is INFINITY
            else curve.point_order(base_point)
        )

        scalar_bits = max(
            1,
            (order - 1).bit_length(),
        )

    require_integer(
        scalar_bits,
        "scalar_bits",
    )

    if scalar_bits < 1:
        raise ValueError(
            "Scalar width must be positive"
        )

    return scalar_bits


def precompute_addends(
    curve,
    base_point,
    scalar_bits=None,
):
    """Return B, 2B, 4B, ... for the chosen width."""

    scalar_bits = resolve_scalar_width(
        curve,
        base_point,
        scalar_bits,
    )

    addends = []

    current = base_point

    for bit in range(scalar_bits):
        addends.append(current)

        if bit + 1 < scalar_bits:
            current = curve.point_double(current)

    return tuple(addends)


def active_stage_indices(
    addends,
    stage_policy="skip_identity",
):
    """Determine stages requiring controlled translation."""

    if stage_policy not in STAGE_POLICIES:
        raise ValueError(
            f"Unsupported stage policy: {stage_policy}"
        )

    return tuple(
        bit
        for bit, point in enumerate(addends)
        if (
            stage_policy == "dense"
            or point is not INFINITY
        )
    )


def _toggle_point_constant(
    circuit,
    qubits,
    encoded,
):
    """XOR a known classical point into a quantum register."""

    for bit, qubit in enumerate(qubits):
        if (encoded >> bit) & 1:
            circuit.x(qubit)


def build_fixed_addend_accumulator(
    curve,
    addends,
    architecture="exact_mcx",
    schedule="factorized",
    composition="controlled_copy",
    *,
    stage_policy="skip_identity",
) -> QuantumCircuit:
    """Accumulate fixed addends under independent controls.

    Arithmetic workspace is reused across every stage.

    The initial accumulator must contain a canonical point.

    The addend register, temporary point and all arithmetic
    workspace must initially contain zero.
    """

    encoding = PointEncoding(curve)

    addends = tuple(addends)

    if not addends:
        raise ValueError(
            "At least one addend is required"
        )

    for point in addends:
        curve.require_point(point)

    executed = active_stage_indices(
        addends,
        stage_policy,
    )

    layout = ScalarMultiplicationLayout(
        encoding,
        len(addends),
        architecture,
        schedule,
        composition,
    )

    circuit = QuantumCircuit(
        layout.num_qubits,
        name=(
            f"ec_fixed_addend_accumulator_{curve.p}_"
            f"{architecture}_{schedule}_{composition}_"
            f"{stage_policy}_{layout.scalar_bits}"
        ),
    )

    arithmetic = list(range(
        layout.arithmetic_width
    ))

    addend_register = list(range(
        layout.addend_offset,
        layout.addend_offset + layout.point_bits,
    ))

    encoded_addends = tuple(
        encoding.encode(point)
        for point in addends
    )

    # Reuse one hierarchical translation definition.
    # An all-identity skipped construction does not
    # require building the translation oracle at all.
    if executed:
        translator = build_controlled_ec_point_translator(
            curve,
            architecture,
            schedule,
            composition,
        )

        if translator.num_qubits != (
            layout.arithmetic_width + 1
        ):
            raise RuntimeError(
                "Controlled translation layout mismatch"
            )

        translator_gate = translator.to_gate()

        for bit in executed:
            encoded = encoded_addends[bit]

            # Load the classical addend.
            _toggle_point_constant(
                circuit,
                addend_register,
                encoded,
            )

            # Preserve the scalar and coherently update
            # the accumulator.
            circuit.append(
                translator_gate,
                arithmetic + [layout.scalar_qubits[bit]],
                copy=False,
            )

            # The translation preserves the addend.
            # XOR the same constant to clear the register.
            _toggle_point_constant(
                circuit,
                addend_register,
                encoded,
            )

    identity_stages = sum(
        point is INFINITY
        for point in addends
    )

    constant_load_x_count = 2 * sum(
        encoded_addends[bit].bit_count()
        for bit in executed
    )

    circuit.metadata = {
        "operation": "ecc_fixed_addend_accumulation",
        "construction": "shared_controlled_translation",
        "modulus": curve.p,
        "curve_a": curve.a,
        "curve_b": curve.b,
        "field_bits": curve.field_bits,
        "architecture": architecture,
        "inversion_schedule": schedule,
        "composition": composition,
        "stage_policy": stage_policy,
        "scalar_bits": layout.scalar_bits,
        "scalar_offset": layout.scalar_offset,
        "scalar_encoding": "unsigned_little_endian",
        "encoded_addends": list(encoded_addends),
        "active_stage_indices": list(executed),
        "active_stages": len(executed),
        "identity_stages": identity_stages,
        "skipped_identity_stages": (
            len(addends) - len(executed)
        ),
        "constant_load_x_count": constant_load_x_count,
        "shared_arithmetic_workspace": True,
        "requires_valid_accumulator": True,
        "requires_clean_workspace": True,
    }

    return circuit


def build_ec_scalar_multiplier(
    curve,
    base_point,
    scalar_bits=None,
    architecture="exact_mcx",
    schedule="factorized",
    composition="controlled_copy",
    *,
    stage_policy="skip_identity",
) -> QuantumCircuit:
    """Accumulate kB into a canonical ECC accumulator."""

    addends = precompute_addends(
        curve,
        base_point,
        scalar_bits,
    )

    circuit = build_fixed_addend_accumulator(
        curve,
        addends,
        architecture,
        schedule,
        composition,
        stage_policy=stage_policy,
    )

    encoding = PointEncoding(curve)

    circuit.metadata.update({
        "operation": "ecc_scalar_multiplication",
        "base_point": base_point,
        "base_point_encoding": encoding.encode(base_point),
        "base_point_order": (
            1
            if base_point is INFINITY
            else curve.point_order(base_point)
        ),
    })

    return circuit