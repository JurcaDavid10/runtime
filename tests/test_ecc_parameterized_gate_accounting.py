"""Validation of arity-aware reversible ECC source accounting."""

import json

from collections import Counter
from pathlib import Path

import pytest

from qiskit import QuantumCircuit

from qiskit.circuit import Gate

from qiskit.circuit.library import (
    MCXGate,
    RCCXGate,
)

from ecc_parameterized_reference import (
    PrimeFieldCurve,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)

from ecc_parameterized_case_selection import (
    build_ec_case_selector,
)

from ecc_parameterized_point_addition import (
    build_ec_point_adder,
)

from ecc_parameterized_point_doubling import (
    build_ec_point_doubler,
)

from ecc_parameterized_complete_addition import (
    COMPOSITIONS,
    build_complete_ec_point_adder,
)

from benchmark_ecc_parameterized_complete_addition import (
    analyze_hierarchical_source,
)

from ecc_parameterized_gate_accounting import (
    GateSignature,
    gate_signature,
    collapse_operation_counts,
    inverse_operation_counts,
    merge_operation_counts,
    replace_operation_counts,
    counts_to_records,
    counts_from_records,
    analyze_arity_hierarchy,
    derive_complete_addition_arity_counts,
)


# ============================================================
# DIRECT SOURCE GATE ARITY VALIDATION
# ============================================================

def test_direct_gate_arities():
    circuit = QuantumCircuit(6)

    circuit.x(0)

    circuit.cx(0, 1)

    circuit.ccx(0, 1, 2)

    circuit.mcx(
        [0, 1, 2],
        3,
    )

    circuit.mcx(
        [0, 1, 2, 3],
        4,
    )

    circuit.mcx(
        [0, 1, 2, 3, 4],
        5,
    )

    circuit.rccx(
        0,
        1,
        2,
    )

    circuit.append(
        RCCXGate().inverse(),
        [0, 1, 2],
    )

    result = analyze_arity_hierarchy(
        circuit
    )

    assert result.signature_counts == {
        gate_signature("x"): 1,
        gate_signature("cx"): 1,
        gate_signature("ccx"): 1,
        gate_signature("mcx", 3): 1,
        gate_signature("mcx", 4): 1,
        gate_signature("mcx", 5): 1,
        gate_signature("rccx"): 1,
        gate_signature("rccx_dg"): 1,
    }

    assert result.operation_count == 8

    assert result.maximum_controls == 5

    assert result.maximum_mcx_controls == 5

    assert result.mcx_arity_counts == {
        3: 1,
        4: 1,
        5: 1,
    }

    assert result.operation_counts == {
        "x": 1,
        "cx": 1,
        "ccx": 1,
        "mcx": 3,
        "rccx": 1,
        "rccx_dg": 1,
    }


# ============================================================
# INVERSE AND REPLACEMENT ACCOUNTING
# ============================================================

def test_inverse_and_controlled_replacement():
    counts = Counter({
        gate_signature("cx"): 10,
        gate_signature("ccx"): 5,
        gate_signature("mcx", 4): 3,
        gate_signature("rccx"): 2,
        gate_signature("rccx_dg"): 7,
    })

    inverse = inverse_operation_counts(
        counts
    )

    assert inverse[
        gate_signature("rccx")
    ] == 7

    assert inverse[
        gate_signature("rccx_dg")
    ] == 2

    assert inverse[
        gate_signature("mcx", 4)
    ] == 3

    assert inverse_operation_counts(
        inverse
    ) == counts

    transformed = replace_operation_counts(
        counts,
        gate_signature("cx"),
        gate_signature("ccx"),
        3,
    )

    transformed = replace_operation_counts(
        transformed,
        gate_signature("ccx"),
        gate_signature("mcx", 3),
        4,
    )

    assert transformed[
        gate_signature("cx")
    ] == 7

    assert transformed[
        gate_signature("ccx")
    ] == 4

    assert transformed[
        gate_signature("mcx", 3)
    ] == 4

    assert transformed[
        gate_signature("mcx", 4)
    ] == 3

    assert sum(
        transformed.values()
    ) == sum(counts.values())

    # Input histogram remains unchanged.
    assert counts[
        gate_signature("cx")
    ] == 10

    with pytest.raises(
        ValueError,
        match="Insufficient source operations",
    ):
        replace_operation_counts(
            counts,
            gate_signature("cx"),
            gate_signature("ccx"),
            11,
        )


# ============================================================
# SERIALIZATION AND VALIDATION
# ============================================================

def test_signature_serialization():
    counts = {
        gate_signature("mcx", 5): 12,
        gate_signature("x"): 3,
        gate_signature("rccx_dg"): 5,
        gate_signature("mcx", 3): 17,
    }

    records = counts_to_records(
        counts
    )

    restored = counts_from_records(
        records
    )

    assert restored == counts

    assert counts_to_records(
        restored
    ) == records

    assert collapse_operation_counts(
        restored
    )["mcx"] == 29

    with pytest.raises(ValueError):
        gate_signature("mcx")

    with pytest.raises(ValueError):
        gate_signature("mcx", 2)

    with pytest.raises(ValueError):
        GateSignature(
            "ccx",
            4,
            3,
        )

    with pytest.raises(ValueError):
        counts_from_records(
            records + [records[0]]
        )

    with pytest.raises(ValueError):
        counts_to_records({
            gate_signature("x"): -1,
        })


# ============================================================
# HIERARCHICAL REUSE
# ============================================================

def test_repeated_definition_reuse():
    block = QuantumCircuit(4)

    block.x(0)

    for _ in range(4):

        block.mcx(
            [0, 1, 2],
            3,
        )

    block_gate = block.to_gate()

    circuit = QuantumCircuit(4)

    for _ in range(32):

        circuit.append(
            block_gate,
            [0, 1, 2, 3],
            copy=False,
        )

    result = analyze_arity_hierarchy(
        circuit
    )

    assert result.signature_counts == {
        gate_signature("x"): 32,
        gate_signature("mcx", 3): 128,
    }

    assert result.operation_count == 160

    assert result.cache_hits > 0

    assert (
        result.visited_definition_instructions
        < result.operation_count
    )


def test_hierarchy_computational_budgets():
    circuit = QuantumCircuit(2)

    circuit.x(0)

    circuit.cx(0, 1)

    with pytest.raises(
        ValueError,
        match="instruction budget exceeded",
    ):
        analyze_arity_hierarchy(
            circuit,
            max_definition_instructions=1,
        )

    inner = circuit.to_gate()

    middle = QuantumCircuit(2)

    middle.append(
        inner,
        [0, 1],
        copy=False,
    )

    outer = QuantumCircuit(2)

    outer.append(
        middle.to_gate(),
        [0, 1],
        copy=False,
    )

    with pytest.raises(
        ValueError,
        match="definition depth exceeded",
    ):
        analyze_arity_hierarchy(
            outer,
            max_depth=1,
        )


def test_unsupported_source_operations():
    circuit = QuantumCircuit(1)

    circuit.h(0)

    with pytest.raises(
        ValueError,
        match="Non-arithmetic source gate",
    ):
        analyze_arity_hierarchy(
            circuit
        )

    opaque = QuantumCircuit(1)

    opaque.append(
        Gate("opaque_test", 1, []),
        [0],
    )

    with pytest.raises(
        ValueError,
        match="Missing definition",
    ):
        analyze_arity_hierarchy(
            opaque
        )

    measured = QuantumCircuit(1, 1)

    measured.measure(0, 0)

    with pytest.raises(ValueError):
        analyze_arity_hierarchy(
            measured
        )


def test_open_controls_rejected():
    circuit = QuantumCircuit(4)

    circuit.append(
        MCXGate(
            3,
            ctrl_state=0,
        ),
        [0, 1, 2, 3],
    )

    with pytest.raises(
        ValueError,
        match="Open-control source gates",
    ):
        analyze_arity_hierarchy(
            circuit
        )


# ============================================================
# REAL ECC COMPONENT VALIDATION
# ============================================================

@pytest.fixture(
    scope="module",
    params=ARCHITECTURES,
)
def components(request):

    curve = PrimeFieldCurve(
        5,
        2,
        1,
    )

    architecture = request.param

    general = build_ec_point_adder(
        curve,
        architecture,
    )

    doubler = build_ec_point_doubler(
        curve,
        architecture,
    )

    selector = build_ec_case_selector(
        curve
    )

    return {
        "curve": curve,
        "architecture": architecture,
        "general": analyze_arity_hierarchy(
            general
        ).signature_counts,
        "doubler": analyze_arity_hierarchy(
            doubler
        ).signature_counts,
        "selector": analyze_arity_hierarchy(
            selector
        ).signature_counts,
    }


@pytest.mark.parametrize(
    "composition",
    COMPOSITIONS,
)
def test_complete_addition_arity_accounting(
    components,
    composition,
):
    curve = components["curve"]

    architecture = components[
        "architecture"
    ]

    derived = (
        derive_complete_addition_arity_counts(
            components["general"],
            components["doubler"],
            components["selector"],
            curve.field_bits,
            composition,
        )
    )

    circuit = build_complete_ec_point_adder(
        curve,
        architecture,
        composition=composition,
    )

    measured = analyze_arity_hierarchy(
        circuit
    )

    assert derived == (
        measured.signature_counts
    )

    legacy = analyze_hierarchical_source(
        circuit
    )

    assert measured.operation_count == (
        legacy.operation_count
    )

    assert measured.operation_counts == (
        legacy.operation_counts
    )

    source_path = Path(
        "benchmark_outputs/"
        "ecc_parameterized_complete_addition/"
        "source/source_resources.json"
    )

    rows = json.loads(
        source_path.read_text()
    )

    reference = next(
        row for row in rows
        if row["modulus"] == 5
        and row["curve_a"] == 2
        and row["curve_b"] == 1
        and row["architecture"] == architecture
        and row["composition"] == composition
        and row["operation"] == "complete_addition"
    )

    assert measured.operation_counts == (
        reference["operation_counts"]
    )

    assert measured.operation_count == (
        reference["expanded_source_operations"]
    )

    if composition == "controlled_copy":

        baseline = merge_operation_counts(
            components["general"],
            components["doubler"],
            components["selector"],
            inverse_operation_counts(
                components["selector"]
            ),
        )

        assert derived.get(
            gate_signature("mcx", 3),
            0,
        ) == (
            baseline.get(
                gate_signature("mcx", 3),
                0,
            )
            + 2 * curve.field_bits
        )

        for signature, count in baseline.items():

            if (
                signature.name == "mcx"
                and signature.num_controls > 3
            ):

                assert derived[signature] == count