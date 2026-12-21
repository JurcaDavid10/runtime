"""Exhaustive validation of complete reversible ECC point addition."""

import numpy as np
import pytest

from arithmetic_validation import simulate_monomial

from ecc_reference import (
    CURVE_ORDER,
    enumerate_curve_points,
    point_add,
)

from ecc_point_encoding import (
    POINT_BITS,
    encode_point,
)

from ecc_complete_addition import (
    Q_OFFSET,
    OUTPUT_OFFSET,
    DATA_QUBITS,
    build_complete_ec_point_adder_17,
    build_optimized_complete_ec_point_adder_17,
)


TOLERANCE = 1e-10

PAIR_COUNT = CURVE_ORDER**2
POINT_MASK = (1 << POINT_BITS) - 1
DIRTY_OUTPUT = POINT_MASK

POINTS = enumerate_curve_points()

POINT_PAIRS = [
    (p, q)
    for p in POINTS
    for q in POINTS
]

BUILDERS = {
    "baseline": (
        build_complete_ec_point_adder_17,
        74,
    ),
    "optimized_rccx": (
        build_optimized_complete_ec_point_adder_17,
        77,
    ),
}


def encode_input(p, q, output):
    return (
        encode_point(p)
        | (encode_point(q) << Q_OFFSET)
        | (output << OUTPUT_OFFSET)
    )


@pytest.fixture(
    scope="module",
    params=list(BUILDERS),
)
def circuit_config(request):
    builder, expected_width = BUILDERS[request.param]

    return builder(), expected_width


@pytest.fixture(scope="module")
def circuit_results(circuit_config):
    circuit, _ = circuit_config

    inputs = []
    expected = []

    for initial_output in (0, DIRTY_OUTPUT):
        for p, q in POINT_PAIRS:
            state = encode_input(p, q, initial_output)

            encoded_sum = encode_point(
                point_add(p, q)
            )

            inputs.append(state)
            expected.append(
                state ^ (encoded_sum << OUTPUT_OFFSET)
            )

    inputs = np.asarray(inputs, dtype=object)
    expected = np.asarray(expected, dtype=object)

    outputs, phases = simulate_monomial(circuit, inputs)

    return inputs, expected, outputs, phases


def test_circuit_structure(circuit_config):
    circuit, expected_width = circuit_config

    assert circuit.num_qubits == expected_width
    assert circuit.num_clbits == 0

    operations = circuit.count_ops()

    assert operations.get("measure", 0) == 0
    assert operations.get("reset", 0) == 0


def test_all_ordered_point_pairs(circuit_results):
    _, expected, outputs, _ = circuit_results

    assert len(POINT_PAIRS) == 361

    np.testing.assert_array_equal(
        outputs[:PAIR_COUNT],
        expected[:PAIR_COUNT],
    )


def test_nonzero_output_xor_semantics(circuit_results):
    _, expected, outputs, _ = circuit_results

    assert len(outputs) == 722

    np.testing.assert_array_equal(
        outputs[PAIR_COUNT:],
        expected[PAIR_COUNT:],
    )


def test_input_and_workspace_preservation(circuit_results):
    inputs, _, outputs, _ = circuit_results

    input_mask = (1 << OUTPUT_OFFSET) - 1

    np.testing.assert_array_equal(
        outputs & input_mask,
        inputs & input_mask,
    )

    np.testing.assert_array_equal(
        outputs >> DATA_QUBITS,
        np.zeros(len(outputs), dtype=object),
    )


def test_relative_phase_preservation(circuit_results):
    _, _, _, phases = circuit_results

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )


def test_inverse_round_trip(
    circuit_config,
    circuit_results,
):
    circuit, _ = circuit_config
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
