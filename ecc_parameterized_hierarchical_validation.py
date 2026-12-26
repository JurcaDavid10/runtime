"""Bounded phase-aware validation of hierarchical ECC circuits."""

from qiskit import QuantumCircuit

from arithmetic_validation import simulate_monomial


SOURCE_LEAF_GATES = frozenset({
    "x",
    "cx",
    "ccx",
    "mcx",
    "rccx",
    "rccx_dg",
})


def expand_monomial_hierarchy(
    circuit,
    *,
    max_operations=1_000_000,
):
    """Expand a bounded hierarchical monomial circuit.

    Preserve primitive reversible and relative-phase gates
    instead of decomposing them into nonmonomial gates.

    All local global phases and qubit mappings are retained.

    This helper is intended for bounded correctness
    validation, not large-scale resource benchmarking.
    """

    if (
        type(max_operations) is not int
        or max_operations <= 0
    ):
        raise ValueError(
            "max_operations must be a positive integer"
        )

    if circuit.num_clbits:
        raise ValueError(
            "Classical registers are not supported"
        )

    expanded = QuantumCircuit(
        circuit.num_qubits,
        name=f"{circuit.name}_validation",
    )

    operation_count = 0

    global_phase = 0.0

    def visit(block, mapping, level=0):
        nonlocal operation_count
        nonlocal global_phase

        if level > 64:
            raise ValueError(
                "Maximum hierarchy depth exceeded"
            )

        if block.num_clbits:
            raise ValueError(
                "Classical registers are not supported"
            )

        global_phase += float(block.global_phase)

        for instruction in block.data:
            operation = instruction.operation

            if operation.name == "barrier":
                continue

            if instruction.clbits:
                raise ValueError(
                    "Classical instructions are not supported"
                )

            positions = [
                mapping[
                    block.find_bit(qubit).index
                ]
                for qubit in instruction.qubits
            ]

            if operation.name in SOURCE_LEAF_GATES:
                if operation_count >= max_operations:
                    raise ValueError(
                        "Maximum validation operation "
                        "limit exceeded"
                    )

                expanded.append(
                    operation,
                    positions,
                    copy=False,
                )

                operation_count += 1

                continue

            definition = operation.definition

            if definition is None:
                raise ValueError(
                    f"Unsupported hierarchical gate: "
                    f"{operation.name}"
                )

            if definition.num_qubits != len(positions):
                raise ValueError(
                    f"Invalid definition width: "
                    f"{operation.name}"
                )

            visit(
                definition,
                positions,
                level + 1,
            )

    visit(
        circuit,
        list(range(circuit.num_qubits)),
    )

    expanded.global_phase = global_phase

    return expanded


def simulate_hierarchical_monomial(
    circuit,
    inputs,
    *,
    max_operations=1_000_000,
):
    """Simulate a bounded hierarchical reversible circuit."""

    expanded = expand_monomial_hierarchy(
        circuit,
        max_operations=max_operations,
    )

    return simulate_monomial(
        expanded,
        inputs,
    )