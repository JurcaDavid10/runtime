"""Matched multi-objective Pareto analysis for logical ECDLP resources."""

import hashlib
import json

from collections import defaultdict
from itertools import product


PROBLEM_FIELDS = (
    "case_id",
    "modulus",
    "curve_a",
    "curve_b",
    "generator",
    "public_key",
    "reference_scalar",
    "k_bits",
    "ell_bits",
    "inversion_schedule",
)

OPTIMIZATION_FIELDS = (
    "architecture",
    "composition",
    "stage_policy",
    "mcx_policy",
    "epsilon_per_rotation",
)

EXPECTED_OPTIONS = set(product(
    ("exact_mcx", "clean_rccx"),
    ("candidate_copy", "controlled_copy"),
    ("dense", "skip_identity"),
    ("ccx_chain", "rccx_chain"),
    (1e-2, 1e-3, 1e-4),
))

SCOPES = (
    "single_execution",
    "certified_recovery_99",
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


def problem_key(row):
    return tuple(
        json.dumps(
            row[field],
            sort_keys=True,
            separators=(",", ":"),
        )
        for field in PROBLEM_FIELDS
    )


def objective_values(row, scope):
    if scope == "single_execution":
        return {
            "logical_qubits": row["logical_qubits"],
            "t_count": row["t_count"],
            "t_depth_upper_bound": row["t_depth_upper_bound"],
            "recovery_probability_lower_bound": (
                row["recovery_probability_lower_bound"]
            ),
        }

    if scope == "certified_recovery_99":
        if not row["finite_conservative_shot_bound"]:
            require(
                row["t_count_99_percent_upper_bound"] is None,
                "Inconsistent certified recovery cost.",
            )
            return None

        shots = row["minimum_shots_99_percent_upper_bound"]

        cost = row["t_count_99_percent_upper_bound"]

        require(
            shots is not None
            and shots >= 1
            and cost == shots * row["t_count"],
            "Invalid certified recovery budget.",
        )

        return {
            "logical_qubits": row["logical_qubits"],

            "t_count_99_percent_upper_bound": cost,

            "t_depth_99_percent_upper_bound": (
                shots * row["t_depth_upper_bound"]
            ),
        }

    raise ValueError(f"Unsupported Pareto scope: {scope}")


def objective_vector(values, scope):
    if scope == "single_execution":
        return (
            values["logical_qubits"],
            values["t_count"],
            values["t_depth_upper_bound"],
            -values["recovery_probability_lower_bound"],
        )

    if scope == "certified_recovery_99":
        return (
            values["logical_qubits"],
            values["t_count_99_percent_upper_bound"],
            values["t_depth_99_percent_upper_bound"],
        )

    raise ValueError(f"Unsupported Pareto scope: {scope}")


def dominates(left, right):
    require(
        len(left) == len(right),
        "Incompatible objective vectors.",
    )

    return (
        all(a <= b for a, b in zip(left, right))
        and any(a < b for a, b in zip(left, right))
    )


def group_workloads(rows):
    groups = defaultdict(list)

    require(
        len({row["job_id"] for row in rows}) == len(rows),
        "Duplicate logical job IDs.",
    )

    for row in rows:
        groups[problem_key(row)].append(row)

    for group in groups.values():
        options = {
            tuple(row[field] for field in OPTIMIZATION_FIELDS)
            for row in group
        }

        require(
            len(group) == len(EXPECTED_OPTIONS)
            and options == EXPECTED_OPTIONS,
            "Incomplete Pareto workload design.",
        )

    return groups


def analyze_workload(rows, scope):
    ordered = sorted(
        rows,
        key=lambda row: row["job_id"],
    )

    reference = ordered[0]

    group_id = stable_id(
        "workload",
        problem_key(reference),
    )

    vectors = defaultdict(list)

    values_by_vector = {}

    excluded = 0

    for row in ordered:
        values = objective_values(row, scope)

        if values is None:
            excluded += 1
            continue

        vector = objective_vector(values, scope)

        vectors[vector].append(row["job_id"])

        values_by_vector[vector] = values

    frontier = []

    for vector in sorted(vectors):
        if any(
            dominates(other, vector)
            for other in vectors
        ):
            continue

        ids = sorted(vectors[vector])

        frontier.append({
            "frontier_id": stable_id(
                scope,
                [group_id, vector],
            ),

            "group_id": group_id,
            "scope": scope,

            "modulus": reference["modulus"],
            "field_bits": reference["field_bits"],
            "k_bits": reference["k_bits"],
            "ell_bits": reference["ell_bits"],

            "full_width": (
                reference["k_bits"]
                == reference["ell_bits"]
                == reference["full_scalar_width"]
            ),

            "objective_values": values_by_vector[vector],

            "representative_job_id": ids[0],
            "equivalent_job_ids": ids,
            "equivalent_configuration_count": len(ids),
        })

    frontier_count = sum(
        row["equivalent_configuration_count"]
        for row in frontier
    )

    eligible = len(ordered) - excluded

    summary = {
        "group_id": group_id,
        "scope": scope,

        "problem_parameters": {
            field: reference[field]
            for field in PROBLEM_FIELDS
        },

        "modulus": reference["modulus"],
        "field_bits": reference["field_bits"],
        "k_bits": reference["k_bits"],
        "ell_bits": reference["ell_bits"],

        "full_width": (
            reference["k_bits"]
            == reference["ell_bits"]
            == reference["full_scalar_width"]
        ),

        "configuration_count": len(ordered),

        "eligible_count": eligible,

        "excluded_count": excluded,

        "unique_objective_vector_count": len(vectors),

        "frontier_vector_count": len(frontier),

        "frontier_configuration_count": frontier_count,

        "dominated_configuration_count": (
            eligible - frontier_count
        ),
    }

    return frontier, summary


def collect_pareto_analysis(rows):
    groups = group_workloads(rows)

    frontiers = []
    summaries = []

    for key in sorted(groups):
        for scope in SCOPES:
            frontier, summary = analyze_workload(
                groups[key],
                scope,
            )

            frontiers.extend(frontier)
            summaries.append(summary)

    require(
        len({row["frontier_id"] for row in frontiers})
        == len(frontiers),
        "Duplicate Pareto frontier IDs.",
    )

    return {
        "pareto_frontiers": frontiers,
        "pareto_group_summary": summaries,
    }
