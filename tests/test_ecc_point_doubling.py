
import numpy as np
import pytest

from arithmetic_validation import simulate_monomial

from ecc_reference import point_double

from ecc_point_doubling import (
    build_ec_point_doubler_17,
    build_optimized_ec_point_doubler_17,
)


MODULUS = 17
NUM_BITS = 5

INPUT_QUBITS = 10
DATA_QUBITS = 20

TOLERANCE = 1e-10


BUILDERS = {
    "baseline":
        build_ec_point_doubler_17,

    "optimized_rccx":
        build_optimized_ec_point_doubler_17,
}


# ============================================================
# INDEPENDENT POINT ENUMERATION
# ============================================================

FIELD_COORDINATES = [
    (x, y)
    for x in range(MODULUS)
    for y in range(MODULUS)
]

POINTS = [
    (x, y)
    for x, y in FIELD_COORDINATES
    if (
        y * y - (x**3 + 2*x + 2)
    ) % MODULUS == 0
]


def encode(point, output=(0, 0)):

    x, y = point
    out_x, out_y = output

    return (
        x
        | (y << 5)
        | (out_x << 10)
        | (out_y << 15)
    )


def formula_reference(point):
    """Affine doubling formula with zero-inverse extension.

    Off-curve inputs are not interpreted as valid EC
    group elements.
    """

    x, y = point

    numerator = (
        3*x*x + 2
    ) % MODULUS

    denominator = (
        2*y
    ) % MODULUS

    inverse_denominator = (
        pow(denominator, -1, MODULUS)
        if denominator != 0
        else 0
    )

    slope = (
        numerator * inverse_denominator
    ) % MODULUS

    x3 = (
        slope**2 - 2*x
    ) % MODULUS

    y3 = (
        slope * (x - x3) - y
    ) % MODULUS

    return x3, y3


# ============================================================
# TEST INPUTS
# ============================================================

CLEAN_INPUTS = np.array(
    [
        encode(point)
        for point in FIELD_COORDINATES
    ],
    dtype=np.int64,
)

DIRTY_OUTPUT = (31, 23)

DIRTY_INPUTS = np.array(
    [
        encode(point, DIRTY_OUTPUT)
        for point in FIELD_COORDINATES
    ],
    dtype=np.int64,
)

ALL_INPUTS = np.concatenate([
    CLEAN_INPUTS,
    DIRTY_INPUTS,
])


# ============================================================
# ARCHITECTURE FIXTURES
# ============================================================

@pytest.fixture(
    scope="module",
    params=list(BUILDERS),
)
def architecture(request):

    return BUILDERS[request.param]()


@pytest.fixture(scope="module")
def circuit_results(architecture):

    outputs, phases = simulate_monomial(
        architecture,
        ALL_INPUTS,
    )

    return ALL_INPUTS, outputs, phases


# ============================================================
# MATHEMATICAL CORRECTNESS
# ============================================================

def test_valid_point_doubling(circuit_results):

    _, outputs, _ = circuit_results

    assert len(POINTS) == 18

    checked = 0

    for point in POINTS:

        x, y = point

        # The curve has no finite point with y = 0.
        assert y != 0

        index = x * MODULUS + y

        expected_point = point_double(point)

        assert expected_point is not None
        assert expected_point in POINTS

        expected = encode(
            point,
            expected_point,
        )

        assert outputs[index] == expected, (
            f"Point doubling failed: {point}"
        )

        checked += 1

    assert checked == 18

    # Explicit known reference: 2G = (6, 3).
    generator = (5, 1)

    index = (
        generator[0] * MODULUS
        + generator[1]
    )

    assert outputs[index] == encode(
        generator,
        (6, 3),
    )


def test_formula_extension(circuit_results):

    _, outputs, _ = circuit_results

    zero_denominator_cases = 0

    for index, point in enumerate(
        FIELD_COORDINATES
    ):

        expected = encode(
            point,
            formula_reference(point),
        )

        assert outputs[index] == expected

        x, y = point

        if y == 0:

            # Zero inversion is a circuit convention,
            # not a mathematical inverse.
            assert formula_reference(point) == (
                (-2*x) % MODULUS,
                0,
            )

            zero_denominator_cases += 1

    assert zero_denominator_cases == 17


def test_nonzero_output_registers(circuit_results):

    _, outputs, _ = circuit_results

    offset = len(FIELD_COORDINATES)

    for index, point in enumerate(
        FIELD_COORDINATES
    ):

        x3, y3 = formula_reference(point)

        expected = encode(
            point,
            (
                DIRTY_OUTPUT[0] ^ x3,
                DIRTY_OUTPUT[1] ^ y3,
            ),
        )

        assert outputs[offset + index] == expected


# ============================================================
# REVERSIBILITY AND QUANTUM CORRECTNESS
# ============================================================

def test_workspace_and_input_preservation(
    circuit_results,
):

    inputs, outputs, _ = circuit_results

    input_mask = (1 << INPUT_QUBITS) - 1

    np.testing.assert_array_equal(
        outputs & input_mask,
        inputs & input_mask,
    )

    # All temporary registers must return to zero.
    assert np.all(
        (outputs >> DATA_QUBITS) == 0
    )

    # Tested inputs must map to distinct outputs.
    assert len(np.unique(outputs)) == len(inputs)


def test_relative_phase_preservation(circuit_results):

    _, _, phases = circuit_results

    np.testing.assert_allclose(
        phases,
        phases[0],
        atol=TOLERANCE,
        rtol=0,
    )


def test_inverse_round_trip(
    architecture,
    circuit_results,
):

    inputs, outputs, phases = circuit_results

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


# ============================================================
# ARCHITECTURE EQUIVALENCE
# ============================================================

def test_architecture_equivalence():

    baseline_outputs, baseline_phases = (
        simulate_monomial(
            build_ec_point_doubler_17(),
            ALL_INPUTS,
        )
    )

    optimized_outputs, optimized_phases = (
        simulate_monomial(
            build_optimized_ec_point_doubler_17(),
            ALL_INPUTS,
        )
    )

    np.testing.assert_array_equal(
        baseline_outputs,
        optimized_outputs,
    )

    np.testing.assert_allclose(
        baseline_phases / baseline_phases[0],
        optimized_phases / optimized_phases[0],
        atol=TOLERANCE,
        rtol=0,
    )


# ============================================================
# FAULT-TOLERANT LOWERING VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "policy",
    ["ccx_chain", "rccx_chain"],
)
def test_fault_tolerant_lowering_equivalence(
    architecture,
    circuit_results,
    policy,
):

    from benchmark_fault_tolerant import (
        lower_controlled_x,
    )

    inputs, expected_outputs, expected_phases = (
        circuit_results
    )

    lowered = lower_controlled_x(
        architecture,
        policy,
    )

    # Protect the existing signed int64 simulator.
    assert lowered.num_qubits <= 63

    actual_outputs, actual_phases = (
        simulate_monomial(
            lowered,
            inputs,
        )
    )

    np.testing.assert_array_equal(
        actual_outputs,
        expected_outputs,
        err_msg=f"Failed policy: {policy}",
    )

    assert np.all(
        (actual_outputs >> DATA_QUBITS) == 0
    )

    np.testing.assert_allclose(
        actual_phases / actual_phases[0],
        expected_phases / expected_phases[0],
        atol=TOLERANCE,
        rtol=0,
        err_msg=f"Phase mismatch: {policy}",
    )
