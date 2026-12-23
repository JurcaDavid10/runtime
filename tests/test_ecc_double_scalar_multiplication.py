"""Phase-aware validation of reversible ECC double-scalar multiplication."""

import numpy as np
import pytest

from arithmetic_validation import simulate_monomial

from ecc_reference import (
    CURVE_ORDER,
    GENERATOR,
    PUBLIC_KEY,
    double_scalar_mul,
    enumerate_curve_points,
    point_add,
    scalar_mul,
)

from ecc_point_encoding import (
    POINT_BITS,
    encode_point,
)

from ecc_complete_addition import P_OFFSET

from ecc_scalar_multiplication import SCALAR_BITS

from ecc_double_scalar_multiplication import (
    build_ec_double_scalar_multiplier_17,
    build_optimized_ec_double_scalar_multiplier_17,
)


TOLERANCE = 1e-10

ARCHITECTURES = [
    pytest.param(
        build_ec_double_scalar_multiplier_17,
        74,
        id="baseline",
    ),
    pytest.param(
        build_optimized_ec_double_scalar_multiplier_17,
        77,
        id="optimized_rccx",
    ),
]


# ============================================================
# CLASSICAL REFERENCE VALIDATION
# ============================================================

def test_classical_reference_all_scalar_pairs():

    assert scalar_mul(7, GENERATOR) == PUBLIC_KEY

    scalar_count = 1 << SCALAR_BITS

    for k in range(scalar_count):

        for ell in range(scalar_count):

            expected = scalar_mul(
                (k + 7 * ell) % CURVE_ORDER,
                GENERATOR,
            )

            assert double_scalar_mul(k, ell) == expected


def test_classical_reference_exceptional_cases():

    assert double_scalar_mul(0, 0) is None

    assert double_scalar_mul(1, 0) == GENERATOR

    assert double_scalar_mul(0, 1) == PUBLIC_KEY

    assert double_scalar_mul(1, 1) == point_add(
        GENERATOR,
        PUBLIC_KEY,
    )

    assert double_scalar_mul(7, 18) is None

    assert double_scalar_mul(19, 0) is None

    assert double_scalar_mul(0, 19) is None


def test_classical_reference_custom_bases():

    assert double_scalar_mul(
        2,
        3,
        base_g=PUBLIC_KEY,
        base_q=GENERATOR,
    ) == scalar_mul(17, GENERATOR)

    assert double_scalar_mul(
        5,
        3,
        base_g=None,
        base_q=GENERATOR,
    ) == scalar_mul(3, GENERATOR)


# ============================================================
# CONFIGURATION VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "builder, arithmetic_width",
    ARCHITECTURES,
)
@pytest.mark.parametrize(
    "kwargs",
    [
        {"k_bits": 0},
        {"ell_bits": 0},
        {"base_g": (0, 0)},
        {"base_q": (0, 0)},
    ],
)
def test_invalid_configuration(
    builder,
    arithmetic_width,
    kwargs,
):

    with pytest.raises(ValueError):

        builder(**kwargs)


# ============================================================
# REVERSIBLE CIRCUIT VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "builder, arithmetic_width",
    ARCHITECTURES,
)
def test_reduced_width_correctness(
    builder,
    arithmetic_width,
):

    # Unequal scalar widths validate independent register mapping.
    k_bits = 2
    ell_bits = 1

    circuit = builder(
        k_bits=k_bits,
        ell_bits=ell_bits,
    )

    k_offset = arithmetic_width
    ell_offset = arithmetic_width + k_bits

    assert circuit.num_qubits == (
        arithmetic_width + k_bits + ell_bits
    )

    assert circuit.num_clbits == 0

    assert circuit.count_ops().get(
        "cswap",
        0,
    ) == (k_bits + ell_bits) * POINT_BITS

    inputs = []
    expected = []

    for point in enumerate_curve_points():

        for k in range(1 << k_bits):

            for ell in range(1 << ell_bits):

                scalar_mask = (
                    (k << k_offset)
                    | (ell << ell_offset)
                )

                inputs.append(
                    (encode_point(point) << P_OFFSET)
                    | scalar_mask
                )

                result = point_add(
                    point,
                    double_scalar_mul(k, ell),
                )

                expected.append(
                    (encode_point(result) << P_OFFSET)
                    | scalar_mask
                )

    inputs = np.array(inputs, dtype=object)
    expected = np.array(expected, dtype=object)

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    # Validate the resulting accumulator, both preserved
    # scalar registers, and cleanup of every temporary qubit.
    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    # Validate coherent phase preservation.
    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )

    # Validate reversibility.
    restored, inverse_phases = simulate_monomial(
        circuit.inverse(),
        outputs,
    )

    np.testing.assert_array_equal(
        restored,
        inputs,
    )

    np.testing.assert_allclose(
        phases * inverse_phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )
