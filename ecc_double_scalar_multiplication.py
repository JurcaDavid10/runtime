"""Reversible fixed-base ECC double-scalar multiplication modulo 17."""

from qiskit import QuantumCircuit

from ecc_reference import (
    GENERATOR,
    PUBLIC_KEY,
    Point,
)

from ecc_scalar_multiplication import (
    SCALAR_BITS,
    precompute_addends,
    build_fixed_addend_accumulator,
)

from ecc_controlled_translation import (
    build_controlled_ec_point_translator_17,
    build_optimized_controlled_ec_point_translator_17,
)


def _build_double_scalar_multiplier(
    translator_builder,
    base_g: Point,
    base_q: Point,
    k_bits: int,
    ell_bits: int,
    name: str,
) -> QuantumCircuit:
    """Coherently accumulate kG + ellQ into a point register.

    Register layout, from lowest to highest qubit index:

        arithmetic workspace
        k scalar register
        ell scalar register

    Both scalar registers are preserved.

    The accumulator must initially contain a canonical point.
    All temporary registers must initially contain zero.
    """

    g_addends = precompute_addends(
        base_g,
        k_bits,
    )

    q_addends = precompute_addends(
        base_q,
        ell_bits,
    )

    return build_fixed_addend_accumulator(
        translator_builder,
        g_addends + q_addends,
        name,
    )


def build_ec_double_scalar_multiplier_17(
    base_g: Point = GENERATOR,
    base_q: Point = PUBLIC_KEY,
    k_bits: int = SCALAR_BITS,
    ell_bits: int = SCALAR_BITS,
) -> QuantumCircuit:
    """Double-scalar accumulation using baseline arithmetic."""

    return _build_double_scalar_multiplier(
        build_controlled_ec_point_translator_17,
        base_g,
        base_q,
        k_bits,
        ell_bits,
        "ec_double_scalar_multiplier_17",
    )


def build_optimized_ec_double_scalar_multiplier_17(
    base_g: Point = GENERATOR,
    base_q: Point = PUBLIC_KEY,
    k_bits: int = SCALAR_BITS,
    ell_bits: int = SCALAR_BITS,
) -> QuantumCircuit:
    """Double-scalar accumulation using RCCX arithmetic."""

    return _build_double_scalar_multiplier(
        build_optimized_controlled_ec_point_translator_17,
        base_g,
        base_q,
        k_bits,
        ell_bits,
        "optimized_ec_double_scalar_multiplier_17",
    )
