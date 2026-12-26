"""Tests for parameterized ECDLP measurement and sampling."""

import numpy as np
import pytest

from qiskit import QuantumCircuit

from ecc_parameterized_reference import (
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPProblem,
    ParameterizedECDLPRegisterLayout,
)

from ecc_parameterized_ecdlp_reference import (
    factorized_fourier_distribution,
)

from ecc_parameterized_ecdlp_recovery import (
    recovery_statistics,
)

from ecc_parameterized_ecdlp_sampling import (
    ParameterizedECDLPMeasuredProgram,
    build_parameterized_ecdlp_measurement_stage,
    attach_parameterized_ecdlp_measurements,
    build_parameterized_ecdlp_measured_program,
    encode_scalar_key,
    decode_scalar_key,
    gate_fourier_distribution,
    sample_fourier_counts,
    analyze_counts,
    independent_shot_success_probability,
    minimum_shots_for_target,
    run_sampling_experiments,
)


def make_problem(case):

    if case == "prime5":
        curve = PrimeFieldCurve(5, 2, 1)
        generator = (0, 1)
        scalar = 2

    elif case == "prime17":
        curve = PrimeFieldCurve(17, 2, 2)
        generator = (5, 1)
        scalar = 7

    elif case == "composite":
        curve = PrimeFieldCurve(7, 1, 0)

        generator = max(
            curve.enumerate_points(),
            key=curve.point_order,
        )

        scalar = 2

    elif case == "zero":
        curve = PrimeFieldCurve(5, 2, 1)
        generator = (0, 1)
        scalar = 0

    elif case == "prime257":
        curve = PrimeFieldCurve(257, 2, 18)
        generator = (0, 77)
        scalar = 2

    else:
        raise ValueError(
            f"Unknown problem case: {case}"
        )

    return ParameterizedECDLPProblem(
        curve=curve,
        generator=generator,
        public_key=curve.scalar_mul(
            scalar,
            generator,
        ),
    )


# ============================================================
# MEASUREMENT REGISTER MAPPING
# ============================================================

@pytest.mark.parametrize(
    "k_bits,ell_bits",
    (
        (1, 2),
        (5, 5),
        (9, 10),
    ),
)
def test_measurement_mapping(
    k_bits,
    ell_bits,
):
    problem = make_problem(
        "prime257"
    )

    encoding = PointEncoding(
        problem.curve
    )

    layout = ParameterizedECDLPRegisterLayout(
        encoding=encoding,
        arithmetic_width=encoding.point_bits + 23,
        k_bits=k_bits,
        ell_bits=ell_bits,
        accumulator_offset=3,
    )

    measurement = (
        build_parameterized_ecdlp_measurement_stage(
            layout
        )
    )

    expected = (
        list(layout.k_qubits)
        + list(layout.ell_qubits)
    )

    assert measurement.num_qubits == (
        layout.total_qubits
    )

    assert measurement.num_clbits == (
        k_bits + ell_bits
    )

    assert len(measurement.data) == (
        k_bits + ell_bits
    )

    for index, instruction in enumerate(
        measurement.data
    ):
        assert (
            instruction.operation.name
            == "measure"
        )

        assert measurement.find_bit(
            instruction.qubits[0]
        ).index == expected[index]

        assert measurement.find_bit(
            instruction.clbits[0]
        ).index == index


@pytest.fixture(scope="module")
def measured_program():
    problem = make_problem(
        "prime5"
    )

    return (
        build_parameterized_ecdlp_measured_program(
            problem,
            k_bits=1,
            ell_bits=2,
        )
    )


def test_measured_program_attachment(
    measured_program,
):
    attached = (
        attach_parameterized_ecdlp_measurements(
            measured_program.unitary
        )
    )

    assert attached.oracle is (
        measured_program.oracle
    )

    circuit = attached.to_circuit()

    unitary = (
        attached.unitary.to_circuit()
    )

    assert circuit.num_qubits == (
        unitary.num_qubits
    )

    assert circuit.num_clbits == 3

    assert circuit.size() == (
        unitary.size() + 3
    )

    assert circuit.metadata[
        "measurement_attached"
    ] is True

    assert circuit.metadata[
        "fourier_processing_attached"
    ] is True

    assert circuit.metadata[
        "measurement_additional_qubits"
    ] == 0

    assert unitary.metadata[
        "measurement_attached"
    ] is False

    for instruction in circuit.data[-3:]:
        assert instruction.operation.name == (
            "measure"
        )


# ============================================================
# MEASUREMENT KEY ENCODING
# ============================================================

@pytest.mark.parametrize(
    "k_bits,ell_bits",
    (
        (1, 1),
        (2, 4),
        (5, 5),
    ),
)
def test_scalar_key_round_trip(
    k_bits,
    ell_bits,
):
    for u in range(1 << k_bits):
        for v in range(1 << ell_bits):

            encoded = encode_scalar_key(
                u,
                v,
                k_bits,
                ell_bits,
            )

            assert len(encoded) == (
                k_bits + ell_bits
            )

            assert decode_scalar_key(
                encoded,
                k_bits,
                ell_bits,
            ) == (u, v)


@pytest.mark.parametrize(
    "key",
    (
        "abc",
        "000",
        "00000",
        "00 1",
    ),
)
def test_invalid_measurement_keys(key):
    with pytest.raises(ValueError):
        decode_scalar_key(
            key,
            2,
            2,
        )


# ============================================================
# ACTUAL QUANTUM FOURIER GATE SIMULATION
# ============================================================

@pytest.mark.parametrize(
    "case,k_bits,ell_bits",
    (
        ("prime5", 2, 3),
        ("prime17", 5, 5),
        ("composite", 3, 3),
        ("zero", 3, 2),
    ),
)
def test_gate_fourier_reference_agreement(
    case,
    k_bits,
    ell_bits,
):
    problem = make_problem(case)

    actual = gate_fourier_distribution(
        problem,
        k_bits,
        ell_bits,
    )

    expected = (
        factorized_fourier_distribution(
            problem,
            1 << k_bits,
            1 << ell_bits,
        )
    )

    np.testing.assert_allclose(
        actual,
        expected,
        atol=1e-10,
        rtol=0,
    )


def test_scalar_statevector_budget():
    problem = make_problem(
        "prime257"
    )

    with pytest.raises(
        ValueError,
        match="simulation budget exceeded",
    ):
        gate_fourier_distribution(
            problem,
            9,
            9,
        )


# ============================================================
# SEEDED FINITE-SHOT SAMPLING
# ============================================================

def test_seeded_sampling_reproducibility():
    problem = make_problem(
        "prime17"
    )

    distribution = (
        factorized_fourier_distribution(
            problem,
            32,
            32,
        )
    )

    first = sample_fourier_counts(
        problem,
        distribution,
        1000,
        42,
    )

    second = sample_fourier_counts(
        problem,
        distribution,
        1000,
        42,
    )

    assert first == second

    assert sum(first.values()) == 1000


def test_empirical_recovery_probability():
    problem = make_problem(
        "prime17"
    )

    distribution = (
        factorized_fourier_distribution(
            problem,
            32,
            32,
        )
    )

    theoretical = recovery_statistics(
        problem,
        distribution,
    )

    counts = sample_fourier_counts(
        problem,
        distribution,
        10000,
        42,
    )

    actual = analyze_counts(
        problem,
        counts,
        5,
        5,
    )

    assert actual["shots"] == 10000

    assert actual["recovered"] is True

    assert actual["recovered_scalar"] == 7

    assert actual[
        "verified_candidate_probability"
    ] == pytest.approx(
        theoretical[
            "verified_candidate_probability"
        ],
        abs=0.03,
    )

    assert (
        actual["verified_count"]
        + actual["rejected_count"]
        + actual["uninformative_count"]
        + actual["inconsistent_count"]
        + actual["noninvertible_count"]
    ) == 10000


# ============================================================
# COMPOSITE SUBGROUP RECOVERY
# ============================================================

def test_composite_policy_sampling_outcomes():
    problem = make_problem(
        "composite"
    )

    counts = {
        encode_scalar_key(2, 4, 3, 3): 3,
        encode_scalar_key(0, 0, 3, 3): 2,
        encode_scalar_key(0, 1, 3, 3): 1,
        encode_scalar_key(1, 1, 3, 3): 4,
    }

    generalized = analyze_counts(
        problem,
        counts,
        3,
        3,
        policy="solve_congruence",
    )

    assert generalized["shots"] == 10

    assert generalized["verified_count"] == 3

    assert generalized["rejected_count"] == 4

    assert generalized["uninformative_count"] == 2

    assert generalized["inconsistent_count"] == 1

    assert generalized["recovered_scalar"] == 2

    assert generalized[
        "total_candidate_verifications"
    ] == 10

    restricted = analyze_counts(
        problem,
        counts,
        3,
        3,
        policy="unit_only",
    )

    assert restricted["noninvertible_count"] == 3

    assert restricted["recovered"] is False

    assert restricted[
        "total_candidate_verifications"
    ] == 4


def test_zero_scalar_and_uninformative_samples():
    problem = make_problem(
        "zero"
    )

    valid = {
        encode_scalar_key(1, 0, 3, 3): 10,
    }

    outcome = analyze_counts(
        problem,
        valid,
        3,
        3,
    )

    assert outcome["recovered"] is True

    assert outcome["recovered_scalar"] == 0

    uninformative = {
        encode_scalar_key(0, 0, 3, 3): 10,
    }

    outcome = analyze_counts(
        problem,
        uninformative,
        3,
        3,
    )

    assert outcome["recovered"] is False

    assert outcome["recovered_scalar"] is None

    assert outcome["uninformative_count"] == 10

    assert outcome[
        "total_candidate_verifications"
    ] == 0


@pytest.mark.parametrize(
    "counts",
    (
        {},
        {"0000": 0},
        {"0000": -1},
        {"0000": True},
        {"bad": 1},
    ),
)
def test_invalid_measurement_counts(counts):
    problem = make_problem(
        "prime5"
    )

    with pytest.raises(
        (TypeError, ValueError)
    ):
        analyze_counts(
            problem,
            counts,
            2,
            2,
        )


# ============================================================
# MULTI-SHOT RECOVERY THEORY
# ============================================================

def test_independent_shot_probabilities():
    assert independent_shot_success_probability(
        0.75,
        1,
    ) == pytest.approx(0.75)

    assert independent_shot_success_probability(
        0.75,
        2,
    ) == pytest.approx(0.9375)

    assert independent_shot_success_probability(
        0.75,
        3,
    ) == pytest.approx(0.984375)

    assert minimum_shots_for_target(
        0.75,
        0.95,
    ) == 3

    assert minimum_shots_for_target(
        0.75,
        0.99,
    ) == 4

    assert minimum_shots_for_target(
        0.0,
        0.99,
    ) is None

    assert minimum_shots_for_target(
        1.0,
        0.99,
    ) == 1


# ============================================================
# REPRODUCIBLE SAMPLING EXPERIMENT
# ============================================================

def test_sampling_experiment():
    problem = make_problem(
        "prime17"
    )

    result = run_sampling_experiments(
        problem,
        5,
        5,
        shot_counts=(1, 1000),
        seeds=(42, 101),
        verify_gate_distribution=True,
    )

    assert len(result["runs"]) == 4

    assert result[
        "gate_reference_max_error"
    ] <= 1e-10

    for run in result["runs"]:
        expected = (
            independent_shot_success_probability(
                run[
                    "theoretical_single_sample_probability"
                ],
                run["shots"],
            )
        )

        assert run[
            "theoretical_multi_shot_probability"
        ] == pytest.approx(expected)

        if run["shots"] == 1000:
            assert run["recovered"] is True

            assert run["recovered_scalar"] == 7


def test_invalid_measurement_attachment(
    measured_program,
):
    incorrect = QuantumCircuit(
        measured_program.layout.total_qubits,
        3,
    )

    with pytest.raises(
        ValueError,
        match="instruction count mismatch",
    ):
        ParameterizedECDLPMeasuredProgram(
            measured_program.unitary,
            incorrect,
        )

    with pytest.raises(TypeError):
        attach_parameterized_ecdlp_measurements(
            None
        )