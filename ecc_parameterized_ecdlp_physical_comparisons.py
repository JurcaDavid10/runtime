"""Matched physical ECDLP resource and recovery cost comparisons."""

import math

from collections import Counter, defaultdict
from statistics import median

from benchmark_ecc_parameterized_ecdlp_physical_recovery import (
    row_sha256,
)


METRICS = (
    "code_distance",
    "total_physical_qubits",
    "serial_runtime_s",
    "t_count",
    "physical_recovery_probability_lower_bound",
    "physical_shots_99_percent_upper_bound",
    "physical_t_count_99_percent_upper_bound",
    "physical_runtime_s_99_percent_upper_bound",
    "physical_qubit_seconds_99_percent_upper_bound",
)

DIRECTIONS = (
    "lower",
    "equal",
    "higher",
    "newly_available",
    "lost",
    "unavailable",
)

PRECISION_GROUP_FIELDS = (
    "case_id",
    "modulus",
    "architecture",
    "inversion_schedule",
    "composition",
    "stage_policy",
    "mcx_policy",
    "k_bits",
    "ell_bits",
    "full_scalar_width",
)

COMPARISON_SPECS = {
    "factories": {
        "dataset": "factory_recovery",
        "group_fields": (
            "logical_job_id",
        ),
        "levels": (1, 2, 4, 8, 16, 32),
        "expected_groups": 432,
    },
    "physical_error_rate": {
        "dataset": "hardware_recovery",
        "group_fields": (
            "logical_job_id",
            "cycle_time_us",
            "residual_magic_error",
        ),
        "levels": (1e-4, 1e-3, 3e-3),
        "expected_groups": 3888,
    },
    "cycle_time_us": {
        "dataset": "hardware_recovery",
        "group_fields": (
            "logical_job_id",
            "physical_error_rate",
            "residual_magic_error",
        ),
        "levels": (0.1, 1.0, 10.0),
        "expected_groups": 3888,
    },
    "residual_magic_error": {
        "dataset": "hardware_recovery",
        "group_fields": (
            "logical_job_id",
            "physical_error_rate",
            "cycle_time_us",
        ),
        "levels": (1e-10, 1e-11, 1e-12),
        "expected_groups": 3888,
    },
    "epsilon_per_rotation": {
        "dataset": "reference_recovery",
        "group_fields": PRECISION_GROUP_FIELDS,
        "levels": (1e-2, 1e-3, 1e-4),
        "expected_groups": 1376,
    },
}


def require(condition, message):

    if not condition:
        raise ValueError(message)


def metric_change(before, after):

    for value in (before, after):

        require(
            value is None
            or (
                type(value) in (int, float)
                and math.isfinite(value)
                and value >= 0
            ),
            "Invalid comparison metric.",
        )

    absolute = None
    percentage = None

    if before is None and after is None:

        direction = "unavailable"

    elif before is None:

        direction = "newly_available"

    elif after is None:

        direction = "lost"

    else:

        absolute = after - before

        if before > 0:

            percentage = (
                100 * absolute / before
            )

        if after < before:
            direction = "lower"

        elif after > before:
            direction = "higher"

        else:
            direction = "equal"

    return {
        "source_value": before,
        "target_value": after,
        "absolute_change": absolute,
        "relative_change_percent": percentage,
        "direction": direction,
    }


def compare_dimension(
    rows,
    dimension,
    group_fields,
    levels,
    expected_groups=None,
):

    groups = defaultdict(dict)

    for row in rows:

        key = tuple(
            row[field]
            for field in group_fields
        )

        value = row[dimension]

        require(
            value in levels,
            f"Unexpected comparison level: {dimension}",
        )

        require(
            value not in groups[key],
            f"Duplicate comparison level: {dimension}",
        )

        groups[key][value] = row

    if expected_groups is not None:

        require(
            len(groups) == expected_groups,
            f"Unexpected group count: {dimension}",
        )

    comparisons = []

    for key, group in sorted(groups.items()):

        require(
            set(group) == set(levels),
            f"Incomplete comparison group: {dimension}",
        )

        identity = dict(
            zip(group_fields, key)
        )

        group_id = row_sha256({
            "dimension": dimension,
            "identity": identity,
        })

        for source_level, target_level in zip(
            levels,
            levels[1:],
        ):

            source = group[source_level]
            target = group[target_level]

            require(
                source["source_dataset"]
                == target["source_dataset"],
                "Source dataset mismatch.",
            )

            comparison_id = row_sha256({
                "dimension": dimension,
                "source_job_id": source["job_id"],
                "target_job_id": target["job_id"],
            })

            comparisons.append({
                "comparison_id": comparison_id,
                "comparison_group_id": group_id,
                "dimension": dimension,
                "source_dataset": source["source_dataset"],
                "source_job_id": source["job_id"],
                "target_job_id": target["job_id"],
                "source_scenario_id": source["scenario_id"],
                "target_scenario_id": target["scenario_id"],
                "source_level": source_level,
                "target_level": target_level,
                "case_id": source["case_id"],
                "modulus": source["modulus"],
                "field_bits": source["field_bits"],
                "matched_identity": identity,
                "source_recovery_status": source[
                    "recovery_status"
                ],
                "target_recovery_status": target[
                    "recovery_status"
                ],
                "metric_changes": {
                    metric: metric_change(
                        source[metric],
                        target[metric],
                    )
                    for metric in METRICS
                },
            })

    require(
        len(comparisons)
        == len(groups) * (len(levels) - 1),
        "Incomplete matched comparison coverage.",
    )

    return comparisons


def summarize_comparisons(comparisons):

    groups = defaultdict(list)

    for row in comparisons:

        key = (
            row["dimension"],
            row["source_level"],
            row["target_level"],
        )

        groups[key].append(row)

    summaries = []
    transitions = []

    for (
        dimension,
        source_level,
        target_level,
    ), rows in sorted(groups.items()):

        recovery_transitions = Counter(
            (
                row["source_recovery_status"]
                + "->"
                + row["target_recovery_status"]
            )
            for row in rows
        )

        transitions.append({
            "dimension": dimension,
            "source_level": source_level,
            "target_level": target_level,
            "comparison_count": len(rows),
            "recovery_transition_counts": dict(
                sorted(recovery_transitions.items())
            ),
        })

        for metric in METRICS:

            changes = [
                row["metric_changes"][metric]
                for row in rows
            ]

            counts = Counter(
                change["direction"]
                for change in changes
            )

            percentages = [
                change["relative_change_percent"]
                for change in changes
                if change["relative_change_percent"]
                is not None
            ]

            absolute = [
                change["absolute_change"]
                for change in changes
                if change["absolute_change"] is not None
            ]

            summaries.append({
                "dimension": dimension,
                "source_level": source_level,
                "target_level": target_level,
                "metric": metric,
                "comparison_count": len(rows),
                "absolute_change_count": len(absolute),
                "relative_change_count": len(percentages),
                "direction_counts": {
                    direction: counts[direction]
                    for direction in DIRECTIONS
                },
                "minimum_change_percent": (
                    min(percentages)
                    if percentages else None
                ),
                "median_change_percent": (
                    median(percentages)
                    if percentages else None
                ),
                "maximum_change_percent": (
                    max(percentages)
                    if percentages else None
                ),
                "median_absolute_change": (
                    median(absolute)
                    if absolute else None
                ),
            })

    return summaries, transitions


def collect_comparisons(datasets):

    comparisons = []

    for dimension, spec in COMPARISON_SPECS.items():

        rows = datasets[spec["dataset"]]

        if dimension == "epsilon_per_rotation":

            rows = [
                row
                for row in rows
                if row["scenario_id"] == "magic_1e-12"
            ]

        comparisons.extend(
            compare_dimension(
                rows=rows,
                dimension=dimension,
                group_fields=spec["group_fields"],
                levels=spec["levels"],
                expected_groups=spec["expected_groups"],
            )
        )

    require(
        len(comparisons) == 28240,
        "Unexpected total comparison count.",
    )

    require(
        len({
            row["comparison_id"]
            for row in comparisons
        }) == len(comparisons),
        "Duplicate matched comparison IDs.",
    )

    summaries, transitions = (
        summarize_comparisons(comparisons)
    )

    return {
        "matched_comparisons": comparisons,
        "comparison_summary": summaries,
        "recovery_transitions": transitions,
    }
