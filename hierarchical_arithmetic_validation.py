"""Hierarchical basis-state and phase validation."""

from operator import index

import numpy as np

from qiskit import QuantumCircuit

from arithmetic_validation import simulate_monomial


def _supported_primitive(operation):
    if operation.name == "barrier":
        return True

    if operation.num_qubits <= 5:
        return True

    base_gate = getattr(operation, "base_gate", None)

    num_controls = getattr(
        operation,
        "num_ctrl_qubits",
        0,
    )

    return (
        getattr(base_gate, "name", None) == "x"
        and num_controls + 1 == operation.num_qubits
    )


def simulate_hierarchical_monomial(circuit, inputs):
    """Simulate nested monomial circuits without global flattening."""

    if circuit.num_clbits:
        raise ValueError(
            "Classical registers are not supported"
        )

    raw = np.asarray(inputs, dtype=object)

    states = np.fromiter(
        (index(value) for value in raw.flat),
        dtype=object,
        count=raw.size,
    ).reshape(raw.shape)

    limit = 1 << circuit.num_qubits

    if any(
        not 0 <= value < limit
        for value in states.flat
    ):
        raise ValueError(
            "Basis-state index outside circuit domain"
        )

    # Reuse the existing optimized simulator directly
    # whenever the circuit contains only supported primitives.
    if all(
        _supported_primitive(item.operation)
        for item in circuit.data
    ):
        return simulate_monomial(circuit, states)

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

        if _supported_primitive(operation):
            local = QuantumCircuit(len(positions))

            local.append(
                operation,
                list(range(len(positions))),
            )

        else:
            local = operation.definition

            if local is None:
                raise ValueError(
                    "Unsupported hierarchical operation: "
                    f"{operation.name}"
                )

        dtype = (
            object
            if len(positions) > 63
            else np.int64
        )

        local_inputs = np.fromiter(
            (
                sum(
                    ((int(state) >> position) & 1) << i
                    for i, position in enumerate(positions)
                )
                for state in states.flat
            ),
            dtype=dtype,
            count=states.size,
        ).reshape(states.shape)

        local_outputs, local_phases = (
            simulate_hierarchical_monomial(
                local,
                local_inputs,
            )
        )

        mask = sum(
            1 << position
            for position in positions
        )

        states = np.fromiter(
            (
                (int(state) & ~mask)
                | sum(
                    ((int(result) >> i) & 1) << position
                    for i, position in enumerate(positions)
                )
                for state, result in zip(
                    states.flat,
                    local_outputs.flat,
                )
            ),
            dtype=object,
            count=states.size,
        ).reshape(states.shape)

        phases *= local_phases

    if circuit.num_qubits <= 63:
        states = states.astype(np.int64)

    return states, phases
