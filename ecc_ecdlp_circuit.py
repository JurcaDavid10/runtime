"""Quantum register preparation and reversible toy-curve ECDLP oracle."""

from dataclasses import dataclass
from operator import index

from qiskit import QuantumCircuit

from ecc_reference import (
    GENERATOR,
    PUBLIC_KEY,
    Point,
    is_on_curve,
)

from ecc_point_encoding import (
    POINT_BITS,
    INFINITY_BIT,
)

from ecc_complete_addition import P_OFFSET

from ecc_scalar_multiplication import SCALAR_BITS

from ecc_double_scalar_multiplication import (
    build_ec_double_scalar_multiplier_17,
    build_optimized_ec_double_scalar_multiplier_17,
)


ARCHITECTURES = (
    "baseline",
    "optimized_rccx",
)


def _positive_width(value: int) -> int:

    if isinstance(value, bool):
        raise TypeError("Register width must be an integer.")

    value = index(value)

    if value < 1:
        raise ValueError("Register width must be positive.")

    return value


# ============================================================
# REGISTER LAYOUT
# ============================================================

@dataclass(frozen=True)
class ECDLPRegisterLayout:
    """Little-endian register mapping for the ECDLP circuit."""

    arithmetic_width: int
    k_bits: int = SCALAR_BITS
    ell_bits: int = SCALAR_BITS

    def __post_init__(self):

        for name in (
            "arithmetic_width",
            "k_bits",
            "ell_bits",
        ):

            object.__setattr__(
                self,
                name,
                _positive_width(getattr(self, name)),
            )

        if self.arithmetic_width < P_OFFSET + POINT_BITS:

            raise ValueError(
                "Arithmetic register cannot contain "
                "the ECC accumulator."
            )

    @property
    def total_qubits(self) -> int:

        return (
            self.arithmetic_width
            + self.k_bits
            + self.ell_bits
        )

    @property
    def point_qubits(self) -> tuple[int, ...]:

        return tuple(range(
            P_OFFSET,
            P_OFFSET + POINT_BITS,
        ))

    @property
    def workspace_qubits(self) -> tuple[int, ...]:

        return tuple(
            q
            for q in range(self.arithmetic_width)
            if q not in self.point_qubits
        )

    @property
    def infinity_qubit(self) -> int:

        return P_OFFSET + INFINITY_BIT

    @property
    def k_offset(self) -> int:

        return self.arithmetic_width

    @property
    def ell_offset(self) -> int:

        return self.k_offset + self.k_bits

    @property
    def k_qubits(self) -> tuple[int, ...]:

        return tuple(range(
            self.k_offset,
            self.ell_offset,
        ))

    @property
    def ell_qubits(self) -> tuple[int, ...]:

        return tuple(range(
            self.ell_offset,
            self.total_qubits,
        ))


# ============================================================
# QUANTUM STATE PREPARATION
# ============================================================

def build_ecdlp_preparation(
    layout: ECDLPRegisterLayout,
) -> QuantumCircuit:
    """Prepare both scalars uniformly and the accumulator at infinity.

    The input state must be the all-zero computational basis state.
    Temporary arithmetic registers remain zero.
    """

    circuit = QuantumCircuit(
        layout.total_qubits,
        name="ecdlp_preparation",
    )

    # Canonical point at infinity.
    circuit.x(layout.infinity_qubit)

    # Independent uniform scalar superpositions.
    circuit.h(list(layout.k_qubits))
    circuit.h(list(layout.ell_qubits))

    return circuit


# ============================================================
# COMPOSABLE ECDLP STAGES
# ============================================================

@dataclass(frozen=True)
class ECDLPStages:
    """Preparation and arithmetic oracle sharing one register layout."""

    architecture: str
    public_key: Point
    layout: ECDLPRegisterLayout
    preparation: QuantumCircuit
    oracle: QuantumCircuit

    def to_circuit(self) -> QuantumCircuit:
        """Materialize the complete pre-Fourier quantum circuit.

        This explicitly allocates an additional composed circuit.
        Large instances should be constructed under a memory guard.
        """

        circuit = self.preparation.copy(
            name=f"ecdlp_pre_fourier_{self.architecture}",
        )

        circuit.compose(
            self.oracle,
            inplace=True,
        )

        return circuit


def build_ecdlp_stages_17(
    architecture: str = "baseline",
    public_key: Point = PUBLIC_KEY,
    k_bits: int = SCALAR_BITS,
    ell_bits: int = SCALAR_BITS,
) -> ECDLPStages:
    """Build the preparation and reversible ECC oracle stages.

    The existing double-scalar multiplier implements

        |R>|k>|ell>|0>
            -> |R + kG + ellQ>|k>|ell>|0>

    Preparation initializes R to the canonical point at infinity.

    Arithmetic width is inferred from the existing oracle rather
    than hard-coded.
    """

    builders = {
        "baseline":
            build_ec_double_scalar_multiplier_17,
        "optimized_rccx":
            build_optimized_ec_double_scalar_multiplier_17,
    }

    if architecture not in builders:

        raise ValueError(
            f"Unsupported ECDLP architecture: {architecture}"
        )

    k_bits = _positive_width(k_bits)
    ell_bits = _positive_width(ell_bits)

    if not is_on_curve(public_key):

        raise ValueError("Invalid elliptic-curve public point.")

    oracle = builders[architecture](
        base_g=GENERATOR,
        base_q=public_key,
        k_bits=k_bits,
        ell_bits=ell_bits,
    )

    if oracle.num_clbits != 0:

        raise ValueError(
            "The reversible oracle must not contain classical bits."
        )

    layout = ECDLPRegisterLayout(
        arithmetic_width=(
            oracle.num_qubits - k_bits - ell_bits
        ),
        k_bits=k_bits,
        ell_bits=ell_bits,
    )

    preparation = build_ecdlp_preparation(layout)

    return ECDLPStages(
        architecture=architecture,
        public_key=public_key,
        layout=layout,
        preparation=preparation,
        oracle=oracle,
    )
