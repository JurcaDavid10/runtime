import numpy as np
import pytest

from ecc_reference import (
    CURVE_ORDER,
    GENERATOR,
    PUBLIC_KEY,
    enumerate_curve_points,
    scalar_mul,
)

from ecc_point_encoding import (
    encode_point,
    INFINITY_CODE,
)

from ecc_ecdlp_reference import (
    GROUP_DOMAIN,
    BINARY_DOMAIN,
    oracle_labels,
    point_probabilities,
    conditional_fourier_distribution,
    fourier_distribution,
    group_frequency,
    scalar_candidate,
    verified_candidate,
    recovery_statistics,
    analyze_reference,
)


@pytest.mark.parametrize(
    "domain_size",
    [GROUP_DOMAIN, BINARY_DOMAIN],
)
def test_oracle_encoding(domain_size):

    labels = oracle_labels(domain_size)

    assert labels.shape == (
        domain_size,
        domain_size,
    )

    assert labels[0, 0] == INFINITY_CODE

    assert labels[1, 0] == encode_point(GENERATOR)

    assert labels[0, 1] == encode_point(PUBLIC_KEY)

    assert labels[12, 1] == INFINITY_CODE

    assert set(np.unique(labels)) == {
        encode_point(point)
        for point in enumerate_curve_points()
    }


def test_group_domain_output_distribution():

    labels = oracle_labels(GROUP_DOMAIN)

    probabilities = point_probabilities(labels)

    assert len(probabilities) == CURVE_ORDER

    for probability in probabilities.values():

        assert probability == pytest.approx(
            1 / CURVE_ORDER
        )


@pytest.mark.parametrize(
    "domain_size",
    [GROUP_DOMAIN, BINARY_DOMAIN],
)
def test_conditional_distribution_normalization(domain_size):

    labels = oracle_labels(domain_size)

    for encoded in point_probabilities(labels):

        distribution = conditional_fourier_distribution(
            labels,
            encoded,
        )

        assert distribution.sum() == pytest.approx(
            1.0,
            abs=1e-12,
        )

        assert np.all(distribution >= 0)


@pytest.mark.parametrize(
    "scalar",
    range(CURVE_ORDER),
)
def test_exact_group_fourier_distribution(scalar):

    public_key = scalar_mul(
        scalar,
        GENERATOR,
    )

    labels = oracle_labels(
        GROUP_DOMAIN,
        public_key,
    )

    actual = fourier_distribution(labels)

    expected = np.zeros(
        (CURVE_ORDER, CURVE_ORDER)
    )

    for u in range(CURVE_ORDER):

        v = (scalar * u) % CURVE_ORDER

        expected[u, v] = 1 / CURVE_ORDER

    np.testing.assert_allclose(
        actual,
        expected,
        atol=1e-12,
        rtol=0,
    )


def test_binary_domain_normalization():

    labels = oracle_labels(BINARY_DOMAIN)

    distribution = fourier_distribution(labels)

    assert distribution.shape == (32, 32)

    assert distribution.sum() == pytest.approx(
        1.0,
        abs=1e-12,
    )

    assert np.all(distribution >= 0)


def test_binary_zero_frequency_probability():

    labels = oracle_labels(BINARY_DOMAIN)

    _, counts = np.unique(
        labels,
        return_counts=True,
    )

    expected = sum(
        int(count)**2
        for count in counts
    ) / BINARY_DOMAIN**4

    actual = fourier_distribution(labels)

    assert actual[0, 0] == pytest.approx(
        expected,
        abs=1e-12,
    )


def test_exact_frequency_mapping():

    for frequency in range(CURVE_ORDER):

        assert group_frequency(
            frequency,
            GROUP_DOMAIN,
        ) == frequency


def test_verified_exact_candidate():

    assert scalar_candidate(
        2, 14, GROUP_DOMAIN
    ) == 7

    assert verified_candidate(
        2, 14, GROUP_DOMAIN
    ) == 7


def test_verified_binary_candidate():

    assert verified_candidate(
        3, 24, BINARY_DOMAIN
    ) == 7


def test_uninformative_sample():

    assert scalar_candidate(
        0, 0, GROUP_DOMAIN
    ) is None


def test_incorrect_candidate_rejected():

    assert verified_candidate(
        1, 1, GROUP_DOMAIN
    ) is None


def test_group_recovery_probability():

    labels = oracle_labels(GROUP_DOMAIN)

    result = recovery_statistics(
        fourier_distribution(labels)
    )

    assert result[
        "verified_candidate_probability"
    ] == pytest.approx(18 / 19, abs=1e-12)

    assert result[
        "uninformative_probability"
    ] == pytest.approx(1 / 19, abs=1e-12)

    assert result[
        "rejected_candidate_probability"
    ] == pytest.approx(0, abs=1e-12)


def test_binary_recovery_probability():

    result = analyze_reference(BINARY_DOMAIN)

    assert result[
        "verified_candidate_probability"
    ] == pytest.approx(
        0.7569571754746114,
        abs=1e-12,
    )

    assert result[
        "uninformative_probability"
    ] == pytest.approx(
        0.056640625,
        abs=1e-12,
    )

    assert result[
        "rejected_candidate_probability"
    ] == pytest.approx(
        0.1864021995253889,
        abs=1e-12,
    )


@pytest.mark.parametrize(
    "domain_size",
    [0, 16, 64, 19.0],
)
def test_unsupported_domains_rejected(domain_size):

    with pytest.raises(ValueError):

        oracle_labels(domain_size)


@pytest.mark.parametrize(
    "sample",
    [-1, 19],
)
def test_invalid_samples_rejected(sample):

    with pytest.raises(ValueError):

        group_frequency(
            sample,
            GROUP_DOMAIN,
        )


def test_invalid_public_key_rejected():

    with pytest.raises(ValueError):

        oracle_labels(
            GROUP_DOMAIN,
            (99, 99),
        )
