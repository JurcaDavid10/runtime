"""Physical recovery resource Pareto optimization."""

import math

from collections import Counter, defaultdict

from benchmark_ecc_parameterized_ecdlp_physical_recovery import (
    row_sha256,
)

from ecc_parameterized_ecdlp_physical_comparisons import (
    require,
)


OBJECTIVES = (
    "total_physical_qubits",
    "physical_runtime_s_99_percent_upper_bound",
    "physical_t_count_99_percent_upper_bound",
)

WORKLOAD_FIELDS = (
    "case_id",
    "modulus",
    "k_bits",
    "ell_bits",
)

IDENTITY_FIELDS = (
    "case_id",
    "modulus",
    "field_bits",
    "architecture",
    "inversion_schedule",
    "composition",
    "stage_policy",
    "mcx_policy",
    "epsilon_per_rotation",
    "k_bits",
    "ell_bits",
    "full_scalar_width",
    "factories",
    "physical_error_rate",
    "cycle_time_us",
    "residual_magic_error",
)

SCOPE_SPECS = {
    "reference_hardware": {
        "dataset": "reference_recovery",
        "group_fields": (
            WORKLOAD_FIELDS + ("scenario_id",)
        ),
        "expected_groups": 430,
        "expected_group_size": 48,
    },
    "matched_factories": {
        "dataset": "factory_recovery",
        "group_fields": ("logical_job_id",),
        "expected_groups": 432,
        "expected_group_size": 6,
    },
    "joint_circuit_factory": {
        "dataset": "factory_recovery",
        "group_fields": WORKLOAD_FIELDS,
        "expected_groups": 9,
        "expected_group_size": 288,
    },
    "hardware_sensitivity": {
        "dataset": "hardware_recovery",
        "group_fields": (
            WORKLOAD_FIELDS + ("scenario_id",)
        ),
        "expected_groups": 243,
        "expected_group_size": 48,
    },
}


def dominates(left, right):

    require(
        len(left) == len(right) and len(left) > 0,
        "Incompatible objective vectors.",
    )

    return (
        all(
            a <= b
            for a, b in zip(left, right)
        )
        and any(
            a < b
            for a, b in zip(left, right)
        )
    )


def objective_vector(row):

    require(
        row["recovery_status"] == "CERTIFIED",
        "Uncertified candidate in objective calculation.",
    )

    values = tuple(
        row[field]
        for field in OBJECTIVES
    )

    require(
        all(
            type(value) in (int, float)
            and math.isfinite(value)
            and value > 0
            for value in values
        ),
        "Invalid physical objective vector.",
    )

    return values


def find_pareto_vectors(rows):

    indexed = defaultdict(list)

    for row in rows:

        if row["recovery_status"] != "CERTIFIED":
            continue

        vector = objective_vector(row)

        indexed[vector].append(row)

    front = {}

    for vector in sorted(indexed):

        if any(
            dominates(other, vector)
            for other in indexed
        ):

            continue

        front[vector] = sorted(
            indexed[vector],
            key=lambda row: row["job_id"],
        )

    return front


def analyze_scope(
    scope,
    rows,
    group_fields,
    expected_groups=None,
    expected_group_size=None,
):

    require(
        len({
            row["job_id"]
            for row in rows
        }) == len(rows),
        "Duplicate Pareto source configuration IDs.",
    )

    grouped = defaultdict(list)

    for row in rows:

        key = tuple(
            row[field]
            for field in group_fields
        )

        grouped[key].append(row)

    if expected_groups is not None:

        require(
            len(grouped) == expected_groups,
            f"Unexpected Pareto group count: {scope}",
        )

    fronts = []
    summaries = []

    for key, group in sorted(grouped.items()):

        if expected_group_size is not None:

            require(
                len(group) == expected_group_size,
                f"Incomplete Pareto group: {scope}",
            )

        identity = dict(
            zip(group_fields, key)
        )

        group_id = row_sha256({
            "scope": scope,
            "identity": identity,
        })

        status_counts = Counter(
            row["recovery_status"]
            for row in group
        )

        certified_count = status_counts["CERTIFIED"]

        front = find_pareto_vectors(group)

        nondominated_count = sum(
            len(candidates)
            for candidates in front.values()
        )

        summaries.append({
            "scope": scope,
            "pareto_group_id": group_id,
            "group_identity": identity,
            "source_count": len(group),
            "certified_count": certified_count,
            "excluded_count": (
                len(group) - certified_count
            ),
            "status_counts": dict(
                sorted(status_counts.items())
            ),
            "dominated_count": (
                certified_count - nondominated_count
            ),
            "nondominated_count": nondominated_count,
            "unique_nondominated_vectors": len(front),
            "empty_front": not bool(front),
        })

        for vector, candidates in front.items():

            vector_id = row_sha256({
                "pareto_group_id": group_id,
                "objectives": vector,
            })

            for row in candidates:

                fronts.append({
                    "pareto_id": row_sha256({
                        "pareto_group_id": group_id,
                        "source_job_id": row["job_id"],
                    }),
                    "scope": scope,
                    "pareto_group_id": group_id,
                    "pareto_vector_id": vector_id,
                    "source_dataset": row["source_dataset"],
                    "source_job_id": row["job_id"],
                    "logical_job_id": row["logical_job_id"],
                    "scenario_id": row["scenario_id"],
                    **{
                        field: row[field]
                        for field in IDENTITY_FIELDS
                    },
                    **{
                        field: row[field]
                        for field in OBJECTIVES
                    },
                    "physical_qubit_seconds_99_percent_upper_bound": (
                        row["physical_qubit_seconds_99_percent_upper_bound"]
                    ),
                    "physical_recovery_probability_lower_bound": (
                        row["physical_recovery_probability_lower_bound"]
                    ),
                    "equivalent_configuration_count": (
                        len(candidates)
                    ),
                })

    return fronts, summaries


def summarize_scopes(groups):

    indexed = defaultdict(list)

    for row in groups:

        indexed[row["scope"]].append(row)

    summaries = []

    for scope, rows in sorted(indexed.items()):

        result = {
            "scope": scope,
            "comparison_group_count": len(rows),
            "empty_group_count": sum(
                row["empty_front"]
                for row in rows
            ),
        }

        for field in (
            "source_count",
            "certified_count",
            "excluded_count",
            "dominated_count",
            "nondominated_count",
            "unique_nondominated_vectors",
        ):

            result[field] = sum(
                row[field]
                for row in rows
            )

        summaries.append(result)

    return summaries


def collect_pareto(datasets):

    fronts = []
    groups = []

    for scope, spec in SCOPE_SPECS.items():

        selected, summaries = analyze_scope(
            scope=scope,
            rows=datasets[spec["dataset"]],
            group_fields=spec["group_fields"],
            expected_groups=spec["expected_groups"],
            expected_group_size=spec[
                "expected_group_size"
            ],
        )

        fronts.extend(selected)
        groups.extend(summaries)

    require(
        len(groups) == 1114,
        "Incorrect total Pareto group coverage.",
    )

    require(
        len({
            row["pareto_id"]
            for row in fronts
        }) == len(fronts),
        "Duplicate Pareto configuration IDs.",
    )

    require(
        len({
            row["pareto_group_id"]
            for row in groups
        }) == len(groups),
        "Duplicate Pareto group IDs.",
    )

    return {
        "physical_pareto_fronts": fronts,
        "physical_pareto_groups": groups,
        "physical_pareto_summary": summarize_scopes(
            groups
        ),
    }
