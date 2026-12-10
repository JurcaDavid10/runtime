
import numpy as np
import pytest

from qiskit.quantum_info import Statevector

from arithmetic_validation import simulate_monomial

from ecc_reference import mod_add, mod_inv

from modular_inversion import (
    build_inverse_lookup_17,
    build_arithmetic_inverter_17,
    build_optimized_arithmetic_inverter_17,
    build_dedicated_inverter_17,
    build_optimized_dedicated_inverter_17,
)


MODULUS = 17
NUM_BITS = 5
REGISTER_SIZE = 2**NUM_BITS
DATA_QUBITS = 2 * NUM_BITS
TOLERANCE = 1e-10


BUILDERS = {
    "arithmetic_baseline":
        build_arithmetic_inverter_17,

    "arithmetic_rccx":
        build_optimized_arithmetic_inverter_17,

    "dedicated_baseline":
        build_dedicated_inverter_17,

    "dedicated_rccx":
        build_optimized_dedicated_inverter_17,
}


def encode(a, c):
    return a | (c << NUM_BITS)


def inverse_reference(a):
    """Total reversible extension of modular inversion."""

    if 1 <= a < MODULUS:
        return mod_inv(a)

    return 0


# ============================================================
# INVERSE LOOKUP VALIDATION
# ============================================================

def test_inverse_lookup():

    circuit = build_inverse_lookup_17()

    inputs = np.arange(
        REGISTER_SIZE**2,
        dtype=np.int64,
    )

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    expected = []

    for index in inputs:

        a = int(index) & (REGISTER_SIZE - 1)
        w = int(index) >> NUM_BITS

        expected.append(
            encode(
                a,
                w ^ inverse_reference(a),
            )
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


def test_inverse_lookup_superposition():

    circuit = build_inverse_lookup_17()

    size = 2**circuit.num_qubits

    rng = np.random.default_rng(42)

    initial = (
        rng.normal(size=size)
        + 1j * rng.normal(size=size)
    )

    initial /= np.linalg.norm(initial)

    expected = np.zeros_like(initial)

    for index, amplitude in enumerate(initial):

        a = index & (REGISTER_SIZE - 1)
        w = index >> NUM_BITS

        output = encode(
            a,
            w ^ inverse_reference(a),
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
# ARCHITECTURE FIXTURES
# ============================================================

@pytest.fixture(
    scope="module",
    params=list(BUILDERS),
)
def architecture(request):

    return BUILDERS[request.param]()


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
# MODULAR INVERSION CORRECTNESS
# ============================================================

def test_valid_inversion(exhaustive_results):

    _, outputs, _ = exhaustive_results

    for a in range(1, MODULUS):
        for c in range(MODULUS):

            index = encode(a, c)

            expected = encode(
                a,
                mod_add(
                    c,
                    mod_inv(a),
                ),
            )

            assert outputs[index] == expected, (
                f"Failed for a={a}, c={c}"
            )


def test_zero_input_convention(exhaustive_results):

    _, outputs, _ = exhaustive_results

    # Zero has no modular inverse.
    # Our circuit must leave C unchanged for A=0.

    for c in range(MODULUS):

        index = encode(0, c)

        assert outputs[index] == index


def test_workspace_and_reversible_extension(
    exhaustive_results,
):

    inputs, outputs, _ = exhaustive_results

    # All intermediate powers, workspace and
    # ancillas must return to zero.
    assert np.all(
        (outputs >> DATA_QUBITS) == 0
    ), "Workspace cleanup failed"

    mask = REGISTER_SIZE - 1

    # Input operand A must remain unchanged.
    np.testing.assert_array_equal(
        outputs & mask,
        inputs & mask,
    )

    # Complete data-register permutation.
    np.testing.assert_array_equal(
        np.sort(outputs),
        inputs,
    )

    def valid_subspace(states):

        a = states & mask

        c = (
            states >> NUM_BITS
        ) & mask

        return (
            (a < MODULUS)
            & (c < MODULUS)
        )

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

def test_architecture_equivalence():

    inputs = np.arange(
        REGISTER_SIZE**2,
        dtype=np.int64,
    )

    field_inputs = np.array([
        encode(a, c)
        for a in range(MODULUS)
        for c in range(MODULUS)
    ])

    results = {}

    for name, builder in BUILDERS.items():

        results[name] = simulate_monomial(
            builder(),
            inputs,
        )

    # Same-algorithm baseline and RCCX variants
    # must agree on all data-register encodings.

    for baseline, optimized in [
        ("arithmetic_baseline", "arithmetic_rccx"),
        ("dedicated_baseline", "dedicated_rccx"),
    ]:

        baseline_outputs, baseline_phases = (
            results[baseline]
        )

        optimized_outputs, optimized_phases = (
            results[optimized]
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

    # Different algorithms must agree on valid
    # field inputs and on the zero convention.

    reference_outputs, reference_phases = (
        results["arithmetic_baseline"]
    )

    for name, (outputs, phases) in results.items():

        np.testing.assert_array_equal(
            outputs[field_inputs],
            reference_outputs[field_inputs],
            err_msg=f"Arithmetic mismatch: {name}",
        )

        np.testing.assert_allclose(
            phases[field_inputs]
            / phases[field_inputs[0]],

            reference_phases[field_inputs]
            / reference_phases[field_inputs[0]],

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

    np.testing.assert_array_equal(
        actual_outputs,
        expected_outputs,
        err_msg=f"Failed policy: {policy}",
    )

    assert np.all(
        (actual_outputs >> DATA_QUBITS) == 0
    ), f"Ancilla cleanup failed: {policy}"

    np.testing.assert_allclose(
        actual_phases / actual_phases[0],
        expected_phases / expected_phases[0],
        atol=TOLERANCE,
        rtol=0,
        err_msg=f"Phase mismatch: {policy}",
    )
