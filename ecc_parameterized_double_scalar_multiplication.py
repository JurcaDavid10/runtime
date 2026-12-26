"""Parameterized reversible fixed-base ECC double-scalar multiplication."""

from dataclasses import dataclass

from qiskit import QuantumCircuit

from ecc_parameterized_reference import INFINITY

from ecc_parameterized_point_encoding import PointEncoding

from ecc_parameterized_scalar_multiplication import (
    ScalarMultiplicationLayout,
    precompute_addends,
    build_fixed_addend_accumulator,
)


@dataclass(frozen=True)
class DoubleScalarMultiplicationLayout:
    """Shared arithmetic workspace and two independent scalars."""

    encoding: PointEncoding

    k_bits: int
    ell_bits: int

    architecture: str = "exact_mcx"
    schedule: str = "factorized"
    composition: str = "controlled_copy"

    def __post_init__(self):
        for name, width in (
            ("k_bits", self.k_bits),
            ("ell_bits", self.ell_bits),
        ):
            if type(width) is not int:
                raise TypeError(
                    f"{name} must be an integer"
                )

            if width <= 0:
                raise ValueError(
                    f"{name} must be positive"
                )

        # Validate the shared scalar multiplication layout.
        _ = self.scalar_layout

    @property
    def scalar_bits(self):
        return self.k_bits + self.ell_bits

    @property
    def scalar_layout(self):
        return ScalarMultiplicationLayout(
            self.encoding,
            self.scalar_bits,
            self.architecture,
            self.schedule,
            self.composition,
        )

    @property
    def point_bits(self):
        return self.scalar_layout.point_bits

    @property
    def arithmetic_width(self):
        return self.scalar_layout.arithmetic_width

    @property
    def accumulator_offset(self):
        return self.scalar_layout.accumulator_offset

    @property
    def addend_offset(self):
        return self.scalar_layout.addend_offset

    @property
    def temporary_offset(self):
        return self.scalar_layout.temporary_offset

    @property
    def workspace_offset(self):
        return self.scalar_layout.workspace_offset

    @property
    def scalar_offset(self):
        return self.scalar_layout.scalar_offset

    @property
    def k_offset(self):
        return self.scalar_offset

    @property
    def ell_offset(self):
        return self.k_offset + self.k_bits

    @property
    def k_qubits(self):
        return tuple(range(
            self.k_offset,
            self.ell_offset,
        ))

    @property
    def ell_qubits(self):
        return tuple(range(
            self.ell_offset,
            self.num_qubits,
        ))

    @property
    def scalar_qubits(self):
        return self.k_qubits + self.ell_qubits

    @property
    def num_qubits(self):
        return self.scalar_layout.num_qubits


def precompute_double_scalar_addends(
    curve,
    base_g,
    base_q,
    k_bits=None,
    ell_bits=None,
):
    """Precompute the classical addends for both scalar registers.

    Each register width is determined independently.

    When a width is omitted, the corresponding base point
    order determines its minimum full-domain scalar width.
    """

    g_addends = precompute_addends(
        curve,
        base_g,
        k_bits,
    )

    q_addends = precompute_addends(
        curve,
        base_q,
        ell_bits,
    )

    return (
        tuple(g_addends),
        tuple(q_addends),
    )


def build_ec_double_scalar_multiplier(
    curve,
    base_g,
    base_q,
    k_bits=None,
    ell_bits=None,
    architecture="exact_mcx",
    schedule="factorized",
    composition="controlled_copy",
    *,
    stage_policy="skip_identity",
) -> QuantumCircuit:
    """Coherently accumulate P + kG + ellQ.

    Register layout, from lowest to highest qubit index:

        shared arithmetic registers
        k scalar register
        ell scalar register

    Both scalar registers use unsigned little-endian encoding.

    The initial accumulator must contain a canonical point.
    The addend, temporary point and arithmetic workspace
    must initially contain zero.

    Both scalar registers are preserved and all temporary
    registers are restored to zero.

    The two sets of classical addends are processed in
    k-then-ell order using one shared controlled translator.
    """

    g_addends, q_addends = (
        precompute_double_scalar_addends(
            curve,
            base_g,
            base_q,
            k_bits,
            ell_bits,
        )
    )

    encoding = PointEncoding(curve)

    layout = DoubleScalarMultiplicationLayout(
        encoding,
        len(g_addends),
        len(q_addends),
        architecture,
        schedule,
        composition,
    )

    # Reuse the generic fixed-addend accumulator.
    #
    # The first k_bits controls correspond to powers of G.
    # The remaining ell_bits controls correspond to powers
    # of Q.
    #
    # A single arithmetic workspace and translator
    # definition are reused throughout both scalar blocks.

    circuit = build_fixed_addend_accumulator(
        curve,
        g_addends + q_addends,
        architecture,
        schedule,
        composition,
        stage_policy=stage_policy,
    )

    if circuit.num_qubits != layout.num_qubits:
        raise RuntimeError(
            "Double-scalar register layout mismatch"
        )

    if circuit.metadata["scalar_offset"] != layout.k_offset:
        raise RuntimeError(
            "Double-scalar control register offset mismatch"
        )

    circuit.name = (
        f"ec_double_scalar_multiplier_{curve.p}_"
        f"{architecture}_{schedule}_{composition}_"
        f"{stage_policy}_{layout.k_bits}_{layout.ell_bits}"
    )

    active_indices = tuple(
        circuit.metadata["active_stage_indices"]
    )

    k_active = tuple(
        index
        for index in active_indices
        if index < layout.k_bits
    )

    ell_active = tuple(
        index - layout.k_bits
        for index in active_indices
        if index >= layout.k_bits
    )

    k_identity_stages = sum(
        point is INFINITY
        for point in g_addends
    )

    ell_identity_stages = sum(
        point is INFINITY
        for point in q_addends
    )

    encoded_g_addends = [
        encoding.encode(point)
        for point in g_addends
    ]

    encoded_q_addends = [
        encoding.encode(point)
        for point in q_addends
    ]

    k_load_x_count = 2 * sum(
        encoded_g_addends[index].bit_count()
        for index in k_active
    )

    ell_load_x_count = 2 * sum(
        encoded_q_addends[index].bit_count()
        for index in ell_active
    )

    if (
        k_load_x_count + ell_load_x_count
        != circuit.metadata["constant_load_x_count"]
    ):
        raise RuntimeError(
            "Double-scalar constant load accounting mismatch"
        )

    circuit.metadata = {
        **circuit.metadata,

        "operation": "ecc_double_scalar_multiplication",

        "construction": "shared_fixed_addend_accumulator",

        "stage_order": "k_then_ell",

        "k_bits": layout.k_bits,

        "ell_bits": layout.ell_bits,

        "k_offset": layout.k_offset,

        "ell_offset": layout.ell_offset,

        "k_qubits": list(layout.k_qubits),

        "ell_qubits": list(layout.ell_qubits),

        "base_g": (
            None
            if base_g is INFINITY
            else list(base_g)
        ),

        "base_q": (
            None
            if base_q is INFINITY
            else list(base_q)
        ),

        "base_g_order": curve.point_order(base_g),

        "base_q_order": curve.point_order(base_q),

        "encoded_base_g": encoding.encode(base_g),

        "encoded_base_q": encoding.encode(base_q),

        "encoded_g_addends": encoded_g_addends,

        "encoded_q_addends": encoded_q_addends,

        "k_active_stage_indices": list(k_active),

        "ell_active_stage_indices": list(ell_active),

        "k_active_stages": len(k_active),

        "ell_active_stages": len(ell_active),

        "k_identity_stages": k_identity_stages,

        "ell_identity_stages": ell_identity_stages,

        "k_skipped_identity_stages": (
            layout.k_bits - len(k_active)
        ),

        "ell_skipped_identity_stages": (
            layout.ell_bits - len(ell_active)
        ),

        "k_constant_load_x_count": k_load_x_count,

        "ell_constant_load_x_count": ell_load_x_count,

        "shared_arithmetic_workspace": True,

        "requires_valid_accumulator": True,

        "requires_clean_workspace": True,
    }

    return circuit