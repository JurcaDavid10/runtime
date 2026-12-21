"""Phase-aware validation of fixed-base ECC scalar multiplication."""

import numpy as np
import pytest

from arithmetic_validation import simulate_monomial

from ecc_reference import (
    GENERATOR,
    PUBLIC_KEY,
    enumerate_curve_points,
    point_add,
    scalar_mul,
)

from ecc_point_encoding import (
    POINT_BITS,
    encode_point,
)

from ecc_scalar_multiplication import (
    SCALAR_BITS,
    precompute_addends,
    build_ec_scalar_multiplier_17,
    build_optimized_ec_scalar_multiplier_17,
)


TOLERANCE = 1e-10

POINTS = enumerate_curve_points()

SCALAR_COUNT = 1 << SCALAR_BITS


# ============================================================
# CLASSICAL ADDEND PRECOMPUTATION
# ============================================================

def test_precomputed_points():

    for point in POINTS:

        assert precompute_addends(point) == [
            scalar_mul(1 << bit, point)
            for bit in range(SCALAR_BITS)
        ]


def test_invalid_configuration():

    with pytest.raises(ValueError):
        precompute_addends(GENERATOR, 0)

    with pytest.raises(ValueError):
        precompute_addends((0, 0))


def test_custom_base_and_width():

    width = 2

    circuit = build_ec_scalar_multiplier_17(
        base_point=PUBLIC_KEY,
        scalar_bits=width,
    )

    offset = circuit.num_qubits - width

    assert circuit.num_qubits == 76

    inputs = np.array([
        encode_point(None) | (k << offset)
        for k in range(1 << width)
    ], dtype=object)

    expected = np.array([
        encode_point(scalar_mul(k, PUBLIC_KEY))
        | (k << offset)
        for k in range(1 << width)
    ], dtype=object)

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


# ============================================================
# ARCHITECTURE FIXTURES
# ============================================================

@pytest.fixture(
    scope="module",
    params=[
        pytest.param(
            (build_ec_scalar_multiplier_17, 79, 279617),
            id="baseline",
        ),
        pytest.param(
            (
                build_optimized_ec_scalar_multiplier_17,
                82,
                1569537,
            ),
            id="optimized_rccx",
        ),
    ],
)
def architecture(request):

    builder, expected_qubits, expected_gates = request.param

    circuit = builder()

    assert circuit.num_qubits == expected_qubits
    assert circuit.size() == expected_gates

    return circuit


@pytest.fixture(scope="module")
def circuit_results(architecture):

    offset = architecture.num_qubits - SCALAR_BITS

    inputs = []
    expected = []

    for point in POINTS:

        for k in range(SCALAR_COUNT):

            scalar_mask = k << offset

            inputs.append(
                encode_point(point) | scalar_mask
            )

            result = point_add(
                point,
                scalar_mul(k, GENERATOR),
            )

            expected.append(
                encode_point(result) | scalar_mask
            )

    inputs = np.array(inputs, dtype=object)

    expected = np.array(expected, dtype=object)

    outputs, phases = simulate_monomial(
        architecture,
        inputs,
    )

    return inputs, expected, outputs, phases


# ============================================================
# SCALAR MULTIPLICATION VALIDATION
# ============================================================

def test_circuit_structure(architecture):

    assert architecture.num_clbits == 0

    assert architecture.count_ops().get(
        "cswap", 0
    ) == SCALAR_BITS * POINT_BITS


def test_all_scalar_values(circuit_results):

    _, expected, outputs, _ = circuit_results

    # The first block corresponds to the point at infinity.
    assert POINTS[0] is None

    np.testing.assert_array_equal(
        outputs[:SCALAR_COUNT],
        expected[:SCALAR_COUNT],
    )


def test_all_initial_accumulators(circuit_results):

    _, expected, outputs, _ = circuit_results

    # Checks the accumulator, scalar preservation,
    # and cleanup of every temporary qubit.
    np.testing.assert_array_equal(
        outputs,
        expected,
    )


def test_phase_preservation(circuit_results):

    _, _, _, phases = circuit_results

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

    inputs, _, outputs, phases = circuit_results

    restored, inverse_phases = simulate_monomial(
        architecture.inverse(),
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
