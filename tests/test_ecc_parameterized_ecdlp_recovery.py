"""Tests for generalized Fourier-frequency ECDLP recovery."""

from math import gcd

import numpy as np
import pytest

from ecc_parameterized_reference import (
    PrimeFieldCurve,
)

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPProblem,
)

from ecc_parameterized_ecdlp_reference import (
    factorized_fourier_distribution,
)

from ecc_parameterized_ecdlp_recovery import (
    RECOVERY_STATUSES,
    RecoveryClassifier,
    group_frequency,
    congruence_candidates,
    classify_sample,
    verified_candidate,
    group_frequency_masses,
    recovery_statistics,
)

from ecc_ecdlp_reference import (
    oracle_labels as legacy_oracle_labels,
    fourier_distribution as legacy_fourier_distribution,
    recovery_statistics as legacy_recovery_statistics,
)


def make_problem(case):

    if case == "prime5":
        curve = PrimeFieldCurve(5, 2, 1)
        generator = (0, 1)
        scalar = 2

    elif case == "prime17":
        curve = PrimeFieldCurve(17, 2, 2)
        generator = (5, 1)
        scalar = 7

    elif case == "composite":
        curve = PrimeFieldCurve(7, 1, 0)

        generator = max(
            curve.enumerate_points(),
            key=curve.point_order,
        )

        scalar = 2

    elif case == "zero":
        curve = PrimeFieldCurve(5, 2, 1)
        generator = (0, 1)
        scalar = 0

    elif case == "prime257":
        curve = PrimeFieldCurve(257, 2, 18)
        generator = (0, 77)
        scalar = 2

    else:
        raise ValueError(
            f"Unknown problem case: {case}"
        )

    public_key = curve.scalar_mul(
        scalar,
        generator,
    )

    return (
        ParameterizedECDLPProblem(
            curve=curve,
            generator=generator,
            public_key=public_key,
        ),
        scalar,
    )


# ============================================================
# FREQUENCY MAPPING
# ============================================================

def test_group_frequency_mapping():
    problem, _ = make_problem(
        "prime5"
    )

    order = problem.subgroup_order

    assert order == 7

    for sample in range(order):
        assert group_frequency(
            problem,
            sample,
            order,
        ) == sample

    assert group_frequency(
        problem,
        4,
        8,
    ) == 4

    assert group_frequency(
        problem,
        7,
        8,
    ) == 6

    assert group_frequency(
        problem,
        15,
        16,
    ) == 0


# ============================================================
# EXHAUSTIVE MODULAR CONGRUENCE VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "order",
    (2, 7, 8, 12, 19),
)
def test_congruence_candidates_exhaustive(
    order,
):
    for a in range(order):
        for b in range(order):

            actual = (
                congruence_candidates(
                    order,
                    a,
                    b,
                    "solve_congruence",
                )
            )

            if a == 0:

                # Never enumerate the entire group from
                # an uninformative sample.
                assert actual == ()

                continue

            expected = tuple(
                d
                for d in range(order)
                if (a * d - b) % order == 0
            )

            assert actual == expected

            unit_only = (
                congruence_candidates(
                    order,
                    a,
                    b,
                    "unit_only",
                )
            )

            if gcd(a, order) == 1:
                assert unit_only == expected
            else:
                assert unit_only == ()


# ============================================================
# VERIFIED SINGLE-SAMPLE RECOVERY
# ============================================================

@pytest.mark.parametrize(
    "case",
    ("prime17", "zero"),
)
def test_prime_and_zero_scalar_recovery(
    case,
):
    problem, scalar = make_problem(case)

    order = problem.subgroup_order

    for a in range(1, order):

        b = (a * scalar) % order

        for policy in (
            "unit_only",
            "solve_congruence",
        ):
            outcome = classify_sample(
                problem,
                a,
                b,
                order,
                order,
                policy=policy,
            )

            assert outcome.status == "verified"

            assert outcome.recovered is True

            assert outcome.verified_scalar == scalar

            assert outcome.candidates == (
                scalar,
            )

            assert verified_candidate(
                problem,
                a,
                b,
                order,
                policy=policy,
            ) == scalar


def test_noninvertible_composite_recovery():
    problem, scalar = make_problem(
        "composite"
    )

    assert problem.subgroup_order == 8

    a = 2

    b = (a * scalar) % 8

    assert b == 4

    generalized = classify_sample(
        problem,
        a,
        b,
        8,
        policy="solve_congruence",
    )

    assert generalized.status == "verified"

    assert generalized.divisor == 2

    assert generalized.candidates == (
        2,
        6,
    )

    assert generalized.verified_scalar == 2

    assert generalized.candidate_count == 2

    restricted = classify_sample(
        problem,
        a,
        b,
        8,
        policy="unit_only",
    )

    assert restricted.status == (
        "noninvertible"
    )

    assert restricted.candidates == ()

    assert restricted.verified_scalar is None

    inconsistent = classify_sample(
        problem,
        2,
        3,
        8,
    )

    assert inconsistent.status == (
        "inconsistent"
    )


def test_uninformative_inconsistent_and_rejected():
    problem, _ = make_problem(
        "prime17"
    )

    order = problem.subgroup_order

    classifier = RecoveryClassifier(
        problem
    )

    zero = classifier.classify_sample(
        0,
        0,
        order,
    )

    assert zero.status == (
        "uninformative"
    )

    assert zero.candidate_count == 0

    assert zero.recovered is False

    inconsistent = classifier.classify_sample(
        0,
        1,
        order,
    )

    assert inconsistent.status == (
        "inconsistent"
    )

    assert inconsistent.candidate_count == 0

    rejected = classifier.classify_sample(
        1,
        1,
        order,
    )

    assert rejected.status == "rejected"

    assert rejected.candidates == (1,)

    assert rejected.verified_scalar is None


# ============================================================
# IDEAL SUBGROUP RECOVERY STATISTICS
# ============================================================

@pytest.mark.parametrize(
    "case",
    (
        "prime5",
        "prime17",
        "composite",
        "zero",
    ),
)
def test_ideal_recovery_statistics(
    case,
):
    problem, _ = make_problem(case)

    order = problem.subgroup_order

    distribution = (
        factorized_fourier_distribution(
            problem,
            order,
            order,
        )
    )

    generalized = recovery_statistics(
        problem,
        distribution,
        policy="solve_congruence",
    )

    restricted = recovery_statistics(
        problem,
        distribution,
        policy="unit_only",
    )

    invertible_count = sum(
        gcd(a, order) == 1
        for a in range(order)
    )

    assert generalized[
        "verified_candidate_probability"
    ] == pytest.approx(
        (order - 1) / order,
        abs=1e-12,
    )

    assert restricted[
        "verified_candidate_probability"
    ] == pytest.approx(
        invertible_count / order,
        abs=1e-12,
    )

    assert restricted[
        "noninvertible_probability"
    ] == pytest.approx(
        (
            order - 1 - invertible_count
        ) / order,
        abs=1e-12,
    )

    for statistics in (
        generalized,
        restricted,
    ):
        assert statistics[
            "uninformative_probability"
        ] == pytest.approx(
            1.0 / order,
            abs=1e-12,
        )

        assert statistics[
            "rejected_candidate_probability"
        ] == pytest.approx(
            0.0,
            abs=1e-12,
        )

        assert statistics[
            "probability_sum"
        ] == pytest.approx(1.0)


# ============================================================
# LEGACY FIXED-CURVE AGREEMENT
# ============================================================

@pytest.mark.parametrize(
    "domain_size",
    (19, 32),
)
def test_legacy_recovery_probability_agreement(
    domain_size,
):
    problem, _ = make_problem(
        "prime17"
    )

    legacy_distribution = (
        legacy_fourier_distribution(
            legacy_oracle_labels(
                domain_size
            )
        )
    )

    legacy = legacy_recovery_statistics(
        legacy_distribution
    )

    actual = recovery_statistics(
        problem,
        factorized_fourier_distribution(
            problem,
            domain_size,
        ),
        policy="unit_only",
    )

    assert actual[
        "verified_candidate_probability"
    ] == pytest.approx(
        legacy[
            "verified_candidate_probability"
        ],
        abs=1e-12,
    )

    assert actual[
        "rejected_candidate_probability"
    ] == pytest.approx(
        legacy[
            "rejected_candidate_probability"
        ],
        abs=1e-12,
    )

    # The legacy implementation classified every zero
    # first frequency as uninformative.
    #
    # The new implementation distinguishes genuinely
    # uninformative and inconsistent frequency pairs.
    assert (
        actual["uninformative_probability"]
        + actual["inconsistent_probability"]
    ) == pytest.approx(
        legacy["uninformative_probability"],
        abs=1e-12,
    )


# ============================================================
# INDEPENDENT RECTANGULAR PROBABILITY ACCOUNTING
# ============================================================

@pytest.mark.parametrize(
    "k_domain,ell_domain",
    ((4, 8), (8, 4)),
)
def test_rectangular_group_mass_and_statistics(
    k_domain,
    ell_domain,
):
    problem, _ = make_problem(
        "prime5"
    )

    distribution = (
        factorized_fourier_distribution(
            problem,
            k_domain,
            ell_domain,
        )
    )

    masses = group_frequency_masses(
        problem,
        distribution,
    )

    order = problem.subgroup_order

    expected_masses = np.zeros(
        (order, order),
        dtype=float,
    )

    explicit = {
        status: 0.0
        for status in RECOVERY_STATUSES
    }

    classifier = RecoveryClassifier(
        problem
    )

    expected_candidates = 0.0

    for u in range(k_domain):
        for v in range(ell_domain):

            probability = float(
                distribution[u, v]
            )

            outcome = classifier.classify_sample(
                u,
                v,
                k_domain,
                ell_domain,
            )

            expected_masses[
                outcome.a,
                outcome.b,
            ] += probability

            explicit[outcome.status] += (
                probability
            )

            expected_candidates += (
                probability
                * outcome.candidate_count
            )

    np.testing.assert_allclose(
        masses,
        expected_masses,
        atol=1e-12,
        rtol=0,
    )

    statistics = recovery_statistics(
        problem,
        distribution,
    )

    for status in RECOVERY_STATUSES:

        key = (
            f"{status}_candidate_probability"
            if status in (
                "verified",
                "rejected",
            )
            else f"{status}_probability"
        )

        assert statistics[key] == (
            pytest.approx(
                explicit[status],
                abs=1e-12,
            )
        )

    assert statistics[
        "expected_candidates_per_sample"
    ] == pytest.approx(
        expected_candidates,
        abs=1e-12,
    )


# ============================================================
# LARGEST EXTENDED-WIDTH RECOVERY STUDY
# ============================================================

def test_largest_extended_width_recovery():
    problem, _ = make_problem(
        "prime257"
    )

    distribution = (
        factorized_fourier_distribution(
            problem,
            1024,
            1024,
        )
    )

    statistics = recovery_statistics(
        problem,
        distribution,
    )

    assert statistics[
        "probability_sum"
    ] == pytest.approx(
        1.0,
        abs=1e-12,
    )

    assert (
        0.0
        < statistics[
            "verified_candidate_probability"
        ]
        < 1.0
    )

    assert statistics[
        "maximum_candidates_per_sample"
    ] == 1

    assert (
        statistics[
            "expected_verifications_per_sample"
        ]
        <= 1.0 + 1e-12
    )


# ============================================================
# INVALID INPUT VALIDATION
# ============================================================

def test_invalid_recovery_inputs():
    problem, _ = make_problem(
        "prime17"
    )

    with pytest.raises(ValueError):
        RecoveryClassifier(
            problem,
            "unsupported_policy",
        )

    with pytest.raises(ValueError):
        group_frequency(
            problem,
            32,
            32,
        )

    with pytest.raises(TypeError):
        group_frequency(
            problem,
            True,
            32,
        )

    with pytest.raises(ValueError):
        congruence_candidates(
            1,
            0,
            0,
        )

    with pytest.raises(ValueError):
        congruence_candidates(
            19,
            -1,
            0,
        )

    with pytest.raises(ValueError):
        recovery_statistics(
            problem,
            np.zeros(
                (32, 32)
            ),
        )