"""Phase-aware validation of controlled ECC translation."""

import numpy as np
import pytest

from arithmetic_validation import simulate_monomial

from ecc_reference import (
    MODULUS,
    enumerate_curve_points,
    point_add,
)

from ecc_point_encoding import (
    FIELD_BITS,
    FIELD_MASK,
    POINT_BITS,
    encode_point,
)

from ecc_controlled_translation import (
    build_controlled_ec_point_negator_17,
    build_controlled_ec_point_translator_17,
    build_optimized_controlled_ec_point_translator_17,
)


TOLERANCE = 1e-10

POINTS = enumerate_curve_points()

POINT_PAIRS = [
    (p, q)
    for p in POINTS
    for q in POINTS
]

PAIR_COUNT = len(POINT_PAIRS)


def encode_pair(p, q):

    return (
        encode_point(p)
        | (encode_point(q) << POINT_BITS)
    )


# ============================================================
# CONTROLLED NEGATION
# ============================================================

def test_controlled_negation_full_domain():

    circuit = build_controlled_ec_point_negator_17()

    inputs = np.arange(
        1 << (POINT_BITS + 1),
        dtype=np.int64,
    )

    expected = []

    for encoded in inputs:

        value = int(encoded)

        control = (value >> POINT_BITS) & 1

        y = (value >> FIELD_BITS) & FIELD_MASK

        negative = (
            (-y) % MODULUS
            if control and y < MODULUS
            else y
        )

        expected.append(
            value ^ ((y ^ negative) << FIELD_BITS)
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
            (build_controlled_ec_point_translator_17, 75),
            id="baseline",
        ),
        pytest.param(
            (
                build_optimized_controlled_ec_point_translator_17,
                78,
            ),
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

    control_position = architecture.num_qubits - 1

    inputs = []
    expected = []

    for control in (0, 1):

        control_mask = control << control_position

        for p, q in POINT_PAIRS:

            inputs.append(
                encode_pair(p, q) | control_mask
            )

            result = (
                point_add(p, q)
                if control
                else p
            )

            expected.append(
                encode_pair(result, q) | control_mask
            )

    inputs = np.array(inputs, dtype=object)

    expected = np.array(expected, dtype=object)

    outputs, phases = simulate_monomial(
        architecture,
        inputs,
    )

    return inputs, expected, outputs, phases


# ============================================================
# CONTROLLED TRANSLATION
# ============================================================

def test_circuit_structure(architecture):

    assert architecture.num_clbits == 0

    assert architecture.count_ops().get(
        "cswap", 0
    ) == POINT_BITS


def test_disabled_branch(circuit_results):

    inputs, _, outputs, _ = circuit_results

    np.testing.assert_array_equal(
        outputs[:PAIR_COUNT],
        inputs[:PAIR_COUNT],
    )


def test_enabled_branch(circuit_results):

    _, expected, outputs, _ = circuit_results

    np.testing.assert_array_equal(
        outputs[PAIR_COUNT:],
        expected[PAIR_COUNT:],
    )


def test_coherent_phase_preservation(circuit_results):

    _, _, _, phases = circuit_results

    # Both control branches must have identical unit phase.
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
