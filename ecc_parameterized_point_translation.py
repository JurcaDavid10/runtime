"""Parameterized reversible and controlled ECC translation."""

from dataclasses import dataclass

from qiskit import QuantumCircuit

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_complete_addition import (
    CompleteAdditionLayout,
    build_complete_ec_point_adder,
)

from ecc_parameterized_point_negation import (
    PointNegationLayout,
    build_ec_point_negator,
)


@dataclass(frozen=True)
class PointTranslationLayout:
    """Shared complete addition and translation layout."""

    encoding: PointEncoding
    architecture: str = "exact_mcx"
    schedule: str = "factorized"
    composition: str = "controlled_copy"
    controlled: bool = False

    def __post_init__(self):
        if type(self.controlled) is not bool:
            raise TypeError("controlled must be boolean")

        # Validate both component configurations.
        self.addition_layout
        self.negation_layout

        if (
            self.negation_scratch_bits
            > self.workspace_bits
        ):
            raise ValueError(
                "Insufficient shared negation workspace"
            )

    @property
    def addition_layout(self):
        return CompleteAdditionLayout(
            self.encoding,
            self.architecture,
            self.schedule,
            self.composition,
        )

    @property
    def negation_layout(self):
        return PointNegationLayout(
            self.encoding,
            self.architecture,
            self.controlled,
        )

    @property
    def point_bits(self):
        return self.encoding.point_bits

    @property
    def p_offset(self):
        return self.addition_layout.p_offset

    @property
    def q_offset(self):
        return self.addition_layout.q_offset

    @property
    def temporary_offset(self):
        return self.addition_layout.output_offset

    @property
    def workspace_offset(self):
        return self.addition_layout.case_offset

    @property
    def arithmetic_width(self):
        return self.addition_layout.num_qubits

    @property
    def workspace_bits(self):
        return (
            self.arithmetic_width
            - self.workspace_offset
        )

    @property
    def negation_scratch_bits(self):
        return (
            self.negation_layout.num_qubits
            - self.point_bits
            - int(self.controlled)
        )

    @property
    def control_offset(self):
        if self.controlled:
            return self.arithmetic_width

        return None

    @property
    def num_qubits(self):
        return (
            self.arithmetic_width
            + int(self.controlled)
        )


def _build_point_translator(
    curve,
    architecture,
    schedule,
    composition,
    *,
    controlled,
):
    encoding = PointEncoding(curve)

    layout = PointTranslationLayout(
        encoding,
        architecture,
        schedule,
        composition,
        controlled,
    )

    adder = build_complete_ec_point_adder(
        curve,
        architecture,
        schedule,
        composition=composition,
    )

    negator = build_ec_point_negator(
        curve,
        architecture,
        controlled=controlled,
    )

    if adder.num_qubits != layout.arithmetic_width:
        raise RuntimeError(
            "Complete addition layout mismatch"
        )

    if negator.num_qubits != layout.negation_layout.num_qubits:
        raise RuntimeError(
            "Point negation layout mismatch"
        )

    # Construct reusable hierarchical gates once.
    adder_gate = adder.to_gate()

    negator_gate = negator.to_gate()

    circuit = QuantumCircuit(
        layout.num_qubits,
        name=(
            f"{'controlled_' if controlled else ''}"
            f"ec_translation_{curve.p}_"
            f"{architecture}_{schedule}_{composition}"
        ),
    )

    n = layout.point_bits

    arithmetic = list(range(
        layout.arithmetic_width
    ))

    p = list(range(
        layout.p_offset,
        layout.p_offset + n,
    ))

    q = list(range(
        layout.q_offset,
        layout.q_offset + n,
    ))

    temporary = list(range(
        layout.temporary_offset,
        layout.temporary_offset + n,
    ))

    # Reuse the cleaned case-selection and arithmetic
    # workspace for the point negation flag and ancillas.
    scratch = list(range(
        layout.workspace_offset,
        layout.workspace_offset
        + layout.negation_scratch_bits,
    ))

    negation_mapping = list(q)

    if controlled:
        negation_mapping.append(
            layout.control_offset
        )

    negation_mapping.extend(scratch)

    # Compute P + Q into the temporary point register.
    circuit.append(
        adder_gate,
        arithmetic,
        copy=False,
    )

    # Exchange the accumulator and temporary point.
    #
    # Explicit primitive gates keep the exchange in the
    # existing source-level resource accounting basis.
    for p_bit, temporary_bit in zip(p, temporary):
        circuit.cx(p_bit, temporary_bit)

        if controlled:
            circuit.ccx(
                layout.control_offset,
                temporary_bit,
                p_bit,
            )
        else:
            circuit.cx(
                temporary_bit,
                p_bit,
            )

        circuit.cx(p_bit, temporary_bit)

    # Temporarily replace Q with -Q in the active branch.
    circuit.append(
        negator_gate,
        negation_mapping,
        copy=False,
    )

    # The same XOR oracle clears the temporary point
    # in both control branches.
    circuit.append(
        adder_gate,
        arithmetic,
        copy=False,
    )

    # Restore Q using the self-inverse negation.
    circuit.append(
        negator_gate,
        negation_mapping,
        copy=False,
    )

    circuit.metadata = {
        "operation": (
            "controlled_ec_point_translation"
            if controlled
            else "ec_point_translation"
        ),
        "construction": "compute_swap_uncompute",
        "modulus": curve.p,
        "curve_a": curve.a,
        "curve_b": curve.b,
        "field_bits": curve.field_bits,
        "architecture": architecture,
        "inversion_schedule": schedule,
        "composition": composition,
        "controlled": controlled,
        "control_offset": layout.control_offset,
        "shared_negation_workspace": True,
        "requires_valid_points": True,
        "requires_clean_workspace": True,
    }

    return circuit


def build_ec_point_translator(
    curve,
    architecture="exact_mcx",
    schedule="factorized",
    composition="controlled_copy",
) -> QuantumCircuit:
    """Transform |P,Q,0,0> into |P+Q,Q,0,0>."""

    return _build_point_translator(
        curve,
        architecture,
        schedule,
        composition,
        controlled=False,
    )


def build_controlled_ec_point_translator(
    curve,
    architecture="exact_mcx",
    schedule="factorized",
    composition="controlled_copy",
) -> QuantumCircuit:
    """Transform |P,Q,0,0,c> into |P+cQ,Q,0,0,c>."""

    return _build_point_translator(
        curve,
        architecture,
        schedule,
        composition,
        controlled=True,
    )