"""Full-width direct and compositional ECC double-scalar validation."""

import os

import numpy as np
import pytest

from qiskit import QuantumCircuit

import ecc_double_scalar_multiplication as double_scalar

from arithmetic_validation import simulate_monomial

from ecc_reference import (
    GENERATOR,
    PUBLIC_KEY,
    double_scalar_mul,
    enumerate_curve_points,
    point_add,
    scalar_mul,
)

from ecc_point_encoding import (
    POINT_BITS,
    encode_point,
)

from ecc_complete_addition import (
    P_OFFSET,
    Q_OFFSET,
)

from ecc_scalar_multiplication import SCALAR_BITS

from ecc_controlled_translation import (
    build_optimized_controlled_ec_point_translator_17,
)


TOLERANCE = 1e-10

EXTENDED = pytest.mark.skipif(
    os.environ.get("QARW_RUN_EXTENDED_ECC") != "1",
    reason="Enable extended ECC validation explicitly.",
)


# ============================================================
# FULL-WIDTH BASELINE VALIDATION
# ============================================================

@EXTENDED
def test_full_width_baseline_direct():

    circuit = double_scalar.build_ec_double_scalar_multiplier_17()

    arithmetic_width = 74

    k_offset = arithmetic_width
    ell_offset = arithmetic_width + SCALAR_BITS

    assert circuit.num_qubits == 84

    assert circuit.num_clbits == 0

    assert circuit.count_ops().get(
        "cswap",
        0,
    ) == 2 * SCALAR_BITS * POINT_BITS

    scalar_count = 1 << SCALAR_BITS

    # All representable scalar pairs starting at infinity.
    cases = [
        (None, k, ell)
        for k in range(scalar_count)
        for ell in range(scalar_count)
    ]

    # Representative boundary and cancellation cases for
    # every non-infinity initial accumulator.
    representative_pairs = [
        (0, 0),
        (1, 1),
        (7, 18),
        (19, 19),
        (31, 31),
        (16, 0),
        (0, 16),
    ]

    for point in enumerate_curve_points():

        if point is None:
            continue

        for k, ell in representative_pairs:

            cases.append((point, k, ell))

    inputs = []
    expected = []

    for point, k, ell in cases:

        scalar_mask = (
            (k << k_offset)
            | (ell << ell_offset)
        )

        inputs.append(
            (encode_point(point) << P_OFFSET)
            | scalar_mask
        )

        result = point_add(
            point,
            double_scalar_mul(k, ell),
        )

        expected.append(
            (encode_point(result) << P_OFFSET)
            | scalar_mask
        )

    outputs, phases = simulate_monomial(
        circuit,
        np.array(inputs, dtype=object),
    )

    np.testing.assert_array_equal(
        outputs,
        np.array(expected, dtype=object),
    )

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )

    print(f"\nBaseline qubits: {circuit.num_qubits}")
    print(f"Source gates: {circuit.size()}")
    print(f"Validated input cases: {len(cases)}")
    print(
        f"Maximum phase error: "
        f"{np.max(np.abs(phases - 1.0)):.3e}"
    )


# ============================================================
# OPTIMIZED FULL-WIDTH COMPOSITIONAL VALIDATION
# ============================================================

@EXTENDED
def test_full_width_optimized_compositional():

    translator = build_optimized_controlled_ec_point_translator_17()

    assert translator.num_qubits == 78

    control_offset = translator.num_qubits - 1

    # Compute the expected addends independently.
    addends = [
        scalar_mul(1 << bit, base)
        for base in (GENERATOR, PUBLIC_KEY)
        for bit in range(SCALAR_BITS)
    ]

    inputs = []
    expected = []

    for addend in addends:

        q_mask = encode_point(addend) << Q_OFFSET

        for point in enumerate_curve_points():

            for control in (0, 1):

                control_mask = control << control_offset

                inputs.append(
                    (encode_point(point) << P_OFFSET)
                    | q_mask
                    | control_mask
                )

                result = (
                    point_add(point, addend)
                    if control
                    else point
                )

                expected.append(
                    (encode_point(result) << P_OFFSET)
                    | q_mask
                    | control_mask
                )

    outputs, phases = simulate_monomial(
        translator,
        np.array(inputs, dtype=object),
    )

    # Validate the accumulator, preserved addend,
    # preserved control and all temporary workspace.
    np.testing.assert_array_equal(
        outputs,
        np.array(expected, dtype=object),
    )

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )

    print(f"\nTranslator qubits: {translator.num_qubits}")
    print(f"Translator gates: {translator.size()}")
    print(f"Validated addends: {len(addends)}")
    print(f"Validated translation cases: {len(inputs)}")
    print(
        f"Maximum phase error: "
        f"{np.max(np.abs(phases - 1.0)):.3e}"
    )


# ============================================================
# FULL-WIDTH REGISTER-WIRING VALIDATION
# ============================================================

def test_full_width_optimized_control_mapping(monkeypatch):

    arithmetic_width = 77

    # Lightweight stand-in used exclusively to verify wiring.
    # Actual translator correctness is validated separately.
    translator = QuantumCircuit(arithmetic_width + 1)

    translator.cx(
        arithmetic_width,
        P_OFFSET,
    )

    monkeypatch.setattr(
        double_scalar,
        "build_optimized_controlled_ec_point_translator_17",
        lambda: translator,
    )

    circuit = (
        double_scalar
        .build_optimized_ec_double_scalar_multiplier_17()
    )

    assert circuit.num_qubits == 87

    addends = [
        scalar_mul(1 << bit, base)
        for base in (GENERATOR, PUBLIC_KEY)
        for bit in range(SCALAR_BITS)
    ]

    expected = []

    for index, addend in enumerate(addends):

        encoded = encode_point(addend)

        loading = [
            ("x", (Q_OFFSET + bit,))
            for bit in range(POINT_BITS)
            if (encoded >> bit) & 1
        ]

        expected.extend(loading)

        expected.append(
            (
                "cx",
                (arithmetic_width + index, P_OFFSET),
            )
        )

        expected.extend(loading)

    actual = [
        (
            instruction.operation.name,
            tuple(
                circuit.find_bit(qubit).index
                for qubit in instruction.qubits
            ),
        )
        for instruction in circuit.data
    ]

    assert actual == expected
