"""Exact Fourier and circuit integration validation."""

import numpy as np
import pytest

from qiskit import QuantumCircuit

from qiskit.quantum_info import (
    Operator,
    Statevector,
)

import ecc_ecdlp_circuit as ecdlp

from ecc_ecdlp_fourier import (
    build_inverse_qft,
    build_scalar_fourier_stage,
    build_ecdlp_fourier_stage,
    attach_ecdlp_fourier,
    build_ecdlp_fourier_program_17,
)

from ecc_ecdlp_reference import (
    BINARY_DOMAIN,
    oracle_labels,
    fourier_distribution,
)

from ecc_reference import (
    GENERATOR,
    PUBLIC_KEY,
    double_scalar_mul,
)

from ecc_point_encoding import (
    POINT_BITS,
    INFINITY_CODE,
    encode_point,
)


TOLERANCE = 1e-10


# ============================================================
# EXACT FOURIER MATRIX VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "num_qubits",
    [1, 2, 3, 4, 5],
)
def test_exact_inverse_qft_matrix(num_qubits):

    circuit = build_inverse_qft(num_qubits)

    dimension = 1 << num_qubits

    expected = np.fft.fft(
        np.eye(dimension, dtype=complex),
        axis=0,
        norm="ortho",
    )

    actual = Operator(circuit).data

    np.testing.assert_allclose(
        actual,
        expected,
        atol=TOLERANCE,
        rtol=0,
    )


@pytest.mark.parametrize(
    "num_qubits",
    [1, 2, 3, 4, 5],
)
def test_inverse_qft_gate_counts(num_qubits):

    circuit = build_inverse_qft(num_qubits)

    counts = circuit.count_ops()

    assert counts.get("h", 0) == num_qubits

    assert counts.get("cp", 0) == (
        num_qubits * (num_qubits - 1) // 2
    )

    assert counts.get("swap", 0) == num_qubits // 2

    assert circuit.num_qubits == num_qubits

    assert circuit.num_clbits == 0


@pytest.mark.parametrize("num_qubits", [0, -1])
def test_invalid_qft_width(num_qubits):

    with pytest.raises(ValueError):

        build_inverse_qft(num_qubits)


@pytest.mark.parametrize("num_qubits", [True, 2.5])
def test_noninteger_qft_width(num_qubits):

    with pytest.raises(TypeError):

        build_inverse_qft(num_qubits)


# ============================================================
# TWO-REGISTER FOURIER VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "k_bits, ell_bits",
    [
        (1, 1),
        (2, 3),
        (3, 2),
        (5, 5),
    ],
)
def test_independent_scalar_transforms(
    k_bits,
    ell_bits,
):

    circuit = build_scalar_fourier_stage(
        k_bits,
        ell_bits,
    )

    k_size = 1 << k_bits
    ell_size = 1 << ell_bits

    rng = np.random.default_rng(42)

    amplitudes = (
        rng.normal(size=(k_size, ell_size))
        + 1j * rng.normal(size=(k_size, ell_size))
    )

    amplitudes /= np.linalg.norm(amplitudes)

    # Qiskit: k occupies the least-significant bits.
    initial = Statevector(
        amplitudes.T.reshape(-1)
    )

    transformed = initial.evolve(circuit)

    actual = transformed.data.reshape(
        ell_size,
        k_size,
    ).T

    expected = np.fft.fft2(
        amplitudes,
        norm="ortho",
    )

    np.testing.assert_allclose(
        actual,
        expected,
        atol=TOLERANCE,
        rtol=0,
    )


# ============================================================
# FULL-WIDTH REGISTER MAPPING
# ============================================================

@pytest.mark.parametrize(
    "arithmetic_width, k_bits, ell_bits",
    [
        (74, 5, 5),
        (77, 5, 5),
        (74, 2, 3),
        (77, 3, 2),
    ],
)
def test_fourier_register_mapping(
    arithmetic_width,
    k_bits,
    ell_bits,
):

    layout = ecdlp.ECDLPRegisterLayout(
        arithmetic_width,
        k_bits,
        ell_bits,
    )

    circuit = build_ecdlp_fourier_stage(layout)

    local = build_scalar_fourier_stage(
        k_bits,
        ell_bits,
    )

    scalar_qubits = (
        layout.k_qubits + layout.ell_qubits
    )

    assert circuit.num_qubits == layout.total_qubits

    assert circuit.num_clbits == 0

    assert circuit.count_ops() == local.count_ops()

    assert len(circuit.data) == len(local.data)

    for actual, expected in zip(
        circuit.data,
        local.data,
    ):

        assert actual.operation.name == (
            expected.operation.name
        )

        assert actual.operation.params == (
            expected.operation.params
        )

        actual_positions = [
            circuit.find_bit(qubit).index
            for qubit in actual.qubits
        ]

        expected_positions = [
            scalar_qubits[
                local.find_bit(qubit).index
            ]
            for qubit in expected.qubits
        ]

        assert actual_positions == expected_positions

        assert all(
            q in scalar_qubits
            for q in actual_positions
        )


def test_full_width_fourier_resource_counts():

    layout = ecdlp.ECDLPRegisterLayout(74)

    circuit = build_ecdlp_fourier_stage(layout)

    assert dict(circuit.count_ops()) == {
        "h": 10,
        "cp": 20,
        "swap": 4,
    }

    assert circuit.size() == 34

    assert circuit.num_qubits == 84


# ============================================================
# FOURIER REFERENCE DISTRIBUTION
# ============================================================

def test_binary_reference_distribution():
    """Simulate both QFTs on conditional ten-qubit scalar states."""

    labels = oracle_labels(BINARY_DOMAIN)

    circuit = build_scalar_fourier_stage(
        5,
        5,
    )

    actual_distribution = np.zeros(
        labels.shape,
        dtype=float,
    )

    for label in np.unique(labels):

        mask = labels == label

        count = np.count_nonzero(mask)

        amplitudes = (
            mask.astype(complex)
            / np.sqrt(count)
        )

        initial = Statevector(
            amplitudes.T.reshape(-1)
        )

        transformed = initial.evolve(circuit)

        actual = transformed.data.reshape(
            BINARY_DOMAIN,
            BINARY_DOMAIN,
        ).T

        expected = np.fft.fft2(
            amplitudes,
            norm="ortho",
        )

        # Validate amplitudes as well as probabilities.
        np.testing.assert_allclose(
            actual,
            expected,
            atol=TOLERANCE,
            rtol=0,
        )

        probability = count / labels.size

        actual_distribution += (
            probability * np.abs(actual) ** 2
        )

    np.testing.assert_allclose(
        actual_distribution,
        fourier_distribution(labels),
        atol=TOLERANCE,
        rtol=0,
    )

    np.testing.assert_allclose(
        actual_distribution.sum(),
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )


# ============================================================
# COMPACT COMPLETE CIRCUIT VALIDATION
# ============================================================

def compact_test_oracle(
    base_g,
    base_q,
    k_bits,
    ell_bits,
):
    """Testing substitute for the large arithmetic oracle."""

    layout = ecdlp.ECDLPRegisterLayout(
        POINT_BITS,
        k_bits,
        ell_bits,
    )

    circuit = QuantumCircuit(layout.total_qubits)

    controls = list(
        layout.k_qubits + layout.ell_qubits
    )

    for k in range(1 << k_bits):

        for ell in range(1 << ell_bits):

            selector = k | (ell << k_bits)

            target = encode_point(
                double_scalar_mul(
                    k,
                    ell,
                    base_g=base_g,
                    base_q=base_q,
                )
            )

            xor_mask = INFINITY_CODE ^ target

            if xor_mask == 0:
                continue

            zeros = [
                q
                for bit, q in enumerate(controls)
                if not ((selector >> bit) & 1)
            ]

            if zeros:
                circuit.x(zeros)

            for bit in range(POINT_BITS):

                if (xor_mask >> bit) & 1:

                    circuit.mcx(
                        controls,
                        bit,
                    )

            if zeros:
                circuit.x(zeros)

    return circuit


def test_attach_preserves_existing_oracle(monkeypatch):

    monkeypatch.setattr(
        ecdlp,
        "build_ec_double_scalar_multiplier_17",
        compact_test_oracle,
    )

    stages = ecdlp.build_ecdlp_stages_17(
        k_bits=2,
        ell_bits=1,
    )

    program = attach_ecdlp_fourier(stages)

    assert program.pre_fourier is stages

    assert program.pre_fourier.oracle is stages.oracle

    assert program.layout is stages.layout

    assert program.architecture == stages.architecture

    assert program.fourier.num_qubits == (
        stages.layout.total_qubits
    )


def test_complete_compact_ecdlp_circuit(monkeypatch):

    monkeypatch.setattr(
        ecdlp,
        "build_ec_double_scalar_multiplier_17",
        compact_test_oracle,
    )

    program = build_ecdlp_fourier_program_17(
        k_bits=2,
        ell_bits=1,
    )

    layout = program.layout
    stages = program.pre_fourier

    preparation_size = stages.preparation.size()
    oracle_size = stages.oracle.size()
    fourier_size = program.fourier.size()

    circuit = program.to_circuit()

    assert circuit.num_qubits == layout.total_qubits

    assert circuit.num_clbits == 0

    assert circuit.size() == (
        preparation_size
        + oracle_size
        + fourier_size
    )

    actual = Statevector.from_instruction(circuit)

    labels = np.zeros(
        (4, 2),
        dtype=int,
    )

    for k in range(4):

        for ell in range(2):

            labels[k, ell] = encode_point(
                double_scalar_mul(
                    k,
                    ell,
                    base_g=GENERATOR,
                    base_q=PUBLIC_KEY,
                )
            )

    expected = np.zeros(
        1 << layout.total_qubits,
        dtype=complex,
    )

    for label in np.unique(labels):

        amplitudes = (
            (labels == label).astype(complex)
            / np.sqrt(labels.size)
        )

        transformed = np.fft.fft2(
            amplitudes,
            norm="ortho",
        )

        for u in range(4):

            for v in range(2):

                basis_index = (
                    int(label)
                    | (u << layout.k_offset)
                    | (v << layout.ell_offset)
                )

                expected[basis_index] = (
                    transformed[u, v]
                )

    np.testing.assert_allclose(
        actual.data,
        expected,
        atol=TOLERANCE,
        rtol=0,
    )

    assert stages.preparation.size() == preparation_size
    assert stages.oracle.size() == oracle_size
    assert program.fourier.size() == fourier_size
