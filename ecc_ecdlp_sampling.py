"""Measurement and reproducible sampling for the modulo-17 ECDLP."""

import argparse
import json

from dataclasses import dataclass
from operator import index

import numpy as np

from qiskit import (
    ClassicalRegister,
    QuantumCircuit,
)

from qiskit.quantum_info import Statevector

from ecc_reference import (
    GENERATOR,
    PUBLIC_KEY,
    Point,
    is_on_curve,
    scalar_mul,
)

from ecc_scalar_multiplication import SCALAR_BITS

from ecc_ecdlp_circuit import ECDLPRegisterLayout

from ecc_ecdlp_fourier import (
    ECDLPFourierProgram,
    build_scalar_fourier_stage,
    build_ecdlp_fourier_program_17,
)

from ecc_ecdlp_reference import (
    BINARY_DOMAIN,
    oracle_labels,
    fourier_distribution,
    scalar_candidate,
    recovery_statistics,
)


TOLERANCE = 1e-10


def _integer(value, minimum=0):

    if isinstance(value, bool):
        raise TypeError("Expected an integer.")

    value = index(value)

    if value < minimum:
        raise ValueError(f"Value must be at least {minimum}.")

    return value


# ============================================================
# QUANTUM MEASUREMENT STAGE
# ============================================================

def build_ecdlp_measurement_stage(
    layout: ECDLPRegisterLayout,
) -> QuantumCircuit:
    """Measure only the two Fourier-transformed scalar registers."""

    scalar_qubits = (
        layout.k_qubits + layout.ell_qubits
    )

    circuit = QuantumCircuit(
        layout.total_qubits,
        len(scalar_qubits),
        name="ecdlp_measurement",
    )

    circuit.measure(
        list(scalar_qubits),
        list(range(len(scalar_qubits))),
    )

    return circuit


@dataclass(frozen=True)
class ECDLPMeasuredProgram:
    """Complete unitary ECDLP algorithm and its measurement stage."""

    unitary: ECDLPFourierProgram
    measurement: QuantumCircuit

    @property
    def layout(self):

        return self.unitary.layout

    def to_circuit(self) -> QuantumCircuit:
        """Explicitly materialize the complete measured circuit."""

        circuit = self.unitary.to_circuit()

        circuit.add_register(
            ClassicalRegister(
                self.layout.k_bits + self.layout.ell_bits,
                "frequencies",
            )
        )

        circuit.compose(
            self.measurement,
            clbits=list(range(circuit.num_clbits)),
            inplace=True,
        )

        circuit.name = (
            f"ecdlp_measured_{self.unitary.architecture}"
        )

        return circuit


def attach_ecdlp_measurements(
    program: ECDLPFourierProgram,
) -> ECDLPMeasuredProgram:

    return ECDLPMeasuredProgram(
        unitary=program,
        measurement=build_ecdlp_measurement_stage(
            program.layout,
        ),
    )


def build_ecdlp_measured_program_17(
    architecture: str = "baseline",
    public_key: Point = PUBLIC_KEY,
    k_bits: int = SCALAR_BITS,
    ell_bits: int = SCALAR_BITS,
) -> ECDLPMeasuredProgram:

    program = build_ecdlp_fourier_program_17(
        architecture=architecture,
        public_key=public_key,
        k_bits=k_bits,
        ell_bits=ell_bits,
    )

    return attach_ecdlp_measurements(program)


# ============================================================
# MEASUREMENT DECODING
# ============================================================

def decode_scalar_key(
    key: str,
    k_bits: int = SCALAR_BITS,
    ell_bits: int = SCALAR_BITS,
) -> tuple[int, int]:
    """Decode a single classical-register bit string into (u, v)."""

    k_bits = _integer(k_bits, 1)
    ell_bits = _integer(ell_bits, 1)

    if (
        not isinstance(key, str)
        or len(key) != k_bits + ell_bits
        or any(bit not in "01" for bit in key)
    ):

        raise ValueError("Invalid scalar measurement key.")

    value = int(key, 2)

    u = value & ((1 << k_bits) - 1)

    v = value >> k_bits

    return u, v


def encode_scalar_key(
    u: int,
    v: int,
    k_bits: int = SCALAR_BITS,
    ell_bits: int = SCALAR_BITS,
) -> str:

    k_bits = _integer(k_bits, 1)
    ell_bits = _integer(ell_bits, 1)

    u = _integer(u)
    v = _integer(v)

    if u >= (1 << k_bits) or v >= (1 << ell_bits):

        raise ValueError("Scalar frequency exceeds register width.")

    return format(
        (v << k_bits) | u,
        f"0{k_bits + ell_bits}b",
    )


# ============================================================
# COMPOSITIONAL QUANTUM FOURIER SIMULATION
# ============================================================

def gate_fourier_distribution(
    public_key: Point = PUBLIC_KEY,
) -> np.ndarray:
    """Simulate actual QFT gates on conditional scalar states.

    The arithmetic output labels are obtained from the classical
    ECC reference. Only ten scalar qubits are simulated.

    This is not a full statevector simulation of the production
    reversible arithmetic circuit.
    """

    labels = oracle_labels(
        BINARY_DOMAIN,
        public_key=public_key,
    )

    circuit = build_scalar_fourier_stage(
        SCALAR_BITS,
        SCALAR_BITS,
    )

    distribution = np.zeros(
        labels.shape,
        dtype=float,
    )

    for label in np.unique(labels):

        mask = labels == label

        count = np.count_nonzero(mask)

        amplitudes = (
            mask.astype(complex)
            / np.sqrt(count)
        )

        state = Statevector(
            amplitudes.T.reshape(-1)
        )

        transformed = state.evolve(circuit)

        probabilities = (
            np.abs(
                transformed.data.reshape(
                    BINARY_DOMAIN,
                    BINARY_DOMAIN,
                ).T
            ) ** 2
        )

        distribution += (
            count / labels.size
        ) * probabilities

    return validate_distribution(distribution)


def validate_distribution(distribution):

    if np.iscomplexobj(distribution):

        raise ValueError("Probabilities must be real.")

    probabilities = np.asarray(
        distribution,
        dtype=float,
    )

    if probabilities.shape != (
        BINARY_DOMAIN,
        BINARY_DOMAIN,
    ):

        raise ValueError("Unexpected Fourier distribution shape.")

    if not np.all(np.isfinite(probabilities)):

        raise ValueError("Nonfinite Fourier probability.")

    if np.any(probabilities < 0):

        raise ValueError("Negative Fourier probability.")

    total = probabilities.sum()

    if not np.isclose(
        total,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    ):

        raise ValueError("Fourier distribution is not normalized.")

    return probabilities / total


# ============================================================
# REPRODUCIBLE FINITE-SHOT SAMPLING
# ============================================================

def sample_fourier_counts(
    distribution: np.ndarray,
    shots: int,
    seed: int,
) -> dict[str, int]:

    shots = _integer(shots, 1)
    seed = _integer(seed)

    probabilities = validate_distribution(
        distribution,
    )

    rng = np.random.default_rng(seed)

    frequencies = rng.multinomial(
        shots,
        probabilities.reshape(-1),
    ).reshape(probabilities.shape)

    return {
        encode_scalar_key(u, v): int(frequencies[u, v])
        for u, v in zip(*np.nonzero(frequencies))
    }


# ============================================================
# CLASSICAL POSTPROCESSING
# ============================================================

def analyze_counts(
    counts,
    public_key: Point = PUBLIC_KEY,
) -> dict:
    """Classify sampled outcomes and verify toy-group candidates."""

    if not is_on_curve(public_key):

        raise ValueError("Invalid elliptic-curve public point.")

    verified = 0
    rejected = 0
    uninformative = 0

    verified_candidates = {}

    for key, raw_count in counts.items():

        u, v = decode_scalar_key(key)

        count = _integer(raw_count)

        if count == 0:
            continue

        candidate = scalar_candidate(
            u,
            v,
            BINARY_DOMAIN,
        )

        if candidate is None:

            uninformative += count

        elif scalar_mul(candidate, GENERATOR) == public_key:

            verified += count

            verified_candidates[candidate] = (
                verified_candidates.get(candidate, 0)
                + count
            )

        else:

            rejected += count

    shots = verified + rejected + uninformative

    if shots == 0:

        raise ValueError("At least one measurement is required.")

    if len(verified_candidates) > 1:

        raise RuntimeError(
            "Multiple verified scalars in the prime-order group."
        )

    recovered_scalar = next(
        iter(verified_candidates),
        None,
    )

    return {
        "shots": shots,
        "verified_count": verified,
        "rejected_count": rejected,
        "uninformative_count": uninformative,
        "verified_candidate_probability": verified / shots,
        "rejected_candidate_probability": rejected / shots,
        "uninformative_probability": uninformative / shots,
        "recovered_scalar": recovered_scalar,
        "recovered": recovered_scalar is not None,
        "verified_candidates": verified_candidates,
    }


# ============================================================
# COMPARATIVE SAMPLING EXPERIMENT
# ============================================================

def run_sampling_experiments(
    shot_counts=(100, 1000, 10000),
    seeds=(42, 101, 202, 303, 404),
    public_key: Point = PUBLIC_KEY,
) -> dict:

    shot_counts = tuple(
        _integer(shots, 1)
        for shots in shot_counts
    )

    seeds = tuple(
        _integer(seed)
        for seed in seeds
    )

    if not shot_counts or not seeds:

        raise ValueError("Shots and seeds must not be empty.")

    distribution = gate_fourier_distribution(
        public_key,
    )

    reference = fourier_distribution(
        oracle_labels(
            BINARY_DOMAIN,
            public_key=public_key,
        )
    )

    max_error = float(
        np.max(np.abs(distribution - reference))
    )

    if max_error > TOLERANCE:

        raise RuntimeError(
            "Gate simulation disagrees with Fourier reference."
        )

    theoretical = recovery_statistics(
        distribution,
        public_key=public_key,
    )

    runs = []

    for shots in shot_counts:

        for seed in seeds:

            counts = sample_fourier_counts(
                distribution,
                shots,
                seed,
            )

            result = analyze_counts(
                counts,
                public_key,
            )

            result["seed"] = seed

            result["distinct_samples"] = len(counts)

            runs.append(result)

    return {
        "method": "conditional_scalar_statevector_multinomial",
        "domain_size": BINARY_DOMAIN,
        "public_key": public_key,
        "max_reference_probability_error": max_error,
        "theoretical": theoretical,
        "runs": runs,
    }


def main():

    parser = argparse.ArgumentParser(
        description="Toy-curve ECDLP sampling experiments",
    )

    parser.add_argument(
        "--shots",
        nargs="+",
        type=int,
        default=[100, 1000, 10000],
    )

    parser.add_argument(
        "--seeds",
        nargs="+",
        type=int,
        default=[42, 101, 202, 303, 404],
    )

    args = parser.parse_args()

    report = run_sampling_experiments(
        shot_counts=args.shots,
        seeds=args.seeds,
    )

    print(json.dumps(report, indent=2))


if __name__ == "__main__":

    main()
