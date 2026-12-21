"""Coherently controlled ECC point translation modulo 17."""

from qiskit import QuantumCircuit

from ecc_point_encoding import POINT_BITS

from ecc_complete_addition import (
    P_OFFSET,
    Q_OFFSET,
    OUTPUT_OFFSET,
    build_complete_ec_point_adder_17,
    build_optimized_complete_ec_point_adder_17,
)

from ecc_point_translation import (
    build_ec_point_negator_17,
)


def build_controlled_ec_point_negator_17() -> QuantumCircuit:
    """Conditionally negate a point without extra workspace.

    The control qubit follows the point register.
    """

    negator = build_ec_point_negator_17()

    control = POINT_BITS

    circuit = QuantumCircuit(
        POINT_BITS + 1,
        name="controlled_ec_point_negator_17",
    )

    for instruction in negator.data:

        operation = instruction.operation

        positions = [
            negator.find_bit(qubit).index
            for qubit in instruction.qubits
        ]

        if operation.name == "x":

            circuit.cx(control, positions[0])

        elif (
            getattr(
                getattr(operation, "base_gate", None),
                "name",
                None,
            ) == "x"
            and operation.ctrl_state
            == (1 << operation.num_ctrl_qubits) - 1
        ):

            circuit.mcx(
                [control] + positions[:-1],
                positions[-1],
            )

        else:

            raise ValueError(
                f"Unexpected negator gate: {operation.name}"
            )

    return circuit


def _build_controlled_point_translator(
    adder_builder,
    name,
):
    """Implement |c,P,Q,0> -> |c,P+cQ,Q,0>.

    The control is the highest-index qubit.
    Both points must have canonical encodings.
    """

    adder = adder_builder()

    negator = build_controlled_ec_point_negator_17()

    control = adder.num_qubits

    circuit = QuantumCircuit(
        adder.num_qubits + 1,
        name=name,
    )

    arithmetic_qubits = list(
        range(adder.num_qubits)
    )

    p = list(range(
        P_OFFSET,
        P_OFFSET + POINT_BITS,
    ))

    q = list(range(
        Q_OFFSET,
        Q_OFFSET + POINT_BITS,
    ))

    temporary = list(range(
        OUTPUT_OFFSET,
        OUTPUT_OFFSET + POINT_BITS,
    ))

    # Compute P + Q unconditionally.
    circuit.compose(
        adder,
        qubits=arithmetic_qubits,
        inplace=True,
    )

    # Update the accumulator only when control = 1.
    for p_qubit, temporary_qubit in zip(p, temporary):
        circuit.cswap(
            control,
            p_qubit,
            temporary_qubit,
        )

    # Negate Q only when control = 1.
    circuit.compose(
        negator,
        qubits=q + [control],
        inplace=True,
    )

    # Clear the temporary point in both control branches.
    circuit.compose(
        adder.inverse(),
        qubits=arithmetic_qubits,
        inplace=True,
    )

    # Restore Q.
    circuit.compose(
        negator.inverse(),
        qubits=q + [control],
        inplace=True,
    )

    return circuit


def build_controlled_ec_point_translator_17() -> QuantumCircuit:
    """Controlled point translation using baseline arithmetic."""

    return _build_controlled_point_translator(
        build_complete_ec_point_adder_17,
        "controlled_ec_point_translator_17",
    )


def build_optimized_controlled_ec_point_translator_17() -> QuantumCircuit:
    """Controlled point translation using RCCX arithmetic."""

    return _build_controlled_point_translator(
        build_optimized_complete_ec_point_adder_17,
        "optimized_controlled_ec_point_translator_17",
    )
