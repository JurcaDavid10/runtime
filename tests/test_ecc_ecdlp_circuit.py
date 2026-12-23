"""Validation of toy-curve quantum ECDLP circuit integration."""

import numpy as np
import pytest

from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

import ecc_ecdlp_circuit as ecdlp

from arithmetic_validation import simulate_monomial

from ecc_reference import (
    GENERATOR,
    PUBLIC_KEY,
    double_scalar_mul,
)

from ecc_point_encoding import (
    POINT_BITS,
    INFINITY_CODE,
    encode_point,
)


TOLERANCE = 1e-10


# ============================================================
# REGISTER LAYOUT
# ============================================================

@pytest.mark.parametrize(
    "arithmetic_width, total_qubits",
    [
        (74, 84),
        (77, 87),
    ],
)
def test_full_width_layout(
    arithmetic_width,
    total_qubits,
):

    layout = ecdlp.ECDLPRegisterLayout(
        arithmetic_width,
    )

    assert layout.total_qubits == total_qubits

    assert layout.point_qubits == tuple(range(11))

    assert layout.infinity_qubit == 10

    assert layout.workspace_qubits == tuple(
        range(11, arithmetic_width)
    )

    assert layout.k_qubits == tuple(
        range(arithmetic_width, arithmetic_width + 5)
    )

    assert layout.ell_qubits == tuple(
        range(arithmetic_width + 5, total_qubits)
    )

    registers = (
        layout.point_qubits
        + layout.workspace_qubits
        + layout.k_qubits
        + layout.ell_qubits
    )

    assert sorted(registers) == list(
        range(total_qubits)
    )


def test_unequal_scalar_widths():

    layout = ecdlp.ECDLPRegisterLayout(
        arithmetic_width=74,
        k_bits=2,
        ell_bits=3,
    )

    assert layout.total_qubits == 79

    assert layout.k_qubits == (74, 75)

    assert layout.ell_qubits == (76, 77, 78)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"arithmetic_width": 10},
        {"arithmetic_width": 0},
        {"arithmetic_width": 74, "k_bits": 0},
        {"arithmetic_width": 74, "ell_bits": -1},
    ],
)
def test_invalid_layout(kwargs):

    with pytest.raises(ValueError):

        ecdlp.ECDLPRegisterLayout(**kwargs)


# ============================================================
# PREPARATION VALIDATION
# ============================================================

def assert_preparation_structure(
    circuit,
    layout,
):

    assert circuit.num_qubits == layout.total_qubits

    assert circuit.num_clbits == 0

    assert dict(circuit.count_ops()) == {
        "x": 1,
        "h": layout.k_bits + layout.ell_bits,
    }

    x_targets = []
    h_targets = []

    for instruction in circuit.data:

        targets = [
            circuit.find_bit(qubit).index
            for qubit in instruction.qubits
        ]

        if instruction.operation.name == "x":

            x_targets.extend(targets)

        elif instruction.operation.name == "h":

            h_targets.extend(targets)

    assert x_targets == [layout.infinity_qubit]

    assert h_targets == list(
        layout.k_qubits + layout.ell_qubits
    )


@pytest.mark.parametrize(
    "arithmetic_width",
    [74, 77],
)
def test_full_width_preparation(arithmetic_width):

    layout = ecdlp.ECDLPRegisterLayout(
        arithmetic_width,
    )

    circuit = ecdlp.build_ecdlp_preparation(layout)

    assert_preparation_structure(
        circuit,
        layout,
    )


def test_preparation_statevector():

    layout = ecdlp.ECDLPRegisterLayout(
        arithmetic_width=POINT_BITS,
        k_bits=2,
        ell_bits=1,
    )

    circuit = ecdlp.build_ecdlp_preparation(layout)

    actual = Statevector.from_instruction(circuit)

    expected = np.zeros(
        1 << layout.total_qubits,
        dtype=complex,
    )

    for k in range(4):

        for ell in range(2):

            basis_index = (
                INFINITY_CODE
                | (k << layout.k_offset)
                | (ell << layout.ell_offset)
            )

            expected[basis_index] = 1 / np.sqrt(8)

    np.testing.assert_allclose(
        actual.data,
        expected,
        atol=TOLERANCE,
        rtol=0,
    )


# ============================================================
# ARCHITECTURE DISPATCH
# ============================================================

@pytest.mark.parametrize(
    "architecture, builder_name, arithmetic_width",
    [
        (
            "baseline",
            "build_ec_double_scalar_multiplier_17",
            74,
        ),
        (
            "optimized_rccx",
            "build_optimized_ec_double_scalar_multiplier_17",
            77,
        ),
    ],
)
def test_full_width_architecture_dispatch(
    monkeypatch,
    architecture,
    builder_name,
    arithmetic_width,
):

    calls = []

    def builder(**kwargs):

        oracle = QuantumCircuit(
            arithmetic_width
            + kwargs["k_bits"]
            + kwargs["ell_bits"]
        )

        calls.append((kwargs, oracle))

        return oracle

    monkeypatch.setattr(
        ecdlp,
        builder_name,
        builder,
    )

    stages = ecdlp.build_ecdlp_stages_17(
        architecture=architecture,
    )

    assert len(calls) == 1

    assert calls[0][0] == {
        "base_g": GENERATOR,
        "base_q": PUBLIC_KEY,
        "k_bits": 5,
        "ell_bits": 5,
    }

    assert stages.oracle is calls[0][1]

    assert stages.architecture == architecture

    assert stages.layout.arithmetic_width == (
        arithmetic_width
    )

    assert_preparation_structure(
        stages.preparation,
        stages.layout,
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"architecture": "unknown"},
        {"public_key": (99, 99)},
        {"k_bits": 0},
        {"ell_bits": -1},
    ],
)
def test_invalid_configuration(kwargs):

    with pytest.raises(ValueError):

        ecdlp.build_ecdlp_stages_17(**kwargs)


# ============================================================
# COMPACT END-TO-END STATEVECTOR VALIDATION
# ============================================================

def compact_test_oracle(
    base_g,
    base_q,
    k_bits,
    ell_bits,
):
    """Small testing oracle, not the production ECC arithmetic.

    Implements the expected point encoding on an accumulator
    initialized at infinity, using a classical truth table.
    """

    layout = ecdlp.ECDLPRegisterLayout(
        arithmetic_width=POINT_BITS,
        k_bits=k_bits,
        ell_bits=ell_bits,
    )

    circuit = QuantumCircuit(layout.total_qubits)

    controls = list(
        layout.k_qubits + layout.ell_qubits
    )

    for k in range(1 << k_bits):

        for ell in range(1 << ell_bits):

            selector = k | (ell << k_bits)

            target = encode_point(
                double_scalar_mul(
                    k,
                    ell,
                    base_g=base_g,
                    base_q=base_q,
                )
            )

            xor_mask = INFINITY_CODE ^ target

            if xor_mask == 0:
                continue

            zero_controls = [
                qubit
                for bit, qubit in enumerate(controls)
                if not ((selector >> bit) & 1)
            ]

            if zero_controls:

                circuit.x(zero_controls)

            for bit in range(POINT_BITS):

                if (xor_mask >> bit) & 1:

                    circuit.mcx(
                        controls,
                        layout.point_qubits[bit],
                    )

            if zero_controls:

                circuit.x(zero_controls)

    return circuit


def test_compact_oracle_integration(monkeypatch):

    monkeypatch.setattr(
        ecdlp,
        "build_ec_double_scalar_multiplier_17",
        compact_test_oracle,
    )

    stages = ecdlp.build_ecdlp_stages_17(
        k_bits=2,
        ell_bits=1,
    )

    layout = stages.layout

    preparation_size = stages.preparation.size()
    oracle_size = stages.oracle.size()

    circuit = stages.to_circuit()

    assert circuit.size() == (
        preparation_size + oracle_size
    )

    actual = Statevector.from_instruction(circuit)

    expected = np.zeros(
        1 << layout.total_qubits,
        dtype=complex,
    )

    for k in range(4):

        for ell in range(2):

            result = encode_point(
                double_scalar_mul(k, ell)
            )

            basis_index = (
                result
                | (k << layout.k_offset)
                | (ell << layout.ell_offset)
            )

            expected[basis_index] = 1 / np.sqrt(8)

    np.testing.assert_allclose(
        actual.data,
        expected,
        atol=TOLERANCE,
        rtol=0,
    )

    # Composition must not modify the source stages.
    assert stages.preparation.size() == preparation_size
    assert stages.oracle.size() == oracle_size


# ============================================================
# REAL REVERSIBLE ECC ARITHMETIC
# ============================================================

@pytest.mark.parametrize(
    "architecture, arithmetic_width",
    [
        ("baseline", 74),
        ("optimized_rccx", 77),
    ],
)
def test_real_arithmetic_oracle(
    architecture,
    arithmetic_width,
):
    """Validate actual arithmetic using a reduced scalar width."""

    stages = ecdlp.build_ecdlp_stages_17(
        architecture=architecture,
        k_bits=1,
        ell_bits=1,
    )

    layout = stages.layout

    assert layout.arithmetic_width == arithmetic_width

    assert layout.total_qubits == arithmetic_width + 2

    assert_preparation_structure(
        stages.preparation,
        layout,
    )

    inputs = []
    expected = []

    for k in range(2):

        for ell in range(2):

            scalar_mask = (
                (k << layout.k_offset)
                | (ell << layout.ell_offset)
            )

            inputs.append(
                INFINITY_CODE | scalar_mask
            )

            expected.append(
                encode_point(
                    double_scalar_mul(k, ell)
                )
                | scalar_mask
            )

    outputs, phases = simulate_monomial(
        stages.oracle,
        np.array(inputs, dtype=object),
    )

    # Check accumulator, scalar preservation,
    # and every temporary arithmetic qubit.
    np.testing.assert_array_equal(
        outputs,
        np.array(expected, dtype=object),
    )

    # Check coherent phases, not only basis-state outputs.
    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )
