"""Exhaustive phase-aware validation of ECC point translation."""

import numpy as np
import pytest

from arithmetic_validation import simulate_monomial

from ecc_reference import (
    MODULUS,
    enumerate_curve_points,
    point_add,
    point_neg,
)

from ecc_point_encoding import (
    FIELD_BITS,
    FIELD_MASK,
    POINT_BITS,
    encode_point,
)

from ecc_point_translation import (
    build_ec_point_negator_17,
    build_ec_point_translator_17,
    build_optimized_ec_point_translator_17,
)


TOLERANCE = 1e-10

POINTS = enumerate_curve_points()

POINT_PAIRS = [
    (p, q)
    for p in POINTS
    for q in POINTS
]


def encode_pair(p, q):
    """Encode two points with zero temporary workspace."""

    return (
        encode_point(p)
        | (encode_point(q) << POINT_BITS)
    )


INPUTS = np.array(
    [
        encode_pair(p, q)
        for p, q in POINT_PAIRS
    ],
    dtype=np.int64,
)

EXPECTED_OUTPUTS = np.array(
    [
        encode_pair(point_add(p, q), q)
        for p, q in POINT_PAIRS
    ],
    dtype=np.int64,
)


# ============================================================
# REVERSIBLE POINT NEGATION
# ============================================================

def test_negation_valid_points():

    circuit = build_ec_point_negator_17()

    inputs = np.array([
        encode_point(point)
        for point in POINTS
    ])

    expected = np.array([
        encode_point(point_neg(point))
        for point in POINTS
    ])

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )


def test_negation_full_encoding_domain():

    circuit = build_ec_point_negator_17()

    inputs = np.arange(
        1 << POINT_BITS,
        dtype=np.int64,
    )

    expected = []

    for encoded in inputs:

        y = (int(encoded) >> FIELD_BITS) & FIELD_MASK

        negative = (
            (-y) % MODULUS
            if y < MODULUS
            else y
        )

        expected.append(
            int(encoded)
            ^ ((y ^ negative) << FIELD_BITS)
        )

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )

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


# ============================================================
# ARCHITECTURE FIXTURES
# ============================================================

@pytest.fixture(
    scope="module",
    params=[
        pytest.param(
            (build_ec_point_translator_17, 74),
            id="baseline",
        ),
        pytest.param(
            (build_optimized_ec_point_translator_17, 77),
            id="optimized_rccx",
        ),
    ],
)
def architecture(request):

    builder, expected_qubits = request.param

    circuit = builder()

    assert circuit.num_qubits == expected_qubits

    return circuit


@pytest.fixture(scope="module")
def circuit_results(architecture):

    outputs, phases = simulate_monomial(
        architecture,
        INPUTS,
    )

    return outputs, phases


# ============================================================
# COMPLETE POINT TRANSLATION
# ============================================================

def test_circuit_structure(architecture):

    assert architecture.num_clbits == 0

    assert architecture.count_ops().get(
        "swap", 0
    ) == POINT_BITS


def test_all_ordered_pairs(circuit_results):

    outputs, _ = circuit_results

    np.testing.assert_array_equal(
        outputs,
        EXPECTED_OUTPUTS,
    )

    # Includes preservation of Q and cleanup of every
    # temporary and arithmetic workspace qubit.
    assert all(
        int(output) >> (2 * POINT_BITS) == 0
        for output in outputs
    )


def test_phase_preservation(circuit_results):

    _, phases = circuit_results

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )


def test_inverse_round_trip(
    architecture,
    circuit_results,
):

    outputs, phases = circuit_results

    restored, inverse_phases = simulate_monomial(
        architecture.inverse(),
        outputs,
    )

    np.testing.assert_array_equal(
        restored,
        INPUTS,
    )

    np.testing.assert_allclose(
        phases * inverse_phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )
