"""Fourier-frequency candidate recovery for parameterized toy ECDLP.

Candidate generation uses only measured Fourier frequencies,
domain sizes and the subgroup order.

Candidates are verified using ordinary elliptic-curve scalar
multiplication, independently of reference subgroup enumeration.
"""

from dataclasses import dataclass
from math import gcd

import numpy as np

from ecc_parameterized_reference import (
    require_integer,
)

from ecc_parameterized_ecdlp_reference import (
    validate_problem,
    validate_domain_size,
    validate_domains,
    validate_distribution,
)


RECOVERY_POLICIES = (
    "unit_only",
    "solve_congruence",
)

RECOVERY_STATUSES = (
    "verified",
    "rejected",
    "uninformative",
    "inconsistent",
    "noninvertible",
)


# ============================================================
# FREQUENCY VALIDATION AND MAPPING
# ============================================================

def validate_policy(policy):
    if policy not in RECOVERY_POLICIES:
        raise ValueError(
            f"Unsupported recovery policy: {policy}"
        )

    return policy


def validate_frequency(
    frequency,
    domain_size,
    name,
):
    require_integer(
        frequency,
        name,
    )

    if not 0 <= frequency < domain_size:
        raise ValueError(
            f"{name} outside frequency domain"
        )

    return frequency


def group_frequency(
    problem,
    sample,
    domain_size,
):
    """Map a measured frequency to the nearest subgroup frequency.

    Exact integer arithmetic is used, with half-way ties rounded
    upward before reducing modulo the subgroup order.
    """

    validate_domain_size(
        problem,
        domain_size,
    )

    sample = validate_frequency(
        sample,
        domain_size,
        "sample",
    )

    order = problem.subgroup_order

    return (
        (2 * order * sample + domain_size)
        // (2 * domain_size)
    ) % order


# ============================================================
# GENERAL MODULAR CONGRUENCE SOLVER
# ============================================================

def congruence_candidates(
    subgroup_order,
    a,
    b,
    policy="solve_congruence",
):
    """Generate scalar candidates satisfying a*d = b modulo r.

    A zero first frequency is never used to enumerate all
    possible subgroup scalars.
    """

    require_integer(
        subgroup_order,
        "subgroup_order",
    )

    if subgroup_order < 2:
        raise ValueError(
            "Subgroup order must be at least two"
        )

    validate_policy(policy)

    a = validate_frequency(
        a,
        subgroup_order,
        "a",
    )

    b = validate_frequency(
        b,
        subgroup_order,
        "b",
    )

    if a == 0:
        return ()

    divisor = gcd(
        a,
        subgroup_order,
    )

    if b % divisor:
        return ()

    if (
        policy == "unit_only"
        and divisor != 1
    ):
        return ()

    reduced_order = (
        subgroup_order // divisor
    )

    reduced_a = a // divisor

    reduced_b = b // divisor

    base = (
        reduced_b
        * pow(
            reduced_a,
            -1,
            reduced_order,
        )
    ) % reduced_order

    return tuple(
        base + offset * reduced_order
        for offset in range(divisor)
    )


# ============================================================
# RECOVERY OUTCOME
# ============================================================

@dataclass(frozen=True)
class RecoveryOutcome:
    """Candidate generation and verification result."""

    a: int
    b: int
    divisor: int
    status: str
    candidates: tuple
    verified_scalar: int | None

    @property
    def candidate_count(self):
        return len(
            self.candidates
        )

    @property
    def recovered(self):
        return (
            self.verified_scalar is not None
        )


# ============================================================
# RECOVERY CLASSIFIER
# ============================================================

class RecoveryClassifier:
    """Recover and verify candidates without subgroup lookup.

    Caches are used only to avoid repeating the same scalar
    multiplication during reference-statistics evaluation.

    No reference scalar is supplied to the classifier.
    """

    def __init__(
        self,
        problem,
        policy="solve_congruence",
    ):
        self.problem = validate_problem(
            problem
        )

        self.policy = validate_policy(
            policy
        )

        self._verification_cache = {}

        self._outcome_cache = {}

    def _verify_candidate(self, candidate):

        if candidate not in self._verification_cache:

            point = (
                self.problem.curve.scalar_mul(
                    candidate,
                    self.problem.generator,
                )
            )

            self._verification_cache[candidate] = (
                point == self.problem.public_key
            )

        return self._verification_cache[
            candidate
        ]

    def classify_group_frequencies(
        self,
        a,
        b,
    ):
        """Classify a pair of mapped subgroup frequencies."""

        order = self.problem.subgroup_order

        a = validate_frequency(
            a,
            order,
            "a",
        )

        b = validate_frequency(
            b,
            order,
            "b",
        )

        key = (a, b)

        if key in self._outcome_cache:
            return self._outcome_cache[key]

        divisor = gcd(a, order)

        candidates = ()

        verified_scalar = None

        if a == 0:

            status = (
                "uninformative"
                if b == 0
                else "inconsistent"
            )

        elif b % divisor:

            status = "inconsistent"

        elif (
            self.policy == "unit_only"
            and divisor != 1
        ):

            status = "noninvertible"

        else:

            candidates = (
                congruence_candidates(
                    order,
                    a,
                    b,
                    self.policy,
                )
            )

            verified = tuple(
                candidate
                for candidate in candidates
                if self._verify_candidate(
                    candidate
                )
            )

            if len(verified) > 1:
                raise RuntimeError(
                    "Multiple verified scalars in cyclic subgroup"
                )

            if verified:

                verified_scalar = verified[0]

                status = "verified"

            else:

                status = "rejected"

        outcome = RecoveryOutcome(
            a=a,
            b=b,
            divisor=divisor,
            status=status,
            candidates=candidates,
            verified_scalar=verified_scalar,
        )

        self._outcome_cache[key] = (
            outcome
        )

        return outcome

    def classify_sample(
        self,
        u,
        v,
        k_domain_size,
        ell_domain_size=None,
    ):
        """Map and classify a measured Fourier frequency pair."""

        k_domain_size, ell_domain_size = (
            validate_domains(
                self.problem,
                k_domain_size,
                ell_domain_size,
            )
        )

        a = group_frequency(
            self.problem,
            u,
            k_domain_size,
        )

        b = group_frequency(
            self.problem,
            v,
            ell_domain_size,
        )

        return self.classify_group_frequencies(
            a,
            b,
        )


# ============================================================
# SINGLE-SAMPLE CONVENIENCE INTERFACES
# ============================================================

def classify_sample(
    problem,
    u,
    v,
    k_domain_size,
    ell_domain_size=None,
    *,
    policy="solve_congruence",
):
    classifier = RecoveryClassifier(
        problem,
        policy,
    )

    return classifier.classify_sample(
        u,
        v,
        k_domain_size,
        ell_domain_size,
    )


def verified_candidate(
    problem,
    u,
    v,
    k_domain_size,
    ell_domain_size=None,
    *,
    policy="solve_congruence",
):
    """Return a verified scalar or None."""

    outcome = classify_sample(
        problem,
        u,
        v,
        k_domain_size,
        ell_domain_size,
        policy=policy,
    )

    return outcome.verified_scalar


# ============================================================
# EFFICIENT EXACT PROBABILITY ACCOUNTING
# ============================================================

def group_frequency_masses(
    problem,
    distribution,
):
    """Aggregate binary-domain probability into subgroup bins.

    This avoids performing candidate recovery separately for
    every binary-domain frequency pair.
    """

    probabilities = validate_distribution(
        problem,
        distribution,
    )

    k_domain_size, ell_domain_size = (
        probabilities.shape
    )

    order = problem.subgroup_order

    k_frequencies = np.arange(
        k_domain_size,
        dtype=np.int64,
    )

    ell_frequencies = np.arange(
        ell_domain_size,
        dtype=np.int64,
    )

    a = (
        (
            2 * order * k_frequencies
            + k_domain_size
        )
        // (2 * k_domain_size)
    ) % order

    b = (
        (
            2 * order * ell_frequencies
            + ell_domain_size
        )
        // (2 * ell_domain_size)
    ) % order

    indices = (
        a[:, None] * order
        + b[None, :]
    )

    masses = np.bincount(
        indices.reshape(-1),
        weights=probabilities.reshape(-1),
        minlength=order ** 2,
    ).reshape(order, order)

    return masses


def recovery_statistics(
    problem,
    distribution,
    *,
    policy="solve_congruence",
):
    """Exact ideal recovery and candidate-verification statistics.

    Expected verification counts describe the selected classical
    policy checking all candidates for a sample. Internal caches
    accelerate this numerical analysis but do not reduce the
    reported candidate-verification workload.
    """

    validate_policy(policy)

    probabilities = validate_distribution(
        problem,
        distribution,
    )

    k_domain_size, ell_domain_size = (
        probabilities.shape
    )

    masses = group_frequency_masses(
        problem,
        probabilities,
    )

    classifier = RecoveryClassifier(
        problem,
        policy,
    )

    totals = {
        status: 0.0
        for status in RECOVERY_STATUSES
    }

    expected_candidates = 0.0

    maximum_candidates = 0

    for a, b in zip(
        *np.nonzero(masses)
    ):
        probability = float(
            masses[a, b]
        )

        outcome = (
            classifier.classify_group_frequencies(
                int(a),
                int(b),
            )
        )

        totals[outcome.status] += (
            probability
        )

        expected_candidates += (
            probability
            * outcome.candidate_count
        )

        maximum_candidates = max(
            maximum_candidates,
            outcome.candidate_count,
        )

    probability_sum = sum(
        totals.values()
    )

    if not np.isclose(
        probability_sum,
        1.0,
        atol=1e-10,
        rtol=0,
    ):
        raise RuntimeError(
            "Recovery probability accounting mismatch"
        )

    return {
        "recovery_policy": policy,
        "subgroup_order": problem.subgroup_order,
        "k_domain_size": k_domain_size,
        "ell_domain_size": ell_domain_size,
        "verified_candidate_probability": (
            totals["verified"]
        ),
        "rejected_candidate_probability": (
            totals["rejected"]
        ),
        "uninformative_probability": (
            totals["uninformative"]
        ),
        "inconsistent_probability": (
            totals["inconsistent"]
        ),
        "noninvertible_probability": (
            totals["noninvertible"]
        ),
        "candidate_generation_probability": (
            totals["verified"]
            + totals["rejected"]
        ),
        "zero_first_group_frequency_probability": (
            float(masses[0, :].sum())
        ),
        "zero_frequency_probability": (
            float(probabilities[0, 0])
        ),
        "expected_candidates_per_sample": (
            expected_candidates
        ),
        "expected_verifications_per_sample": (
            expected_candidates
        ),
        "maximum_candidates_per_sample": (
            maximum_candidates
        ),
        "probability_sum": probability_sum,
    }