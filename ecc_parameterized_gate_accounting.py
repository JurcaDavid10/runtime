"""Arity-aware hierarchical source accounting for reversible ECC.

Source gate counts retain the number of controls of every
multi-controlled X operation.

Repeated circuit definitions are counted compositionally without
materializing a flattened version of the complete arithmetic circuit.
"""

from collections import Counter
from dataclasses import dataclass

from qiskit import QuantumCircuit

from ecc_parameterized_reference import (
    require_integer,
)


SOURCE_LEAF_GATES = frozenset({
    "x",
    "cx",
    "ccx",
    "mcx",
    "rccx",
    "rccx_dg",
})

FIXED_CONTROL_COUNTS = {
    "x": 0,
    "cx": 1,
    "ccx": 2,
    "rccx": 2,
    "rccx_dg": 2,
}

INVERSE_GATE_NAMES = {
    "x": "x",
    "cx": "cx",
    "ccx": "ccx",
    "mcx": "mcx",
    "rccx": "rccx_dg",
    "rccx_dg": "rccx",
}

NON_ARITHMETIC_GATES = frozenset({
    "h",
    "cp",
    "swap",
    "measure",
    "reset",
    "barrier",
    "delay",
})

DEFAULT_MAX_DEFINITION_DEPTH = 64

DEFAULT_MAX_DEFINITION_INSTRUCTIONS = 1_000_000


# ============================================================
# SOURCE GATE SIGNATURES
# ============================================================

@dataclass(frozen=True, order=True)
class GateSignature:
    """Source gate identity including its control arity."""

    name: str
    num_qubits: int
    num_controls: int

    def __post_init__(self):

        require_integer(
            self.num_qubits,
            "num_qubits",
        )

        require_integer(
            self.num_controls,
            "num_controls",
        )

        if self.name not in SOURCE_LEAF_GATES:
            raise ValueError(
                f"Unsupported source gate: {self.name}"
            )

        if self.num_qubits != self.num_controls + 1:
            raise ValueError(
                "Invalid controlled-X gate arity"
            )

        if self.name == "mcx":

            if self.num_controls < 3:
                raise ValueError(
                    "MCX signatures require at least three controls"
                )

        elif (
            self.num_controls
            != FIXED_CONTROL_COUNTS[self.name]
        ):
            raise ValueError(
                f"Invalid control count for {self.name}"
            )


def gate_signature(
    name,
    num_controls=None,
):
    """Create a validated closed-control source gate signature."""

    if name not in SOURCE_LEAF_GATES:
        raise ValueError(
            f"Unsupported source gate: {name}"
        )

    if num_controls is None:

        if name == "mcx":
            raise ValueError(
                "MCX requires an explicit control count"
            )

        num_controls = (
            FIXED_CONTROL_COUNTS[name]
        )

    require_integer(
        num_controls,
        "num_controls",
    )

    return GateSignature(
        name=name,
        num_qubits=num_controls + 1,
        num_controls=num_controls,
    )


def signature_from_operation(operation):
    """Extract the source signature of a supported Qiskit gate."""

    name = operation.name

    if name not in SOURCE_LEAF_GATES:
        raise ValueError(
            f"Unsupported source gate: {name}"
        )

    if name == "mcx":

        controls = operation.num_qubits - 1

    else:

        controls = FIXED_CONTROL_COUNTS[
            name
        ]

    declared_controls = getattr(
        operation,
        "num_ctrl_qubits",
        None,
    )

    if (
        declared_controls is not None
        and declared_controls != controls
    ):
        raise ValueError(
            f"Inconsistent control count for {name}"
        )

    control_state = getattr(
        operation,
        "ctrl_state",
        None,
    )

    if (
        controls
        and control_state is not None
        and control_state != (1 << controls) - 1
    ):
        raise ValueError(
            "Open-control source gates are unsupported"
        )

    result = GateSignature(
        name=name,
        num_qubits=operation.num_qubits,
        num_controls=controls,
    )

    return result


# ============================================================
# EXACT HISTOGRAM OPERATIONS
# ============================================================

def normalize_counts(counts):
    """Validate arity-aware counts and discard zero entries."""

    result = Counter()

    for signature, count in counts.items():

        if not isinstance(
            signature,
            GateSignature,
        ):
            raise TypeError(
                "Expected GateSignature histogram keys"
            )

        require_integer(
            count,
            "operation_count",
        )

        if count < 0:
            raise ValueError(
                "Negative source operation count"
            )

        if count:
            result[signature] = count

    return result


def collapse_operation_counts(counts):
    """Recover the original operation-name-only source histogram."""

    result = Counter()

    for signature, count in normalize_counts(
        counts
    ).items():

        result[signature.name] += count

    return dict(
        sorted(result.items())
    )


def inverse_operation_counts(counts):
    """Derive exact source counts for an inverse circuit."""

    result = Counter()

    for signature, count in normalize_counts(
        counts
    ).items():

        inverse = gate_signature(
            INVERSE_GATE_NAMES[signature.name],
            signature.num_controls,
        )

        result[inverse] += count

    return result


def merge_operation_counts(*histograms):
    """Combine source histograms without losing arity information."""

    result = Counter()

    for histogram in histograms:

        result.update(
            normalize_counts(histogram)
        )

    return result


def replace_operation_counts(
    counts,
    original,
    replacement,
    amount,
):
    """Replace a verified number of source operations."""

    result = normalize_counts(counts)

    if not isinstance(
        original,
        GateSignature,
    ):
        raise TypeError(
            "Expected original gate signature"
        )

    if not isinstance(
        replacement,
        GateSignature,
    ):
        raise TypeError(
            "Expected replacement gate signature"
        )

    require_integer(
        amount,
        "amount",
    )

    if amount < 0:
        raise ValueError(
            "Replacement count must be nonnegative"
        )

    if result[original] < amount:
        raise ValueError(
            "Insufficient source operations for replacement"
        )

    result[original] -= amount

    result[replacement] += amount

    return normalize_counts(
        result
    )


# ============================================================
# DETERMINISTIC SERIALIZATION
# ============================================================

def counts_to_records(counts):
    """Serialize arity-aware counts deterministically."""

    normalized = normalize_counts(
        counts
    )

    return [
        {
            "name": signature.name,
            "num_qubits": signature.num_qubits,
            "num_controls": signature.num_controls,
            "count": normalized[signature],
        }
        for signature in sorted(normalized)
    ]


def counts_from_records(records):
    """Restore a serialized arity-aware source histogram."""

    result = Counter()

    seen = set()

    for row in records:

        signature = GateSignature(
            name=row["name"],
            num_qubits=row["num_qubits"],
            num_controls=row["num_controls"],
        )

        if signature in seen:
            raise ValueError(
                "Duplicate source gate signature"
            )

        seen.add(signature)

        result[signature] = row["count"]

    return normalize_counts(
        result
    )


# ============================================================
# HIERARCHICAL ACCOUNTING RESULT
# ============================================================

@dataclass(frozen=True)
class ArityAccounting:
    """Exact source counts and hierarchy traversal diagnostics."""

    signature_counts: dict
    visited_definition_instructions: int
    unique_circuit_definitions: int
    cache_hits: int

    @property
    def operation_counts(self):
        return collapse_operation_counts(
            self.signature_counts
        )

    @property
    def operation_count(self):
        return sum(
            self.signature_counts.values()
        )

    @property
    def maximum_controls(self):
        return max(
            (
                signature.num_controls
                for signature in self.signature_counts
            ),
            default=0,
        )

    @property
    def maximum_mcx_controls(self):
        return max(
            (
                signature.num_controls
                for signature in self.signature_counts
                if signature.name == "mcx"
            ),
            default=0,
        )

    @property
    def mcx_arity_counts(self):
        return {
            signature.num_controls: count
            for signature, count in sorted(
                self.signature_counts.items()
            )
            if signature.name == "mcx"
        }

    def to_records(self):
        return counts_to_records(
            self.signature_counts
        )


# ============================================================
# MEMORY-EFFICIENT HIERARCHICAL SOURCE ACCOUNTING
# ============================================================

def analyze_arity_hierarchy(
    circuit: QuantumCircuit,
    *,
    max_depth=DEFAULT_MAX_DEFINITION_DEPTH,
    max_definition_instructions=(
        DEFAULT_MAX_DEFINITION_INSTRUCTIONS
    ),
):
    """Count source leaves by gate type and number of controls.

    Definitions are memoized by object identity, not operation
    name. Distinct operations sharing the same name therefore
    cannot accidentally share an incorrect resource histogram.

    No circuit flattening or Clifford-T decomposition is performed.
    """

    if not isinstance(
        circuit,
        QuantumCircuit,
    ):
        raise TypeError(
            "Expected a QuantumCircuit"
        )

    require_integer(
        max_depth,
        "max_depth",
    )

    require_integer(
        max_definition_instructions,
        "max_definition_instructions",
    )

    if max_depth < 1:
        raise ValueError(
            "Maximum definition depth must be positive"
        )

    if max_definition_instructions < 1:
        raise ValueError(
            "Instruction budget must be positive"
        )

    cache = {}

    active = set()

    visited = 0

    cache_hits = 0

    def visit(block, depth):

        nonlocal visited

        nonlocal cache_hits

        if depth > max_depth:
            raise ValueError(
                "Maximum circuit definition depth exceeded"
            )

        identity = id(block)

        if identity in active:
            raise ValueError(
                "Recursive circuit definition detected"
            )

        if identity in cache:

            _, cached_counts, height = cache[
                identity
            ]

            if depth + height > max_depth:
                raise ValueError(
                    "Maximum circuit definition depth exceeded"
                )

            cache_hits += 1

            return (
                cached_counts,
                height,
            )

        if block.num_clbits:
            raise ValueError(
                "Classical registers are unsupported"
            )

        active.add(
            identity
        )

        counts = Counter()

        height = 0

        try:

            for instruction in block.data:

                visited += 1

                if visited > max_definition_instructions:
                    raise ValueError(
                        "Definition instruction budget exceeded"
                    )

                operation = instruction.operation

                name = operation.name

                if instruction.clbits:
                    raise ValueError(
                        "Classical operations are unsupported"
                    )

                if getattr(
                    operation,
                    "condition",
                    None,
                ) is not None:
                    raise ValueError(
                        "Conditional operations are unsupported"
                    )

                if name in NON_ARITHMETIC_GATES:
                    raise ValueError(
                        f"Non-arithmetic source gate: {name}"
                    )

                if any(
                    name.startswith(
                        leaf + "_o"
                    )
                    for leaf in SOURCE_LEAF_GATES
                ):
                    raise ValueError(
                        "Open-control source gates are unsupported"
                    )

                if name in SOURCE_LEAF_GATES:

                    signature = (
                        signature_from_operation(
                            operation
                        )
                    )

                    counts[signature] += 1

                    continue

                definition = operation.definition

                if definition is None:
                    raise ValueError(
                        f"Missing definition: {name}"
                    )

                if definition.num_qubits != (
                    operation.num_qubits
                ):
                    raise ValueError(
                        "Circuit definition width mismatch"
                    )

                child_counts, child_height = visit(
                    definition,
                    depth + 1,
                )

                counts.update(
                    child_counts
                )

                height = max(
                    height,
                    1 + child_height,
                )

        finally:
            active.remove(
                identity
            )

        # Retain a strong reference to the circuit definition.
        # This prevents Python object identity reuse while
        # its cached histogram remains available.
        cache[identity] = (
            block,
            counts,
            height,
        )

        return counts, height

    counts, _ = visit(
        circuit,
        0,
    )

    return ArityAccounting(
        signature_counts=dict(
            normalize_counts(counts)
        ),
        visited_definition_instructions=visited,
        unique_circuit_definitions=len(cache),
        cache_hits=cache_hits,
    )


# ============================================================
# COMPLETE ECC ADDITION COMPOSITION
# ============================================================

def derive_complete_addition_arity_counts(
    general_counts,
    doubler_counts,
    selector_counts,
    field_bits,
    composition,
):
    """Derive complete-addition counts from verified components.

    This mirrors the existing complete-addition source accounting,
    retaining the precise three-control arity introduced by
    the controlled-copy transformation.
    """

    require_integer(
        field_bits,
        "field_bits",
    )

    if field_bits < 1:
        raise ValueError(
            "Field width must be positive"
        )

    if composition not in (
        "candidate_copy",
        "controlled_copy",
    ):
        raise ValueError(
            f"Unsupported composition: {composition}"
        )

    coordinate_bits = 2 * field_bits

    point_bits = coordinate_bits + 1

    counts = merge_operation_counts(
        general_counts,
        doubler_counts,
        selector_counts,
        inverse_operation_counts(
            selector_counts
        ),
    )

    if composition == "candidate_copy":

        counts.update(
            inverse_operation_counts(
                general_counts
            )
        )

        counts.update(
            inverse_operation_counts(
                doubler_counts
            )
        )

        counts[
            gate_signature("ccx")
        ] += (
            coordinate_bits
            + point_bits
        )

    else:

        counts = replace_operation_counts(
            counts,
            gate_signature("cx"),
            gate_signature("ccx"),
            coordinate_bits + 1,
        )

        counts = replace_operation_counts(
            counts,
            gate_signature("ccx"),
            gate_signature("mcx", 3),
            coordinate_bits,
        )

    # Conditional copies for the two identity branches.
    counts[
        gate_signature("ccx")
    ] += (
        2 * point_bits
    )

    # The two canonical infinity branches.
    counts[
        gate_signature("cx")
    ] += 2

    return normalize_counts(
        counts
    )