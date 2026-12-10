
import numpy as np
import pytest

from qiskit.quantum_info import Statevector

from arithmetic_validation import simulate_monomial

from ecc_reference import mod_add, mod_mul

from modular_multiplication import (
    build_modular_doubler_17,
    build_modular_multiplier_17,
    build_optimized_modular_multiplier_17,
)


MODULUS = 17
NUM_BITS = 5
REGISTER_SIZE = 2**NUM_BITS
DATA_QUBITS = 3 * NUM_BITS
TOLERANCE = 1e-10


def encode(a, b, c):

    return (
        a
        | (b << NUM_BITS)
        | (c << (2 * NUM_BITS))
    )


# ============================================================
# MODULAR DOUBLING VALIDATION
# ============================================================

def test_modular_doubling():

    circuit = build_modular_doubler_17()

    inputs = np.arange(
        REGISTER_SIZE,
        dtype=np.int64,
    )

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    expected = np.array([
        (2 * a) % MODULUS
        if a < MODULUS else a
        for a in inputs
    ])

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


def test_doubling_superposition():

    circuit = build_modular_doubler_17()

    rng = np.random.default_rng(42)

    initial = (
        rng.normal(size=REGISTER_SIZE)
        + 1j * rng.normal(size=REGISTER_SIZE)
    )

    initial /= np.linalg.norm(initial)

    expected = np.zeros_like(initial)

    for value, amplitude in enumerate(initial):

        output = (
            (2 * value) % MODULUS
            if value < MODULUS
            else value
        )

        expected[output] = amplitude

    actual = Statevector(initial).evolve(
        circuit
    ).data

    np.testing.assert_allclose(
        actual,
        expected,
        atol=TOLERANCE,
        rtol=0,
    )


# ============================================================
# MULTIPLICATION FIXTURES
# ============================================================

@pytest.fixture(
    scope="module",
    params=["baseline", "optimized_rccx"],
)
def architecture(request):

    if request.param == "baseline":
        return build_modular_multiplier_17()

    return build_optimized_modular_multiplier_17()


@pytest.fixture(scope="module")
def exhaustive_results(architecture):

    inputs = np.arange(
        2**DATA_QUBITS,
        dtype=np.int64,
    )

    outputs, phases = simulate_monomial(
        architecture,
        inputs,
    )

    return inputs, outputs, phases


# ============================================================
# MULTIPLICATION CORRECTNESS
# ============================================================

def test_valid_multiply_accumulate(
    exhaustive_results,
):

    _, outputs, _ = exhaustive_results

    for a in range(MODULUS):
        for b in range(MODULUS):
            for c in range(MODULUS):

                index = encode(a, b, c)

                expected_c = mod_add(
                    c,
                    mod_mul(a, b),
                )

                expected = encode(
                    a,
                    b,
                    expected_c,
                )

                assert outputs[index] == expected, (
                    f"Failed for a={a}, b={b}, c={c}"
                )


def test_clean_workspace_and_reversible_extension(
    exhaustive_results,
):

    inputs, outputs, _ = exhaustive_results

    # Workspace and adder ancillas must be clean.
    assert np.all(
        (outputs >> DATA_QUBITS) == 0
    ), "Workspace cleanup failed"

    # Both input operands must be preserved.
    operand_mask = (1 << (2 * NUM_BITS)) - 1

    np.testing.assert_array_equal(
        outputs & operand_mask,
        inputs & operand_mask,
    )

    # Every data-register state must occur once.
    np.testing.assert_array_equal(
        np.sort(outputs),
        inputs,
    )

    mask = REGISTER_SIZE - 1

    def valid_subspace(states):

        a = states & mask

        b = (
            states >> NUM_BITS
        ) & mask

        c = (
            states >> (2 * NUM_BITS)
        ) & mask

        return (
            (a < MODULUS)
            & (b < MODULUS)
            & (c < MODULUS)
        )

    # Valid and invalid subspaces must remain separate.
    np.testing.assert_array_equal(
        valid_subspace(inputs),
        valid_subspace(outputs),
    )


def test_relative_phase_preservation(
    exhaustive_results,
):

    _, _, phases = exhaustive_results

    np.testing.assert_allclose(
        phases,
        phases[0],
        atol=TOLERANCE,
        rtol=0,
    )


def test_inverse_round_trip(
    architecture,
    exhaustive_results,
):

    inputs, outputs, phases = exhaustive_results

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

def test_multiplier_architecture_equivalence():

    baseline = build_modular_multiplier_17()

    optimized = (
        build_optimized_modular_multiplier_17()
    )

    inputs = np.arange(
        2**DATA_QUBITS,
        dtype=np.int64,
    )

    baseline_outputs, baseline_phases = (
        simulate_monomial(
            baseline,
            inputs,
        )
    )

    optimized_outputs, optimized_phases = (
        simulate_monomial(
            optimized,
            inputs,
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



@pytest.mark.parametrize(
    "policy",
    ["ccx_chain", "rccx_chain"],
)
def test_fault_tolerant_lowering_equivalence(
    architecture,
    exhaustive_results,
    policy,
):
    from benchmark_fault_tolerant import (
        lower_controlled_x,
    )

    inputs, expected_outputs, expected_phases = (
        exhaustive_results
    )

    lowered = lower_controlled_x(
        architecture,
        policy,
    )

    actual_outputs, actual_phases = (
        simulate_monomial(
            lowered,
            inputs,
        )
    )

    # Verify arithmetic and workspace cleanup.
    np.testing.assert_array_equal(
        actual_outputs,
        expected_outputs,
        err_msg=f"Failed policy: {policy}",
    )

    # Verify additional lowering ancillas.
    assert np.all(
        (actual_outputs >> DATA_QUBITS) == 0
    ), f"Ancilla cleanup failed: {policy}"

    # Verify relative phases up to global phase.
    np.testing.assert_allclose(
        actual_phases / actual_phases[0],
        expected_phases / expected_phases[0],
        atol=TOLERANCE,
        rtol=0,
        err_msg=f"Phase mismatch: {policy}",
    )
