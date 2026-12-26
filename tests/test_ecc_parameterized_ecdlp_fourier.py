"""Validation of parameterized ECDLP Fourier integration."""

from collections import Counter

import numpy as np
import pytest

from qiskit import QuantumCircuit

from qiskit.quantum_info import (
    Operator,
    Statevector,
)

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPProblem,
    ParameterizedECDLPRegisterLayout,
    build_parameterized_ecdlp_preparation,
)

from ecc_parameterized_ecdlp_fourier import (
    FOURIER_LEAF_GATES,
    ParameterizedECDLPFourierProgram,
    expected_fourier_gate_counts,
    build_parameterized_scalar_fourier_stage,
    build_parameterized_ecdlp_fourier_stage,
    attach_parameterized_ecdlp_fourier,
    build_parameterized_ecdlp_fourier_program,
)


def negative_fourier_matrix(domain_size):
    """Independent mathematical inverse QFT matrix."""

    indices = np.arange(
        domain_size,
        dtype=np.float64,
    )

    return (
        np.exp(
            -2j
            * np.pi
            * np.outer(indices, indices)
            / domain_size
        )
        / np.sqrt(domain_size)
    )


def count_fourier_source_operations(circuit):
    """Recursively count Fourier source leaf operations."""

    counts = Counter()

    def visit(block):
        for instruction in block.data:
            operation = instruction.operation

            if operation.name in FOURIER_LEAF_GATES:
                counts[operation.name] += 1
            else:
                definition = operation.definition

                if definition is None:
                    raise ValueError(
                        f"Unexpected Fourier gate: {operation.name}"
                    )

                visit(definition)

    visit(circuit)

    return dict(counts)


# ============================================================
# INDEPENDENT FOURIER MATRIX VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "k_bits,ell_bits",
    (
        (1, 1),
        (1, 3),
        (2, 3),
        (3, 2),
        (4, 1),
    ),
)
def test_independent_scalar_fourier_matrix(
    k_bits,
    ell_bits,
):
    circuit = (
        build_parameterized_scalar_fourier_stage(
            k_bits,
            ell_bits,
        )
    )

    k_domain = 1 << k_bits
    ell_domain = 1 << ell_bits

    # Qiskit places the first scalar in the
    # least-significant qubits.
    expected = np.kron(
        negative_fourier_matrix(ell_domain),
        negative_fourier_matrix(k_domain),
    )

    actual = Operator(circuit).data

    np.testing.assert_allclose(
        actual,
        expected,
        atol=1e-10,
        rtol=0,
    )


# ============================================================
# FOURIER SOURCE RESOURCE VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "k_bits,ell_bits",
    (
        (1, 1),
        (2, 4),
        (5, 5),
        (9, 10),
    ),
)
def test_fourier_source_gate_counts(
    k_bits,
    ell_bits,
):
    circuit = (
        build_parameterized_scalar_fourier_stage(
            k_bits,
            ell_bits,
        )
    )

    expected = expected_fourier_gate_counts(
        k_bits,
        ell_bits,
    )

    measured = (
        count_fourier_source_operations(
            circuit
        )
    )

    assert measured == expected

    assert measured.get("h", 0) == (
        k_bits + ell_bits
    )

    assert measured.get("cp", 0) == (
        k_bits * (k_bits - 1) // 2
        + ell_bits * (ell_bits - 1) // 2
    )

    assert measured.get("swap", 0) == (
        k_bits // 2
        + ell_bits // 2
    )


# ============================================================
# FULL REGISTER MAPPING
# ============================================================

@pytest.mark.parametrize(
    "k_bits,ell_bits",
    (
        (1, 2),
        (5, 5),
        (9, 10),
    ),
)
def test_parameterized_fourier_register_mapping(
    k_bits,
    ell_bits,
):
    curve = PrimeFieldCurve(
        257,
        2,
        18,
    )

    encoding = PointEncoding(curve)

    layout = ParameterizedECDLPRegisterLayout(
        encoding=encoding,
        arithmetic_width=encoding.point_bits + 23,
        k_bits=k_bits,
        ell_bits=ell_bits,
        accumulator_offset=3,
    )

    stage = (
        build_parameterized_ecdlp_fourier_stage(
            layout
        )
    )

    scalar = (
        build_parameterized_scalar_fourier_stage(
            k_bits,
            ell_bits,
        )
    )

    mapping = (
        list(layout.k_qubits)
        + list(layout.ell_qubits)
    )

    assert stage.num_qubits == layout.total_qubits

    assert stage.num_clbits == 0

    assert stage.size() == scalar.size()

    arithmetic = set(
        range(layout.arithmetic_width)
    )

    for actual, expected in zip(
        stage.data,
        scalar.data,
    ):
        actual_positions = [
            stage.find_bit(qubit).index
            for qubit in actual.qubits
        ]

        expected_positions = [
            mapping[
                scalar.find_bit(qubit).index
            ]
            for qubit in expected.qubits
        ]

        assert actual_positions == expected_positions

        assert not (
            set(actual_positions)
            & arithmetic
        )

        assert (
            actual.operation.name
            == expected.operation.name
        )

        assert (
            actual.operation.params
            == expected.operation.params
        )

    assert stage.metadata[
        "additional_qubits"
    ] == 0

    assert stage.metadata[
        "arithmetic_registers_untouched"
    ] is True


# ============================================================
# COMPACT END-TO-END QUANTUM VALIDATION
# ============================================================

def test_compact_oracle_fourier_distribution():
    """Compare actual Fourier gates with direct Fourier amplitudes.

    A compact truth-table oracle is used only for validation.

    This is not a production arithmetic oracle and does not
    simulate its full arithmetic workspace.
    """

    curve = PrimeFieldCurve(5, 2, 1)

    generator = (0, 1)

    public_key = curve.scalar_mul(
        2,
        generator,
    )

    encoding = PointEncoding(curve)

    layout = ParameterizedECDLPRegisterLayout(
        encoding=encoding,
        arithmetic_width=encoding.point_bits,
        k_bits=1,
        ell_bits=2,
    )

    k_domain = 1 << layout.k_bits

    ell_domain = 1 << layout.ell_bits

    scalar_qubits = (
        list(layout.k_qubits)
        + list(layout.ell_qubits)
    )

    point_qubits = list(
        layout.point_qubits
    )

    infinity_encoding = encoding.encode(
        INFINITY
    )

    preparation = (
        build_parameterized_ecdlp_preparation(
            layout
        )
    )

    oracle = QuantumCircuit(
        layout.total_qubits
    )

    labels = np.zeros(
        (k_domain, ell_domain),
        dtype=np.int64,
    )

    for k in range(k_domain):
        for ell in range(ell_domain):

            point = curve.double_scalar_mul(
                k,
                ell,
                generator,
                public_key,
            )

            encoded = encoding.encode(point)

            labels[k, ell] = encoded

            control_value = (
                k | (ell << layout.k_bits)
            )

            zero_controls = [
                qubit
                for bit, qubit in enumerate(
                    scalar_qubits
                )
                if not (
                    (control_value >> bit) & 1
                )
            ]

            if zero_controls:
                oracle.x(zero_controls)

            difference = (
                encoded ^ infinity_encoding
            )

            for bit, target in enumerate(
                point_qubits
            ):
                if (difference >> bit) & 1:
                    oracle.mcx(
                        scalar_qubits,
                        target,
                    )

            if zero_controls:
                oracle.x(zero_controls)

    circuit = preparation.copy()

    circuit.compose(
        oracle,
        inplace=True,
    )

    circuit.compose(
        build_parameterized_ecdlp_fourier_stage(
            layout
        ),
        inplace=True,
        copy=False,
    )

    state = Statevector.from_instruction(
        circuit
    )

    measured = (
        state.probabilities(
            qargs=scalar_qubits,
        )
        .reshape(ell_domain, k_domain)
        .T
    )

    # Independent direct summation of Fourier amplitudes,
    # grouped by orthogonal encoded output points.
    expected = np.zeros(
        (k_domain, ell_domain),
        dtype=np.float64,
    )

    for u in range(k_domain):
        for v in range(ell_domain):

            amplitudes = {}

            for k in range(k_domain):
                for ell in range(ell_domain):

                    label = int(labels[k, ell])

                    angle = -2j * np.pi * (
                        k * u / k_domain
                        + ell * v / ell_domain
                    )

                    amplitude = (
                        np.exp(angle)
                        / (k_domain * ell_domain)
                    )

                    amplitudes[label] = (
                        amplitudes.get(label, 0j)
                        + amplitude
                    )

            expected[u, v] = sum(
                abs(amplitude) ** 2
                for amplitude in amplitudes.values()
            )

    np.testing.assert_allclose(
        measured,
        expected,
        atol=1e-10,
        rtol=0,
    )

    assert measured.sum() == pytest.approx(
        1.0,
        abs=1e-12,
    )


# ============================================================
# REAL REVERSIBLE ORACLE INTEGRATION
# ============================================================

@pytest.fixture(scope="module")
def real_program():
    curve = PrimeFieldCurve(5, 2, 1)

    generator = (0, 1)

    public_key = curve.scalar_mul(
        2,
        generator,
    )

    problem = ParameterizedECDLPProblem(
        curve=curve,
        generator=generator,
        public_key=public_key,
    )

    return build_parameterized_ecdlp_fourier_program(
        problem,
        architecture="exact_mcx",
        k_bits=1,
        ell_bits=2,
        composition="controlled_copy",
    )


def test_attach_preserves_real_oracle(
    real_program,
):
    attached = (
        attach_parameterized_ecdlp_fourier(
            real_program.stages
        )
    )

    assert attached.stages is real_program.stages

    assert attached.oracle is real_program.oracle

    assert (
        attached.preparation
        is real_program.preparation
    )

    assert attached.problem is real_program.problem

    assert attached.layout == real_program.layout

    assert (
        attached.fourier.num_qubits
        == attached.oracle.num_qubits
    )

    assert attached.layout.k_bits == 1

    assert attached.layout.ell_bits == 2


def test_compact_real_unitary_program(
    real_program,
):
    circuit = real_program.to_circuit()

    assert circuit.num_qubits == (
        real_program.layout.total_qubits
    )

    assert circuit.num_clbits == 0

    # The complete arithmetic oracle remains one
    # hierarchical operation.
    expected_size = (
        real_program.preparation.size()
        + 1
        + real_program.fourier.size()
    )

    assert circuit.size() == expected_size

    oracle_instruction = circuit.data[
        real_program.preparation.size()
    ]

    assert (
        oracle_instruction.operation.definition
        is not None
    )

    assert len(oracle_instruction.qubits) == (
        circuit.num_qubits
    )

    assert circuit.metadata[
        "fourier_processing_attached"
    ] is True

    assert circuit.metadata[
        "measurement_attached"
    ] is False

    assert circuit.metadata[
        "fourier_additional_qubits"
    ] == 0

    assert circuit.metadata[
        "fourier_sign"
    ] == -1

    assert real_program.stages.to_circuit().metadata[
        "fourier_processing_attached"
    ] is False


# ============================================================
# INVALID CONFIGURATION VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "k_bits,ell_bits",
    (
        (0, 1),
        (1, 0),
        (-1, 2),
        (True, 2),
        (2, 1.5),
    ),
)
def test_invalid_fourier_widths(
    k_bits,
    ell_bits,
):
    with pytest.raises(
        (TypeError, ValueError)
    ):
        build_parameterized_scalar_fourier_stage(
            k_bits,
            ell_bits,
        )

    with pytest.raises(
        (TypeError, ValueError)
    ):
        expected_fourier_gate_counts(
            k_bits,
            ell_bits,
        )


def test_invalid_fourier_attachment(
    real_program,
):
    with pytest.raises(TypeError):
        build_parameterized_ecdlp_fourier_stage(
            None
        )

    with pytest.raises(TypeError):
        attach_parameterized_ecdlp_fourier(
            None
        )

    incorrect_width = QuantumCircuit(1)

    with pytest.raises(
        ValueError,
        match="layout mismatch",
    ):
        ParameterizedECDLPFourierProgram(
            real_program.stages,
            incorrect_width,
        )

    incorrect_mapping = QuantumCircuit(
        real_program.layout.total_qubits
    )

    incorrect_mapping.h(
        real_program.layout.point_qubits[0]
    )

    with pytest.raises(
        ValueError,
        match="touches arithmetic registers",
    ):
        ParameterizedECDLPFourierProgram(
            real_program.stages,
            incorrect_mapping,
        )