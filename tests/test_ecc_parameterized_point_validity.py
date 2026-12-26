"""Validation of arithmetic-based reversible ECC point validity."""

import numpy as np
import pytest

from arithmetic_validation import simulate_monomial

from ecc_parameterized_reference import (
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_curve_selection import (
    select_curve_cases,
)

from ecc_parameterized_point_validity import (
    PointValidityLayout,
    build_ec_point_validity,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)


TOLERANCE = 1e-10

ZERO_Y_CURVE = PrimeFieldCurve(7, 1, 0)

CURVES = tuple(
    dict.fromkeys(
        [
            case.curve
            for case in select_curve_cases()
        ]
        + [ZERO_Y_CURVE]
    )
)

SMALL_CURVES = tuple(
    curve
    for curve in CURVES
    if curve.p <= 17
)

LARGE_CURVES = tuple(
    curve
    for curve in CURVES
    if curve.p > 17
)


def curve_id(curve):
    return f"p{curve.p}-a{curve.a}-b{curve.b}"


def reference_validity(encoding, value):
    """Classify an encoding using the independent reference."""

    try:
        encoding.decode(int(value))
    except ValueError:
        return 0

    return 1


def validate_encodings(
    curve,
    architecture,
    encoded_values,
    verify_inverse=False,
):
    encoding = PointEncoding(curve)

    layout = PointValidityLayout(
        encoding,
        architecture,
    )

    circuit = build_ec_point_validity(
        curve,
        architecture,
    )

    assert circuit.num_qubits == layout.num_qubits
    assert circuit.num_clbits == 0

    encoded_values = np.asarray(
        encoded_values,
        dtype=np.int64,
    )

    expected_flags = np.asarray(
        [
            reference_validity(encoding, value)
            for value in encoded_values
        ],
        dtype=np.int64,
    )

    target_mask = 1 << layout.validity_index

    # Test every supplied encoding with both possible
    # initial values of the validity target.

    inputs = np.concatenate(
        [
            encoded_values,
            encoded_values | target_mask,
        ]
    )

    expected = inputs ^ (
        np.tile(expected_flags, 2)
        << layout.validity_index
    )

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    # Correct XOR validity result.

    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    # Preserve the complete encoded point register.

    point_mask = (
        1 << layout.point_bits
    ) - 1

    np.testing.assert_array_equal(
        outputs & point_mask,
        inputs & point_mask,
    )

    # Confirm that every ancilla returns to zero.

    np.testing.assert_array_equal(
        outputs >> layout.workspace_offset,
        np.zeros_like(outputs),
    )

    # Confirm phase preservation.

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )

    if verify_inverse:
        restored, inverse_phases = simulate_monomial(
            circuit.inverse(),
            outputs,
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


@pytest.mark.parametrize(
    "architecture",
    ARCHITECTURES,
)
@pytest.mark.parametrize(
    "curve",
    CURVES,
    ids=curve_id,
)
def test_register_layout(curve, architecture):
    encoding = PointEncoding(curve)

    layout = PointValidityLayout(
        encoding,
        architecture,
    )

    n = curve.field_bits

    assert layout.field_bits == n
    assert layout.point_bits == 2 * n + 1

    assert layout.infinity_index == 2 * n
    assert layout.validity_index == 2 * n + 1
    assert layout.workspace_offset == 2 * n + 2

    if architecture == "exact_mcx":
        assert layout.work_bits == 0
        assert layout.num_qubits == 4 * n + 8

    else:
        assert layout.work_bits == n + 3
        assert layout.num_qubits == 5 * n + 11


@pytest.mark.parametrize(
    "architecture",
    ARCHITECTURES,
)
@pytest.mark.parametrize(
    "curve",
    SMALL_CURVES,
    ids=curve_id,
)
def test_exhaustive_small_field_domains(
    curve,
    architecture,
):
    encoding = PointEncoding(curve)

    # Every possible encoding, not only valid points.

    encoded_values = np.arange(
        1 << encoding.point_bits,
        dtype=np.int64,
    )

    validate_encodings(
        curve,
        architecture,
        encoded_values,
        verify_inverse=True,
    )


@pytest.mark.parametrize(
    "architecture",
    ARCHITECTURES,
)
@pytest.mark.parametrize(
    "curve",
    LARGE_CURVES,
    ids=curve_id,
)
def test_larger_field_domains(
    curve,
    architecture,
):
    encoding = PointEncoding(curve)

    n = encoding.coordinate_bits

    # Include every valid point on the curve.

    encoded_values = set(
        encoding.valid_encodings()
    )

    # Boundary coordinates cover valid residues and
    # out-of-range values.

    boundary = sorted(
        {
            0,
            1,
            curve.p - 1,
            curve.p,
            encoding.coordinate_mask,
        }
    )

    for x in boundary:
        for y in boundary:
            finite = x | (y << n)

            encoded_values.add(finite)

            # Include noncanonical infinity encodings.

            encoded_values.add(
                finite | encoding.infinity_encoding
            )

    # Deterministic additional samples across the
    # entire encoding domain.

    rng = np.random.default_rng(curve.p)

    samples = rng.integers(
        0,
        encoding.max_encoding + 1,
        size=64,
    )

    encoded_values.update(
        int(value)
        for value in samples
    )

    validate_encodings(
        curve,
        architecture,
        sorted(encoded_values),
    )


def test_invalid_arguments():
    curve = PrimeFieldCurve(17, 2, 2)

    with pytest.raises(TypeError):
        PointValidityLayout(None)

    with pytest.raises(ValueError):
        PointValidityLayout(
            PointEncoding(curve),
            "unsupported",
        )

    with pytest.raises(TypeError):
        build_ec_point_validity(None)

    with pytest.raises(ValueError):
        build_ec_point_validity(
            curve,
            "unsupported",
        )