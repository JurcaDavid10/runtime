"""Explicit inverse QFT integration for toy-curve ECDLP circuits."""

from dataclasses import dataclass
from math import pi
from operator import index

from qiskit import QuantumCircuit

from ecc_reference import (
    PUBLIC_KEY,
    Point,
)

from ecc_scalar_multiplication import SCALAR_BITS

from ecc_ecdlp_circuit import (
    ECDLPRegisterLayout,
    ECDLPStages,
    build_ecdlp_stages_17,
)


# ============================================================
# EXACT INVERSE QUANTUM FOURIER TRANSFORM
# ============================================================

def build_inverse_qft(
    num_qubits: int,
) -> QuantumCircuit:
    """Implement the negative-exponent normalized Fourier transform.

    Uses little-endian qubit ordering and explicit SWAP gates,
    so no external bit reversal is required.
    """

    if isinstance(num_qubits, bool):

        raise TypeError("QFT width must be an integer.")

    num_qubits = index(num_qubits)

    if num_qubits < 1:

        raise ValueError("QFT width must be positive.")

    circuit = QuantumCircuit(
        num_qubits,
        name="inverse_qft",
    )

    # Reverse the output ordering of the forward QFT.
    for i in range(num_qubits // 2):

        circuit.swap(
            i,
            num_qubits - i - 1,
        )

    # Reverse the forward QFT gate ordering and phases.
    for target in range(num_qubits):

        for control in range(target):

            angle = -pi / (2 ** (target - control))

            circuit.cp(
                angle,
                control,
                target,
            )

        circuit.h(target)

    return circuit


# ============================================================
# TWO-REGISTER FOURIER TRANSFORM
# ============================================================

def build_scalar_fourier_stage(
    k_bits: int = SCALAR_BITS,
    ell_bits: int = SCALAR_BITS,
) -> QuantumCircuit:
    """Apply independent inverse QFTs to both scalar registers."""

    k_qft = build_inverse_qft(k_bits)

    ell_qft = build_inverse_qft(ell_bits)

    k_bits = k_qft.num_qubits
    ell_bits = ell_qft.num_qubits

    circuit = QuantumCircuit(
        k_bits + ell_bits,
        name="scalar_fourier_stage",
    )

    circuit.compose(
        k_qft,
        qubits=list(range(k_bits)),
        inplace=True,
    )

    circuit.compose(
        ell_qft,
        qubits=list(range(
            k_bits,
            k_bits + ell_bits,
        )),
        inplace=True,
    )

    return circuit


def build_ecdlp_fourier_stage(
    layout: ECDLPRegisterLayout,
) -> QuantumCircuit:
    """Map the inverse QFTs onto the existing ECDLP registers.

    The accumulator and all arithmetic workspace qubits are
    left unchanged.
    """

    scalar_fourier = build_scalar_fourier_stage(
        layout.k_bits,
        layout.ell_bits,
    )

    circuit = QuantumCircuit(
        layout.total_qubits,
        name="ecdlp_fourier_stage",
    )

    circuit.compose(
        scalar_fourier,
        qubits=list(
            layout.k_qubits + layout.ell_qubits
        ),
        inplace=True,
    )

    return circuit


# ============================================================
# COMPOSABLE ECDLP FOURIER PROGRAM
# ============================================================

@dataclass(frozen=True)
class ECDLPFourierProgram:
    """Preparation, reversible oracle and Fourier stages."""

    pre_fourier: ECDLPStages
    fourier: QuantumCircuit

    @property
    def layout(self) -> ECDLPRegisterLayout:

        return self.pre_fourier.layout

    @property
    def architecture(self) -> str:

        return self.pre_fourier.architecture

    def to_circuit(self) -> QuantumCircuit:
        """Materialize the complete unitary quantum algorithm.

        Large circuits should only be materialized under
        an appropriate memory guard.
        """

        circuit = self.pre_fourier.to_circuit()

        circuit.name = (
            f"ecdlp_fourier_{self.architecture}"
        )

        circuit.compose(
            self.fourier,
            inplace=True,
        )

        return circuit


def attach_ecdlp_fourier(
    stages: ECDLPStages,
) -> ECDLPFourierProgram:
    """Attach the Fourier stage without rebuilding the oracle."""

    return ECDLPFourierProgram(
        pre_fourier=stages,
        fourier=build_ecdlp_fourier_stage(
            stages.layout,
        ),
    )


def build_ecdlp_fourier_program_17(
    architecture: str = "baseline",
    public_key: Point = PUBLIC_KEY,
    k_bits: int = SCALAR_BITS,
    ell_bits: int = SCALAR_BITS,
) -> ECDLPFourierProgram:
    """Build the complete toy-curve unitary ECDLP program."""

    stages = build_ecdlp_stages_17(
        architecture=architecture,
        public_key=public_key,
        k_bits=k_bits,
        ell_bits=ell_bits,
    )

    return attach_ecdlp_fourier(stages)
