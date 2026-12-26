"""Quantum measurements and seeded sampling for toy-curve ECDLP."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import ceil, expm1, isfinite, log1p

import numpy as np

from qiskit import (
    ClassicalRegister,
    QuantumCircuit,
)

from qiskit.quantum_info import Statevector

from ecc_parameterized_reference import (
    require_integer,
)

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPRegisterLayout,
)

from ecc_parameterized_ecdlp_fourier import (
    ParameterizedECDLPFourierProgram,
    positive_width,
    build_parameterized_scalar_fourier_stage,
    build_parameterized_ecdlp_fourier_program,
)

from ecc_parameterized_ecdlp_reference import (
    MAX_REFERENCE_DOMAIN_SIZE,
    validate_problem,
    validate_domains,
    validate_distribution,
    oracle_labels,
    factorized_fourier_distribution,
)

from ecc_parameterized_ecdlp_recovery import (
    RECOVERY_STATUSES,
    RecoveryClassifier,
    validate_policy,
    recovery_statistics,
)


TOLERANCE = 1e-10

MAX_GATE_SIMULATION_QUBITS = 12

DEFAULT_SHOT_COUNTS = (
    1,
    10,
    100,
    1000,
)

DEFAULT_SEEDS = (
    42,
    101,
    202,
    303,
    404,
)


# ============================================================
# INPUT VALIDATION
# ============================================================

def integer_at_least(
    value,
    name,
    minimum,
):
    require_integer(
        value,
        name,
    )

    if value < minimum:
        raise ValueError(
            f"{name} must be at least {minimum}"
        )

    return value


def resolve_binary_widths(
    problem,
    k_bits=None,
    ell_bits=None,
):
    validate_problem(problem)

    if k_bits is None:
        k_bits = problem.scalar_bits

    if ell_bits is None:
        ell_bits = problem.scalar_bits

    k_bits = positive_width(
        k_bits,
        "k_bits",
    )

    ell_bits = positive_width(
        ell_bits,
        "ell_bits",
    )

    maximum_bits = (
        MAX_REFERENCE_DOMAIN_SIZE.bit_length() - 1
    )

    if max(k_bits, ell_bits) > maximum_bits:
        raise ValueError(
            "Scalar width exceeds reference budget"
        )

    validate_domains(
        problem,
        1 << k_bits,
        1 << ell_bits,
    )

    return (
        k_bits,
        ell_bits,
    )


# ============================================================
# QUANTUM MEASUREMENT STAGE
# ============================================================

def build_parameterized_ecdlp_measurement_stage(
    layout: ParameterizedECDLPRegisterLayout,
) -> QuantumCircuit:
    """Measure only the Fourier-transformed scalar registers."""

    if not isinstance(
        layout,
        ParameterizedECDLPRegisterLayout,
    ):
        raise TypeError(
            "Expected parameterized ECDLP register layout"
        )

    scalar_qubits = (
        list(layout.k_qubits)
        + list(layout.ell_qubits)
    )

    circuit = QuantumCircuit(
        layout.total_qubits,
        len(scalar_qubits),
        name="parameterized_ecdlp_measurement",
    )

    circuit.measure(
        scalar_qubits,
        list(range(len(scalar_qubits))),
    )

    circuit.metadata = {
        "operation": "ecdlp_scalar_measurement",
        "k_bits": layout.k_bits,
        "ell_bits": layout.ell_bits,
        "k_classical_offset": 0,
        "ell_classical_offset": layout.k_bits,
        "measured_scalar_qubits": scalar_qubits,
        "arithmetic_registers_measured": False,
        "classical_encoding": "unsigned_little_endian",
    }

    return circuit


# ============================================================
# COMPLETE MEASURED ECDLP PROGRAM
# ============================================================

@dataclass(frozen=True)
class ParameterizedECDLPMeasuredProgram:
    """Complete unitary ECDLP algorithm and scalar measurements."""

    unitary: ParameterizedECDLPFourierProgram
    measurement: QuantumCircuit

    def __post_init__(self):

        if not isinstance(
            self.unitary,
            ParameterizedECDLPFourierProgram,
        ):
            raise TypeError(
                "Expected a parameterized ECDLP Fourier program"
            )

        expected_qubits = (
            list(self.layout.k_qubits)
            + list(self.layout.ell_qubits)
        )

        if self.measurement.num_qubits != (
            self.layout.total_qubits
        ):
            raise ValueError(
                "Measurement quantum layout mismatch"
            )

        if self.measurement.num_clbits != (
            len(expected_qubits)
        ):
            raise ValueError(
                "Measurement classical layout mismatch"
            )

        if len(self.measurement.data) != (
            len(expected_qubits)
        ):
            raise ValueError(
                "Measurement instruction count mismatch"
            )

        for index, instruction in enumerate(
            self.measurement.data
        ):
            if instruction.operation.name != "measure":
                raise ValueError(
                    "Unexpected measurement-stage operation"
                )

            qubit = (
                self.measurement.find_bit(
                    instruction.qubits[0]
                ).index
            )

            clbit = (
                self.measurement.find_bit(
                    instruction.clbits[0]
                ).index
            )

            if (
                qubit != expected_qubits[index]
                or clbit != index
            ):
                raise ValueError(
                    "Incorrect scalar measurement mapping"
                )

    @property
    def layout(self):
        return self.unitary.layout

    @property
    def problem(self):
        return self.unitary.problem

    @property
    def oracle(self):
        return self.unitary.oracle

    @property
    def architecture(self):
        return self.unitary.architecture

    @property
    def composition(self):
        return self.unitary.composition

    def to_circuit(self) -> QuantumCircuit:
        """Attach measurements while preserving the oracle hierarchy."""

        circuit = self.unitary.to_circuit()

        circuit.add_register(
            ClassicalRegister(
                self.layout.k_bits
                + self.layout.ell_bits,
                "frequencies",
            )
        )

        circuit.compose(
            self.measurement,
            clbits=list(
                range(circuit.num_clbits)
            ),
            inplace=True,
            copy=False,
        )

        circuit.name = (
            f"parameterized_ecdlp_measured_"
            f"{self.problem.curve.p}_"
            f"{self.architecture}_"
            f"{self.composition}_"
            f"{self.layout.k_bits}_"
            f"{self.layout.ell_bits}"
        )

        metadata = dict(
            circuit.metadata or {}
        )

        metadata.update({
            "operation": "parameterized_ecdlp_measured",
            "measurement_attached": True,
            "measured_scalar_bits": (
                self.layout.k_bits
                + self.layout.ell_bits
            ),
            "measurement_additional_qubits": 0,
            "arithmetic_registers_measured": False,
        })

        circuit.metadata = metadata

        return circuit


def attach_parameterized_ecdlp_measurements(
    program,
):
    if not isinstance(
        program,
        ParameterizedECDLPFourierProgram,
    ):
        raise TypeError(
            "Expected a parameterized Fourier program"
        )

    return ParameterizedECDLPMeasuredProgram(
        unitary=program,
        measurement=(
            build_parameterized_ecdlp_measurement_stage(
                program.layout
            )
        ),
    )


def build_parameterized_ecdlp_measured_program(
    problem,
    architecture="exact_mcx",
    k_bits=None,
    ell_bits=None,
    schedule="factorized",
    composition="controlled_copy",
    *,
    stage_policy="skip_identity",
):
    program = (
        build_parameterized_ecdlp_fourier_program(
            problem,
            architecture=architecture,
            k_bits=k_bits,
            ell_bits=ell_bits,
            schedule=schedule,
            composition=composition,
            stage_policy=stage_policy,
        )
    )

    return attach_parameterized_ecdlp_measurements(
        program
    )


# ============================================================
# SCALAR MEASUREMENT KEY ENCODING
# ============================================================

def encode_scalar_key(
    u,
    v,
    k_bits,
    ell_bits,
):
    k_bits = positive_width(
        k_bits,
        "k_bits",
    )

    ell_bits = positive_width(
        ell_bits,
        "ell_bits",
    )

    u = integer_at_least(
        u,
        "u",
        0,
    )

    v = integer_at_least(
        v,
        "v",
        0,
    )

    if (
        u >= (1 << k_bits)
        or v >= (1 << ell_bits)
    ):
        raise ValueError(
            "Frequency exceeds scalar-register width"
        )

    return format(
        (v << k_bits) | u,
        f"0{k_bits + ell_bits}b",
    )


def decode_scalar_key(
    key,
    k_bits,
    ell_bits,
):
    k_bits = positive_width(
        k_bits,
        "k_bits",
    )

    ell_bits = positive_width(
        ell_bits,
        "ell_bits",
    )

    if (
        not isinstance(key, str)
        or len(key) != k_bits + ell_bits
        or any(bit not in "01" for bit in key)
    ):
        raise ValueError(
            "Invalid scalar measurement key"
        )

    value = int(key, 2)

    u = value & (
        (1 << k_bits) - 1
    )

    v = value >> k_bits

    return u, v


# ============================================================
# COMPOSITIONAL QUANTUM FOURIER SIMULATION
# ============================================================

def gate_fourier_distribution(
    problem,
    k_bits=None,
    ell_bits=None,
):
    """Simulate actual inverse QFT gates on conditional states.

    Oracle labels come from classical toy ECC arithmetic.

    Only the scalar-register statevector is simulated.
    """

    k_bits, ell_bits = (
        resolve_binary_widths(
            problem,
            k_bits,
            ell_bits,
        )
    )

    if (
        k_bits + ell_bits
        > MAX_GATE_SIMULATION_QUBITS
    ):
        raise ValueError(
            "Scalar statevector simulation budget exceeded"
        )

    k_domain = 1 << k_bits

    ell_domain = 1 << ell_bits

    labels = oracle_labels(
        problem,
        k_domain,
        ell_domain,
    )

    circuit = (
        build_parameterized_scalar_fourier_stage(
            k_bits,
            ell_bits,
        )
    )

    distribution = np.zeros(
        labels.shape,
        dtype=np.float64,
    )

    for label in np.unique(labels):

        mask = (
            labels == label
        )

        count = int(
            np.count_nonzero(mask)
        )

        amplitudes = (
            mask.astype(np.complex128)
            / np.sqrt(count)
        )

        state = Statevector(
            amplitudes.T.reshape(-1)
        )

        transformed = state.evolve(
            circuit
        )

        probabilities = (
            np.abs(
                transformed.data.reshape(
                    ell_domain,
                    k_domain,
                ).T
            ) ** 2
        )

        distribution += (
            count / labels.size
        ) * probabilities

    return validate_distribution(
        problem,
        distribution,
    )


# ============================================================
# REPRODUCIBLE FINITE-SHOT SAMPLING
# ============================================================

def sample_fourier_counts(
    problem,
    distribution,
    shots,
    seed,
):
    """Draw independent samples from an ideal Fourier distribution."""

    shots = integer_at_least(
        shots,
        "shots",
        1,
    )

    seed = integer_at_least(
        seed,
        "seed",
        0,
    )

    probabilities = validate_distribution(
        problem,
        distribution,
    )

    k_domain, ell_domain = (
        probabilities.shape
    )

    k_bits = k_domain.bit_length() - 1

    ell_bits = ell_domain.bit_length() - 1

    if (
        (1 << k_bits) != k_domain
        or (1 << ell_bits) != ell_domain
    ):
        raise ValueError(
            "Measurement keys require binary domains"
        )

    rng = np.random.default_rng(
        seed
    )

    frequencies = rng.multinomial(
        shots,
        probabilities.reshape(-1),
    ).reshape(probabilities.shape)

    return {
        encode_scalar_key(
            int(u),
            int(v),
            k_bits,
            ell_bits,
        ): int(frequencies[u, v])
        for u, v in zip(
            *np.nonzero(frequencies)
        )
    }


# ============================================================
# MEASUREMENT COUNT ANALYSIS
# ============================================================

def analyze_counts(
    problem,
    counts,
    k_bits,
    ell_bits,
    *,
    policy="solve_congruence",
):
    """Classify finite-shot observations and verify candidates."""

    k_bits, ell_bits = (
        resolve_binary_widths(
            problem,
            k_bits,
            ell_bits,
        )
    )

    validate_policy(policy)

    if not isinstance(
        counts,
        Mapping,
    ):
        raise TypeError(
            "Expected a measurement-count mapping"
        )

    classifier = RecoveryClassifier(
        problem,
        policy,
    )

    totals = {
        status: 0
        for status in RECOVERY_STATUSES
    }

    verified_candidates = {}

    total_candidates = 0

    maximum_candidates = 0

    distinct_samples = 0

    for key, raw_count in counts.items():

        u, v = decode_scalar_key(
            key,
            k_bits,
            ell_bits,
        )

        count = integer_at_least(
            raw_count,
            "count",
            0,
        )

        if count == 0:
            continue

        distinct_samples += 1

        outcome = classifier.classify_sample(
            u,
            v,
            1 << k_bits,
            1 << ell_bits,
        )

        totals[outcome.status] += count

        total_candidates += (
            count * outcome.candidate_count
        )

        maximum_candidates = max(
            maximum_candidates,
            outcome.candidate_count,
        )

        if outcome.recovered:

            candidate = outcome.verified_scalar

            verified_candidates[candidate] = (
                verified_candidates.get(
                    candidate,
                    0,
                )
                + count
            )

    shots = sum(
        totals.values()
    )

    if shots == 0:
        raise ValueError(
            "At least one measurement is required"
        )

    if len(verified_candidates) > 1:
        raise RuntimeError(
            "Multiple verified scalars in cyclic subgroup"
        )

    recovered_scalar = next(
        iter(verified_candidates),
        None,
    )

    return {
        "shots": shots,
        "distinct_samples": distinct_samples,
        "recovery_policy": policy,
        "k_bits": k_bits,
        "ell_bits": ell_bits,
        "verified_count": totals["verified"],
        "rejected_count": totals["rejected"],
        "uninformative_count": totals["uninformative"],
        "inconsistent_count": totals["inconsistent"],
        "noninvertible_count": totals["noninvertible"],
        "verified_candidate_probability": (
            totals["verified"] / shots
        ),
        "rejected_candidate_probability": (
            totals["rejected"] / shots
        ),
        "uninformative_probability": (
            totals["uninformative"] / shots
        ),
        "inconsistent_probability": (
            totals["inconsistent"] / shots
        ),
        "noninvertible_probability": (
            totals["noninvertible"] / shots
        ),
        "total_candidates": total_candidates,
        "total_candidate_verifications": total_candidates,
        "mean_candidate_verifications": (
            total_candidates / shots
        ),
        "maximum_candidates_per_sample": (
            maximum_candidates
        ),
        "recovered_scalar": recovered_scalar,
        "recovered": recovered_scalar is not None,
        "verified_candidates": verified_candidates,
    }


# ============================================================
# MULTI-SHOT RECOVERY PROBABILITIES
# ============================================================

def validate_probability(value):
    if isinstance(value, bool):
        raise TypeError(
            "Expected numerical probability"
        )

    value = float(value)

    if (
        not isfinite(value)
        or not 0.0 <= value <= 1.0
    ):
        raise ValueError(
            "Probability outside [0, 1]"
        )

    return value


def independent_shot_success_probability(
    single_sample_probability,
    shots,
):
    probability = validate_probability(
        single_sample_probability
    )

    shots = integer_at_least(
        shots,
        "shots",
        1,
    )

    if probability == 0.0:
        return 0.0

    if probability == 1.0:
        return 1.0

    return -expm1(
        shots * log1p(-probability)
    )


def minimum_shots_for_target(
    single_sample_probability,
    target_probability=0.95,
):
    probability = validate_probability(
        single_sample_probability
    )

    target = validate_probability(
        target_probability
    )

    if not 0.0 < target < 1.0:
        raise ValueError(
            "Target probability must be strictly between zero and one"
        )

    if probability == 0.0:
        return None

    if probability == 1.0:
        return 1

    shots = max(
        1,
        ceil(
            log1p(-target)
            / log1p(-probability)
        ),
    )

    return shots


# ============================================================
# REPRODUCIBLE SAMPLING EXPERIMENTS
# ============================================================

def run_sampling_experiments(
    problem,
    k_bits=None,
    ell_bits=None,
    *,
    shot_counts=DEFAULT_SHOT_COUNTS,
    seeds=DEFAULT_SEEDS,
    policy="solve_congruence",
    verify_gate_distribution=False,
):
    k_bits, ell_bits = (
        resolve_binary_widths(
            problem,
            k_bits,
            ell_bits,
        )
    )

    validate_policy(policy)

    shot_counts = tuple(
        integer_at_least(
            shots,
            "shots",
            1,
        )
        for shots in shot_counts
    )

    seeds = tuple(
        integer_at_least(
            seed,
            "seed",
            0,
        )
        for seed in seeds
    )

    if not shot_counts or not seeds:
        raise ValueError(
            "Shot counts and seeds must not be empty"
        )

    distribution = (
        factorized_fourier_distribution(
            problem,
            1 << k_bits,
            1 << ell_bits,
        )
    )

    max_reference_error = None

    if verify_gate_distribution:

        gate_distribution = (
            gate_fourier_distribution(
                problem,
                k_bits,
                ell_bits,
            )
        )

        max_reference_error = float(
            np.max(
                np.abs(
                    gate_distribution
                    - distribution
                )
            )
        )

        if max_reference_error > TOLERANCE:
            raise RuntimeError(
                "Gate simulation disagrees with reference"
            )

    theoretical = recovery_statistics(
        problem,
        distribution,
        policy=policy,
    )

    single_sample_probability = theoretical[
        "verified_candidate_probability"
    ]

    runs = []

    for shots in shot_counts:
        for seed in seeds:

            counts = sample_fourier_counts(
                problem,
                distribution,
                shots,
                seed,
            )

            result = analyze_counts(
                problem,
                counts,
                k_bits,
                ell_bits,
                policy=policy,
            )

            result["seed"] = seed

            result[
                "theoretical_single_sample_probability"
            ] = single_sample_probability

            result[
                "theoretical_multi_shot_probability"
            ] = independent_shot_success_probability(
                single_sample_probability,
                shots,
            )

            runs.append(result)

    return {
        "method": "factorized_reference_multinomial",
        "modulus": problem.curve.p,
        "subgroup_order": problem.subgroup_order,
        "k_bits": k_bits,
        "ell_bits": ell_bits,
        "k_domain_size": 1 << k_bits,
        "ell_domain_size": 1 << ell_bits,
        "recovery_policy": policy,
        "gate_reference_max_error": max_reference_error,
        "theoretical": theoretical,
        "minimum_shots_95_percent": (
            minimum_shots_for_target(
                single_sample_probability,
                0.95,
            )
        ),
        "minimum_shots_99_percent": (
            minimum_shots_for_target(
                single_sample_probability,
                0.99,
            )
        ),
        "runs": runs,
    }