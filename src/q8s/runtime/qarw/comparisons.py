"""Controlled comparisons and seed statistics for QARW studies."""

from __future__ import annotations

import json
import math

from collections import Counter, defaultdict
from copy import deepcopy
from itertools import combinations
from statistics import mean, median, pstdev

from .config import CompilationConfig
from .study import (
    ProfileStudyResult,
    compilation_configuration_id,
    _digest,
)
from .topology import CouplingTopology


STRUCTURAL_METRICS = (
    "num_qubits",
    "depth",
    "operation_count",
    "two_qubit_gate_count",
    "two_qubit_depth",
    "cx_count",
    "pass_count",
)

TIMING_METRICS = (
    "compilation_wall_time_s",
    "recorded_pass_time_s",
)

COMPARISON_DIMENSIONS = {
    "optimization_level",
    "basis_gates",
    "topology",
    "initial_layout",
}


def _validate_structural_metric(name, value):
    if type(value) is not int or value < 0:
        raise ValueError(
            f"Invalid structural metric: {name}"
        )

    return value


def _validate_timing_metric(name, value):
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError(
            f"Invalid timing metric: {name}"
        )

    return value


def _reconstruct_configuration(data):
    arguments = dict(data)

    topology = arguments.get("topology")

    if topology is not None:
        arguments["topology"] = CouplingTopology(
            **topology
        )

    configuration = CompilationConfig(
        **arguments
    )

    if configuration.to_dict() != data:
        raise ValueError(
            "Noncanonical configuration representation"
        )

    return configuration


def _extract_run_metrics(study):
    if not isinstance(study, ProfileStudyResult):
        raise TypeError(
            "Expected a ProfileStudyResult"
        )

    if not study.runs:
        raise ValueError(
            "Cannot analyze an empty study"
        )

    rows = []
    identifiers = []

    for index, run in enumerate(study.runs):
        if run["configuration_index"] != index:
            raise ValueError(
                "Invalid configuration ordering"
            )

        configuration = _reconstruct_configuration(
            run["configuration"]
        )

        identifier = compilation_configuration_id(
            configuration
        )

        if identifier != run["configuration_id"]:
            raise ValueError(
                "Configuration identity mismatch"
            )

        identifiers.append(identifier)

        row = {
            "configuration_index": index,
            "configuration_id": identifier,
            "configuration": configuration.to_dict(),
            "status": run["status"],
            "structural_metrics": None,
            "timing_metrics": None,
            "error": deepcopy(run["error"]),
        }

        if run["status"] == "failed":
            if (
                run["profile"] is not None
                or not isinstance(run["error"], dict)
            ):
                raise ValueError(
                    "Invalid failed configuration record"
                )

        elif run["status"] == "completed":
            profile = run["profile"]

            if (
                not isinstance(profile, dict)
                or run["error"] is not None
            ):
                raise ValueError(
                    "Invalid completed configuration record"
                )

            if profile["configuration"] != (
                row["configuration"]
            ):
                raise ValueError(
                    "Profile configuration mismatch"
                )

            if profile["input_metrics"] != (
                study.input_metrics
            ):
                raise ValueError(
                    "Profile input metrics mismatch"
                )

            output = profile["output_metrics"]

            summary = profile["compiler_summary"]

            compilation = profile["provenance"][
                "compilation"
            ]

            structural = {
                name: output[name]
                for name in STRUCTURAL_METRICS
                if name not in ("cx_count", "pass_count")
            }

            structural["cx_count"] = (
                output["gate_counts"].get("cx", 0)
            )

            structural["pass_count"] = (
                summary["pass_count"]
            )

            row["structural_metrics"] = {
                name: _validate_structural_metric(
                    name,
                    structural[name],
                )
                for name in STRUCTURAL_METRICS
            }

            if (
                compilation["output_depth"] != output["depth"]
                or compilation["output_gate_counts"]
                != output["gate_counts"]
                or len(compilation["passes"])
                != summary["pass_count"]
            ):
                raise ValueError(
                    "Compiler provenance metrics mismatch"
                )

            timing = {
                "compilation_wall_time_s": (
                    compilation["duration_s"]
                ),
                "recorded_pass_time_s": (
                    summary["total_recorded_pass_time_s"]
                ),
            }

            row["timing_metrics"] = {
                name: _validate_timing_metric(
                    name,
                    timing[name],
                )
                for name in TIMING_METRICS
            }

        else:
            raise ValueError(
                "Unknown profiling configuration status"
            )

        rows.append(row)

    if len(set(identifiers)) != len(identifiers):
        raise ValueError(
            "Duplicate configuration identity"
        )

    expected_plan = _digest({
        "schema_version": 1,
        "configuration_ids": identifiers,
    })

    if expected_plan != study.configuration_plan_sha256:
        raise ValueError(
            "Configuration plan identity mismatch"
        )

    return rows


def _statistics(values):
    if not values:
        return None

    return {
        "sample_count": len(values),
        "minimum": min(values),
        "maximum": max(values),
        "mean": mean(values),
        "median": median(values),
        "population_stddev": pstdev(values),
    }


def _build_seed_groups(rows):
    groups = defaultdict(list)

    for row in rows:
        configuration = deepcopy(
            row["configuration"]
        )

        configuration.pop("seed_transpiler")

        identifier = _digest({
            "schema_version": 1,
            "configuration_without_seed": configuration,
        })

        groups[identifier].append(row)

    profiles = []

    for identifier, members in groups.items():
        configuration = deepcopy(
            members[0]["configuration"]
        )

        configuration.pop("seed_transpiler")

        seeded = [
            row for row in members
            if row["configuration"]["seed_transpiler"]
            is not None
        ]

        completed = [
            row for row in seeded
            if row["status"] == "completed"
        ]

        failed_count = sum(
            row["status"] == "failed"
            for row in seeded
        )

        structural = {
            name: _statistics([
                row["structural_metrics"][name]
                for row in completed
            ])
            for name in STRUCTURAL_METRICS
        }

        timing = {
            name: _statistics([
                row["timing_metrics"][name]
                for row in completed
            ])
            for name in TIMING_METRICS
        }

        if len(completed) < 2:
            status = "insufficient_seed_coverage"

        elif failed_count:
            status = "incomplete_seed_coverage"

        elif all(
            item["minimum"] == item["maximum"]
            for item in structural.values()
        ):
            status = "stable"

        else:
            status = "variable"

        profiles.append({
            "group_id": identifier,
            "configuration_without_seed": configuration,
            "seed_values": sorted(
                row["configuration"]["seed_transpiler"]
                for row in seeded
            ),
            "expected_seed_count": len(seeded),
            "completed_seed_count": len(completed),
            "failed_seed_count": failed_count,
            "unseeded_count": len(members) - len(seeded),
            "observed_structural_stability": status,
            "structural_statistics": structural,
            "observed_timing_statistics": timing,
        })

    return profiles


def _orientation_key(dimension, value):
    if dimension == "optimization_level":
        return (0, value)

    if value is None:
        return (0, "")

    return (
        1,
        json.dumps(value, sort_keys=True),
    )


def _build_matched_comparisons(rows):
    comparisons = []

    for first, second in combinations(rows, 2):
        a = first["configuration"]
        b = second["configuration"]

        changed = [
            key for key in a
            if a[key] != b[key]
        ]

        if len(changed) != 1:
            continue

        dimension = changed[0]

        if dimension not in COMPARISON_DIMENSIONS:
            continue

        left, right = sorted(
            (first, second),
            key=lambda row: _orientation_key(
                dimension,
                row["configuration"][dimension],
            ),
        )

        metrics = {}

        if (
            left["status"] != "completed"
            or right["status"] != "completed"
        ):
            status = "unavailable_failed_run"

        elif (
            left["configuration"]["seed_transpiler"]
            is None
        ):
            status = "unseeded_contextual_only"

        elif dimension == "basis_gates":
            status = "basis_contextual_only"

        else:
            status = "controlled_structural"

        numerical = (
            status == "controlled_structural"
        )

        if (
            left["status"] == "completed"
            and right["status"] == "completed"
        ):
            for name in STRUCTURAL_METRICS:
                lvalue = left[
                    "structural_metrics"
                ][name]

                rvalue = right[
                    "structural_metrics"
                ][name]

                metrics[name] = {
                    "left": lvalue,
                    "right": rvalue,
                    "delta": (
                        rvalue - lvalue
                        if numerical
                        else None
                    ),
                    "relative_change_pct": (
                        100 * (rvalue - lvalue) / lvalue
                        if numerical and lvalue != 0
                        else None
                    ),
                }

        comparisons.append({
            "comparison_dimension": dimension,
            "left_configuration_id": (
                left["configuration_id"]
            ),
            "right_configuration_id": (
                right["configuration_id"]
            ),
            "left_value": deepcopy(
                left["configuration"][dimension]
            ),
            "right_value": deepcopy(
                right["configuration"][dimension]
            ),
            "status": status,
            "numerical_comparison_performed": numerical,
            "timing_comparison_performed": False,
            "metrics": metrics,
        })

    return comparisons


def analyze_profiling_study(
    study: ProfileStudyResult,
) -> dict:
    """
    Analyze one profiling study without executing circuits.

    All comparisons are restricted to matched configurations
    within the same study.
    """

    rows = _extract_run_metrics(study)

    groups = _build_seed_groups(rows)

    comparisons = _build_matched_comparisons(rows)

    return {
        "schema_version": 1,
        "analysis_kind": "matched_compiler_study_analysis",
        "study_id": study.study_id,
        "configuration_plan_sha256": (
            study.configuration_plan_sha256
        ),
        "summary": {
            "configuration_count": len(rows),
            "completed_count": sum(
                row["status"] == "completed"
                for row in rows
            ),
            "failed_count": sum(
                row["status"] == "failed"
                for row in rows
            ),
            "seed_group_count": len(groups),
            "seed_group_status_counts": dict(sorted(
                Counter(
                    group["observed_structural_stability"]
                    for group in groups
                ).items()
            )),
            "matched_comparison_count": len(comparisons),
            "comparison_dimension_counts": dict(sorted(
                Counter(
                    comparison["comparison_dimension"]
                    for comparison in comparisons
                ).items()
            )),
            "comparison_status_counts": dict(sorted(
                Counter(
                    comparison["status"]
                    for comparison in comparisons
                ).items()
            )),
            "numerical_comparison_count": sum(
                comparison["numerical_comparison_performed"]
                for comparison in comparisons
            ),
            "timing_comparison_count": 0,
        },
        "run_metrics": rows,
        "seed_groups": groups,
        "matched_comparisons": comparisons,
    }
