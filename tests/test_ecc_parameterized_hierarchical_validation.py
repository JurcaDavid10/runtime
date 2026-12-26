"""Tests for bounded hierarchical phase-aware validation."""

import numpy as np
import pytest

from qiskit import QuantumCircuit

from arithmetic_validation import simulate_monomial

from ecc_parameterized_hierarchical_validation import (
    expand_monomial_hierarchy,
    simulate_hierarchical_monomial,
)


def test_hierarchical_mapping_and_global_phase():
    inner = QuantumCircuit(
        3,
        global_phase=0.17,
    )

    inner.rccx(0, 1, 2)
    inner.cx(2, 0)

    gate = inner.to_gate()

    hierarchy = QuantumCircuit(
        4,
        global_phase=0.23,
    )

    # Reuse the same hierarchical gate with different
    # qubit mappings.
    hierarchy.append(
        gate,
        [3, 0, 1],
        copy=False,
    )

    hierarchy.append(
        gate,
        [1, 2, 3],
        copy=False,
    )

    hierarchy.x(0)

    # Independently construct the expected primitive circuit.
    reference = QuantumCircuit(
        4,
        global_phase=0.23 + 2 * 0.17,
    )

    reference.rccx(3, 0, 1)
    reference.cx(1, 3)

    reference.rccx(1, 2, 3)
    reference.cx(3, 1)

    reference.x(0)

    inputs = np.arange(
        16,
        dtype=np.int64,
    )

    expected, expected_phases = simulate_monomial(
        reference,
        inputs,
    )

    outputs, phases = simulate_hierarchical_monomial(
        hierarchy,
        inputs,
    )

    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    np.testing.assert_allclose(
        phases,
        expected_phases,
        atol=1e-10,
        rtol=0,
    )

    expanded = expand_monomial_hierarchy(hierarchy)

    assert expanded.size() == reference.size()

    assert dict(expanded.count_ops()) == dict(
        reference.count_ops()
    )


def test_operation_limit():
    inner = QuantumCircuit(2)

    inner.cx(0, 1)
    inner.x(0)

    outer = QuantumCircuit(2)

    outer.append(
        inner.to_gate(),
        [0, 1],
    )

    with pytest.raises(
        ValueError,
        match="operation limit",
    ):
        expand_monomial_hierarchy(
            outer,
            max_operations=1,
        )