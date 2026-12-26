"""Cross-field validation of parameterized ECC case selection."""

import numpy as np
import pytest

from arithmetic_validation import simulate_monomial

from ecc_case_selection import (
    build_ec_case_selector_17,
)

from ecc_point_encoding import ECAdditionCase

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_curve_selection import (
    select_curve_cases,
)

from ecc_parameterized_case_selection import (
    CaseSelectionLayout,
    build_ec_case_selector,
)


TOLERANCE = 1e-10

LEGACY_CURVE = PrimeFieldCurve(17, 2, 2)

# Explicitly include a nonsingular curve with finite y=0 points.
ZERO_Y_CURVE = PrimeFieldCurve(7, 1, 0)

CURVES = tuple(
    dict.fromkeys(
        [
            case.curve
            for case in select_curve_cases()
        ]
        + [LEGACY_CURVE, ZERO_Y_CURVE]
    )
)


def curve_id(curve):
    return f"p{curve.p}-a{curve.a}-b{curve.b}"


def reference_case_mask(curve, first, second):
    """Independent classical classification of valid point pairs."""

    if first is INFINITY and second is INFINITY:
        case = ECAdditionCase.BOTH_INFINITY

    elif first is INFINITY:
        case = ECAdditionCase.LEFT_INFINITY

    elif second is INFINITY:
        case = ECAdditionCase.RIGHT_INFINITY

    elif second == curve.point_neg(first):
        case = ECAdditionCase.INVERSE_OR_ZERO_DOUBLE

    elif first == second:
        case = ECAdditionCase.DOUBLE

    else:
        case = ECAdditionCase.GENERAL_ADD

    return 1 << int(case)


def pair_inputs_and_masks(curve, layout):
    """Generate every ordered pair of valid encoded points."""

    encoding = layout.encoding
    points = curve.enumerate_points()

    inputs = []
    masks = []

    for first in points:
        first_encoded = encoding.encode(first)

        for second in points:
            second_encoded = encoding.encode(second)

            state = (
                first_encoded
                | (second_encoded << layout.q_offset)
            )

            inputs.append(state)

            masks.append(
                reference_case_mask(
                    curve,
                    first,
                    second,
                )
            )

    return (
        np.asarray(inputs, dtype=np.int64),
        np.asarray(masks, dtype=np.int64),
    )


@pytest.mark.parametrize(
    "curve",
    CURVES,
    ids=curve_id,
)
def test_register_layout(curve):
    encoding = PointEncoding(curve)
    layout = CaseSelectionLayout(encoding)

    n = curve.field_bits

    assert layout.field_bits == n
    assert layout.point_bits == 2 * n + 1

    assert layout.p_offset == 0
    assert layout.q_offset == layout.point_bits
    assert layout.case_offset == 2 * layout.point_bits

    assert layout.case_bits == 6

    assert (
        layout.work_offset
        == layout.case_offset + layout.case_bits
    )

    assert layout.num_qubits == 4 * n + 11

    circuit = build_ec_case_selector(curve)

    assert circuit.num_qubits == layout.num_qubits
    assert circuit.num_clbits == 0


@pytest.mark.parametrize(
    "curve",
    CURVES,
    ids=curve_id,
)
def test_all_valid_ordered_pairs(curve):
    layout = CaseSelectionLayout(
        PointEncoding(curve)
    )

    circuit = build_ec_case_selector(curve)

    inputs, masks = pair_inputs_and_masks(
        curve,
        layout,
    )

    expected = inputs ^ (
        masks << layout.case_offset
    )

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    assert len(inputs) == curve.group_order**2

    # Correct classification for every ordered point pair.
    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    # Preserve both input point registers.
    input_mask = (1 << layout.case_offset) - 1

    np.testing.assert_array_equal(
        outputs & input_mask,
        inputs & input_mask,
    )

    # Restore the complete workspace.
    np.testing.assert_array_equal(
        outputs >> layout.work_offset,
        np.zeros_like(outputs),
    )

    # All valid pairs receive exactly one case bit.
    observed_masks = (
        outputs >> layout.case_offset
    ) & ((1 << layout.case_bits) - 1)

    assert all(
        int(mask).bit_count() == 1
        for mask in observed_masks
    )

    # No unwanted relative or global phase.
    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )


@pytest.mark.parametrize(
    "curve",
    [LEGACY_CURVE, ZERO_Y_CURVE],
    ids=curve_id,
)
def test_all_selector_values_and_inverse(curve):
    layout = CaseSelectionLayout(
        PointEncoding(curve)
    )

    circuit = build_ec_case_selector(curve)

    base_inputs, masks = pair_inputs_and_masks(
        curve,
        layout,
    )

    selector_count = 1 << layout.case_bits

    selectors = np.tile(
        np.arange(
            selector_count,
            dtype=np.int64,
        ),
        len(base_inputs),
    )

    inputs = (
        np.repeat(base_inputs, selector_count)
        | (selectors << layout.case_offset)
    )

    expected = inputs ^ (
        np.repeat(masks, selector_count)
        << layout.case_offset
    )

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    # Validate XOR for all possible initial case registers.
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

    # Apply the inverse circuit.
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


def test_legacy_selector_equivalence():
    layout = CaseSelectionLayout(
        PointEncoding(LEGACY_CURVE)
    )

    parameterized = build_ec_case_selector(
        LEGACY_CURVE
    )

    legacy = build_ec_case_selector_17()

    assert parameterized.num_qubits == 31
    assert legacy.num_qubits == 31

    inputs, _ = pair_inputs_and_masks(
        LEGACY_CURVE,
        layout,
    )

    selector_count = 1 << layout.case_bits

    inputs = (
        np.repeat(inputs, selector_count)
        | (
            np.tile(
                np.arange(
                    selector_count,
                    dtype=np.int64,
                ),
                len(inputs),
            )
            << layout.case_offset
        )
    )

    parameterized_outputs, parameterized_phases = (
        simulate_monomial(parameterized, inputs)
    )

    legacy_outputs, legacy_phases = simulate_monomial(
        legacy,
        inputs,
    )

    np.testing.assert_array_equal(
        parameterized_outputs,
        legacy_outputs,
    )

    np.testing.assert_allclose(
        parameterized_phases,
        legacy_phases,
        atol=TOLERANCE,
        rtol=0,
    )


def test_zero_y_doubling():
    curve = ZERO_Y_CURVE

    point = (0, 0)

    assert curve.is_on_curve(point)
    assert curve.point_double(point) is INFINITY

    encoding = PointEncoding(curve)
    layout = CaseSelectionLayout(encoding)

    encoded = encoding.encode(point)

    state = (
        encoded
        | (encoded << layout.q_offset)
    )

    expected_mask = (
        1 << int(
            ECAdditionCase.INVERSE_OR_ZERO_DOUBLE
        )
    )

    expected = state ^ (
        expected_mask << layout.case_offset
    )

    circuit = build_ec_case_selector(curve)

    outputs, phases = simulate_monomial(
        circuit,
        np.asarray([state], dtype=np.int64),
    )

    assert int(outputs[0]) == expected

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )


def test_invalid_arguments():
    with pytest.raises(TypeError):
        CaseSelectionLayout(None)

    with pytest.raises(TypeError):
        build_ec_case_selector(None)
