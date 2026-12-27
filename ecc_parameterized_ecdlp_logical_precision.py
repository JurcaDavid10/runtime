"""Matched synthesis precision and recovery-cost analysis."""

from collections import defaultdict
from itertools import combinations

from ecc_parameterized_ecdlp_logical_comparisons import IDENTITY_FIELDS

PRECISIONS = (1e-2, 1e-3, 1e-4)

PRECISION_INVARIANTS = (
    *(field for field in IDENTITY_FIELDS
      if field != "epsilon_per_rotation"),
    "source_qubits",
    "logical_qubits",
    "pre_fourier_t_count",
    "pre_fourier_clifford_count",
    "oracle_t_count",
    "oracle_clifford_count",
    "measurement_count",
    "source_operation_counts",
    "source_operations",
    "ideal_recovery_probability",
    "recovery_policy",
    "probability_scope",
    "pre_fourier_row_sha256",
    "measured_source_row_sha256",
)

PRECISION_METRICS = (
    "t_count",
    "clifford_count",
    "fourier_t_count",
    "fourier_t_depth",
    "t_depth_upper_bound",
    "rotation_error_bound",
    "recovery_probability_lower_bound",
    "expected_shots_upper_bound",
    "expected_t_count_upper_bound",
    "minimum_shots_99_percent_upper_bound",
    "t_count_99_percent_upper_bound",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def precision_change(baseline, alternative):
    if baseline is None and alternative is None:
        direction = "unavailable"
    elif baseline is None:
        direction = "newly_available"
    elif alternative is None:
        direction = "lost_availability"
    elif alternative < baseline:
        direction = "lower"
    elif alternative > baseline:
        direction = "higher"
    else:
        direction = "equal"

    available = baseline is not None and alternative is not None
    difference = alternative - baseline if available else None

    return {
        "baseline": baseline,
        "alternative": alternative,
        "absolute_change": difference,
        "change_percent": (
            100 * difference / baseline
            if available and baseline != 0
            else None
        ),
        "direction": direction,
    }


def group_precision_resources(rows):
    groups = defaultdict(dict)

    for row in rows:
        key = row["pre_fourier_job_id"]
        epsilon = row["epsilon_per_rotation"]

        require(epsilon in PRECISIONS, "Unsupported synthesis precision.")
        require(
            epsilon not in groups[key],
            "Duplicate precision configuration.",
        )

        groups[key][epsilon] = row

    for group in groups.values():
        require(
            set(group) == set(PRECISIONS),
            "Incomplete precision comparison group.",
        )

        reference = group[PRECISIONS[0]]

        for row in group.values():
            for field in PRECISION_INVARIANTS:
                require(
                    row[field] == reference[field],
                    f"Precision invariant changed: {field}",
                )

    return groups


def matched_parameters(row):
    return {
        field: row[field]
        for field in IDENTITY_FIELDS
        if field != "epsilon_per_rotation"
    }


def full_width(row):
    return (
        row["k_bits"] == row["ell_bits"]
        == row["full_scalar_width"]
    )


def derive_precision_comparison(baseline, alternative):
    coarse = baseline["epsilon_per_rotation"]
    fine = alternative["epsilon_per_rotation"]

    require(fine < coarse, "Expected increasing synthesis precision.")

    require(
        baseline["pre_fourier_job_id"]
        == alternative["pre_fourier_job_id"],
        "Unmatched precision configurations.",
    )

    require(
        alternative["t_count"] >= baseline["t_count"],
        "Unexpected decreasing synthesis T-count.",
    )

    require(
        alternative["rotation_error_bound"]
        <= baseline["rotation_error_bound"] + 1e-12,
        "Unexpected increasing synthesis error bound.",
    )

    require(
        alternative["recovery_probability_lower_bound"]
        >= baseline["recovery_probability_lower_bound"] - 1e-12,
        "Unexpected decreasing recovery lower bound.",
    )

    before = baseline["finite_conservative_shot_bound"]
    after = alternative["finite_conservative_shot_bound"]

    require(not before or after, "Certified recovery bound lost.")

    if before:
        certification = "finite_to_finite"
    elif after:
        certification = "newly_certified"
    else:
        certification = "still_uncertified"

    job_id = baseline["pre_fourier_job_id"]

    return {
        "comparison_id": f"{job_id}_{coarse:.0e}_to_{fine:.0e}",
        "pre_fourier_job_id": job_id,
        "baseline_job_id": baseline["job_id"],
        "alternative_job_id": alternative["job_id"],
        "baseline_precision": coarse,
        "alternative_precision": fine,
        "modulus": baseline["modulus"],
        "field_bits": baseline["field_bits"],
        "k_bits": baseline["k_bits"],
        "ell_bits": baseline["ell_bits"],
        "full_width": full_width(baseline),
        "matched_parameters": matched_parameters(baseline),
        "ideal_recovery_probability": baseline[
            "ideal_recovery_probability"
        ],
        "recovery_lower_bound_change_pp": 100 * (
            alternative["recovery_probability_lower_bound"]
            - baseline["recovery_probability_lower_bound"]
        ),
        "certification_transition": certification,
        "metrics": {
            field: precision_change(baseline[field], alternative[field])
            for field in PRECISION_METRICS
        },
        "comparison_scope": "matched_synthesis_precision_tradeoff",
    }


def minimum_precision_options(rows, metric):
    eligible = [
        row for row in rows
        if row["finite_conservative_shot_bound"]
        and row[metric] is not None
    ]

    if not eligible:
        return {
            "minimum_cost": None,
            "best_precisions": [],
            "best_job_ids": [],
        }

    minimum = min(row[metric] for row in eligible)

    best = [
        row for row in eligible
        if row[metric] == minimum
    ]

    return {
        "minimum_cost": minimum,
        "best_precisions": [
            row["epsilon_per_rotation"] for row in best
        ],
        "best_job_ids": [
            row["job_id"] for row in best
        ],
    }


def derive_precision_choices(group):
    ordered = [group[epsilon] for epsilon in PRECISIONS]
    reference = ordered[0]

    fields = (
        "job_id",
        "epsilon_per_rotation",
        "t_count",
        "rotation_error_bound",
        "recovery_probability_lower_bound",
        "finite_conservative_shot_bound",
        "expected_t_count_upper_bound",
        "t_count_99_percent_upper_bound",
    )

    return {
        "pre_fourier_job_id": reference["pre_fourier_job_id"],
        "matched_parameters": matched_parameters(reference),
        "modulus": reference["modulus"],
        "field_bits": reference["field_bits"],
        "full_width": full_width(reference),
        "ideal_recovery_probability": reference[
            "ideal_recovery_probability"
        ],
        "options": [
            {field: row[field] for field in fields}
            for row in ordered
        ],
        "best_certified_single_run": minimum_precision_options(
            ordered, "t_count"
        ),
        "best_expected_t_cost": minimum_precision_options(
            ordered, "expected_t_count_upper_bound"
        ),
        "best_99_percent_t_cost": minimum_precision_options(
            ordered, "t_count_99_percent_upper_bound"
        ),
        "selection_scope": (
            "minimum_certified_cost_among_tested_precisions"
        ),
    }


def collect_precision_analysis(rows):
    groups = group_precision_resources(rows)

    tradeoffs = []
    choices = []

    for key in sorted(groups):
        group = groups[key]

        for coarse, fine in combinations(PRECISIONS, 2):
            tradeoffs.append(
                derive_precision_comparison(group[coarse], group[fine])
            )

        choices.append(derive_precision_choices(group))

    require(
        len({row["comparison_id"] for row in tradeoffs})
        == len(tradeoffs),
        "Duplicate precision comparison IDs.",
    )

    return {
        "precision_tradeoffs": tradeoffs,
        "precision_choices": choices,
    }
