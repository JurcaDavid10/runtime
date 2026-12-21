"""Numerical stability tests for monomial phase tracking."""

import numpy as np

from qiskit import QuantumCircuit
from qiskit.circuit.library import RCCXGate
from qiskit.quantum_info import Operator

from arithmetic_validation import simulate_monomial


def test_repeated_relative_phase_operations():

    circuit = QuantumCircuit(3)

    inverse = RCCXGate().inverse()

    for _ in range(1024):

        circuit.rccx(0, 1, 2)

        circuit.append(
            inverse,
            [0, 1, 2],
        )

    inputs = np.arange(8, dtype=np.int64)

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    np.testing.assert_array_equal(
        outputs,
        inputs,
    )

    np.testing.assert_allclose(
        np.abs(phases),
        1.0,
        atol=1e-14,
        rtol=0,
    )

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=1e-10,
        rtol=0,
    )


def test_relative_phases_are_preserved():

    circuit = QuantumCircuit(3)

    circuit.rccx(0, 1, 2)

    inputs = np.arange(8, dtype=np.int64)

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    matrix = Operator(circuit).data

    expected_outputs = np.argmax(
        np.abs(matrix),
        axis=0,
    )

    expected_phases = matrix[
        expected_outputs,
        inputs,
    ]

    np.testing.assert_array_equal(
        outputs,
        expected_outputs,
    )

    np.testing.assert_allclose(
        phases,
        expected_phases,
        atol=1e-10,
        rtol=0,
    )
