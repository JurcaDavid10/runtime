"""Validation of parameterized ECDLP preparation and oracle integration."""

import numpy as np
import pytest

from qiskit.quantum_info import Statevector

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
)

from ecc_parameterized_curve_selection import (
    SUPPORTED_MODULI,
    select_curve_case,
)

from ecc_parameterized_point_encoding import PointEncoding

from ecc_parameterized_complete_addition import COMPOSITIONS

from ecc_parameterized_double_scalar_multiplication import (
    DoubleScalarMultiplicationLayout,
)

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPProblem,
    ParameterizedECDLPRegisterLayout,
    build_parameterized_ecdlp_preparation,
    build_parameterized_ecdlp_stages,
)

from ecc_parameterized_hierarchical_validation import (
    simulate_hierarchical_monomial,
)

from parameterized_modular_arithmetic import ARCHITECTURES


TOLERANCE = 1e-10


@pytest.mark.parametrize("modulus", SUPPORTED_MODULI)
def test_problem_curve_selection(modulus):
    case = select_curve_case(modulus)

    problem = ParameterizedECDLPProblem(
        case.curve,
        case.generator,
        case.public_key,
    )

    assert (
        problem.subgroup_order
        == case.subgroup_order
    )

    assert (
        problem.group_order
        == case.group_order
    )

    assert problem.cofactor == 1

    assert (
        problem.scalar_bits
        == case.scalar_bits
    )

    assert (
        problem.public_key_order
        == case.subgroup_order
    )

    assert problem.curve.scalar_mul(
        case.reference_scalar,
        problem.generator,
    ) == problem.public_key


def test_problem_subgroup_membership():
    # This curve contains multiple distinct order-two
    # points. An order test alone cannot establish
    # actual membership in a generated subgroup.

    curve = PrimeFieldCurve(5, 4, 0)

    generator = (0, 0)

    outside = (1, 0)

    assert curve.point_order(generator) == 2

    assert curve.point_order(outside) == 2

    assert curve.scalar_mul(
        2,
        outside,
    ) is INFINITY

    with pytest.raises(
        ValueError,
        match="generator subgroup",
    ):
        ParameterizedECDLPProblem(
            curve,
            generator,
            outside,
        )


def test_problem_trivial_public_key():
    curve = PrimeFieldCurve(5, 2, 1)

    problem = ParameterizedECDLPProblem(
        curve,
        (0, 1),
        INFINITY,
    )

    assert problem.subgroup_order == 7

    assert problem.public_key_order == 1

    assert problem.scalar_bits == 3


@pytest.mark.parametrize("architecture", ARCHITECTURES)
@pytest.mark.parametrize("composition", COMPOSITIONS)
def test_register_layout(
    architecture,
    composition,
):
    case = select_curve_case(257)

    encoding = PointEncoding(
        case.curve
    )

    oracle_layout = DoubleScalarMultiplicationLayout(
        encoding,
        3,
        5,
        architecture,
        "factorized",
        composition,
    )

    layout = (
        ParameterizedECDLPRegisterLayout
        .from_double_scalar_layout(
            oracle_layout
        )
    )

    assert (
        layout.total_qubits
        == oracle_layout.num_qubits
    )

    assert (
        layout.arithmetic_width
        == oracle_layout.arithmetic_width
    )

    assert layout.k_bits == 3

    assert layout.ell_bits == 5

    assert layout.point_bits == 19

    assert (
        layout.k_qubits
        == oracle_layout.k_qubits
    )

    assert (
        layout.ell_qubits
        == oracle_layout.ell_qubits
    )

    assert (
        layout.infinity_qubit
        in layout.point_qubits
    )

    assert not (
        set(layout.workspace_qubits)
        & set(layout.point_qubits)
    )

    assert not (
        set(layout.k_qubits)
        & set(layout.ell_qubits)
    )

    all_qubits = (
        set(layout.point_qubits)
        | set(layout.workspace_qubits)
        | set(layout.scalar_qubits)
    )

    assert all_qubits == set(
        range(layout.total_qubits)
    )

    assert (
        layout.k_domain_size
        == 8
    )

    assert (
        layout.ell_domain_size
        == 32
    )


def test_preparation_structure():
    case = select_curve_case(257)

    oracle_layout = DoubleScalarMultiplicationLayout(
        PointEncoding(case.curve),
        3,
        5,
    )

    layout = (
        ParameterizedECDLPRegisterLayout
        .from_double_scalar_layout(
            oracle_layout
        )
    )

    circuit = (
        build_parameterized_ecdlp_preparation(
            layout
        )
    )

    assert circuit.num_qubits == layout.total_qubits

    assert circuit.num_clbits == 0

    assert dict(circuit.count_ops()) == {
        "x": 1,
        "h": 8,
    }

    x_qubits = []

    h_qubits = []

    for instruction in circuit.data:
        positions = [
            circuit.find_bit(qubit).index
            for qubit in instruction.qubits
        ]

        if instruction.operation.name == "x":
            x_qubits.extend(positions)

        elif instruction.operation.name == "h":
            h_qubits.extend(positions)

    assert x_qubits == [
        layout.infinity_qubit
    ]

    assert h_qubits == list(
        layout.scalar_qubits
    )

    assert not (
        set(x_qubits + h_qubits)
        & set(layout.workspace_qubits)
    )


def test_preparation_statevector():
    curve = PrimeFieldCurve(5, 2, 1)

    encoding = PointEncoding(curve)

    # Compact layout used solely for explicit statevector
    # validation. Include a nonzero accumulator offset
    # to independently verify the register mapping.

    layout = ParameterizedECDLPRegisterLayout(
        encoding=encoding,
        arithmetic_width=encoding.point_bits + 2,
        k_bits=1,
        ell_bits=2,
        accumulator_offset=1,
    )

    circuit = (
        build_parameterized_ecdlp_preparation(
            layout
        )
    )

    state = Statevector.from_instruction(
        circuit
    )

    expected = np.zeros(
        1 << layout.total_qubits,
        dtype=complex,
    )

    amplitude = 1.0 / np.sqrt(
        layout.k_domain_size
        * layout.ell_domain_size
    )

    for k in range(layout.k_domain_size):
        for ell in range(layout.ell_domain_size):
            index = (
                (
                    encoding.encode(INFINITY)
                    << layout.accumulator_offset
                )
                | (k << layout.k_offset)
                | (ell << layout.ell_offset)
            )

            expected[index] = amplitude

    np.testing.assert_allclose(
        state.data,
        expected,
        atol=TOLERANCE,
        rtol=0,
    )


def assert_oracle_action(stages, oracle=None):
    """Validate all prepared binary basis branches and their phases."""

    if oracle is None:
        oracle = stages.oracle

    layout = stages.layout

    encoding = layout.encoding

    inputs = []

    expected = []

    for k in range(layout.k_domain_size):
        for ell in range(layout.ell_domain_size):
            scalar_value = (
                (k << layout.k_offset)
                | (ell << layout.ell_offset)
            )

            result = stages.curve.double_scalar_mul(
                k,
                ell,
                stages.generator,
                stages.public_key,
            )

            inputs.append(
                (
                    encoding.encode(INFINITY)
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

    outputs, phases = (
        simulate_hierarchical_monomial(
            oracle,
            inputs,
        )
    )

    # Comparing the complete packed output also verifies
    # that the arithmetic workspace is clean and that
    # both scalar registers retain their original values.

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


@pytest.mark.parametrize("architecture", ARCHITECTURES)
@pytest.mark.parametrize("composition", COMPOSITIONS)
def test_real_oracle_integration(
    architecture,
    composition,
):
    case = select_curve_case(5)

    problem = ParameterizedECDLPProblem(
        case.curve,
        case.generator,
        case.public_key,
    )

    stages = build_parameterized_ecdlp_stages(
        problem,
        architecture,
        k_bits=2,
        ell_bits=1,
        composition=composition,
    )

    assert (
        stages.preparation.num_qubits
        == stages.oracle.num_qubits
        == stages.layout.total_qubits
    )

    assert stages.oracle.num_clbits == 0

    assert (
        stages.subgroup_order
        == case.subgroup_order
    )

    assert_oracle_action(stages)


def test_composite_subgroup_oracle():
    curve = PrimeFieldCurve(7, 1, 0)

    generator = (1, 3)

    public_key = curve.scalar_mul(
        2,
        generator,
    )

    problem = ParameterizedECDLPProblem(
        curve,
        generator,
        public_key,
    )

    assert problem.subgroup_order == 4

    assert problem.public_key_order == 2

    stages = build_parameterized_ecdlp_stages(
        problem,
        k_bits=1,
        ell_bits=2,
    )

    assert_oracle_action(stages)


def test_compact_pre_fourier_program():
    case = select_curve_case(5)

    problem = ParameterizedECDLPProblem(
        case.curve,
        case.generator,
        case.public_key,
    )

    stages = build_parameterized_ecdlp_stages(
        problem,
        k_bits=1,
        ell_bits=1,
    )

    circuit = stages.to_circuit()

    assert (
        circuit.num_qubits
        == stages.layout.total_qubits
    )

    assert circuit.num_clbits == 0

    assert (
        circuit.size()
        == stages.preparation.size() + 1
    )

    assert circuit.metadata[
        "hierarchical_oracle_calls"
    ] == 1

    assert circuit.metadata[
        "fourier_processing_attached"
    ] is False

    for actual, expected in zip(
        circuit.data[:-1],
        stages.preparation.data,
    ):
        assert (
            actual.operation.name
            == expected.operation.name
        )

        assert [
            circuit.find_bit(qubit).index
            for qubit in actual.qubits
        ] == [
            stages.preparation.find_bit(qubit).index
            for qubit in expected.qubits
        ]

    instruction = circuit.data[-1]

    assert instruction.operation.definition is not None

    assert [
        circuit.find_bit(qubit).index
        for qubit in instruction.qubits
    ] == list(
        range(stages.layout.total_qubits)
    )

    assert_oracle_action(
        stages,
        oracle=instruction.operation.definition,
    )


def test_default_width_public_infinity():
    curve = PrimeFieldCurve(5, 2, 1)

    problem = ParameterizedECDLPProblem(
        curve,
        (0, 1),
        INFINITY,
    )

    stages = build_parameterized_ecdlp_stages(
        problem
    )

    # Both scalar registers must use the generator
    # subgroup width, even though Q has order one.

    assert stages.layout.k_bits == 3

    assert stages.layout.ell_bits == 3

    assert stages.oracle.metadata[
        "ell_active_stages"
    ] == 0

    assert stages.oracle.metadata[
        "ell_skipped_identity_stages"
    ] == 3

    assert stages.oracle.metadata[
        "k_active_stages"
    ] == 3


def test_invalid_configuration():
    curve = PrimeFieldCurve(5, 2, 1)

    encoding = PointEncoding(curve)

    problem = ParameterizedECDLPProblem(
        curve,
        (0, 1),
        (0, 4),
    )

    with pytest.raises(TypeError):
        ParameterizedECDLPProblem(
            None,
            (0, 1),
            (0, 4),
        )

    with pytest.raises(ValueError):
        ParameterizedECDLPProblem(
            curve,
            INFINITY,
            (0, 1),
        )

    with pytest.raises(ValueError):
        ParameterizedECDLPProblem(
            curve,
            (curve.p, 0),
            (0, 1),
        )

    with pytest.raises(ValueError):
        ParameterizedECDLPProblem(
            curve,
            (0, 1),
            (curve.p, 0),
        )

    with pytest.raises(ValueError):
        ParameterizedECDLPRegisterLayout(
            encoding,
            1,
            2,
            2,
        )

    with pytest.raises(ValueError):
        ParameterizedECDLPRegisterLayout(
            encoding,
            encoding.point_bits,
            0,
            2,
        )

    with pytest.raises(TypeError):
        ParameterizedECDLPRegisterLayout(
            encoding,
            encoding.point_bits,
            2,
            True,
        )

    with pytest.raises(ValueError):
        build_parameterized_ecdlp_stages(
            problem,
            k_bits=0,
        )

    with pytest.raises(TypeError):
        build_parameterized_ecdlp_stages(
            problem,
            ell_bits=True,
        )

    with pytest.raises(ValueError):
        build_parameterized_ecdlp_stages(
            problem,
            stage_policy="unsupported",
        )