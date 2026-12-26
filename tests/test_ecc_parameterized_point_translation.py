"""Correctness tests for parameterized ECC translation."""

import numpy as np
import pytest

from ecc_parameterized_hierarchical_validation import (
    simulate_hierarchical_monomial,
)

from ecc_parameterized_reference import (
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_point_translation import (
    PointTranslationLayout,
    build_ec_point_translator,
    build_controlled_ec_point_translator,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)


SMALL_CURVES = [
    PrimeFieldCurve(5, 2, 1),
    PrimeFieldCurve(7, 1, 0),
]

LAYOUT_CURVES = [
    PrimeFieldCurve(5, 2, 1),
    PrimeFieldCurve(17, 2, 2),
    PrimeFieldCurve(257, 2, 18),
]

TOLERANCE = 1e-10


@pytest.mark.parametrize("curve", LAYOUT_CURVES)
@pytest.mark.parametrize("architecture", ARCHITECTURES)
@pytest.mark.parametrize("controlled", [False, True])
def test_translation_layout(
    curve,
    architecture,
    controlled,
):
    layout = PointTranslationLayout(
        PointEncoding(curve),
        architecture,
        controlled=controlled,
    )

    assert layout.num_qubits == (
        layout.addition_layout.num_qubits
        + int(controlled)
    )

    assert layout.negation_scratch_bits <= (
        layout.workspace_bits
    )

    if controlled:
        assert layout.control_offset == (
            layout.arithmetic_width
        )
    else:
        assert layout.control_offset is None


def check_translation(
    curve,
    architecture,
    controlled,
    composition="controlled_copy",
):
    encoding = PointEncoding(curve)

    layout = PointTranslationLayout(
        encoding,
        architecture,
        composition=composition,
        controlled=controlled,
    )

    builder = (
        build_controlled_ec_point_translator
        if controlled
        else build_ec_point_translator
    )

    circuit = builder(
        curve,
        architecture,
        composition=composition,
    )

    assert circuit.num_qubits == layout.num_qubits
    assert circuit.num_clbits == 0

    # Two additions, two negations and three
    # primitive exchange gates per point bit.
    assert circuit.size() == (
        4 + 3 * layout.point_bits
    )

    controls = (0, 1) if controlled else (1,)

    points = curve.enumerate_points()

    inputs = []
    expected = []

    for control in controls:
        control_mask = (
            control << layout.control_offset
            if controlled
            else 0
        )

        for p in points:
            for q in points:
                q_value = (
                    encoding.encode(q)
                    << layout.q_offset
                )

                state = (
                    encoding.encode(p)
                    | q_value
                    | control_mask
                )

                result_point = (
                    curve.point_add(p, q)
                    if control
                    else p
                )

                result = (
                    encoding.encode(result_point)
                    | q_value
                    | control_mask
                )

                inputs.append(state)
                expected.append(result)

    inputs = np.asarray(inputs, dtype=object)

    expected = np.asarray(expected, dtype=object)

    outputs, phases = simulate_hierarchical_monomial(
        circuit,
        inputs,
    )

    # This full-state comparison also verifies temporary
    # point cleanup, workspace cleanup, addend preservation
    # and external control preservation.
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

    return circuit, inputs, outputs, phases


@pytest.mark.parametrize("curve", SMALL_CURVES)
@pytest.mark.parametrize("architecture", ARCHITECTURES)
@pytest.mark.parametrize("controlled", [False, True])
def test_exhaustive_translation(
    curve,
    architecture,
    controlled,
):
    check_translation(
        curve,
        architecture,
        controlled,
    )


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_candidate_copy_translation(architecture):
    check_translation(
        PrimeFieldCurve(5, 2, 1),
        architecture,
        True,
        composition="candidate_copy",
    )


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_translation_inverse_round_trip(architecture):
    circuit, inputs, outputs, phases = check_translation(
        PrimeFieldCurve(5, 2, 1),
        architecture,
        True,
    )

    restored, inverse_phases = simulate_hierarchical_monomial(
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


def test_invalid_arguments():
    curve = PrimeFieldCurve(5, 2, 1)

    with pytest.raises(TypeError):
        PointTranslationLayout(None)

    with pytest.raises(ValueError):
        build_ec_point_translator(
            curve,
            "unsupported",
        )

    with pytest.raises(ValueError):
        build_ec_point_translator(
            curve,
            composition="unsupported",
        )