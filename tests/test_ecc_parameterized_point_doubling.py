"""Validation of parameterized reversible ECC point doubling."""

import random

import numpy as np
import pytest

from arithmetic_validation import simulate_monomial

from hierarchical_arithmetic_validation import (
    simulate_hierarchical_monomial,
)

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
)

from ecc_parameterized_curve_selection import (
    select_curve_cases,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_point_doubling import (
    PointDoublingLayout,
    build_ec_point_doubler,
)

from ecc_point_doubling import (
    build_ec_point_doubler_17,
    build_optimized_ec_point_doubler_17,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)


TOLERANCE = 1e-10

LEGACY_CURVE = PrimeFieldCurve(17, 2, 2)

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


def sampled_points(curve):
    """Deterministic sample including all exceptional points."""

    points = curve.enumerate_points()

    exceptional_points = [
        point
        for point in points
        if point is not INFINITY
        and point[1] == 0
    ]

    ordinary_points = [
        point
        for point in points
        if point is not INFINITY
        and point[1] != 0
    ]

    rng = random.Random(curve.p)

    selected = rng.sample(
        ordinary_points,
        min(6, len(ordinary_points)),
    )

    return tuple(
        [INFINITY]
        + exceptional_points
        + selected
    )


def validate_doubler(
    curve,
    architecture,
    points,
    targets,
    schedule="factorized",
    verify_inverse=False,
):
    """Validate full-register behavior and complex phases."""

    encoding = PointEncoding(curve)

    layout = PointDoublingLayout(
        encoding,
        architecture,
        schedule,
    )

    circuit = build_ec_point_doubler(
        curve,
        architecture,
        schedule,
    )

    assert circuit.num_qubits == layout.num_qubits
    assert circuit.num_clbits == 0

    assert circuit.metadata["hierarchical"] is True
    assert circuit.metadata["target_semantics"] == "xor"

    inputs = []
    expected = []

    for point in points:
        encoded_point = encoding.encode(point)

        doubled_point = curve.point_double(point)

        encoded_double = encoding.encode(
            doubled_point
        )

        for target in targets:
            inputs.append(
                encoded_point
                | (target << layout.output_offset)
            )

            expected.append(
                encoded_point
                | (
                    (target ^ encoded_double)
                    << layout.output_offset
                )
            )

    # Python integers support states wider than 63 bits.

    inputs = np.asarray(
        inputs,
        dtype=object,
    )

    expected = np.asarray(
        expected,
        dtype=object,
    )

    outputs, phases = (
        simulate_hierarchical_monomial(
            circuit,
            inputs,
        )
    )

    # Complete-register comparison verifies the
    # mathematical result and XOR target semantics.

    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    # Preserve the input register.

    input_mask = (
        1 << layout.point_bits
    ) - 1

    np.testing.assert_array_equal(
        outputs & input_mask,
        inputs & input_mask,
    )

    # Restore every arithmetic and inversion ancilla.

    assert all(
        int(state) >> layout.workspace_offset == 0
        for state in outputs
    )

    # Distinct inputs must remain distinct.

    assert len(set(map(int, outputs))) == len(inputs)

    # No unwanted global or relative phases.

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )

    # Explicitly verify all tested exceptional points
    # when the target register initially contains zero.

    if 0 in targets:
        target_index = targets.index(0)

        for point_index, point in enumerate(points):
            if point is INFINITY or point[1] == 0:
                state = outputs[
                    point_index * len(targets)
                    + target_index
                ]

                observed_result = (
                    int(state) >> layout.output_offset
                ) & encoding.max_encoding

                assert (
                    observed_result
                    == encoding.infinity_encoding
                )

    if verify_inverse:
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

    return layout, outputs


def validate_legacy_equivalence(
    architecture,
    points,
    targets,
    layout,
    outputs,
):
    """Compare the new F17 circuit to the original circuit."""

    if architecture == "exact_mcx":
        legacy = build_ec_point_doubler_17()
    else:
        legacy = (
            build_optimized_ec_point_doubler_17()
        )

    encoding = layout.encoding

    finite_indices = [
        index
        for index, point in enumerate(points)
        if point is not INFINITY
    ]

    legacy_inputs = np.asarray(
        [
            encoding.encode(points[index])
            for index in finite_indices
        ],
        dtype=np.int64,
    )

    legacy_outputs, legacy_phases = (
        simulate_monomial(
            legacy,
            legacy_inputs,
        )
    )

    target_index = targets.index(0)

    parameterized_results = [
        (
            int(
                outputs[
                    index * len(targets)
                    + target_index
                ]
            )
            >> layout.output_offset
        ) & encoding.max_encoding
        for index in finite_indices
    ]

    n = layout.field_bits

    legacy_results = [
        (
            int(state) >> (2 * n)
        ) & ((1 << (2 * n)) - 1)
        for state in legacy_outputs
    ]

    np.testing.assert_array_equal(
        parameterized_results,
        legacy_results,
    )

    np.testing.assert_allclose(
        legacy_phases / legacy_phases[0],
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

    layout = PointDoublingLayout(
        encoding,
        architecture,
    )

    n = curve.field_bits

    assert layout.field_bits == n
    assert layout.point_bits == 2 * n + 1

    assert layout.input_offset == 0
    assert layout.output_offset == 2 * n + 1

    assert layout.workspace_offset == 4 * n + 2

    assert (
        layout.history_bits
        == n * len(layout.addition_chain)
    )

    assert (
        layout.arithmetic_workspace_bits
        == 7 * n
    )

    if architecture == "exact_mcx":
        assert layout.work_bits == 0

    else:
        assert layout.work_bits == n + 3

    assert layout.num_qubits == (
        11 * n
        + layout.history_bits
        + 7
        + layout.work_bits
    )


@pytest.mark.parametrize(
    "architecture",
    ARCHITECTURES,
)
@pytest.mark.parametrize(
    "curve",
    SMALL_CURVES,
    ids=curve_id,
)
def test_exhaustive_small_field_valid_points(
    curve,
    architecture,
):
    encoding = PointEncoding(curve)

    points = tuple(
        curve.enumerate_points()
    )

    # Include clean and deliberately nonzero target
    # registers, including the infinity bit.

    targets = (
        0,
        encoding.max_encoding,
        encoding.infinity_encoding,
    )

    layout, outputs = validate_doubler(
        curve,
        architecture,
        points,
        targets,
        verify_inverse=(
            curve.p in (5, 17)
            or curve == ZERO_Y_CURVE
        ),
    )

    if curve == LEGACY_CURVE:
        validate_legacy_equivalence(
            architecture,
            points,
            targets,
            layout,
            outputs,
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
def test_sampled_large_field_valid_points(
    curve,
    architecture,
):
    encoding = PointEncoding(curve)

    points = sampled_points(curve)

    targets = (
        0,
        encoding.max_encoding,
    )

    validate_doubler(
        curve,
        architecture,
        points,
        targets,
    )


def test_binary_inversion_schedule():
    curve = LEGACY_CURVE

    encoding = PointEncoding(curve)

    points = (
        INFINITY,
        (5, 1),
        (6, 3),
    )

    validate_doubler(
        curve,
        "exact_mcx",
        points,
        (0, encoding.max_encoding),
        schedule="binary",
    )


def test_invalid_arguments():
    encoding = PointEncoding(
        LEGACY_CURVE
    )

    with pytest.raises(TypeError):
        PointDoublingLayout(None)

    with pytest.raises(ValueError):
        PointDoublingLayout(
            encoding,
            "unsupported",
        )

    with pytest.raises(ValueError):
        PointDoublingLayout(
            encoding,
            schedule="unsupported",
        )

    with pytest.raises(TypeError):
        build_ec_point_doubler(None)

    with pytest.raises(ValueError):
        build_ec_point_doubler(
            LEGACY_CURVE,
            "unsupported",
        )