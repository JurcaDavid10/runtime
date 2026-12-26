"""Validation of parameterized reversible ECC scalar multiplication."""

import numpy as np
import pytest

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_scalar_multiplication import (
    ScalarMultiplicationLayout,
    precompute_addends,
    build_ec_scalar_multiplier,
    build_fixed_addend_accumulator,
)

from ecc_parameterized_hierarchical_validation import (
    simulate_hierarchical_monomial,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)


TOLERANCE = 1e-10

SMALL_CASES = [
    (
        PrimeFieldCurve(5, 2, 1),
        (0, 1),
    ),
    (
        PrimeFieldCurve(7, 1, 0),
        (1, 3),
    ),
]

REFERENCE_CURVES = [
    PrimeFieldCurve(5, 2, 1),
    PrimeFieldCurve(7, 1, 0),
    PrimeFieldCurve(17, 2, 2),
    PrimeFieldCurve(257, 2, 18),
]


@pytest.mark.parametrize("curve", REFERENCE_CURVES)
def test_precomputed_addends_and_default_width(curve):
    base = next(
        point
        for point in curve.enumerate_points()
        if point is not INFINITY
    )

    order = curve.point_order(base)

    width = max(
        1,
        (order - 1).bit_length(),
    )

    default = precompute_addends(
        curve,
        base,
    )

    assert len(default) == width

    extended = precompute_addends(
        curve,
        base,
        width + 2,
    )

    assert extended == tuple(
        curve.scalar_mul(1 << bit, base)
        for bit in range(width + 2)
    )


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_scalar_layout(architecture):
    encoding = PointEncoding(
        PrimeFieldCurve(257, 2, 18)
    )

    narrow = ScalarMultiplicationLayout(
        encoding,
        3,
        architecture,
    )

    wide = ScalarMultiplicationLayout(
        encoding,
        9,
        architecture,
    )

    assert narrow.arithmetic_width == wide.arithmetic_width

    assert wide.num_qubits - narrow.num_qubits == 6

    assert wide.num_qubits == (
        wide.translation_layout.num_qubits
        - 1
        + wide.scalar_bits
    )

    assert wide.scalar_qubits == tuple(range(
        wide.scalar_offset,
        wide.num_qubits,
    ))


def check_accumulation(
    curve,
    circuit,
    scalar_bits,
    architecture,
    reference,
):
    encoding = PointEncoding(curve)

    layout = ScalarMultiplicationLayout(
        encoding,
        scalar_bits,
        architecture,
    )

    assert circuit.num_qubits == layout.num_qubits
    assert circuit.num_clbits == 0

    assert circuit.size() == (
        circuit.metadata["active_stages"]
        + circuit.metadata["constant_load_x_count"]
    )

    inputs = []
    expected = []

    for scalar in range(1 << scalar_bits):
        scalar_value = (
            scalar << layout.scalar_offset
        )

        for initial in curve.enumerate_points():
            result = reference(initial, scalar)

            inputs.append(
                (
                    encoding.encode(initial)
                    << layout.accumulator_offset
                )
                | scalar_value
            )

            expected.append(
                (
                    encoding.encode(result)
                    << layout.accumulator_offset
                )
                | scalar_value
            )

    inputs = np.asarray(inputs, dtype=object)

    expected = np.asarray(expected, dtype=object)

    outputs, phases = simulate_hierarchical_monomial(
        circuit,
        inputs,
    )

    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )

    return inputs, outputs, phases


@pytest.mark.parametrize("curve,base", SMALL_CASES)
@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_exhaustive_scalar_domain(
    curve,
    base,
    architecture,
):
    scalar_bits = 3

    circuit = build_ec_scalar_multiplier(
        curve,
        base,
        scalar_bits,
        architecture,
    )

    check_accumulation(
        curve,
        circuit,
        scalar_bits,
        architecture,
        lambda initial, scalar: curve.point_add(
            initial,
            curve.scalar_mul(scalar, base),
        ),
    )


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_identity_stage_policy_equivalence(architecture):
    curve = PrimeFieldCurve(7, 1, 0)

    # This point has order two.
    base = (0, 0)

    assert curve.point_order(base) == 2

    scalar_bits = 3

    dense = build_ec_scalar_multiplier(
        curve,
        base,
        scalar_bits,
        architecture,
        stage_policy="dense",
    )

    compact = build_ec_scalar_multiplier(
        curve,
        base,
        scalar_bits,
        architecture,
        stage_policy="skip_identity",
    )

    assert dense.metadata["active_stages"] == 3

    assert compact.metadata["active_stages"] == 1

    assert compact.metadata["skipped_identity_stages"] == 2

    assert dense.num_qubits == compact.num_qubits

    assert compact.size() < dense.size()

    def reference(initial, scalar):
        return curve.point_add(
            initial,
            curve.scalar_mul(scalar, base),
        )

    _, dense_outputs, dense_phases = check_accumulation(
        curve,
        dense,
        scalar_bits,
        architecture,
        reference,
    )

    _, compact_outputs, compact_phases = check_accumulation(
        curve,
        compact,
        scalar_bits,
        architecture,
        reference,
    )

    np.testing.assert_array_equal(
        compact_outputs,
        dense_outputs,
    )

    np.testing.assert_allclose(
        compact_phases,
        dense_phases,
        atol=TOLERANCE,
        rtol=0,
    )


def test_all_identity_stages_skipped():
    curve = PrimeFieldCurve(5, 2, 1)

    circuit = build_ec_scalar_multiplier(
        curve,
        INFINITY,
        3,
    )

    assert circuit.size() == 0

    assert circuit.metadata["active_stages"] == 0

    assert circuit.metadata["skipped_identity_stages"] == 3

    check_accumulation(
        curve,
        circuit,
        3,
        "exact_mcx",
        lambda initial, scalar: initial,
    )


def test_generic_fixed_addend_accumulator():
    curve = PrimeFieldCurve(5, 2, 1)

    base = (0, 1)

    addends = (
        base,
        curve.point_neg(base),
        INFINITY,
    )

    circuit = build_fixed_addend_accumulator(
        curve,
        addends,
    )

    assert circuit.metadata["active_stages"] == 2

    def reference(initial, scalar):
        result = initial

        for bit, point in enumerate(addends):
            if (scalar >> bit) & 1:
                result = curve.point_add(
                    result,
                    point,
                )

        return result

    check_accumulation(
        curve,
        circuit,
        3,
        "exact_mcx",
        reference,
    )


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_scalar_inverse_round_trip(architecture):
    curve = PrimeFieldCurve(5, 2, 1)

    base = (0, 1)

    scalar_bits = 2

    circuit = build_ec_scalar_multiplier(
        curve,
        base,
        scalar_bits,
        architecture,
    )

    inputs, outputs, phases = check_accumulation(
        curve,
        circuit,
        scalar_bits,
        architecture,
        lambda initial, scalar: curve.point_add(
            initial,
            curve.scalar_mul(scalar, base),
        ),
    )

    restored, inverse_phases = (
        simulate_hierarchical_monomial(
            circuit.inverse(),
            outputs,
        )
    )

    np.testing.assert_array_equal(
        restored,
        inputs,
    )

    np.testing.assert_allclose(
        phases * inverse_phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )


def test_invalid_arguments():
    curve = PrimeFieldCurve(5, 2, 1)

    base = (0, 1)

    with pytest.raises(ValueError):
        build_ec_scalar_multiplier(
            curve,
            base,
            0,
        )

    with pytest.raises(TypeError):
        build_ec_scalar_multiplier(
            curve,
            base,
            True,
        )

    with pytest.raises(ValueError):
        build_ec_scalar_multiplier(
            curve,
            (curve.p, 0),
            3,
        )

    with pytest.raises(ValueError):
        build_fixed_addend_accumulator(
            curve,
            [],
        )

    with pytest.raises(ValueError):
        build_ec_scalar_multiplier(
            curve,
            base,
            3,
            stage_policy="unsupported",
        )