"""Cross-field scaling analysis for parameterized ECDLP resources."""

import hashlib
import json

from collections import defaultdict
from itertools import combinations


POLICY_FIELDS = (
    "architecture",
    "inversion_schedule",
    "composition",
    "stage_policy",
    "mcx_policy",
    "epsilon_per_rotation",
)


SCALING_METRICS = (
    "logical_qubits",
    "t_count",
    "clifford_count",
    "oracle_t_count",
    "t_depth_lower_bound",
    "t_depth_upper_bound",
    "expected_t_count_upper_bound",
    "t_count_99_percent_upper_bound",
)


POINT_FIELDS = (
    "job_id",
    "case_id",
    "modulus",
    "curve_a",
    "curve_b",
    "field_bits",
    "group_order",
    "subgroup_order",
    "cofactor",
    "full_scalar_width",
    "k_bits",
    "ell_bits",
    *POLICY_FIELDS,
    *SCALING_METRICS,
    "fourier_t_count",
    "fourier_t_depth",
    "rotation_error_bound",
    "ideal_recovery_probability",
    "recovery_probability_lower_bound",
    "recovery_probability_upper_bound",
    "finite_conservative_shot_bound",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def stable_id(prefix, values):
    digest = hashlib.sha256(
        json.dumps(
            values,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()[:20]

    return f"{prefix}_{digest}"


def policy_key(row):
    return tuple(
        row[field]
        for field in POLICY_FIELDS
    )


def is_full_width(row):
    return (
        row["k_bits"]
        == row["ell_bits"]
        == row["full_scalar_width"]
    )


def resource_point(row):
    return {
        **{
            field: row[field]
            for field in POINT_FIELDS
        },

        "full_width": is_full_width(row),

        "fourier_t_share_percent": (
            100 * row["fourier_t_count"]
            / row["t_count"]
            if row["t_count"] > 0
            else None
        ),
    }


def growth_metrics(baseline, alternative):
    if baseline is None or alternative is None:
        return {
            "baseline": baseline,
            "alternative": alternative,
            "absolute_change": None,
            "growth_ratio": None,
            "growth_percent": None,
            "available": False,
        }

    require(
        baseline >= 0 and alternative >= 0,
        "Invalid negative resource metric.",
    )

    difference = alternative - baseline

    return {
        "baseline": baseline,
        "alternative": alternative,

        "absolute_change": difference,

        "growth_ratio": (
            alternative / baseline
            if baseline > 0
            else None
        ),

        "growth_percent": (
            100 * difference / baseline
            if baseline > 0
            else None
        ),

        "available": True,
    }


def derive_scaling_comparison(
    baseline,
    alternative,
    scope,
):
    require(
        policy_key(baseline)
        == policy_key(alternative),
        "Scaling policy mismatch.",
    )

    require(
        baseline["modulus"] < alternative["modulus"],
        "Scaling moduli must be ordered.",
    )

    if scope == "adjacent_full_width":
        require(
            is_full_width(baseline)
            and is_full_width(alternative),
            "Expected full-width configurations.",
        )

    elif scope == "matched_same_field_width":
        require(
            baseline["field_bits"]
            == alternative["field_bits"],
            "Field bit width mismatch.",
        )

        require(
            baseline["k_bits"]
            == alternative["k_bits"]
            and baseline["ell_bits"]
            == alternative["ell_bits"],
            "Scalar register width mismatch.",
        )

    else:
        raise ValueError(
            f"Unsupported scaling scope: {scope}"
        )

    return {
        "comparison_id": stable_id(
            scope,
            [
                baseline["job_id"],
                alternative["job_id"],
            ],
        ),

        "comparison_scope": scope,

        "baseline_job_id": baseline["job_id"],

        "alternative_job_id": alternative["job_id"],

        "baseline_modulus": baseline["modulus"],

        "alternative_modulus": alternative["modulus"],

        "field_bits_difference": (
            alternative["field_bits"]
            - baseline["field_bits"]
        ),

        "scalar_width_difference": (
            alternative["full_scalar_width"]
            - baseline["full_scalar_width"]
        ),

        "policies": {
            field: baseline[field]
            for field in POLICY_FIELDS
        },

        "baseline": resource_point(baseline),

        "alternative": resource_point(alternative),

        "metrics": {
            metric: growth_metrics(
                baseline[metric],
                alternative[metric],
            )
            for metric in SCALING_METRICS
        },

        "interpretation_scope": (
            "descriptive_cross_curve_resource_comparison"
        ),
    }


def collect_full_width_scaling(rows):
    moduli = sorted({
        row["modulus"]
        for row in rows
    })

    groups = defaultdict(dict)

    for row in rows:
        require(
            row["modulus"].bit_length()
            == row["field_bits"],
            "Field bit width inconsistent with modulus.",
        )

        if not is_full_width(row):
            continue

        key = policy_key(row)

        modulus = row["modulus"]

        require(
            modulus not in groups[key],
            "Duplicate full-width field configuration.",
        )

        groups[key][modulus] = row

    points = []

    adjacent = []

    for key in sorted(groups):
        group = groups[key]

        require(
            set(group) == set(moduli),
            "Incomplete full-width scaling series.",
        )

        series_id = stable_id(
            "full_width",
            key,
        )

        ordered = [
            group[modulus]
            for modulus in moduli
        ]

        for row in ordered:
            points.append({
                "series_id": series_id,

                **resource_point(row),

                "resource_scope": (
                    "full_width_cross_field_scaling"
                ),
            })

        for baseline, alternative in zip(
            ordered,
            ordered[1:],
        ):
            adjacent.append({
                "series_id": series_id,

                **derive_scaling_comparison(
                    baseline,
                    alternative,
                    "adjacent_full_width",
                ),
            })

    return points, adjacent


def collect_same_width_comparisons(rows):
    groups = defaultdict(dict)

    for row in rows:
        key = (
            row["field_bits"],
            row["k_bits"],
            row["ell_bits"],
            *policy_key(row),
        )

        modulus = row["modulus"]

        require(
            modulus not in groups[key],
            "Duplicate same-width field configuration.",
        )

        groups[key][modulus] = row

    comparisons = []

    for key in sorted(groups):
        group = groups[key]

        if len(group) < 2:
            continue

        for smaller, larger in combinations(
            sorted(group),
            2,
        ):
            comparisons.append(
                derive_scaling_comparison(
                    group[smaller],
                    group[larger],
                    "matched_same_field_width",
                )
            )

    return comparisons


def collect_scaling(rows):
    points, adjacent = (
        collect_full_width_scaling(rows)
    )

    same_width = (
        collect_same_width_comparisons(rows)
    )

    require(
        len({
            row["comparison_id"]
            for row in adjacent + same_width
        }) == len(adjacent) + len(same_width),
        "Duplicate scaling comparison IDs.",
    )

    return {
        "full_width_scaling": points,

        "adjacent_field_scaling": adjacent,

        "same_width_comparisons": same_width,
    }
