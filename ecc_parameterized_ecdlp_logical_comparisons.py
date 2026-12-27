"""Matched comparisons of parameterized ECDLP logical resources."""

import hashlib
import json

from collections import defaultdict
from statistics import median


PAIR_SPECS = {
    "architecture": (
        "exact_mcx",
        "clean_rccx",
    ),
    "composition": (
        "candidate_copy",
        "controlled_copy",
    ),
    "stage_policy": (
        "dense",
        "skip_identity",
    ),
    "mcx_policy": (
        "ccx_chain",
        "rccx_chain",
    ),
}


IDENTITY_FIELDS = (
    "case_id",
    "modulus",
    "curve_a",
    "curve_b",
    "generator",
    "public_key",
    "reference_scalar",
    "architecture",
    "inversion_schedule",
    "composition",
    "stage_policy",
    "mcx_policy",
    "k_bits",
    "ell_bits",
    "epsilon_per_rotation",
)


INVARIANT_FIELDS = (
    "field_bits",
    "full_scalar_width",
    "k_qft_profile_id",
    "ell_qft_profile_id",
    "fourier_t_count",
    "fourier_clifford_count",
    "fourier_t_depth",
    "rotation_error_bound",
    "ideal_recovery_probability",
    "recovery_probability_lower_bound",
    "recovery_probability_upper_bound",
    "measurement_count",
    "recovery_policy",
    "probability_scope",
)


RESOURCE_METRICS = (
    "source_qubits",
    "logical_qubits",
    "lowering_extra_qubits",
    "source_operations",
    "oracle_t_count",
    "oracle_clifford_count",
    "t_count",
    "clifford_count",
    "t_depth_lower_bound",
    "t_depth_upper_bound",
    "expected_t_count_upper_bound",
    "t_count_95_percent_upper_bound",
    "t_count_99_percent_upper_bound",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def comparison_key(row, dimension):
    require(
        dimension in PAIR_SPECS,
        "Unsupported comparison dimension.",
    )

    return tuple(
        json.dumps(
            row[name],
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        for name in IDENTITY_FIELDS
        if name != dimension
    )


def metric_change(baseline, alternative):
    if baseline is None or alternative is None:
        require(
            baseline is None and alternative is None,
            "Inconsistent metric availability.",
        )

        return {
            "baseline": None,
            "alternative": None,
            "reduction": None,
            "reduction_percent": None,
            "direction": "unavailable",
        }

    require(
        baseline >= 0 and alternative >= 0,
        "Resource metrics must be nonnegative.",
    )

    reduction = baseline - alternative

    percentage = (
        100 * reduction / baseline
        if baseline > 0
        else None
    )

    if reduction > 0:
        direction = "lower"

    elif reduction < 0:
        direction = "higher"

    else:
        direction = "equal"

    return {
        "baseline": baseline,
        "alternative": alternative,
        "reduction": reduction,
        "reduction_percent": percentage,
        "direction": direction,
    }


def derive_comparison(
    baseline,
    alternative,
    dimension,
):
    baseline_value, alternative_value = (
        PAIR_SPECS[dimension]
    )

    require(
        baseline[dimension] == baseline_value,
        "Unexpected baseline value.",
    )

    require(
        alternative[dimension] == alternative_value,
        "Unexpected alternative value.",
    )

    require(
        comparison_key(baseline, dimension)
        == comparison_key(alternative, dimension),
        "Unmatched comparison parameters.",
    )

    for field in INVARIANT_FIELDS:
        require(
            baseline[field] == alternative[field],
            f"Comparison invariant changed: {field}",
        )

    pair_hash = hashlib.sha256(
        json.dumps(
            [
                dimension,
                baseline["job_id"],
                alternative["job_id"],
            ],
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()[:20]

    changes = {
        metric: metric_change(
            baseline[metric],
            alternative[metric],
        )
        for metric in RESOURCE_METRICS
    }

    return {
        "comparison_id": (
            f"{dimension}_{pair_hash}"
        ),

        "dimension": dimension,

        "baseline_value": baseline_value,

        "alternative_value": alternative_value,

        "baseline_job_id": baseline["job_id"],

        "alternative_job_id": alternative["job_id"],

        "matched_parameters": {
            name: baseline[name]
            for name in IDENTITY_FIELDS
            if name != dimension
        },

        "modulus": baseline["modulus"],

        "field_bits": baseline["field_bits"],

        "k_bits": baseline["k_bits"],

        "ell_bits": baseline["ell_bits"],

        "full_scalar_width": (
            baseline["full_scalar_width"]
        ),

        "full_width": (
            baseline["k_bits"]
            == baseline["ell_bits"]
            == baseline["full_scalar_width"]
        ),

        "epsilon_per_rotation": (
            baseline["epsilon_per_rotation"]
        ),

        "fourier_t_count": (
            baseline["fourier_t_count"]
        ),

        "ideal_recovery_probability": (
            baseline["ideal_recovery_probability"]
        ),

        "recovery_probability_lower_bound": (
            baseline["recovery_probability_lower_bound"]
        ),

        "finite_conservative_shot_bound": (
            baseline["finite_conservative_shot_bound"]
        ),

        "metrics": changes,

        "comparison_scope": (
            "matched_single_parameter_logical_resources"
        ),
    }


def build_matched_pairs(rows, dimension):
    require(
        dimension in PAIR_SPECS,
        "Unsupported comparison dimension.",
    )

    baseline_value, alternative_value = (
        PAIR_SPECS[dimension]
    )

    expected = {
        baseline_value,
        alternative_value,
    }

    groups = defaultdict(dict)

    for row in rows:
        key = comparison_key(
            row,
            dimension,
        )

        value = row[dimension]

        require(
            value in expected,
            f"Unexpected comparison value: {value}",
        )

        require(
            value not in groups[key],
            "Duplicate matched configuration.",
        )

        groups[key][value] = row

    comparisons = []

    for key in sorted(groups):
        group = groups[key]

        require(
            set(group) == expected,
            "Incomplete matched comparison.",
        )

        comparisons.append(
            derive_comparison(
                group[baseline_value],
                group[alternative_value],
                dimension,
            )
        )

    return comparisons


def collect_comparisons(rows):
    results = []

    for dimension in PAIR_SPECS:
        results.extend(
            build_matched_pairs(
                rows,
                dimension,
            )
        )

    require(
        len({
            row["comparison_id"]
            for row in results
        }) == len(results),
        "Duplicate comparison IDs.",
    )

    return results


def summarize_metric(comparisons, metric):
    require(
        metric in RESOURCE_METRICS,
        "Unsupported resource metric.",
    )

    values = [
        row["metrics"][metric]
        for row in comparisons
    ]

    percentages = [
        row["reduction_percent"]
        for row in values
        if row["reduction_percent"] is not None
    ]

    return {
        "comparison_count": len(values),

        "lower_count": sum(
            row["direction"] == "lower"
            for row in values
        ),

        "equal_count": sum(
            row["direction"] == "equal"
            for row in values
        ),

        "higher_count": sum(
            row["direction"] == "higher"
            for row in values
        ),

        "unavailable_count": sum(
            row["direction"] == "unavailable"
            for row in values
        ),

        "percentage_defined_count": (
            len(percentages)
        ),

        "median_reduction_percent": (
            median(percentages)
            if percentages
            else None
        ),

        "minimum_reduction_percent": (
            min(percentages)
            if percentages
            else None
        ),

        "maximum_reduction_percent": (
            max(percentages)
            if percentages
            else None
        ),
    }


def summarize_comparisons(comparisons):
    summaries = []

    for dimension in PAIR_SPECS:
        dimension_rows = [
            row for row in comparisons
            if row["dimension"] == dimension
        ]

        scopes = {
            "all_configurations": dimension_rows,

            "full_width": [
                row for row in dimension_rows
                if row["full_width"]
            ],
        }

        for scope, rows in scopes.items():
            summaries.append({
                "dimension": dimension,

                "scope": scope,

                "baseline_value": (
                    PAIR_SPECS[dimension][0]
                ),

                "alternative_value": (
                    PAIR_SPECS[dimension][1]
                ),

                "comparison_count": len(rows),

                "metrics": {
                    metric: summarize_metric(
                        rows,
                        metric,
                    )
                    for metric in RESOURCE_METRICS
                },
            })

    return summaries
