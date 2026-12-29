"""Exact clean-ancilla MCX preparation for the arithmetic example."""

from qiskit import QuantumCircuit
from qiskit.circuit.library import MCXGate


def prepare_exact_mcx_circuit(source):
    """Replace standard MCX gates with exact clean CCX chains."""

    if source.num_clbits or source.num_parameters:
        raise ValueError(
            "Expected a static circuit without classical bits "
            "or unbound parameters"
        )

    maximum_controls = 0

    for instruction in source.data:
        operation = instruction.operation

        if operation.name != "mcx":
            continue

        if not isinstance(operation, MCXGate):
            raise TypeError("Expected standard Qiskit MCXGate")

        controls = operation.num_ctrl_qubits

        if operation.num_qubits != controls + 1:
            raise ValueError("Unexpected MCX qubit layout")

        if operation.ctrl_state != (1 << controls) - 1:
            raise ValueError("Open-control MCX is not supported")

        maximum_controls = max(
            maximum_controls,
            controls,
        )

    extra_ancillas = max(0, maximum_controls - 2)

    result = QuantumCircuit(
        source.num_qubits + extra_ancillas,
        name=f"{source.name}_ccx_chain",
    )

    result.global_phase = source.global_phase

    ancillas = list(
        range(
            source.num_qubits,
            result.num_qubits,
        )
    )

    for instruction in source.data:
        operation = instruction.operation

        qubits = [
            source.find_bit(qubit).index
            for qubit in instruction.qubits
        ]

        if operation.name != "mcx":
            if operation.name not in {"x", "cx", "ccx"}:
                raise ValueError(
                    f"Unexpected source gate: {operation.name}"
                )

            result.append(operation, qubits)
            continue

        controls = qubits[:-1]
        target = qubits[-1]
        k = len(controls)

        if k == 1:
            result.cx(controls[0], target)
            continue

        if k == 2:
            result.ccx(
                controls[0],
                controls[1],
                target,
            )
            continue

        chain = [
            (
                controls[0],
                controls[1],
                ancillas[0],
            )
        ]

        for i in range(2, k - 1):
            chain.append(
                (
                    ancillas[i - 2],
                    controls[i],
                    ancillas[i - 1],
                )
            )

        for gate in chain:
            result.ccx(*gate)

        result.ccx(
            ancillas[k - 3],
            controls[-1],
            target,
        )

        for gate in reversed(chain):
            result.ccx(*gate)

    return result
