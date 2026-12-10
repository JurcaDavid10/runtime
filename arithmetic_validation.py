"""Shared phase-aware validation for quantum arithmetic."""

import numpy as np

from qiskit.quantum_info import Operator


TOLERANCE = 1e-10

def simulate_monomial(circuit, inputs):
    """Track basis-state indices and complex phases."""

    states = np.asarray(inputs, dtype=np.int64).copy()

    phases = np.full(
        states.shape,
        np.exp(1j * float(circuit.global_phase)),
        dtype=complex,
    )

    for instruction in circuit.data:
        operation = instruction.operation

        if operation.name == "barrier":
            continue

        positions = [
            circuit.find_bit(qubit).index
            for qubit in instruction.qubits
        ]

        # Efficient simulation of controlled-X gates.
        base_gate = getattr(operation, "base_gate", None)
        num_controls = getattr(
            operation, "num_ctrl_qubits", 0
        )

        if (
            getattr(base_gate, "name", None) == "x"
            and num_controls + 1 == len(positions)
        ):
            active = np.ones(states.shape, dtype=bool)
            control_state = operation.ctrl_state

            for i, position in enumerate(positions[:-1]):
                expected_bit = (control_state >> i) & 1
                actual_bit = (states >> position) & 1

                active &= actual_bit == expected_bit

            states[active] ^= 1 << positions[-1]
            continue

        # Inspect the matrix of smaller gates,
        # including relative-phase Toffoli gates.
        if len(positions) > 5:
            raise ValueError(
                f"Unsupported large gate: {operation.name}"
            )

        matrix = Operator(operation).data
        nonzero = np.abs(matrix) > TOLERANCE

        # A monomial gate has exactly one nonzero
        # element in every row and column.
        assert np.all(nonzero.sum(axis=0) == 1)
        assert np.all(nonzero.sum(axis=1) == 1)

        permutation = np.argmax(
            np.abs(matrix), axis=0
        )

        coefficients = matrix[
            permutation,
            np.arange(matrix.shape[1]),
        ]

        np.testing.assert_allclose(
            np.abs(coefficients),
            1.0,
            atol=TOLERANCE,
            rtol=0,
        )

        local_inputs = np.zeros_like(states)

        for i, position in enumerate(positions):
            local_inputs |= (
                ((states >> position) & 1) << i
            )

        local_outputs = permutation[local_inputs]
        phases *= coefficients[local_inputs]

        mask = sum(
            1 << position for position in positions
        )

        states &= ~mask

        for i, position in enumerate(positions):
            states |= (
                ((local_outputs >> i) & 1) << position
            )

    return states, phases
