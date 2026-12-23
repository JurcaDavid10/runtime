"""Algorithm-level Fourier sampling reference for toy-curve ECDLP.

Restricted to the existing order-19 elliptic-curve group.

This module evaluates the scalar-register measurement distribution
without constructing the full reversible arithmetic circuit.
"""

import json

from operator import index

import numpy as np

from ecc_reference import (
    CURVE_ORDER,
    GENERATOR,
    PUBLIC_KEY,
    Point,
    is_on_curve,
    scalar_mul,
    double_scalar_mul,
)

from ecc_point_encoding import (
    encode_point,
    decode_point,
)


GROUP_DOMAIN = CURVE_ORDER
SCALAR_BITS = (CURVE_ORDER - 1).bit_length()
BINARY_DOMAIN = 1 << SCALAR_BITS

SUPPORTED_DOMAINS = (
    GROUP_DOMAIN,
    BINARY_DOMAIN,
)


def validate_domain(domain_size):

    if (
        type(domain_size) is not int
        or domain_size not in SUPPORTED_DOMAINS
    ):

        raise ValueError(
            "Expected the order-19 or binary-32 toy domain."
        )


def oracle_labels(
    domain_size: int,
    public_key: Point = PUBLIC_KEY,
) -> np.ndarray:
    """Return canonical encodings of f(k, ell) = kG + ellQ."""

    validate_domain(domain_size)

    if not is_on_curve(public_key):

        raise ValueError("Invalid public key.")

    labels = np.empty(
        (domain_size, domain_size),
        dtype=np.int64,
    )

    for k in range(domain_size):

        for ell in range(domain_size):

            point = double_scalar_mul(
                k,
                ell,
                base_g=GENERATOR,
                base_q=public_key,
            )

            labels[k, ell] = encode_point(point)

    return labels


def validate_labels(labels):

    labels = np.asarray(labels)

    if (
        labels.ndim != 2
        or labels.shape[0] != labels.shape[1]
        or not np.issubdtype(labels.dtype, np.integer)
    ):

        raise ValueError(
            "Expected a square integer oracle label array."
        )

    validate_domain(labels.shape[0])

    for encoded in np.unique(labels):

        decode_point(int(encoded))

    return labels


def point_probabilities(labels):
    """Distribution of the encoded output point."""

    labels = validate_labels(labels)

    codes, counts = np.unique(
        labels,
        return_counts=True,
    )

    return {
        int(code): int(count) / labels.size
        for code, count in zip(codes, counts)
    }


def conditional_fourier_distribution(
    labels,
    encoded_point,
):
    """Fourier distribution conditioned on a measured output point."""

    labels = validate_labels(labels)

    encoded_point = index(encoded_point)

    decode_point(encoded_point)

    mask = labels == encoded_point

    count = int(np.count_nonzero(mask))

    if not count:

        raise ValueError(
            "Output point has zero probability."
        )

    # Normalized coherent superposition of all scalar pairs
    # producing the selected output point.
    amplitudes = (
        mask.astype(np.float64) / np.sqrt(count)
    )

    # Negative-phase Fourier transform, equivalent to applying
    # an inverse QFT to each scalar register.
    transformed = np.fft.fft2(
        amplitudes,
        norm="ortho",
    )

    probabilities = np.abs(transformed) ** 2

    if not np.isclose(
        probabilities.sum(),
        1.0,
        atol=1e-12,
        rtol=0,
    ):

        raise ValueError(
            "Conditional Fourier distribution is not normalized."
        )

    return probabilities


def fourier_distribution(labels):
    """Marginal scalar-register distribution after Fourier transforms.

    Orthogonal output-point classes are combined as probabilities,
    not as amplitudes.
    """

    labels = validate_labels(labels)

    distribution = np.zeros(
        labels.shape,
        dtype=np.float64,
    )

    for encoded, weight in point_probabilities(labels).items():

        conditional = conditional_fourier_distribution(
            labels,
            encoded,
        )

        distribution += weight * conditional

    if not np.isclose(
        distribution.sum(),
        1.0,
        atol=1e-12,
        rtol=0,
    ):

        raise ValueError(
            "Marginal Fourier distribution is not normalized."
        )

    return distribution


def group_frequency(
    sample: int,
    domain_size: int,
) -> int:
    """Map a Fourier index to its nearest order-19 frequency.

    For the binary domain, this is a deliberately simple
    nearest-frequency post-processing heuristic.
    """

    validate_domain(domain_size)

    sample = index(sample)

    if not 0 <= sample < domain_size:

        raise ValueError(
            "Fourier sample outside the domain."
        )

    return (
        (2 * CURVE_ORDER * sample + domain_size)
        // (2 * domain_size)
    ) % CURVE_ORDER


def scalar_candidate(
    u: int,
    v: int,
    domain_size: int,
):
    """Return a toy-curve scalar candidate, if informative."""

    a = group_frequency(u, domain_size)
    b = group_frequency(v, domain_size)

    if a == 0:

        return None

    return (
        b * pow(a, -1, CURVE_ORDER)
    ) % CURVE_ORDER


def verified_candidate(
    u: int,
    v: int,
    domain_size: int,
    public_key: Point = PUBLIC_KEY,
):
    """Accept a scalar candidate only if it matches the toy public point."""

    if not is_on_curve(public_key):

        raise ValueError("Invalid public key.")

    candidate = scalar_candidate(
        u,
        v,
        domain_size,
    )

    if candidate is None:

        return None

    if scalar_mul(candidate, GENERATOR) != public_key:

        return None

    return candidate


def recovery_statistics(
    distribution,
    public_key: Point = PUBLIC_KEY,
):
    """Calculate exact probability masses for sample outcomes."""

    distribution = np.asarray(
        distribution,
        dtype=np.float64,
    )

    if (
        distribution.ndim != 2
        or distribution.shape[0] != distribution.shape[1]
    ):

        raise ValueError(
            "Expected a square probability distribution."
        )

    domain_size = distribution.shape[0]

    validate_domain(domain_size)

    if not is_on_curve(public_key):

        raise ValueError("Invalid public key.")

    if (
        not np.isfinite(distribution).all()
        or np.any(distribution < 0)
        or not np.isclose(
            distribution.sum(),
            1.0,
            atol=1e-12,
            rtol=0,
        )
    ):

        raise ValueError(
            "Invalid probability distribution."
        )

    verified = 0.0
    uninformative = 0.0
    rejected = 0.0

    for u in range(domain_size):

        for v in range(domain_size):

            probability = float(
                distribution[u, v]
            )

            candidate = scalar_candidate(
                u,
                v,
                domain_size,
            )

            if candidate is None:

                uninformative += probability

            elif scalar_mul(candidate, GENERATOR) == public_key:

                verified += probability

            else:

                rejected += probability

    return {
        "domain_size": domain_size,
        "verified_candidate_probability": verified,
        "uninformative_probability": uninformative,
        "rejected_candidate_probability": rejected,
    }


def analyze_reference(
    domain_size: int,
    public_key: Point = PUBLIC_KEY,
):

    labels = oracle_labels(
        domain_size,
        public_key,
    )

    distribution = fourier_distribution(labels)

    output_probabilities = point_probabilities(labels)

    return {
        "group_order": CURVE_ORDER,
        "domain_size": domain_size,
        "scalar_pair_count": labels.size,
        "distinct_output_points": len(output_probabilities),
        "distribution_sum": float(distribution.sum()),
        "zero_frequency_probability": float(distribution[0, 0]),
        **recovery_statistics(distribution, public_key),
    }


if __name__ == "__main__":

    print("QARW — TOY ECC ECDLP FOURIER REFERENCE")

    for name, domain_size in (
        ("Ideal group-order reference", GROUP_DOMAIN),
        ("Binary five-qubit reference", BINARY_DOMAIN),
    ):

        print()
        print(name)
        print("-" * 60)

        print(json.dumps(
            analyze_reference(domain_size),
            indent=2,
        ))
