"""Compositional gate-arity accounting for parameterized ECC."""

from collections import Counter

from ecc_parameterized_gate_accounting import (
    gate_signature,
    normalize_counts,
)


def require_nonnegative_integer(value, name):
    """Reject invalid resource multiplicities."""

    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < 0
    ):
        raise ValueError(
            f"{name} must be a nonnegative integer"
        )

    return value


def scale_counts(counts, multiplicity):
    """Repeat an existing gate histogram."""

    multiplicity = require_nonnegative_integer(
        multiplicity,
        "multiplicity",
    )

    counts = normalize_counts(counts)

    return Counter({
        signature: count * multiplicity
        for signature, count in counts.items()
        if count * multiplicity
    })


def derive_translation_counts(
    complete_counts,
    negation_counts,
    point_bits,
    controlled,
):
    """Account for compute-swap-uncompute point translation.

    The implementation invokes the same forward XOR
    addition oracle twice and the same forward point
    negation oracle twice.

    No inverse gate substitution is performed.
    """

    point_bits = require_nonnegative_integer(
        point_bits,
        "point_bits",
    )

    if point_bits == 0:
        raise ValueError(
            "point_bits must be positive"
        )

    if not isinstance(controlled, bool):
        raise ValueError(
            "controlled must be a boolean"
        )

    counts = (
        scale_counts(complete_counts, 2)
        + scale_counts(negation_counts, 2)
    )

    if controlled:
        counts[gate_signature("cx")] += (
            2 * point_bits
        )

        counts[gate_signature("ccx")] += point_bits

    else:
        counts[gate_signature("cx")] += (
            3 * point_bits
        )

    return counts


def derive_scalar_counts(
    translation_counts,
    active_stages,
    constant_load_x_count,
):
    """Account for repeated controlled translations."""

    active_stages = require_nonnegative_integer(
        active_stages,
        "active_stages",
    )

    constant_load_x_count = (
        require_nonnegative_integer(
            constant_load_x_count,
            "constant_load_x_count",
        )
    )

    if active_stages == 0 and constant_load_x_count:
        raise ValueError(
            "Inactive scalar stages cannot load constants"
        )

    if constant_load_x_count % 2:
        raise ValueError(
            "Constant loading and clearing must be paired"
        )

    counts = scale_counts(
        translation_counts,
        active_stages,
    )

    if constant_load_x_count:
        counts[gate_signature("x")] += (
            constant_load_x_count
        )

    return counts


def derive_double_scalar_counts(
    translation_counts,
    k_active_stages,
    ell_active_stages,
    k_constant_load_x_count,
    ell_constant_load_x_count,
):
    """Account for two scalar registers sharing workspace."""

    k_counts = derive_scalar_counts(
        translation_counts,
        k_active_stages,
        k_constant_load_x_count,
    )

    ell_counts = derive_scalar_counts(
        translation_counts,
        ell_active_stages,
        ell_constant_load_x_count,
    )

    return k_counts + ell_counts


def validate_stage_accounting(
    encoded_addends,
    active_indices,
    stage_policy,
    identity_encoding,
    constant_load_x_count,
):
    """Validate stage selection and constant-loading costs."""

    if stage_policy not in (
        "dense",
        "skip_identity",
    ):
        raise ValueError(
            f"Unknown stage policy: {stage_policy}"
        )

    require_nonnegative_integer(
        identity_encoding,
        "identity_encoding",
    )

    encoded = tuple(
        require_nonnegative_integer(
            value,
            "encoded_addend",
        )
        for value in encoded_addends
    )

    indices = tuple(
        require_nonnegative_integer(
            value,
            "active_index",
        )
        for value in active_indices
    )

    expected_indices = tuple(
        index
        for index, value in enumerate(encoded)
        if (
            stage_policy == "dense"
            or value != identity_encoding
        )
    )

    if indices != expected_indices:
        raise ValueError(
            "Active stage indices do not match stage policy"
        )

    expected_loads = 2 * sum(
        encoded[index].bit_count()
        for index in indices
    )

    if constant_load_x_count != expected_loads:
        raise ValueError(
            "Incorrect constant-loading X count"
        )

    identity_stages = sum(
        value == identity_encoding
        for value in encoded
    )

    return {
        "active_stages": len(indices),
        "identity_stages": identity_stages,
        "skipped_identity_stages": (
            len(encoded) - len(indices)
        ),
        "constant_load_x_count": expected_loads,
    }
