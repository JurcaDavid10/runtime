"""Correctness tests for parameterized ECC point negation."""

import numpy as np
import pytest

from arithmetic_validation import simulate_monomial

from ecc_parameterized_reference import (
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_point_negation import (
    PointNegationLayout,
    build_ec_point_negator,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)


CURVES = [
    PrimeFieldCurve(5, 2, 1),
    PrimeFieldCurve(7, 1, 0),
    PrimeFieldCurve(17, 2, 2),
    PrimeFieldCurve(257, 2, 18),
]

TOLERANCE = 1e-10


@pytest.mark.parametrize("curve", CURVES)
@pytest.mark.parametrize("architecture", ARCHITECTURES)
@pytest.mark.parametrize("controlled", [False, True])
def test_negation_domain_and_phase(
    curve,
    architecture,
    controlled,
):
    encoding = PointEncoding(curve)

    layout = PointNegationLayout(
        encoding,
        architecture,
        controlled,
    )

    circuit = build_ec_point_negator(
        curve,
        architecture,
        controlled=controlled,
    )

    assert circuit.num_qubits == layout.num_qubits
    assert circuit.num_clbits == 0

    n = encoding.coordinate_bits

    controls = (0, 1) if controlled else (1,)

    inputs = []
    expected = []

    # Test every possible y encoding, including invalid
    # residues, with representative x encodings.
    x_values = sorted({
        0,
        curve.p - 1,
        encoding.coordinate_mask,
    })

    for control in controls:
        control_mask = (
            control << layout.control_offset
            if controlled
            else 0
        )

        for infinity in (0, 1):
            for x in x_values:
                for y in range(1 << n):
                    point_value = (
                        x
                        | (y << n)
                        | (infinity << (2 * n))
                    )

                    active = (
                        control
                        and not infinity
                        and 0 < y < curve.p
                    )

                    result_y = (
                        curve.p - y
                        if active
                        else y
                    )

                    result = (
                        x
                        | (result_y << n)
                        | (infinity << (2 * n))
                    )

                    inputs.append(
                        point_value | control_mask
                    )

                    expected.append(
                        result | control_mask
                    )

        # Independently validate every canonical curve
        # point against the classical ECC reference.
        for point in curve.enumerate_points():
            result_point = (
                curve.point_neg(point)
                if control
                else point
            )

            inputs.append(
                encoding.encode(point) | control_mask
            )

            expected.append(
                encoding.encode(result_point)
                | control_mask
            )

    inputs = np.asarray(inputs, dtype=object)

    expected = np.asarray(expected, dtype=object)

    outputs, phases = simulate_monomial(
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

    # Negation must be self-inverse on the clean-workspace
    # domain, including the arithmetic extension.
    restored, inverse_phases = simulate_monomial(
        circuit,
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


def test_invalid_arguments():
    curve = PrimeFieldCurve(5, 2, 1)

    with pytest.raises(TypeError):
        PointNegationLayout(None)

    with pytest.raises(ValueError):
        build_ec_point_negator(
            curve,
            "unsupported",
        )

    with pytest.raises(TypeError):
        build_ec_point_negator(
            curve,
            controlled=1,
        )