"""Verified comparative analysis for unified QARW workflows."""

from __future__ import annotations

import math

from collections import Counter
from copy import deepcopy
from itertools import combinations

from q8s.runtime.qprov.fault_tolerant_resources import (
    FaultTolerantResources,
)

from .comparisons import analyze_profiling_study

from .logical_resources import (
    LogicalResourceConfig,
    LogicalResourceResult,
)

from .physical_resources import (
    MODEL_ID,
    SurfaceCodeAssumptions,
    PhysicalResourceStudyResult,
    _canonical_json,
    _digest,
    _evaluate,
    _normalize_assumptions,
    _validate_logical_result,
)

from .results import ProfilingResult
from .study import ProfileStudyResult

from .workflow import (
    ResourceEstimationResult,
    WorkflowResult,
)


DEFAULT_ANALYSIS_MAX_SCENARIOS = 64


PHYSICAL_METRICS = {
    "code_distance": "code_distance",
    "active_factories": "factories",
    "factory_batches": "batches",
    "total_patches": "patches",
    "data_physical_qubits": "physical_qubits",
    "factory_physical_qubits": "physical_qubits",
    "buffer_physical_qubits": "physical_qubits",
    "total_physical_qubits": "physical_qubits",
    "gate_cycles": "cycles",
    "factory_cycles": "cycles",
    "total_cycles": "cycles",
    "serial_runtime_s": "seconds",
    "idealized_t_layer_time_lower_bound_s": "seconds",
    "idealized_t_layer_time_upper_bound_s": "seconds",
    "patch_failure_union_term": "dimensionless",
    "magic_failure_union_term": "dimensionless",
    "modeled_failure_union_bound": "dimensionless",
}


def verify_logical_report(
    report: dict,
) -> LogicalResourceResult:
    """
    Validate a structured logical report.

    This verifies schema and internal resource consistency.
    It does not reconstruct or authenticate the source circuit.
    """

    if not isinstance(report, dict):
        raise TypeError(
            "Expected a logical resource report"
        )

    try:
        configuration = LogicalResourceConfig(
            **report["configuration"]
        )

        resources = FaultTolerantResources(
            **deepcopy(report["resources"])
        )

        version = report["methodology"][
            "qiskit_version"
        ]

        logical = LogicalResourceResult(
            configuration=configuration,
            input_metrics=deepcopy(
                report["input_metrics"]
            ),
            resources=resources,
        )

    except (KeyError, TypeError) as exc:
        raise ValueError(
            "Malformed logical resource report"
        ) from exc

    if not isinstance(version, str) or not version:
        raise ValueError(
            "Invalid recorded Qiskit version"
        )

    _validate_logical_result(logical)

    expected = logical.to_dict()

    # Retain the originally recorded software version.
    # This is provenance, not a new execution claim.
    expected["methodology"][
        "qiskit_version"
    ] = version

    if _canonical_json(expected) != _canonical_json(report):
        raise ValueError(
            "Logical resource report schema or "
            "methodology mismatch"
        )

    return logical


def verify_physical_study(
    study: PhysicalResourceStudyResult | dict,
    *,
    max_scenarios: int = DEFAULT_ANALYSIS_MAX_SCENARIOS,
) -> PhysicalResourceStudyResult:
    """
    Verify physical report integrity against the existing
    deterministic model and normalized assumptions.

    The verification does not execute quantum circuits
    or establish physical hardware performance.
    """

    if (
        type(max_scenarios) is not int
        or max_scenarios < 1
    ):
        raise ValueError(
            "max_scenarios must be a positive integer"
        )

    if isinstance(
        study,
        PhysicalResourceStudyResult,
    ):
        if not study.scenarios:
            raise ValueError(
                "Cannot verify an empty physical study"
            )

        if len(study.scenarios) > max_scenarios:
            raise ValueError(
                "Physical analysis scenario limit exceeded"
            )

        payload = study.to_dict()

    elif isinstance(study, dict):
        payload = deepcopy(study)

    else:
        raise TypeError(
            "Expected a physical resource study or report"
        )

    if (
        type(payload.get("schema_version")) is not int
        or payload["schema_version"] != 1
        or payload.get("analysis_kind")
        != "physical_surface_code_scenario_study"
    ):
        raise ValueError(
            "Unsupported physical study report schema"
        )

    scenarios = payload.get("scenarios")

    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError(
            "Physical study requires nonempty scenarios"
        )

    if len(scenarios) > max_scenarios:
        raise ValueError(
            "Physical analysis scenario limit exceeded"
        )

    logical_input = payload.get(
        "logical_input"
    )

    verify_logical_report(logical_input)

    logical_sha256 = _digest(logical_input)

    if payload.get("logical_input_sha256") != logical_sha256:
        raise ValueError(
            "Physical study logical input digest mismatch"
        )

    verified = []

    identifiers = set()

    for index, scenario in enumerate(scenarios):
        if not isinstance(scenario, dict):
            raise ValueError(
                f"Invalid physical scenario at index {index}"
            )

        try:
            assumptions = _normalize_assumptions(
                SurfaceCodeAssumptions(
                    **scenario["assumptions"]
                )
            )
        except (KeyError, TypeError) as exc:
            raise ValueError(
                f"Invalid scenario assumptions at index {index}"
            ) from exc

        expected = _evaluate(
            logical_input,
            assumptions,
        )

        if expected.scenario_id in identifiers:
            raise ValueError(
                "Duplicate physical scenario identity"
            )

        identifiers.add(
            expected.scenario_id
        )

        if (
            _canonical_json(expected.to_scenario_dict())
            != _canonical_json(scenario)
        ):
            raise ValueError(
                f"Physical scenario model or identity "
                f"mismatch at index {index}"
            )

        verified.append(expected)

    expected_study_id = _digest({
        "model_id": MODEL_ID,
        "logical_input_sha256": logical_sha256,
        "scenario_ids": [
            scenario.scenario_id
            for scenario in verified
        ],
    })

    result = PhysicalResourceStudyResult(
        study_id=expected_study_id,
        scenarios=tuple(verified),
    )

    if (
        _canonical_json(result.to_dict())
        != _canonical_json(payload)
    ):
        raise ValueError(
            "Physical study summary, identity or "
            "methodology mismatch"
        )

    return result


def _relative_change(left, right):
    if left == 0:
        return None, "undefined_zero_baseline"

    try:
        value = 100 * (right - left) / left
    except OverflowError:
        return None, "outside_finite_range"

    if not math.isfinite(value):
        return None, "outside_finite_range"

    return value, "calculated"


def _metric_contrast(
    name,
    left,
    right,
    numerical,
):
    if numerical:
        relative, relative_status = (
            _relative_change(left, right)
        )

        delta = right - left

    else:
        relative = None
        relative_status = "not_performed"
        delta = None

    return {
        "unit": PHYSICAL_METRICS[name],
        "left": left,
        "right": right,
        "delta": delta,
        "relative_change_pct": relative,
        "relative_change_status": relative_status,
    }


def _scenario_rows(study):
    rows = []

    for index, scenario in enumerate(
        study.scenarios
    ):
        data = scenario.to_scenario_dict()

        model = data["model_result"]

        if scenario.status == "OK":
            metrics = {
                name: model[name]
                for name in PHYSICAL_METRICS
            }
        else:
            metrics = None

        rows.append({
            "scenario_index": index,
            "scenario_id": scenario.scenario_id,
            "assumptions": data["assumptions"],
            "status": scenario.status,
            "reason_code": model["reason_code"],
            "reason": model["reason"],
            "physical_metrics": metrics,
        })

    return rows


def _build_physical_comparisons(rows):
    comparisons = []

    for left, right in combinations(rows, 2):
        a = left["assumptions"]
        b = right["assumptions"]

        changes = [
            {
                "field": name,
                "left": a[name],
                "right": b[name],
            }
            for name in sorted(a)
            if a[name] != b[name]
        ]

        if not changes:
            raise ValueError(
                "Duplicate physical assumptions"
            )

        if (
            left["status"] != "OK"
            or right["status"] != "OK"
        ):
            status = "unavailable_infeasible_scenario"

        elif len(changes) == 1:
            status = "controlled_model_contrast"

        else:
            status = "contextual_multiple_assumptions"

        numerical = (
            status == "controlled_model_contrast"
        )

        metrics = {}

        if (
            left["status"] == "OK"
            and right["status"] == "OK"
        ):
            metrics = {
                name: _metric_contrast(
                    name,
                    left["physical_metrics"][name],
                    right["physical_metrics"][name],
                    numerical,
                )
                for name in PHYSICAL_METRICS
            }

        comparisons.append({
            "left_scenario_index": (
                left["scenario_index"]
            ),
            "right_scenario_index": (
                right["scenario_index"]
            ),
            "left_scenario_id": left["scenario_id"],
            "right_scenario_id": right["scenario_id"],
            "left_status": left["status"],
            "right_status": right["status"],
            "left_reason_code": left["reason_code"],
            "right_reason_code": right["reason_code"],
            "changed_assumption_count": len(changes),
            "changed_assumptions": changes,
            "comparison_dimension": (
                changes[0]["field"]
                if len(changes) == 1
                else None
            ),
            "status": status,
            "numerical_comparison_performed": numerical,
            "actual_hardware_comparison_performed": False,
            "metrics": metrics,
        })

    return comparisons


def analyze_physical_study(
    study: PhysicalResourceStudyResult | dict,
    *,
    max_scenarios: int = DEFAULT_ANALYSIS_MAX_SCENARIOS,
) -> dict:
    """
    Verify and analyze one conditional physical study.

    Numerical comparisons require exactly one changed
    assumption and two feasible scenarios.
    """

    verified = verify_physical_study(
        study,
        max_scenarios=max_scenarios,
    )

    rows = _scenario_rows(verified)

    pairs = _build_physical_comparisons(rows)

    numerical = [
        pair
        for pair in pairs
        if pair["numerical_comparison_performed"]
    ]

    return {
        "schema_version": 1,
        "analysis_kind": (
            "controlled_physical_scenario_analysis"
        ),
        "model_id": MODEL_ID,
        "study_id": verified.study_id,
        "logical_input_sha256": (
            verified.logical_input_sha256
        ),
        "comparison_policy": {
            "scope": "same_logical_input_and_model",
            "orientation": "declared_scenario_order",
            "difference_definition": "right_minus_left",
            "relative_change_baseline": "left",
            "required_changed_assumptions": 1,
            "both_scenarios_must_be_feasible": True,
            "model_results_reverified": True,
            "hardware_measurements_compared": False,
            "cross_workload_ranking_performed": False,
        },
        "summary": {
            **verified.summary,
            "pairwise_assessment_count": len(pairs),
            "comparison_status_counts": dict(sorted(
                Counter(
                    pair["status"]
                    for pair in pairs
                ).items()
            )),
            "numerical_comparison_count": len(numerical),
            "controlled_dimension_counts": dict(sorted(
                Counter(
                    pair["comparison_dimension"]
                    for pair in numerical
                ).items()
            )),
            "actual_hardware_comparison_count": 0,
            "cross_workload_ranking_count": 0,
        },
        "scenario_metrics": rows,
        "pairwise_assessments": pairs,
    }


def analyze_workflow_result(
    result: WorkflowResult,
    *,
    max_scenarios: int = DEFAULT_ANALYSIS_MAX_SCENARIOS,
) -> dict:
    """
    Analyze one completed unified workflow.

    Compiler, logical and physical resource semantics
    remain separate in the resulting report.
    """

    if not isinstance(result, WorkflowResult):
        raise TypeError(
            "Expected a WorkflowResult"
        )

    compiler = None
    logical = None
    physical = None

    if result.kind == "profile":
        if not isinstance(
            result.profiling,
            ProfilingResult,
        ):
            raise ValueError(
                "Invalid single-profile workflow result"
            )

        profile = result.profiling.to_dict()

        compiler = {
            "schema_version": 1,
            "analysis_kind": "single_compiler_profile",
            "configuration": profile["configuration"],
            "input_metrics": profile["input_metrics"],
            "output_metrics": profile["output_metrics"],
            "compiler_summary": profile["compiler_summary"],
            "comparison_performed": False,
        }

    elif result.kind == "study":
        if not isinstance(
            result.profiling,
            ProfileStudyResult,
        ):
            raise ValueError(
                "Invalid compiler study workflow result"
            )

        compiler = analyze_profiling_study(
            result.profiling
        )

    elif result.kind == "resources":
        if (
            result.profiling is not None
            or result.resources is None
        ):
            raise ValueError(
                "Invalid standalone resource workflow result"
            )

    else:
        raise ValueError(
            "Unknown workflow kind"
        )

    if result.resources is not None:
        if not isinstance(
            result.resources,
            ResourceEstimationResult,
        ):
            raise ValueError(
                "Invalid resource estimation workflow result"
            )

        logical = result.resources.logical.to_dict()

        verify_logical_report(logical)

        if (
            result.kind == "profile"
            and result.profiling.input_metrics["num_qubits"]
            != logical["resources"]["logical_qubits"]
        ):
            raise ValueError(
                "Compiler and logical input width mismatch"
            )

        if (
            result.kind == "study"
            and result.profiling.input_metrics["num_qubits"]
            != logical["resources"]["logical_qubits"]
        ):
            raise ValueError(
                "Compiler study and logical input width mismatch"
            )

        if result.resources.physical is not None:
            physical = analyze_physical_study(
                result.resources.physical,
                max_scenarios=max_scenarios,
            )

            if (
                physical["logical_input_sha256"]
                != _digest(logical)
            ):
                raise ValueError(
                    "Workflow logical and physical "
                    "resource input mismatch"
                )

    return {
        "schema_version": 1,
        "analysis_kind": "unified_workflow_analysis",
        "kind": result.kind,
        "execution_performed": False,
        "compiler_analysis": compiler,
        "logical_resource_report": logical,
        "physical_analysis": physical,
        "cross_resource_level_comparisons_performed": False,
    }
