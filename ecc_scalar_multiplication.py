"""Reversible fixed-base ECC scalar multiplication modulo 17."""

from operator import index

from qiskit import QuantumCircuit

from ecc_reference import (
    CURVE_ORDER,
    GENERATOR,
    Point,
    is_on_curve,
    point_double,
)

from ecc_point_encoding import (
    POINT_BITS,
    encode_point,
)

from ecc_complete_addition import Q_OFFSET

from ecc_controlled_translation import (
    build_controlled_ec_point_translator_17,
    build_optimized_controlled_ec_point_translator_17,
)


SCALAR_BITS = (CURVE_ORDER - 1).bit_length()


def precompute_addends(
    base_point: Point,
    scalar_bits: int = SCALAR_BITS,
) -> list[Point]:
    """Return B, 2B, 4B, ..., 2**(n-1)B."""

    scalar_bits = index(scalar_bits)

    if scalar_bits < 1:
        raise ValueError("Scalar width must be positive.")

    if not is_on_curve(base_point):
        raise ValueError("Invalid elliptic-curve base point.")

    addends = []
    current = base_point

    for _ in range(scalar_bits):

        addends.append(current)

        current = point_double(current)

    return addends


def _toggle_point_constant(circuit, qubits, encoded):
    """XOR a classical encoded point into a quantum register."""

    for i, qubit in enumerate(qubits):

        if (encoded >> i) & 1:
            circuit.x(qubit)


def _build_scalar_multiplier(
    translator_builder,
    base_point,
    scalar_bits,
    name,
):
    """Accumulate kB into a canonical point register.

    The scalar occupies the highest-index qubits.

    All temporary registers must initially contain zero.
    The accumulator must initially contain a canonical point.
    """

    addends = precompute_addends(
        base_point,
        scalar_bits,
    )

    return build_fixed_addend_accumulator(
        translator_builder,
        addends,
        name,
    )


def build_fixed_addend_accumulator(
    translator_builder,
    addends: list[Point],
    name: str,
) -> QuantumCircuit:
    """Accumulate precomputed points under independent controls.

    The arithmetic workspace is shared across all addends.
    One control qubit is allocated per addend, following the
    arithmetic register.

    The accumulator must initially contain a canonical point.
    All temporary registers must initially contain zero.
    """

    if not addends:
        raise ValueError("At least one addend is required.")

    translator = translator_builder()

    scalar_bits = len(addends)

    # Replace the translator's single control with
    # a reusable register of scalar control bits.
    arithmetic_width = translator.num_qubits - 1

    circuit = QuantumCircuit(
        arithmetic_width + scalar_bits,
        name=name,
    )

    arithmetic_qubits = list(
        range(arithmetic_width)
    )

    scalar = list(range(
        arithmetic_width,
        arithmetic_width + scalar_bits,
    ))

    addend_register = list(range(
        Q_OFFSET,
        Q_OFFSET + POINT_BITS,
    ))

    for bit, addend in enumerate(addends):

        encoded = encode_point(addend)

        # Load the precomputed point selected by this control bit.
        _toggle_point_constant(
            circuit,
            addend_register,
            encoded,
        )

        # Conditionally accumulate the point.
        circuit.compose(
            translator,
            qubits=arithmetic_qubits + [scalar[bit]],
            inplace=True,
        )

        # Clear the preserved addend register.
        _toggle_point_constant(
            circuit,
            addend_register,
            encoded,
        )

    return circuit


def build_ec_scalar_multiplier_17(
    base_point: Point = GENERATOR,
    scalar_bits: int = SCALAR_BITS,
) -> QuantumCircuit:
    """Fixed-base scalar accumulation using baseline arithmetic."""

    return _build_scalar_multiplier(
        build_controlled_ec_point_translator_17,
        base_point,
        scalar_bits,
        "ec_scalar_multiplier_17",
    )


def build_optimized_ec_scalar_multiplier_17(
    base_point: Point = GENERATOR,
    scalar_bits: int = SCALAR_BITS,
) -> QuantumCircuit:
    """Fixed-base scalar accumulation using RCCX arithmetic."""

    return _build_scalar_multiplier(
        build_optimized_controlled_ec_point_translator_17,
        base_point,
        scalar_bits,
        "optimized_ec_scalar_multiplier_17",
    )
