"""Conservative physical resource analysis of published ECDLP estimates."""

from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations


PHYSICAL_RESOURCE_LEVELS = frozenset({
    "physical",
    "hardware",
    "physical_resource",
    "hardware_parameter",
})

LOGICAL_RESOURCE_LEVELS = frozenset({
    "logical",
    "logical_resource",
})


def select_physical_observations(records, resource_level):
    """Select physical observations using declared metric semantics."""
    selected = []
    identifiers = set()

    for record in records:
        normalized = record["normalized"]
        observation = record["observation"]
        context = observation["context"]

        for key in (
            "observation_id",
            "source_id",
            "scenario_id",
            "edition_identifier",
        ):
            if normalized[key] != observation[key]:
                raise ValueError(
                    f"Observation identity mismatch: {key}"
                )

        for key in ("metric_id", "scope", "value_kind"):
            if normalized[key] != context[key]:
                raise ValueError(
                    f"Observation context mismatch: {key}"
                )

        identifier = normalized["observation_id"]

        if identifier in identifiers:
            raise ValueError(
                f"Duplicate observation identifier: {identifier}"
            )

        identifiers.add(identifier)

        level = resource_level(normalized["metric_id"])

        if level in PHYSICAL_RESOURCE_LEVELS:
            selected.append(record)

        elif level not in LOGICAL_RESOURCE_LEVELS:
            raise ValueError(
                f"Unsupported resource level: {level!r}"
            )

    return sorted(
        selected,
        key=lambda row: row["normalized"]["observation_id"],
    )


def build_physical_profiles(records):
    """Group observations without merging incompatible resource scopes."""
    groups = defaultdict(list)

    for record in records:
        normalized = record["normalized"]

        key = (
            normalized["source_id"],
            normalized["edition_identifier"],
            normalized["scenario_id"],
        )

        groups[key].append(record)

    profiles = []

    for key, rows in sorted(groups.items()):
        source_id, edition, scenario_id = key

        rows = sorted(
            rows,
            key=lambda row: row["normalized"]["observation_id"],
        )

        contexts = [
            row["observation"]["context"]
            for row in rows
        ]

        profiles.append({
            "source_id": source_id,
            "edition_identifier": edition,
            "scenario_id": scenario_id,
            "observation_count": len(rows),
            "observation_ids": [
                row["normalized"]["observation_id"]
                for row in rows
            ],
            "metric_ids": sorted({
                row["normalized"]["metric_id"]
                for row in rows
            }),
            "scope_counts": dict(sorted(Counter(
                row["normalized"]["scope"]
                for row in rows
            ).items())),
            "physical_assumption_ids": sorted({
                context["physical_assumption_id"]
                for context in contexts
                if context.get("physical_assumption_id") is not None
            }),
            "observations_without_physical_assumption_count": sum(
                context.get("physical_assumption_id") is None
                for context in contexts
            ),
            "observations": rows,
        })

    return profiles


def changed_fields(left, right):
    """Differentiate missing fields from explicitly unknown values."""
    changes = {}

    for key in sorted(set(left) | set(right)):
        left_present = key in left
        right_present = key in right

        if (
            left_present != right_present
            or left.get(key) != right.get(key)
        ):
            changes[key] = {
                "left_present": left_present,
                "right_present": right_present,
                "left_value": left.get(key),
                "right_value": right.get(key),
            }

    return changes


def positive_point_value(normalized):
    """Read a positive normalized point without inventing exactness."""
    if normalized["relation"] not in {"eq", "approx"}:
        return None

    if len(normalized["values"]) != 1:
        return None

    value = normalized["values"][0]

    result = Fraction(
        int(value["numerator"]),
        int(value["denominator"]),
    )

    if result <= 0:
        raise ValueError("Physical resource value must be positive")

    return result


def controlled_webber_dimension(left, right):
    """Recognize explicitly restricted within-source contrasts."""
    left_normalized = left["normalized"]
    right_normalized = right["normalized"]

    left_observation = left["observation"]
    right_observation = right["observation"]

    normalized_requirements = {
        "source_id": "webber_2022",
        "metric_id": "total_physical_qubits",
        "scope": "single_execution",
        "canonical_unit": "qubits",
        "value_kind": "estimate",
        "evidence_review_status": "source_reviewed",
    }

    for key, expected in normalized_requirements.items():
        if (
            left_normalized.get(key) != expected
            or right_normalized.get(key) != expected
        ):
            return None

    if (
        left_normalized["edition_identifier"]
        != right_normalized["edition_identifier"]
    ):
        return None

    left_context = dict(left_observation["context"])
    right_context = dict(right_observation["context"])

    for context in (left_context, right_context):
        if not context.pop("physical_assumption_id", None):
            return None

        for key in (
            "definition_id",
            "workload_id",
            "field_type",
            "field_bits",
        ):
            if context.get(key) is None:
                return None

    if left_context != right_context:
        return None

    if (
        left_normalized["scenario_id"]
        == right_normalized["scenario_id"]
    ):
        return None

    left_assumptions = left_observation["assumptions"]
    right_assumptions = right_observation["assumptions"]

    # Source-specific hardware contrasts require the same explicitly
    # referenced logical circuit resources, not just a shared field size.
    required_input_fields = (
        "logical_resource_source",
        "logical_resource_reference",
        "input_logical_qubits",
        "input_measurement_depth",
        "input_t_count",
    )

    for key in required_input_fields:
        left_value = left_assumptions.get(key)
        right_value = right_assumptions.get(key)

        if (
            left_value is None
            or left_value == ""
            or left_value != right_value
        ):
            return None

    if (
        left_assumptions["logical_resource_source"] != "haner_2020"
        or left_assumptions["logical_resource_reference"]
        != "haner_2020_p256_low_d"
    ):
        return None

    changes = changed_fields(
        left_assumptions,
        right_assumptions,
    )

    dimensions = {
        frozenset({
            "maximum_runtime_label",
            "maximum_runtime_seconds",
        }): "maximum_runtime_constraint",

        frozenset({
            "physical_error_rate",
        }): "physical_error_rate",
    }

    dimension = dimensions.get(frozenset(changes))

    if dimension is None:
        return None

    for change in changes.values():
        if (
            not change["left_present"]
            or not change["right_present"]
            or change["left_value"] is None
            or change["right_value"] is None
        ):
            return None

    return dimension


def assess_physical_pair(left, right):
    """Compare resource observations without assuming metric equivalence."""
    left_normalized = left["normalized"]
    right_normalized = right["normalized"]

    left_observation = left["observation"]
    right_observation = right["observation"]

    if (
        left_normalized["metric_id"]
        != right_normalized["metric_id"]
    ):
        raise ValueError("Physical pair must share a metric identifier")

    result = {
        "left_observation_id": left_normalized["observation_id"],
        "right_observation_id": right_normalized["observation_id"],
        "left_source_id": left_normalized["source_id"],
        "right_source_id": right_normalized["source_id"],
        "metric_id": left_normalized["metric_id"],
        "status": "contextual_only",
        "comparison_dimension": None,
        "numerical_comparison_performed": False,
        "right_over_left_reported_ratio": None,
        "reported_value_relations": {
            "left": left_normalized["relation"],
            "right": right_normalized["relation"],
        },
        "semantic_differences": changed_fields(
            left_observation["context"],
            right_observation["context"],
        ),
        "assumption_differences": changed_fields(
            left_observation["assumptions"],
            right_observation["assumptions"],
        ),
    }

    if (
        left_normalized["source_id"]
        != right_normalized["source_id"]
    ):
        result["restriction"] = (
            "Cross-source physical metric equivalence is not established."
        )
        return result

    dimension = controlled_webber_dimension(left, right)

    if dimension is None:
        result["restriction"] = (
            "No explicitly authorized matched physical scenario contrast."
        )
        return result

    left_value = positive_point_value(left_normalized)
    right_value = positive_point_value(right_normalized)

    if left_value is None or right_value is None:
        result["restriction"] = (
            "Reported values are not comparable positive point estimates."
        )
        return result

    ratio = right_value / left_value

    result.update({
        "status": "controlled_source_contrast",
        "comparison_dimension": dimension,
        "numerical_comparison_performed": True,
        "right_over_left_reported_ratio": {
            "numerator": str(ratio.numerator),
            "denominator": str(ratio.denominator),
        },
        "restriction": (
            "Descriptive ratio of published estimates only; "
            "not an independently verified hardware speedup or cost."
        ),
    })

    return result


def build_physical_pairwise_analysis(records):
    """Assess all unordered same-metric physical observation pairs."""
    groups = defaultdict(list)

    for record in records:
        metric = record["normalized"]["metric_id"]
        groups[metric].append(record)

    pairs = []

    for metric, rows in sorted(groups.items()):
        rows = sorted(
            rows,
            key=lambda row: row["normalized"]["observation_id"],
        )

        for left, right in combinations(rows, 2):
            pairs.append(assess_physical_pair(left, right))

    return pairs


def build_physical_summary(records, profiles, pairs):
    """Summarize physical evidence and comparison coverage."""
    sources = {
        record["normalized"]["source_id"]
        for record in records
    }

    return {
        "physical_observation_count": len(records),
        "physical_profile_count": len(profiles),
        "physical_source_count": len(sources),
        "physical_sources": sorted(sources),
        "metric_counts": dict(sorted(Counter(
            record["normalized"]["metric_id"]
            for record in records
        ).items())),
        "scope_counts": dict(sorted(Counter(
            record["normalized"]["scope"]
            for record in records
        ).items())),
        "pairwise_assessment_count": len(pairs),
        "comparison_status_counts": dict(sorted(Counter(
            pair["status"]
            for pair in pairs
        ).items())),
        "numerical_comparison_count": sum(
            pair["numerical_comparison_performed"]
            for pair in pairs
        ),
        "controlled_dimension_counts": dict(sorted(Counter(
            pair["comparison_dimension"]
            for pair in pairs
            if pair["comparison_dimension"] is not None
        ).items())),
        "cross_source_rankings_calculated": 0,
        "production_scale_predictions_calculated": 0,
    }
