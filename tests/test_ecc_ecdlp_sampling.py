"""Validation of ECDLP measurements and finite-shot sampling."""

import numpy as np
import pytest

from qiskit import QuantumCircuit

from ecc_reference import (
    GENERATOR,
    PUBLIC_KEY,
    scalar_mul,
)

from ecc_point_encoding import POINT_BITS

from ecc_ecdlp_circuit import (
    ECDLPRegisterLayout,
    ECDLPStages,
    build_ecdlp_preparation,
)

from ecc_ecdlp_fourier import attach_ecdlp_fourier

from ecc_ecdlp_reference import (
    BINARY_DOMAIN,
    oracle_labels,
    fourier_distribution,
)

from ecc_ecdlp_sampling import (
    build_ecdlp_measurement_stage,
    attach_ecdlp_measurements,
    encode_scalar_key,
    decode_scalar_key,
    gate_fourier_distribution,
    validate_distribution,
    sample_fourier_counts,
    analyze_counts,
    run_sampling_experiments,
)


TOLERANCE = 1e-10


# ============================================================
# MEASUREMENT VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "width, k_bits, ell_bits",
    [
        (74, 5, 5),
        (77, 5, 5),
        (74, 2, 3),
    ],
)
def test_measurement_mapping(
    width,
    k_bits,
    ell_bits,
):

    layout = ECDLPRegisterLayout(
        width,
        k_bits,
        ell_bits,
    )

    circuit = build_ecdlp_measurement_stage(layout)

    assert circuit.num_qubits == layout.total_qubits

    assert circuit.num_clbits == k_bits + ell_bits

    assert dict(circuit.count_ops()) == {
        "measure": k_bits + ell_bits,
    }

    expected_qubits = (
        layout.k_qubits + layout.ell_qubits
    )

    for i, instruction in enumerate(circuit.data):

        assert circuit.find_bit(
            instruction.qubits[0]
        ).index == expected_qubits[i]

        assert circuit.find_bit(
            instruction.clbits[0]
        ).index == i


def test_measurement_attachment():

    layout = ECDLPRegisterLayout(
        POINT_BITS,
        2,
        1,
    )

    stages = ECDLPStages(
        architecture="baseline",
        public_key=PUBLIC_KEY,
        layout=layout,
        preparation=build_ecdlp_preparation(layout),
        oracle=QuantumCircuit(layout.total_qubits),
    )

    unitary = attach_ecdlp_fourier(stages)

    program = attach_ecdlp_measurements(unitary)

    circuit = program.to_circuit()

    assert program.unitary is unitary

    assert circuit.num_clbits == 3

    assert circuit.num_qubits == layout.total_qubits

    assert circuit.count_ops()["measure"] == 3

    assert all(
        instruction.operation.name == "measure"
        for instruction in circuit.data[-3:]
    )

    # The source unitary stages remain measurement-free.
    assert stages.oracle.num_clbits == 0
    assert stages.preparation.num_clbits == 0
    assert unitary.fourier.num_clbits == 0


# ============================================================
# CLASSICAL BIT ORDERING
# ============================================================

def test_exhaustive_key_round_trip():

    for u in range(BINARY_DOMAIN):

        for v in range(BINARY_DOMAIN):

            key = encode_scalar_key(u, v)

            assert len(key) == 10

            assert key == format(
                (v << 5) | u,
                "010b",
            )

            assert decode_scalar_key(key) == (u, v)


def test_unequal_width_key_round_trip():

    for u in range(4):

        for v in range(8):

            key = encode_scalar_key(u, v, 2, 3)

            assert decode_scalar_key(
                key,
                2,
                3,
            ) == (u, v)


@pytest.mark.parametrize(
    "key",
    [
        "",
        "00001",
        "00000000002",
        "abcdefghij",
        "00000 0000",
    ],
)
def test_invalid_measurement_keys(key):

    with pytest.raises(ValueError):

        decode_scalar_key(key)


# ============================================================
# GATE-LEVEL FOURIER DISTRIBUTION
# ============================================================

@pytest.mark.parametrize(
    "secret",
    [0, 1, 7, 18],
)
def test_gate_fourier_reference_agreement(secret):

    public_key = scalar_mul(secret, GENERATOR)

    actual = gate_fourier_distribution(
        public_key,
    )

    expected = fourier_distribution(
        oracle_labels(
            BINARY_DOMAIN,
            public_key=public_key,
        )
    )

    np.testing.assert_allclose(
        actual,
        expected,
        atol=TOLERANCE,
        rtol=0,
    )

    np.testing.assert_allclose(
        actual.sum(),
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )


@pytest.mark.parametrize(
    "distribution",
    [
        np.ones((2, 2)),
        np.zeros((32, 32)),
        np.full((32, 32), np.nan),
        np.full((32, 32), -1.0),
    ],
)
def test_invalid_probability_distribution(distribution):

    with pytest.raises(ValueError):

        validate_distribution(distribution)


# ============================================================
# SAMPLING AND POSTPROCESSING
# ============================================================

def test_seeded_sampling_reproducibility():

    distribution = gate_fourier_distribution()

    first = sample_fourier_counts(
        distribution,
        shots=1000,
        seed=42,
    )

    second = sample_fourier_counts(
        distribution,
        shots=1000,
        seed=42,
    )

    assert first == second

    assert sum(first.values()) == 1000

    assert all(
        count > 0
        for count in first.values()
    )


def test_known_candidate_outcomes():

    counts = {
        encode_scalar_key(3, 24): 700,
        encode_scalar_key(0, 0): 100,
        encode_scalar_key(2, 0): 200,
    }

    result = analyze_counts(counts)

    assert result["shots"] == 1000

    assert result["verified_count"] == 700

    assert result["uninformative_count"] == 100

    assert result["rejected_count"] == 200

    assert result["recovered_scalar"] == 7

    assert result["recovered"] is True


def test_zero_scalar_recovery():

    counts = {
        encode_scalar_key(3, 0): 10,
    }

    result = analyze_counts(
        counts,
        public_key=None,
    )

    assert result["recovered_scalar"] == 0

    assert result["recovered"] is True


def test_uninformative_only():

    result = analyze_counts({
        encode_scalar_key(0, 0): 10,
    })

    assert result["recovered_scalar"] is None

    assert result["recovered"] is False

    assert result["uninformative_probability"] == 1.0


@pytest.mark.parametrize(
    "counts",
    [
        {},
        {"0000000000": 0},
        {"0000000000": -1},
        {"111": 1},
    ],
)
def test_invalid_counts(counts):

    with pytest.raises(ValueError):

        analyze_counts(counts)


def test_empirical_recovery_probability():

    distribution = gate_fourier_distribution()

    counts = sample_fourier_counts(
        distribution,
        shots=10000,
        seed=42,
    )

    result = analyze_counts(counts)

    assert result["recovered_scalar"] == 7

    assert result["recovered"] is True

    # Statistical tolerance, not numerical tolerance.
    assert result["verified_candidate_probability"] == (
        pytest.approx(
            0.7569571754746114,
            abs=0.025,
        )
    )

    assert (
        result["verified_count"]
        + result["rejected_count"]
        + result["uninformative_count"]
    ) == 10000


def test_sampling_experiment():

    report = run_sampling_experiments(
        shot_counts=(100, 1000),
        seeds=(42, 101),
    )

    assert len(report["runs"]) == 4

    assert report["max_reference_probability_error"] < (
        TOLERANCE
    )

    assert report["theoretical"][
        "verified_candidate_probability"
    ] == pytest.approx(
        0.7569571754746114,
        abs=TOLERANCE,
    )

    assert {
        (run["shots"], run["seed"])
        for run in report["runs"]
    } == {
        (100, 42),
        (100, 101),
        (1000, 42),
        (1000, 101),
    }

    assert all(
        run["recovered_scalar"] == 7
        for run in report["runs"]
    )
