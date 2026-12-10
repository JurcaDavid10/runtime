
import numpy as np
import pytest

from arithmetic_validation import simulate_monomial

from ecc_reference import point_add

from ecc_point_addition import (
    build_ec_point_adder_17,
    build_optimized_ec_point_adder_17,
)


MODULUS = 17
NUM_BITS = 5

INPUT_QUBITS = 20
DATA_QUBITS = 30

TOLERANCE = 1e-10


BUILDERS = {
    "baseline":
        build_ec_point_adder_17,

    "optimized_rccx":
        build_optimized_ec_point_adder_17,
}


# ============================================================
# INDEPENDENT FINITE-POINT ENUMERATION
# ============================================================

POINTS = [
    (x, y)
    for x in range(MODULUS)
    for y in range(MODULUS)
    if (
        y * y - (x**3 + 2 * x + 2)
    ) % MODULUS == 0
]

POINT_PAIRS = [
    (p, q)
    for p in POINTS
    for q in POINTS
]


def encode(p, q, output=(0, 0)):

    x1, y1 = p
    x2, y2 = q
    out_x, out_y = output

    return (
        x1
        | (y1 << 5)
        | (x2 << 10)
        | (y2 << 15)
        | (out_x << 20)
        | (out_y << 25)
    )


def formula_reference(p, q):
    """Affine formula with the defined zero-inverse extension.

    For equal-x inputs this is NOT the EC group law.
    """

    x1, y1 = p
    x2, y2 = q

    dx = (x2 - x1) % MODULUS
    dy = (y2 - y1) % MODULUS

    inverse_dx = (
        pow(dx, -1, MODULUS)
        if dx != 0
        else 0
    )

    slope = (
        dy * inverse_dx
    ) % MODULUS

    x3 = (
        slope**2 - x1 - x2
    ) % MODULUS

    y3 = (
        slope * (x1 - x3) - y1
    ) % MODULUS

    return x3, y3


# ============================================================
# TEST INPUTS
# ============================================================

CLEAN_INPUTS = np.array(
    [
        encode(p, q)
        for p, q in POINT_PAIRS
    ],
    dtype=np.int64,
)

# Nonzero output registers verify genuine XOR behavior.
DIRTY_OUTPUT = (31, 23)

DIRTY_INPUTS = np.array(
    [
        encode(p, q, DIRTY_OUTPUT)
        for p, q in POINT_PAIRS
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

def test_distinct_x_point_addition(circuit_results):

    _, outputs, _ = circuit_results

    assert len(POINTS) == 18

    checked = 0

    for index, (p, q) in enumerate(POINT_PAIRS):

        if p[0] == q[0]:
            continue

        expected_point = point_add(p, q)

        assert expected_point is not None
        assert expected_point in POINTS

        expected = encode(
            p,
            q,
            expected_point,
        )

        assert outputs[index] == expected, (
            f"Point addition failed: {p} + {q}"
        )

        checked += 1

    assert checked == 288


def test_equal_x_formula_extension(circuit_results):

    _, outputs, _ = circuit_results

    checked = 0

    for index, (p, q) in enumerate(POINT_PAIRS):

        if p[0] != q[0]:
            continue

        # This verifies the reversible formula extension,
        # not point doubling or addition to infinity.

        expected = encode(
            p,
            q,
            formula_reference(p, q),
        )

        assert outputs[index] == expected

        checked += 1

    assert checked == 36


def test_nonzero_output_registers(circuit_results):

    _, outputs, _ = circuit_results

    offset = len(POINT_PAIRS)

    for index, (p, q) in enumerate(POINT_PAIRS):

        x3, y3 = formula_reference(p, q)

        expected = encode(
            p,
            q,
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

    # Preserve both input points.
    np.testing.assert_array_equal(
        outputs & input_mask,
        inputs & input_mask,
    )

    # Every intermediate and scratch register is clean.
    assert np.all(
        (outputs >> DATA_QUBITS) == 0
    )

    # The tested inputs must map to distinct outputs.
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
            build_ec_point_adder_17(),
            ALL_INPUTS,
        )
    )

    optimized_outputs, optimized_phases = (
        simulate_monomial(
            build_optimized_ec_point_adder_17(),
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

    actual_outputs, actual_phases = simulate_monomial(
        lowered,
        inputs,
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
