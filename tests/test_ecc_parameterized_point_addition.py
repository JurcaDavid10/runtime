"""Correctness tests for parameterized reversible affine addition."""

import itertools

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

from ecc_parameterized_point_addition import (
    PointAdditionLayout,
    build_ec_point_adder,
)

from ecc_point_addition import (
    build_ec_point_adder_17,
    build_optimized_ec_point_adder_17,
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


def curve_id(curve):
    return f"p{curve.p}-a{curve.a}-b{curve.b}"


def affine_reference(curve, first, second):
    """Classical affine formula with a zero-inverse extension."""

    x1, y1 = first
    x2, y2 = second

    modulus = curve.p

    denominator = (
        x2 - x1
    ) % modulus

    numerator = (
        y2 - y1
    ) % modulus

    reciprocal = (
        pow(denominator, -1, modulus)
        if denominator != 0
        else 0
    )

    slope = (
        numerator * reciprocal
    ) % modulus

    x3 = (
        slope**2 - x1 - x2
    ) % modulus

    y3 = (
        slope * (x1 - x3) - y1
    ) % modulus

    return x3, y3


def encode_coordinates(point, n):
    x, y = point

    return x | (y << n)


def encode_input(
    first,
    second,
    target,
    layout,
):
    n = layout.field_bits

    return (
        encode_coordinates(first, n)
        | (
            encode_coordinates(second, n)
            << layout.q_offset
        )
        | (target << layout.output_offset)
    )


def validate_adder(
    curve,
    architecture,
    pairs,
    targets,
    schedule="factorized",
    verify_inverse=False,
):
    encoding = PointEncoding(curve)

    layout = PointAdditionLayout(
        encoding,
        architecture,
        schedule,
    )

    circuit = build_ec_point_adder(
        curve,
        architecture,
        schedule,
    )

    assert circuit.num_qubits == layout.num_qubits
    assert circuit.num_clbits == 0

    assert circuit.metadata["hierarchical"] is True

    inputs = []
    expected = []

    for first, second in pairs:
        result = affine_reference(
            curve,
            first,
            second,
        )

        # Independently confirm the group operation
        # on its valid mathematical domain.

        if (
            curve.is_on_curve(first)
            and curve.is_on_curve(second)
            and first[0] != second[0]
        ):
            assert (
                curve.point_add(first, second)
                == result
            )

        encoded_result = encode_coordinates(
            result,
            layout.field_bits,
        )

        for target in targets:
            inputs.append(
                encode_input(
                    first,
                    second,
                    target,
                    layout,
                )
            )

            expected.append(
                encode_input(
                    first,
                    second,
                    target ^ encoded_result,
                    layout,
                )
            )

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

    # Complete-register comparison checks arithmetic,
    # input preservation, XOR and workspace cleanup.

    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    input_mask = (
        1 << layout.output_offset
    ) - 1

    np.testing.assert_array_equal(
        outputs & input_mask,
        inputs & input_mask,
    )

    assert all(
        int(state) >> layout.workspace_offset == 0
        for state in outputs
    )

    assert len(set(map(int, outputs))) == len(inputs)

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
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

    return layout, inputs, outputs


def validate_legacy_equivalence(
    architecture,
    curve,
    layout,
    pairs,
    targets,
    inputs,
    outputs,
):
    """Compare selected valid F17 cases to the legacy kernel."""

    if architecture == "exact_mcx":
        legacy = build_ec_point_adder_17()

    else:
        legacy = (
            build_optimized_ec_point_adder_17()
        )

    observed = {
        int(source): int(target)
        for source, target in zip(
            inputs,
            outputs,
        )
    }

    selected_pairs = [
        (first, second)
        for first, second in pairs
        if (
            curve.is_on_curve(first)
            and curve.is_on_curve(second)
            and first[0] != second[0]
        )
    ][:8]

    legacy_inputs = np.asarray(
        [
            encode_input(
                first,
                second,
                target,
                layout,
            )
            for first, second in selected_pairs
            for target in targets
        ],
        dtype=object,
    )

    legacy_outputs, legacy_phases = (
        simulate_monomial(
            legacy,
            legacy_inputs,
        )
    )

    expected = np.asarray(
        [
            observed[int(state)]
            for state in legacy_inputs
        ],
        dtype=object,
    )

    np.testing.assert_array_equal(
        legacy_outputs,
        expected,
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
    layout = PointAdditionLayout(
        PointEncoding(curve),
        architecture,
    )

    n = curve.field_bits

    assert layout.field_bits == n
    assert layout.coordinate_pair_bits == 2 * n

    assert layout.p_offset == 0
    assert layout.q_offset == 2 * n
    assert layout.output_offset == 4 * n
    assert layout.workspace_offset == 6 * n

    assert (
        layout.arithmetic_workspace_bits
        == 5 * n
    )

    assert (
        layout.history_bits
        == n * len(layout.addition_chain)
    )

    if architecture == "exact_mcx":
        assert layout.work_bits == 0

    else:
        assert layout.work_bits == n + 3

    assert layout.num_qubits == (
        11 * n
        + layout.history_bits
        + 4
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
def test_exhaustive_small_field_pairs(
    curve,
    architecture,
):
    # Include every finite valid point, plus the
    # zero coordinate pair used by canonical infinity.

    coordinates = tuple(
        dict.fromkeys(
            [
                point
                for point in curve.enumerate_points()
                if point is not INFINITY
            ]
            + [(0, 0)]
        )
    )

    pairs = tuple(
        itertools.product(
            coordinates,
            repeat=2,
        )
    )

    targets = (
        0,
        (1 << (2 * curve.field_bits)) - 1,
    )

    layout, inputs, outputs = validate_adder(
        curve,
        architecture,
        pairs,
        targets,
        verify_inverse=(
            curve.p == 5
            or curve == ZERO_Y_CURVE
        ),
    )

    if curve == LEGACY_CURVE:
        validate_legacy_equivalence(
            architecture,
            curve,
            layout,
            pairs,
            targets,
            inputs,
            outputs,
        )


@pytest.mark.parametrize(
    "architecture",
    ARCHITECTURES,
)
def test_p5_exhaustive_coordinate_domain(
    architecture,
):
    curve = PrimeFieldCurve(5, 2, 1)

    coordinates = tuple(
        itertools.product(
            range(curve.p),
            repeat=2,
        )
    )

    pairs = tuple(
        itertools.product(
            coordinates,
            repeat=2,
        )
    )

    # Test all 5^4 coordinate combinations, including
    # off-curve points and equal-x inputs.

    assert len(pairs) == 625

    validate_adder(
        curve,
        architecture,
        pairs,
        (0,),
    )


def test_binary_schedule():
    curve = LEGACY_CURVE

    pairs = (
        ((5, 1), (6, 3)),
        ((5, 1), (5, 16)),
        ((0, 0), (6, 3)),
    )

    validate_adder(
        curve,
        "exact_mcx",
        pairs,
        (
            0,
            (1 << (2 * curve.field_bits)) - 1,
        ),
        schedule="binary",
    )


def test_invalid_arguments():
    encoding = PointEncoding(
        LEGACY_CURVE
    )

    with pytest.raises(TypeError):
        PointAdditionLayout(None)

    with pytest.raises(ValueError):
        PointAdditionLayout(
            encoding,
            "unsupported",
        )

    with pytest.raises(ValueError):
        PointAdditionLayout(
            encoding,
            schedule="unsupported",
        )

    with pytest.raises(TypeError):
        build_ec_point_adder(None)

    with pytest.raises(ValueError):
        build_ec_point_adder(
            LEGACY_CURVE,
            "unsupported",
        )