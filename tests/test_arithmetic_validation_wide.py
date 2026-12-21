"""Validation of arbitrary-width phase-aware arithmetic simulation."""

import numpy as np
import pytest

from qiskit import QuantumCircuit
from qiskit.circuit.library import XGate

from arithmetic_validation import simulate_monomial

TOLERANCE = 1e-10


@pytest.mark.parametrize("width", [63, 64, 65, 77, 129])
def test_high_bit_operations(width):
    highest = width - 1
    high_mask = 1 << highest

    circuit = QuantumCircuit(width)

    circuit.x(highest)
    circuit.cx(0, highest)

    inputs = [
        0,
        1,
        high_mask,
        high_mask | 1,
    ]

    expected = [
        high_mask,
        1,
        0,
        high_mask | 1,
    ]

    outputs, phases = simulate_monomial(circuit, inputs)

    assert outputs.tolist() == expected

    expected_dtype = (
        np.dtype(np.int64)
        if width <= 63
        else np.dtype(object)
    )

    assert outputs.dtype == expected_dtype

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )

    restored, inverse_phases = simulate_monomial(
        circuit.inverse(),
        outputs,
    )

    assert restored.tolist() == inputs

    np.testing.assert_allclose(
        phases * inverse_phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )


def test_wide_mixed_gate_and_phase_equivalence():
    small = QuantumCircuit(4)
    small.global_phase = 0.125

    small.x(3)
    small.cx(3, 0)
    small.ccx(0, 1, 2)
    small.rccx(1, 2, 3)
    small.z(0)

    small.append(
        XGate().control(3, ctrl_state=0b101),
        [0, 2, 3, 1],
    )

    positions = [0, 63, 64, 76]
    spectator = 1 << 70

    wide = QuantumCircuit(77)

    wide.compose(
        small,
        qubits=positions,
        inplace=True,
    )

    def embed(state):
        return sum(
            ((int(state) >> i) & 1) << position
            for i, position in enumerate(positions)
        )

    small_inputs = np.arange(16, dtype=np.int64)

    small_outputs, small_phases = simulate_monomial(
        small,
        small_inputs,
    )

    wide_inputs = [
        embed(state) | extra
        for extra in (0, spectator)
        for state in small_inputs
    ]

    expected = [
        embed(state) | extra
        for extra in (0, spectator)
        for state in small_outputs
    ]

    wide_outputs, wide_phases = simulate_monomial(
        wide,
        wide_inputs,
    )

    assert wide_outputs.tolist() == expected

    np.testing.assert_allclose(
        wide_phases,
        np.tile(small_phases, 2),
        atol=TOLERANCE,
        rtol=0,
    )

    restored, inverse_phases = simulate_monomial(
        wide.inverse(),
        wide_outputs,
    )

    assert restored.tolist() == wide_inputs

    np.testing.assert_allclose(
        wide_phases * inverse_phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )
