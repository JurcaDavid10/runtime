"""Exact unit normalization and observation comparison eligibility."""

from fractions import Fraction

from ecc_ecdlp_literature_metrics import (
    METRIC_DEFINITIONS,
    ComparisonDecision,
    assess_comparability,
)

from ecc_ecdlp_literature_observations import (
    COMPATIBLE_UNITS,
    parse_decimal,
    registry_snapshot,
    validate_context,
    validate_observation,
    validate_reported_value,
)

from ecc_ecdlp_literature_registry_v2 import (
    DEFAULT_REGISTRY,
    require,
)


UNIT_FACTORS = {
    "qubits": {"qubits": Fraction(1)},
    "gates": {"gates": Fraction(1)},
    "layers": {"layers": Fraction(1)},
    "seconds": {
        "microseconds": Fraction(1, 1_000_000),
        "milliseconds": Fraction(1, 1_000),
        "seconds": Fraction(1),
        "minutes": Fraction(60),
        "hours": Fraction(3600),
        "days": Fraction(86400),
    },
    "qubit_seconds": {
        "qubit_seconds": Fraction(1),
        "qubit_minutes": Fraction(60),
        "qubit_hours": Fraction(3600),
        "qubit_days": Fraction(86400),
    },
    "results_per_second": {
        "results_per_second": Fraction(1),
        "results_per_minute": Fraction(1, 60),
        "results_per_hour": Fraction(1, 3600),
        "results_per_day": Fraction(1, 86400),
    },
}


SCOPE_REQUIRED_ASSUMPTIONS = {
    "fixed_execution_budget": (
        "execution_count",
    ),
    "batch_execution": (
        "batch_instance_count",
        "batch_execution_policy",
    ),
    "amortized_per_result": (
        "amortization_basis",
        "result_definition",
    ),
    "steady_state_throughput": (
        "throughput_basis",
        "result_definition",
    ),
}


def validate_unit_catalog():
    require(
        set(UNIT_FACTORS) == set(COMPATIBLE_UNITS),
        "Canonical unit catalogs disagree",
    )

    for canonical_unit, factors in UNIT_FACTORS.items():
        require(
            set(factors) == COMPATIBLE_UNITS[canonical_unit],
            f"Unit catalog mismatch: {canonical_unit}",
        )

        require(
            all(factor > 0 for factor in factors.values()),
            "Unit conversion factors must be positive",
        )


def serialize_fraction(value):
    return {
        "numerator": str(value.numerator),
        "denominator": str(value.denominator),
    }


def exact_fraction(value):
    """Convert a decimal string without arithmetic rounding."""

    decimal_value = parse_decimal(value)
    components = decimal_value.as_tuple()

    require(
        len(components.digits) <= 1000
        and abs(components.exponent) <= 1000,
        "Resource value exceeds normalization precision policy",
    )

    return Fraction(decimal_value)


def normalize_reported_value(reported, context):
    validate_unit_catalog()
    validate_reported_value(reported, context)

    definition = METRIC_DEFINITIONS[context.metric_id]

    canonical_unit = definition.canonical_unit
    original_unit = reported["unit"]

    factor = UNIT_FACTORS[canonical_unit][original_unit]

    values = [
        serialize_fraction(exact_fraction(value) * factor)
        for value in reported["values"]
    ]

    return {
        "metric_id": context.metric_id,
        "value_kind": context.value_kind,
        "scope": context.scope,
        "relation": reported["relation"],
        "original_unit": original_unit,
        "canonical_unit": canonical_unit,
        "conversion_factor": serialize_fraction(factor),
        "values": values,
        "normalization_kind": "exact_unit_conversion",
    }


def get_sources(registry_path=DEFAULT_REGISTRY):
    registry, _ = registry_snapshot(registry_path)

    return {
        source["source_id"]: source
        for source in registry["sources"]
    }


def normalize_observation(
    observation,
    registry_path=DEFAULT_REGISTRY,
):
    sources = get_sources(registry_path)

    validate_observation(observation, sources)

    context = validate_context(observation["context"])

    normalized = normalize_reported_value(
        observation["reported_value"],
        context,
    )

    return {
        "observation_id": observation["observation_id"],
        "source_id": observation["source_id"],
        "edition_identifier": observation["edition_identifier"],
        "scenario_id": observation["scenario_id"],
        "evidence_review_status": (
            observation["evidence"]["review_status"]
        ),
        **normalized,
    }


def assess_observation_comparability(
    left,
    right,
    registry_path=DEFAULT_REGISTRY,
):
    """Extend semantic comparison with provenance and value checks.

    A comparable result is eligibility for matched analysis,
    not independent verification of the scientific evidence.
    """

    sources = get_sources(registry_path)

    validate_observation(left, sources)
    validate_observation(right, sources)

    left_context = validate_context(left["context"])
    right_context = validate_context(right["context"])

    base = assess_comparability(
        left_context,
        right_context,
    )

    if base.status == "incompatible":
        return base

    reasons = list(base.reasons)

    for label, observation, context in (
        ("left", left, left_context),
        ("right", right, right_context),
    ):
        if (
            observation["evidence"]["review_status"]
            != "source_reviewed"
        ):
            reasons.append(f"unreviewed:{label}")

        try:
            normalize_reported_value(
                observation["reported_value"],
                context,
            )
        except ValueError:
            reasons.append(f"normalization_unavailable:{label}")

    if (
        left["reported_value"]["relation"]
        != right["reported_value"]["relation"]
    ):
        reasons.append("different:resource_relation")

    scopes = {
        left_context.scope,
        right_context.scope,
    }

    required = set()

    for scope in scopes:
        required.update(
            SCOPE_REQUIRED_ASSUMPTIONS.get(scope, ())
        )

    for key in sorted(required):
        left_value = left["assumptions"].get(key)
        right_value = right["assumptions"].get(key)

        if left_value is None or right_value is None:
            reasons.append(f"missing:assumptions.{key}")
        elif left_value != right_value:
            reasons.append(f"different:assumptions.{key}")

    if reasons:
        return ComparisonDecision(
            "contextual_only",
            tuple(dict.fromkeys(reasons)),
        )

    return ComparisonDecision("comparable", ())


def main():
    validate_unit_catalog()

    conversion_count = sum(
        len(factors)
        for factors in UNIT_FACTORS.values()
    )

    print("Canonical unit families:", len(UNIT_FACTORS))
    print("Supported unit mappings:", conversion_count)
    print(
        "Extended scope assumption contracts:",
        len(SCOPE_REQUIRED_ASSUMPTIONS),
    )
    print()
    print("PASS: Unit normalization catalog validated.")


if __name__ == "__main__":
    main()
