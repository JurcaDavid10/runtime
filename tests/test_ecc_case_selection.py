"""Exhaustive validation of coherent ECC addition-case selection."""

import numpy as np
import pytest

from arithmetic_validation import simulate_monomial
from ecc_reference import CURVE_ORDER, enumerate_curve_points

from ecc_point_encoding import (
    encode_point,
    addition_case_mask,
)

from ecc_case_selection import (
    Q_OFFSET,
    CASE_OFFSET,
    CASE_BITS,
    WORK_OFFSET,
    NUM_QUBITS,
    build_ec_case_selector_17,
)

TOLERANCE = 1e-10
MASK_COUNT = 1 << CASE_BITS


@pytest.fixture(scope="module")
def circuit():
    return build_ec_case_selector_17()


@pytest.fixture(scope="module")
def circuit_results(circuit):
    points = enumerate_curve_points()

    inputs = []
    expected = []

    for p in points:
        for q in points:
            encoded_inputs = (
                encode_point(p)
                | (encode_point(q) << Q_OFFSET)
            )

            expected_mask = addition_case_mask(p, q)

            for selector in range(MASK_COUNT):
                state = encoded_inputs | (selector << CASE_OFFSET)

                inputs.append(state)
                expected.append(
                    state ^ (expected_mask << CASE_OFFSET)
                )

    inputs = np.asarray(inputs, dtype=np.int64)
    expected = np.asarray(expected, dtype=np.int64)

    outputs, phases = simulate_monomial(circuit, inputs)

    return inputs, expected, outputs, phases


def test_circuit_structure(circuit):
    assert NUM_QUBITS == 31
    assert CASE_BITS == 6
    assert circuit.num_qubits == NUM_QUBITS
    assert circuit.num_clbits == 0


def test_all_ordered_pairs(circuit_results):
    _, expected, outputs, _ = circuit_results

    # Every pair with an initially zero case register.
    assert len(outputs[::MASK_COUNT]) == CURVE_ORDER**2

    np.testing.assert_array_equal(
        outputs[::MASK_COUNT],
        expected[::MASK_COUNT],
    )

    for state in outputs[::MASK_COUNT]:
        mask = int(state >> CASE_OFFSET) & (MASK_COUNT - 1)
        assert mask.bit_count() == 1


def test_all_case_register_values(circuit_results):
    _, expected, outputs, _ = circuit_results

    assert len(outputs) == CURVE_ORDER**2 * MASK_COUNT
    assert len(outputs) == 23104

    np.testing.assert_array_equal(outputs, expected)


def test_input_and_workspace_preservation(circuit_results):
    inputs, _, outputs, _ = circuit_results

    input_mask = (1 << CASE_OFFSET) - 1

    np.testing.assert_array_equal(
        outputs & input_mask,
        inputs & input_mask,
    )

    np.testing.assert_array_equal(
        outputs >> WORK_OFFSET,
        np.zeros_like(outputs),
    )


def test_relative_phase_preservation(circuit_results):
    _, _, _, phases = circuit_results

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )


def test_inverse_round_trip(circuit, circuit_results):
    inputs, _, outputs, phases = circuit_results

    restored, inverse_phases = simulate_monomial(
        circuit.inverse(),
        outputs,
    )

    np.testing.assert_array_equal(restored, inputs)

    np.testing.assert_allclose(
        phases * inverse_phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )
