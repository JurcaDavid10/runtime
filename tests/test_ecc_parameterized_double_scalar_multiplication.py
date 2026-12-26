"""Validation of parameterized reversible ECC double-scalar multiplication."""

import numpy as np
import pytest

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import PointEncoding

from ecc_parameterized_complete_addition import COMPOSITIONS

from ecc_parameterized_scalar_multiplication import (
    ScalarMultiplicationLayout,
)

from ecc_parameterized_double_scalar_multiplication import (
    DoubleScalarMultiplicationLayout,
    precompute_double_scalar_addends,
    build_ec_double_scalar_multiplier,
)

from ecc_parameterized_hierarchical_validation import (
    simulate_hierarchical_monomial,
)

from parameterized_modular_arithmetic import ARCHITECTURES


TOLERANCE = 1e-10

REFERENCE_CURVES = [
    PrimeFieldCurve(5, 2, 1),
    PrimeFieldCurve(7, 1, 0),
    PrimeFieldCurve(17, 2, 2),
    PrimeFieldCurve(257, 2, 18),
]

SMALL_CASES = [
    (
        PrimeFieldCurve(5, 2, 1),
        (0, 1),
        (0, 4),
        2,
        1,
    ),
    (
        PrimeFieldCurve(7, 1, 0),
        (1, 3),
        (0, 0),
        1,
        2,
    ),
]


def check_double_accumulation(
    curve,
    circuit,
    base_g,
    base_q,
    k_bits,
    ell_bits,
    architecture,
    composition="controlled_copy",
):
    """Validate all inputs in the bounded double-scalar domain."""

    encoding = PointEncoding(curve)

    layout = DoubleScalarMultiplicationLayout(
        encoding,
        k_bits,
        ell_bits,
        architecture,
        "factorized",
        composition,
    )

    assert circuit.num_qubits == layout.num_qubits

    assert circuit.num_clbits == 0

    assert circuit.size() == (
        circuit.metadata["active_stages"]
        + circuit.metadata["constant_load_x_count"]
    )

    assert (
        circuit.metadata["k_active_stages"]
        + circuit.metadata["ell_active_stages"]
        == circuit.metadata["active_stages"]
    )

    assert (
        circuit.metadata["k_identity_stages"]
        + circuit.metadata["ell_identity_stages"]
        == circuit.metadata["identity_stages"]
    )

    assert (
        circuit.metadata["k_constant_load_x_count"]
        + circuit.metadata["ell_constant_load_x_count"]
        == circuit.metadata["constant_load_x_count"]
    )

    inputs = []
    expected = []

    for k in range(1 << k_bits):
        for ell in range(1 << ell_bits):
            scalar_value = (
                (k << layout.k_offset)
                | (ell << layout.ell_offset)
            )

            displacement = curve.point_add(
                curve.scalar_mul(k, base_g),
                curve.scalar_mul(ell, base_q),
            )

            for initial in curve.enumerate_points():
                result = curve.point_add(
                    initial,
                    displacement,
                )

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

    inputs = np.asarray(
        inputs,
        dtype=object,
    )

    expected = np.asarray(
        expected,
        dtype=object,
    )

    outputs, phases = simulate_hierarchical_monomial(
        circuit,
        inputs,
    )

    # Comparing the entire packed state validates both
    # scalar registers and every temporary qubit.
    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    # Exact phase preservation is required on the valid
    # canonical input domain.
    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )

    return inputs, outputs, phases


@pytest.mark.parametrize("curve", REFERENCE_CURVES)
def test_precomputed_double_scalar_addends(curve):
    base_g = next(
        point
        for point in curve.enumerate_points()
        if point is not INFINITY
    )

    base_q = curve.point_neg(base_g)

    default_g, default_q = (
        precompute_double_scalar_addends(
            curve,
            base_g,
            base_q,
        )
    )

    expected_g_width = max(
        1,
        (curve.point_order(base_g) - 1).bit_length(),
    )

    expected_q_width = max(
        1,
        (curve.point_order(base_q) - 1).bit_length(),
    )

    assert len(default_g) == expected_g_width

    assert len(default_q) == expected_q_width

    explicit_g, explicit_q = (
        precompute_double_scalar_addends(
            curve,
            base_g,
            base_q,
            k_bits=2,
            ell_bits=3,
        )
    )

    assert explicit_g == tuple(
        curve.scalar_mul(1 << bit, base_g)
        for bit in range(2)
    )

    assert explicit_q == tuple(
        curve.scalar_mul(1 << bit, base_q)
        for bit in range(3)
    )


@pytest.mark.parametrize("architecture", ARCHITECTURES)
@pytest.mark.parametrize("composition", COMPOSITIONS)
def test_double_scalar_layout(
    architecture,
    composition,
):
    curve = PrimeFieldCurve(257, 2, 18)

    encoding = PointEncoding(curve)

    layout = DoubleScalarMultiplicationLayout(
        encoding,
        3,
        5,
        architecture,
        "factorized",
        composition,
    )

    single_layout = ScalarMultiplicationLayout(
        encoding,
        8,
        architecture,
        "factorized",
        composition,
    )

    redistributed = DoubleScalarMultiplicationLayout(
        encoding,
        2,
        6,
        architecture,
        "factorized",
        composition,
    )

    assert layout.scalar_bits == 8

    assert (
        layout.arithmetic_width
        == single_layout.arithmetic_width
    )

    assert (
        layout.num_qubits
        == single_layout.num_qubits
    )

    assert (
        layout.num_qubits
        == layout.arithmetic_width + 8
    )

    assert layout.k_offset == layout.arithmetic_width

    assert layout.ell_offset == layout.k_offset + 3

    assert len(layout.k_qubits) == 3

    assert len(layout.ell_qubits) == 5

    assert not (
        set(layout.k_qubits)
        & set(layout.ell_qubits)
    )

    assert (
        layout.k_qubits + layout.ell_qubits
        == single_layout.scalar_qubits
    )

    assert (
        redistributed.num_qubits
        == layout.num_qubits
    )


def test_default_builder_widths():
    curve = PrimeFieldCurve(5, 2, 1)

    base_g = (0, 1)
    base_q = INFINITY

    circuit = build_ec_double_scalar_multiplier(
        curve,
        base_g,
        base_q,
    )

    assert circuit.metadata["k_bits"] == 3

    assert circuit.metadata["ell_bits"] == 1

    assert circuit.metadata["scalar_bits"] == 4

    assert circuit.metadata["base_g_order"] == 7

    assert circuit.metadata["base_q_order"] == 1

    assert circuit.metadata["k_active_stages"] == 3

    assert circuit.metadata["ell_active_stages"] == 0

    assert circuit.metadata[
        "ell_skipped_identity_stages"
    ] == 1


@pytest.mark.parametrize(
    "curve,base_g,base_q,k_bits,ell_bits",
    SMALL_CASES,
)
@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_exhaustive_double_scalar_domain(
    curve,
    base_g,
    base_q,
    k_bits,
    ell_bits,
    architecture,
):
    circuit = build_ec_double_scalar_multiplier(
        curve,
        base_g,
        base_q,
        k_bits,
        ell_bits,
        architecture,
    )

    check_double_accumulation(
        curve,
        circuit,
        base_g,
        base_q,
        k_bits,
        ell_bits,
        architecture,
    )


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_candidate_copy_double_scalar(architecture):
    curve = PrimeFieldCurve(5, 2, 1)

    base_g = (0, 1)

    base_q = curve.scalar_mul(
        2,
        base_g,
    )

    circuit = build_ec_double_scalar_multiplier(
        curve,
        base_g,
        base_q,
        1,
        1,
        architecture,
        composition="candidate_copy",
    )

    check_double_accumulation(
        curve,
        circuit,
        base_g,
        base_q,
        1,
        1,
        architecture,
        composition="candidate_copy",
    )


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_identity_stage_policy_equivalence(architecture):
    curve = PrimeFieldCurve(7, 1, 0)

    base_g = (0, 0)
    base_q = INFINITY

    k_bits = 2
    ell_bits = 1

    dense = build_ec_double_scalar_multiplier(
        curve,
        base_g,
        base_q,
        k_bits,
        ell_bits,
        architecture,
        stage_policy="dense",
    )

    compact = build_ec_double_scalar_multiplier(
        curve,
        base_g,
        base_q,
        k_bits,
        ell_bits,
        architecture,
        stage_policy="skip_identity",
    )

    assert dense.metadata["active_stages"] == 3

    assert compact.metadata["active_stages"] == 1

    assert compact.metadata["k_active_stages"] == 1

    assert compact.metadata["ell_active_stages"] == 0

    assert compact.metadata[
        "k_skipped_identity_stages"
    ] == 1

    assert compact.metadata[
        "ell_skipped_identity_stages"
    ] == 1

    assert compact.metadata[
        "skipped_identity_stages"
    ] == 2

    assert dense.num_qubits == compact.num_qubits

    assert compact.size() < dense.size()

    _, dense_outputs, dense_phases = (
        check_double_accumulation(
            curve,
            dense,
            base_g,
            base_q,
            k_bits,
            ell_bits,
            architecture,
        )
    )

    _, compact_outputs, compact_phases = (
        check_double_accumulation(
            curve,
            compact,
            base_g,
            base_q,
            k_bits,
            ell_bits,
            architecture,
        )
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

    circuit = build_ec_double_scalar_multiplier(
        curve,
        INFINITY,
        INFINITY,
        k_bits=2,
        ell_bits=3,
    )

    assert circuit.size() == 0

    assert circuit.metadata["active_stages"] == 0

    assert circuit.metadata["identity_stages"] == 5

    assert circuit.metadata[
        "skipped_identity_stages"
    ] == 5

    assert circuit.metadata[
        "constant_load_x_count"
    ] == 0

    check_double_accumulation(
        curve,
        circuit,
        INFINITY,
        INFINITY,
        2,
        3,
        "exact_mcx",
    )


@pytest.mark.parametrize(
    "relationship",
    ["equal", "opposite"],
)
def test_base_relationships(relationship):
    curve = PrimeFieldCurve(5, 2, 1)

    base_g = (0, 1)

    base_q = (
        base_g
        if relationship == "equal"
        else curve.point_neg(base_g)
    )

    circuit = build_ec_double_scalar_multiplier(
        curve,
        base_g,
        base_q,
        2,
        1,
    )

    check_double_accumulation(
        curve,
        circuit,
        base_g,
        base_q,
        2,
        1,
        "exact_mcx",
    )


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_double_scalar_inverse_round_trip(architecture):
    curve = PrimeFieldCurve(5, 2, 1)

    base_g = (0, 1)

    base_q = curve.scalar_mul(
        2,
        base_g,
    )

    circuit = build_ec_double_scalar_multiplier(
        curve,
        base_g,
        base_q,
        1,
        1,
        architecture,
    )

    inputs, outputs, phases = (
        check_double_accumulation(
            curve,
            circuit,
            base_g,
            base_q,
            1,
            1,
            architecture,
        )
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

    base_g = (0, 1)
    base_q = (0, 4)

    encoding = PointEncoding(curve)

    with pytest.raises(ValueError):
        DoubleScalarMultiplicationLayout(
            encoding,
            0,
            2,
        )

    with pytest.raises(ValueError):
        DoubleScalarMultiplicationLayout(
            encoding,
            2,
            0,
        )

    with pytest.raises(TypeError):
        DoubleScalarMultiplicationLayout(
            encoding,
            True,
            2,
        )

    with pytest.raises(TypeError):
        DoubleScalarMultiplicationLayout(
            encoding,
            2,
            1.5,
        )

    with pytest.raises(ValueError):
        build_ec_double_scalar_multiplier(
            curve,
            base_g,
            base_q,
            0,
            2,
        )

    with pytest.raises(TypeError):
        build_ec_double_scalar_multiplier(
            curve,
            base_g,
            base_q,
            2,
            True,
        )

    with pytest.raises(ValueError):
        build_ec_double_scalar_multiplier(
            curve,
            (curve.p, 0),
            base_q,
            2,
            2,
        )

    with pytest.raises(ValueError):
        build_ec_double_scalar_multiplier(
            curve,
            base_g,
            (curve.p, 0),
            2,
            2,
        )

    with pytest.raises(ValueError):
        build_ec_double_scalar_multiplier(
            curve,
            base_g,
            base_q,
            2,
            2,
            stage_policy="unsupported",
        )