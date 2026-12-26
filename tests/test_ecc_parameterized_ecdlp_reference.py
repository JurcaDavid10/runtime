"""Validation of parameterized ECDLP probability references."""

import numpy as np
import pytest

import ecc_parameterized_ecdlp_reference as reference

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPProblem,
)

from ecc_parameterized_ecdlp_reference import (
    validate_domains,
    oracle_labels,
    validate_labels,
    validate_distribution,
    point_probabilities,
    conditional_fourier_distribution,
    fourier_distribution,
    factorized_fourier_distribution,
    analyze_reference,
)

from ecc_ecdlp_reference import (
    oracle_labels as legacy_oracle_labels,
    fourier_distribution as legacy_fourier_distribution,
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

    problem = ParameterizedECDLPProblem(
        curve=curve,
        generator=generator,
        public_key=public_key,
    )

    return problem, scalar


# ============================================================
# ORACLE LABEL VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "case,k_domain,ell_domain",
    (
        ("prime5", 4, 8),
        ("prime17", 8, 16),
        ("composite", 4, 8),
    ),
)
def test_oracle_labels_against_direct_arithmetic(
    case,
    k_domain,
    ell_domain,
):
    problem, _ = make_problem(case)

    encoding = PointEncoding(
        problem.curve
    )

    labels = oracle_labels(
        problem,
        k_domain,
        ell_domain,
    )

    assert labels.shape == (
        k_domain,
        ell_domain,
    )

    for k in range(k_domain):
        for ell in range(ell_domain):

            point = (
                problem.curve.double_scalar_mul(
                    k,
                    ell,
                    problem.generator,
                    problem.public_key,
                )
            )

            assert labels[k, ell] == (
                encoding.encode(point)
            )

    assert labels[0, 0] == (
        encoding.encode(INFINITY)
    )


# ============================================================
# INDEPENDENT NUMERICAL METHODS
# ============================================================

@pytest.mark.parametrize(
    "case,k_domain,ell_domain",
    (
        ("prime5", 4, 8),
        ("prime5", 8, 4),
        ("prime17", 16, 32),
        ("composite", 8, 16),
        ("zero", 4, 8),
    ),
)
def test_factorized_agrees_with_output_class_fft(
    case,
    k_domain,
    ell_domain,
):
    problem, _ = make_problem(case)

    labels = oracle_labels(
        problem,
        k_domain,
        ell_domain,
    )

    explicit = fourier_distribution(
        problem,
        labels,
    )

    factorized = (
        factorized_fourier_distribution(
            problem,
            k_domain,
            ell_domain,
        )
    )

    np.testing.assert_allclose(
        explicit,
        factorized,
        atol=1e-12,
        rtol=0,
    )

    assert factorized.sum() == pytest.approx(
        1.0,
        abs=1e-12,
    )


# ============================================================
# EXACT SUBGROUP-DOMAIN PROBABILITIES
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
def test_exact_group_fourier_distribution(
    case,
):
    problem, scalar = make_problem(case)

    order = problem.subgroup_order

    actual = (
        factorized_fourier_distribution(
            problem,
            order,
            order,
        )
    )

    expected = np.zeros(
        (order, order),
        dtype=np.float64,
    )

    for u in range(order):
        v = (scalar * u) % order

        expected[u, v] = (
            1.0 / order
        )

    np.testing.assert_allclose(
        actual,
        expected,
        atol=1e-12,
        rtol=0,
    )


# ============================================================
# CONDITIONAL AND MARGINAL PROBABILITIES
# ============================================================

@pytest.mark.parametrize(
    "domain_size",
    (7, 8),
)
def test_conditional_and_point_probabilities(
    domain_size,
):
    problem, _ = make_problem(
        "prime5"
    )

    labels = oracle_labels(
        problem,
        domain_size,
    )

    weights = point_probabilities(
        problem,
        labels,
    )

    assert sum(weights.values()) == (
        pytest.approx(1.0)
    )

    combined = np.zeros(
        labels.shape,
        dtype=np.float64,
    )

    for code, weight in weights.items():

        conditional = (
            conditional_fourier_distribution(
                problem,
                labels,
                code,
            )
        )

        assert conditional.sum() == (
            pytest.approx(1.0)
        )

        combined += weight * conditional

        if domain_size == problem.subgroup_order:
            assert weight == pytest.approx(
                1.0 / problem.subgroup_order
            )

    expected = (
        factorized_fourier_distribution(
            problem,
            domain_size,
        )
    )

    np.testing.assert_allclose(
        combined,
        expected,
        atol=1e-12,
        rtol=0,
    )


# ============================================================
# AGREEMENT WITH PREVIOUS FIXED-CURVE IMPLEMENTATION
# ============================================================

@pytest.mark.parametrize(
    "domain_size",
    (19, 32),
)
def test_legacy_reference_agreement(
    domain_size,
):
    problem, _ = make_problem(
        "prime17"
    )

    legacy = legacy_fourier_distribution(
        legacy_oracle_labels(
            domain_size
        )
    )

    parameterized = (
        factorized_fourier_distribution(
            problem,
            domain_size,
        )
    )

    np.testing.assert_allclose(
        legacy,
        parameterized,
        atol=1e-12,
        rtol=0,
    )


# ============================================================
# LARGEST EXTENDED-WIDTH REFERENCE
# ============================================================

def test_largest_extended_width_reference():
    problem, _ = make_problem(
        "prime257"
    )

    probabilities = (
        factorized_fourier_distribution(
            problem,
            1024,
            1024,
        )
    )

    assert probabilities.shape == (
        1024,
        1024,
    )

    assert np.isfinite(
        probabilities
    ).all()

    assert np.all(
        probabilities >= 0
    )

    assert probabilities.sum() == (
        pytest.approx(
            1.0,
            abs=1e-12,
        )
    )

    labels = oracle_labels(
        problem,
        1024,
        1024,
    )

    weights = point_probabilities(
        problem,
        labels,
    )

    # Independent analytical zero-frequency identity:
    # P(0,0) = sum_R P(R)^2.
    expected_zero = sum(
        weight ** 2
        for weight in weights.values()
    )

    assert probabilities[0, 0] == (
        pytest.approx(
            expected_zero,
            abs=1e-12,
        )
    )

    assert len(weights) == (
        problem.subgroup_order
    )

    summary = analyze_reference(
        problem,
        1024,
        1024,
    )

    assert summary["scalar_pair_count"] == (
        1048576
    )

    assert summary[
        "distinct_output_points"
    ] == problem.subgroup_order


# ============================================================
# INVALID INPUT AND COMPUTATIONAL BUDGET TESTS
# ============================================================

@pytest.mark.parametrize(
    "k_domain,ell_domain",
    (
        (0, 8),
        (1, 8),
        (4, 3),
        (2048, 8),
        (True, 8),
        (4, 8.0),
    ),
)
def test_invalid_domains(
    k_domain,
    ell_domain,
):
    problem, _ = make_problem(
        "prime5"
    )

    with pytest.raises(
        (TypeError, ValueError)
    ):
        validate_domains(
            problem,
            k_domain,
            ell_domain,
        )


def test_invalid_labels_and_distributions():
    problem, _ = make_problem(
        "prime5"
    )

    with pytest.raises(
        ValueError,
    ):
        validate_labels(
            problem,
            np.zeros(
                (4, 8),
                dtype=float,
            ),
        )

    with pytest.raises(
        ValueError,
        match="Invalid subgroup output encoding",
    ):
        validate_labels(
            problem,
            np.full(
                (4, 8),
                -1,
                dtype=np.int64,
            ),
        )

    with pytest.raises(ValueError):
        validate_distribution(
            problem,
            np.zeros(
                (4, 8),
                dtype=float,
            ),
        )

    with pytest.raises(ValueError):
        validate_distribution(
            problem,
            np.ones(
                (4, 8),
                dtype=complex,
            ),
        )

    with pytest.raises(ValueError):
        validate_distribution(
            problem,
            np.full(
                (4, 8),
                np.nan,
            ),
        )

    labels = oracle_labels(
        problem,
        4,
        8,
    )

    with pytest.raises(
        ValueError,
        match="zero probability",
    ):
        conditional_fourier_distribution(
            problem,
            labels,
            -1,
        )


def test_output_class_fft_work_guard(
    monkeypatch,
):
    problem, _ = make_problem(
        "prime5"
    )

    labels = oracle_labels(
        problem,
        4,
        8,
    )

    monkeypatch.setattr(
        reference,
        "MAX_LABEL_FFT_WORK",
        1,
    )

    with pytest.raises(
        ValueError,
        match="work budget exceeded",
    ):
        fourier_distribution(
            problem,
            labels,
        )

    # The factorized approach remains available.
    probabilities = (
        factorized_fourier_distribution(
            problem,
            4,
            8,
        )
    )

    assert probabilities.sum() == (
        pytest.approx(1.0)
    )