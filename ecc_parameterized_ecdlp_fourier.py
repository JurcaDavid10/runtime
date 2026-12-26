"""Parameterized inverse QFT integration for toy-curve ECDLP."""

from dataclasses import dataclass

from qiskit import QuantumCircuit

from ecc_parameterized_reference import (
    require_integer,
)

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPProblem,
    ParameterizedECDLPRegisterLayout,
    ParameterizedECDLPStages,
    build_parameterized_ecdlp_stages,
)

from ecc_ecdlp_fourier import (
    build_scalar_fourier_stage,
)


FOURIER_LEAF_GATES = frozenset({
    "h",
    "cp",
    "swap",
})


def positive_width(value, name):
    """Validate a positive integer scalar-register width."""

    require_integer(value, name)

    if value < 1:
        raise ValueError(
            f"{name} must be positive"
        )

    return value


# ============================================================
# EXACT FOURIER RESOURCE ACCOUNTING
# ============================================================

def expected_fourier_gate_counts(
    k_bits,
    ell_bits,
):
    """Source gate counts for independent exact inverse QFTs."""

    k_bits = positive_width(
        k_bits,
        "k_bits",
    )

    ell_bits = positive_width(
        ell_bits,
        "ell_bits",
    )

    counts = {
        "h": k_bits + ell_bits,
        "cp": (
            k_bits * (k_bits - 1) // 2
            + ell_bits * (ell_bits - 1) // 2
        ),
        "swap": (
            k_bits // 2
            + ell_bits // 2
        ),
    }

    return {
        name: count
        for name, count in counts.items()
        if count
    }


# ============================================================
# SCALAR-REGISTER FOURIER TRANSFORMS
# ============================================================

def build_parameterized_scalar_fourier_stage(
    k_bits,
    ell_bits,
) -> QuantumCircuit:
    """Apply independent inverse QFTs to two binary registers.

    Qubits 0 through k_bits-1 contain the first scalar.

    The remaining qubits contain the second scalar.

    Both registers use unsigned little-endian encoding.
    """

    k_bits = positive_width(
        k_bits,
        "k_bits",
    )

    ell_bits = positive_width(
        ell_bits,
        "ell_bits",
    )

    circuit = build_scalar_fourier_stage(
        k_bits,
        ell_bits,
    )

    if circuit.num_qubits != k_bits + ell_bits:
        raise RuntimeError(
            "Scalar Fourier width mismatch"
        )

    if circuit.num_clbits:
        raise RuntimeError(
            "Unexpected classical bits in Fourier stage"
        )

    circuit.name = (
        f"parameterized_scalar_iqft_"
        f"{k_bits}_{ell_bits}"
    )

    circuit.metadata = {
        "operation": "independent_scalar_inverse_qft",
        "k_bits": k_bits,
        "ell_bits": ell_bits,
        "k_domain_size": 1 << k_bits,
        "ell_domain_size": 1 << ell_bits,
        "fourier_sign": -1,
        "fourier_approximation": "none",
        "scalar_encoding": "unsigned_little_endian",
        "expected_source_operation_counts": (
            expected_fourier_gate_counts(
                k_bits,
                ell_bits,
            )
        ),
    }

    return circuit


# ============================================================
# FOURIER REGISTER MAPPING
# ============================================================

def build_parameterized_ecdlp_fourier_stage(
    layout: ParameterizedECDLPRegisterLayout,
) -> QuantumCircuit:
    """Attach independent inverse QFTs to the scalar registers.

    The point accumulator and arithmetic workspace are untouched.

    No additional quantum or classical registers are allocated.
    """

    if not isinstance(
        layout,
        ParameterizedECDLPRegisterLayout,
    ):
        raise TypeError(
            "Expected a parameterized ECDLP register layout"
        )

    scalar_stage = (
        build_parameterized_scalar_fourier_stage(
            layout.k_bits,
            layout.ell_bits,
        )
    )

    scalar_qubits = (
        list(layout.k_qubits)
        + list(layout.ell_qubits)
    )

    circuit = QuantumCircuit(
        layout.total_qubits,
        name="parameterized_ecdlp_fourier",
    )

    circuit.compose(
        scalar_stage,
        qubits=scalar_qubits,
        inplace=True,
        copy=False,
    )

    circuit.metadata = {
        "operation": "parameterized_ecdlp_fourier",
        "k_bits": layout.k_bits,
        "ell_bits": layout.ell_bits,
        "k_offset": layout.k_offset,
        "ell_offset": layout.ell_offset,
        "k_domain_size": 1 << layout.k_bits,
        "ell_domain_size": 1 << layout.ell_bits,
        "fourier_sign": -1,
        "fourier_approximation": "none",
        "scalar_encoding": "unsigned_little_endian",
        "scalar_qubits": scalar_qubits,
        "arithmetic_registers_untouched": True,
        "additional_qubits": 0,
        "expected_source_operation_counts": (
            expected_fourier_gate_counts(
                layout.k_bits,
                layout.ell_bits,
            )
        ),
    }

    return circuit


# ============================================================
# COMPOSABLE PARAMETERIZED ECDLP PROGRAM
# ============================================================

@dataclass(frozen=True)
class ParameterizedECDLPFourierProgram:
    """Preparation, reversible oracle and exact inverse QFTs."""

    stages: ParameterizedECDLPStages
    fourier: QuantumCircuit

    def __post_init__(self):
        if not isinstance(
            self.stages,
            ParameterizedECDLPStages,
        ):
            raise TypeError(
                "Expected parameterized pre-Fourier ECDLP stages"
            )

        if self.fourier.num_qubits != (
            self.layout.total_qubits
        ):
            raise ValueError(
                "Fourier register layout mismatch"
            )

        if self.fourier.num_clbits:
            raise ValueError(
                "Fourier stage must be unitary"
            )

        scalar_qubits = set(
            list(self.layout.k_qubits)
            + list(self.layout.ell_qubits)
        )

        for instruction in self.fourier.data:
            positions = {
                self.fourier.find_bit(qubit).index
                for qubit in instruction.qubits
            }

            if not positions.issubset(scalar_qubits):
                raise ValueError(
                    "Fourier operation touches arithmetic registers"
                )

    @property
    def problem(self):
        return self.stages.problem

    @property
    def layout(self):
        return self.stages.layout

    @property
    def curve(self):
        return self.problem.curve

    @property
    def generator(self):
        return self.problem.generator

    @property
    def public_key(self):
        return self.problem.public_key

    @property
    def subgroup_order(self):
        return self.problem.subgroup_order

    @property
    def architecture(self):
        return self.stages.architecture

    @property
    def schedule(self):
        return self.stages.schedule

    @property
    def composition(self):
        return self.stages.composition

    @property
    def stage_policy(self):
        return self.stages.stage_policy

    @property
    def preparation(self):
        return self.stages.preparation

    @property
    def oracle(self):
        return self.stages.oracle

    def to_circuit(self) -> QuantumCircuit:
        """Materialize the unitary pre-measurement ECDLP circuit.

        The previously constructed arithmetic oracle remains a
        hierarchical gate. Its entire definition is not flattened.
        """

        circuit = self.stages.to_circuit()

        circuit.compose(
            self.fourier,
            inplace=True,
            copy=False,
        )

        circuit.name = (
            f"parameterized_ecdlp_fourier_"
            f"{self.curve.p}_"
            f"{self.architecture}_"
            f"{self.composition}_"
            f"{self.layout.k_bits}_"
            f"{self.layout.ell_bits}"
        )

        metadata = dict(
            circuit.metadata or {}
        )

        metadata.update({
            "operation": "parameterized_ecdlp_unitary",
            "fourier_processing_attached": True,
            "fourier_transform": "independent_inverse_qft",
            "fourier_sign": -1,
            "fourier_approximation": "none",
            "fourier_stage_operation_counts": (
                expected_fourier_gate_counts(
                    self.layout.k_bits,
                    self.layout.ell_bits,
                )
            ),
            "fourier_additional_qubits": 0,
            "measurement_attached": False,
        })

        circuit.metadata = metadata

        return circuit


def attach_parameterized_ecdlp_fourier(
    stages: ParameterizedECDLPStages,
) -> ParameterizedECDLPFourierProgram:
    """Attach Fourier processing without rebuilding the oracle."""

    if not isinstance(
        stages,
        ParameterizedECDLPStages,
    ):
        raise TypeError(
            "Expected parameterized pre-Fourier ECDLP stages"
        )

    fourier = (
        build_parameterized_ecdlp_fourier_stage(
            stages.layout
        )
    )

    return ParameterizedECDLPFourierProgram(
        stages=stages,
        fourier=fourier,
    )


def build_parameterized_ecdlp_fourier_program(
    problem: ParameterizedECDLPProblem,
    architecture="exact_mcx",
    k_bits=None,
    ell_bits=None,
    schedule="factorized",
    composition="controlled_copy",
    *,
    stage_policy="skip_identity",
) -> ParameterizedECDLPFourierProgram:
    """Construct the complete unitary parameterized ECDLP program."""

    stages = build_parameterized_ecdlp_stages(
        problem,
        architecture=architecture,
        k_bits=k_bits,
        ell_bits=ell_bits,
        schedule=schedule,
        composition=composition,
        stage_policy=stage_policy,
    )

    return attach_parameterized_ecdlp_fourier(
        stages
    )