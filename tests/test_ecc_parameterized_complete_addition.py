"""Validation of complete parameterized reversible ECC addition."""

import itertools

import numpy as np
import pytest

from qiskit import QuantumCircuit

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

from ecc_parameterized_complete_addition import (
    COMPOSITIONS,
    CompleteAdditionLayout,
    _append_selected_output,
    build_complete_ec_point_adder,
)

from ecc_complete_addition import (
    build_complete_ec_point_adder_17,
    build_optimized_complete_ec_point_adder_17,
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


def sampled_case_pairs(curve):
    """Construct representative pairs for each group-law branch."""

    finite = [
        point
        for point in curve.enumerate_points()
        if point is not INFINITY
    ]

    anchor = finite[0]

    pairs = [
        (INFINITY, INFINITY),
        (INFINITY, anchor),
        (anchor, INFINITY),
    ]

    ordinary = next(
        (
            point
            for point in finite
            if point[1] != 0
        ),
        None,
    )

    if ordinary is not None:
        pairs.extend([
            (ordinary, ordinary),
            (
                ordinary,
                curve.point_neg(ordinary),
            ),
        ])

    general = next(
        (
            (first, second)
            for first in finite
            for second in finite
            if first[0] != second[0]
        ),
        None,
    )

    if general is not None:
        pairs.append(general)

        pairs.append(
            (general[1], general[0])
        )

    for point in finite:
        if point[1] == 0:
            pairs.append(
                (point, point)
            )

    return tuple(
        dict.fromkeys(pairs)
    )


def encode_input(
    encoding,
    layout,
    first,
    second,
    target,
):
    return (
        encoding.encode(first)
        | (
            encoding.encode(second)
            << layout.q_offset
        )
        | (target << layout.output_offset)
    )


def validate_complete_adder(
    curve,
    architecture,
    pairs,
    targets,
    schedule="factorized",
    composition="controlled_copy",
    verify_inverse=False,
):
    encoding = PointEncoding(curve)

    layout = CompleteAdditionLayout(
        encoding,
        architecture,
        schedule,
        composition,
    )

    circuit = build_complete_ec_point_adder(
        curve,
        architecture,
        schedule,
        composition,
    )

    assert circuit.num_qubits == layout.num_qubits
    assert circuit.num_clbits == 0

    assert (
        circuit.metadata["composition"]
        == composition
    )

    inputs = []
    expected = []

    for first, second in pairs:
        encoded_sum = encoding.encode(
            curve.point_add(first, second)
        )

        for target in targets:
            inputs.append(
                encode_input(
                    encoding,
                    layout,
                    first,
                    second,
                    target,
                )
            )

            expected.append(
                encode_input(
                    encoding,
                    layout,
                    first,
                    second,
                    target ^ encoded_sum,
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

    # Correct group-law result and XOR semantics.

    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    # Preserve both input points.

    input_mask = (
        1 << layout.output_offset
    ) - 1

    np.testing.assert_array_equal(
        outputs & input_mask,
        inputs & input_mask,
    )

    # Clear all case flags and arithmetic workspace.

    assert all(
        int(state) >> layout.case_offset == 0
        for state in outputs
    )

    assert len(set(map(int, outputs))) == len(inputs)

    # Phase correctness.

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

    return inputs, outputs


def validate_legacy_equivalence(
    architecture,
    curve,
    inputs,
    outputs,
):
    encoding = PointEncoding(curve)

    layout = CompleteAdditionLayout(
        encoding,
        architecture,
    )

    if architecture == "exact_mcx":
        legacy = (
            build_complete_ec_point_adder_17()
        )

    else:
        legacy = (
            build_optimized_complete_ec_point_adder_17()
        )

    observed = {
        int(source): int(target)
        for source, target in zip(
            inputs,
            outputs,
        )
    }

    pairs = sampled_case_pairs(curve)

    legacy_inputs = np.asarray(
        [
            encode_input(
                encoding,
                layout,
                first,
                second,
                target,
            )
            for first, second in pairs
            for target in (
                0,
                encoding.max_encoding,
            )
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
        legacy_phases,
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

    direct = CompleteAdditionLayout(
        encoding,
        architecture,
        composition="controlled_copy",
    )

    candidate = CompleteAdditionLayout(
        encoding,
        architecture,
        composition="candidate_copy",
    )

    point_bits = encoding.point_bits

    assert direct.p_offset == 0

    assert direct.q_offset == point_bits

    assert direct.output_offset == 2 * point_bits

    assert direct.case_offset == 3 * point_bits

    assert direct.case_bits == 6

    assert direct.candidate_bits == 0

    assert candidate.candidate_bits == point_bits

    assert (
        direct.workspace_bits
        == candidate.workspace_bits
    )

    assert (
        candidate.num_qubits
        - direct.num_qubits
        == point_bits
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
    encoding = PointEncoding(curve)

    points = tuple(
        curve.enumerate_points()
    )

    pairs = tuple(
        itertools.product(
            points,
            repeat=2,
        )
    )

    inputs, outputs = validate_complete_adder(
        curve,
        architecture,
        pairs,
        (
            0,
            encoding.max_encoding,
        ),
        verify_inverse=(
            curve.p == 5
            or curve == ZERO_Y_CURVE
        ),
    )

    if curve == LEGACY_CURVE:
        validate_legacy_equivalence(
            architecture,
            curve,
            inputs,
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
def test_sampled_large_field_cases(
    curve,
    architecture,
):
    encoding = PointEncoding(curve)

    pairs = sampled_case_pairs(curve)

    # Use a nonzero output to verify XOR semantics
    # simultaneously with the mathematical result.

    validate_complete_adder(
        curve,
        architecture,
        pairs,
        (encoding.max_encoding,),
    )


@pytest.mark.parametrize(
    "architecture",
    ARCHITECTURES,
)
@pytest.mark.parametrize(
    "curve",
    [
        PrimeFieldCurve(5, 2, 1),
        ZERO_Y_CURVE,
    ],
    ids=curve_id,
)
def test_composition_equivalence(
    curve,
    architecture,
):
    encoding = PointEncoding(curve)

    pairs = sampled_case_pairs(curve)

    targets = (
        0,
        encoding.max_encoding,
    )

    _, candidate_outputs = (
        validate_complete_adder(
            curve,
            architecture,
            pairs,
            targets,
            composition="candidate_copy",
        )
    )

    _, controlled_outputs = (
        validate_complete_adder(
            curve,
            architecture,
            pairs,
            targets,
            composition="controlled_copy",
        )
    )

    np.testing.assert_array_equal(
        candidate_outputs,
        controlled_outputs,
    )


def test_binary_schedule():
    curve = LEGACY_CURVE

    validate_complete_adder(
        curve,
        "exact_mcx",
        sampled_case_pairs(curve),
        (0,),
        schedule="binary",
    )


@pytest.mark.parametrize(
    "invalid_interaction",
    [
        "output_read",
        "duplicate_write",
        "missing_write",
    ],
)
def test_controlled_copy_contract_rejection(
    invalid_interaction,
):
    formula = QuantumCircuit(3)

    if invalid_interaction == "output_read":
        formula.cx(2, 0)

    elif invalid_interaction == "duplicate_write":
        formula.cx(0, 2)
        formula.cx(1, 2)

    else:
        formula.x(0)

    destination = QuantumCircuit(4)

    with pytest.raises(ValueError):
        _append_selected_output(
            destination,
            formula,
            mapping=[0, 1, 2],
            control=3,
            output_offset=2,
            output_bits=1,
        )

    # Ensure no partial transformation was applied.

    assert destination.size() == 0


def test_invalid_arguments():
    encoding = PointEncoding(
        LEGACY_CURVE
    )

    for argument in (
        {"architecture": "unsupported"},
        {"schedule": "unsupported"},
        {"composition": "unsupported"},
    ):
        with pytest.raises(ValueError):
            CompleteAdditionLayout(
                encoding,
                **argument,
            )

    with pytest.raises(TypeError):
        CompleteAdditionLayout(None)

    with pytest.raises(TypeError):
        build_complete_ec_point_adder(None)