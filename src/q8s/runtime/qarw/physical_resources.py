"""Unified conditional surface-code resource estimation."""

from __future__ import annotations

import hashlib
import json
import math

from dataclasses import asdict, dataclass, field

from q8s.runtime.qprov.fault_tolerant_resources import (
    CLIFFORD_GATES,
    T_GATES,
    FaultTolerantResources,
)

from q8s.runtime.qprov.surface_code_resources import (
    SurfaceCodeAssumptions,
    evaluate_surface_code_scenario,
)

from .logical_resources import (
    LogicalResourceConfig,
    LogicalResourceResult,
)


MODEL_ID = "surface_code_serial_scenario_v1"

_FLOAT_ASSUMPTIONS = (
    "physical_error_rate",
    "failure_budget",
    "cycle_time_us",
    "residual_magic_error",
    "threshold",
    "prefactor",
)


def _canonical_json(value) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def _digest(value) -> str:
    return hashlib.sha256(
        _canonical_json(value).encode("utf-8")
    ).hexdigest()


def _methodology() -> dict:
    return {
        "model_id": MODEL_ID,
        "resource_level": "physical",
        "projection_kind": "conditional_model",
        "execution_scope": "single_modeled_execution",
        "scheduling_policy": "serial_non_overlapping",
        "t_depth_input_policy": (
            "dependency_aware_point_as_degenerate_interval"
        ),
        "magic_state_error_policy": "exogenous_residual",
        "failure_budget_policy": (
            "patch_cycle_union_term_plus_magic_error"
        ),
        "physical_hardware_measured": False,
        "execution_performed": False,
        "routed_schedule_established": False,
        "factory_design_established": False,
        "limitations": [
            (
                "Physical resources are conditional model "
                "projections, not hardware measurements."
            ),
            (
                "Gate and factory cycles are modeled "
                "serially without overlap."
            ),
            (
                "The supplied logical T-depth is "
                "dependency-aware, not globally optimized."
            ),
            (
                "Idealized T-layer time is not a full "
                "execution schedule."
            ),
            (
                "Residual magic-state error is an "
                "external assumption."
            ),
            (
                "No hardware-specific routing, factory "
                "yield or injection circuitry is established."
            ),
        ],
    }


def _normalize_assumptions(
    assumptions: SurfaceCodeAssumptions,
) -> SurfaceCodeAssumptions:
    if type(assumptions) is not SurfaceCodeAssumptions:
        raise TypeError(
            "assumptions must be SurfaceCodeAssumptions"
        )

    values = asdict(assumptions)

    # Revalidate before normalizing numeric representations.
    SurfaceCodeAssumptions(**values)

    for name in _FLOAT_ASSUMPTIONS:
        value = values[name]

        values[name] = (
            0.0 if value == 0 else float(value)
        )

    return SurfaceCodeAssumptions(**values)


def _validate_logical_result(
    logical: LogicalResourceResult,
) -> None:
    if not isinstance(logical, LogicalResourceResult):
        raise TypeError(
            "logical must be a LogicalResourceResult"
        )

    if not isinstance(
        logical.configuration,
        LogicalResourceConfig,
    ):
        raise ValueError(
            "Invalid logical resource configuration"
        )

    resources = logical.resources

    if not isinstance(
        resources,
        FaultTolerantResources,
    ):
        raise ValueError(
            "Invalid logical resource record"
        )

    for name in (
        "logical_qubits",
        "t_count",
        "t_depth",
        "clifford_count",
        "magic_states",
    ):
        value = getattr(resources, name)

        if type(value) is not int or value < 0:
            raise ValueError(
                f"Invalid logical resource value: {name}"
            )

    if resources.logical_qubits < 1:
        raise ValueError(
            "Logical qubit count must be positive"
        )

    if resources.magic_states != resources.t_count:
        raise ValueError(
            "Inconsistent logical magic-state count"
        )

    if (
        resources.t_depth > resources.t_count
        or (
            resources.t_count > 0
            and resources.t_depth == 0
        )
        or (
            resources.t_count
            > resources.logical_qubits * resources.t_depth
        )
    ):
        raise ValueError(
            "Inconsistent logical T-depth"
        )

    if resources.decomposition_method != (
        "exact_recursive_gate_definitions"
    ):
        raise ValueError(
            "Unsupported logical decomposition method"
        )

    counts = resources.gate_counts

    if not isinstance(counts, dict):
        raise ValueError(
            "Invalid logical gate counts"
        )

    if any(
        name not in CLIFFORD_GATES | T_GATES
        or type(value) is not int
        or value <= 0
        for name, value in counts.items()
    ):
        raise ValueError(
            "Invalid logical primitive gate counts"
        )

    if sum(
        counts.get(name, 0)
        for name in T_GATES
    ) != resources.t_count:
        raise ValueError(
            "Inconsistent logical T-count"
        )

    if sum(
        counts.get(name, 0)
        for name in CLIFFORD_GATES
    ) != resources.clifford_count:
        raise ValueError(
            "Inconsistent logical Clifford count"
        )

    metrics = logical.input_metrics

    if not isinstance(metrics, dict):
        raise ValueError(
            "Invalid logical input metrics"
        )

    if (
        type(metrics.get("num_qubits")) is not int
        or metrics["num_qubits"]
        != resources.logical_qubits
    ):
        raise ValueError(
            "Logical qubit count does not match input metrics"
        )

    for name in (
        "num_clbits",
        "operation_count",
    ):
        value = metrics.get(name)

        if type(value) is not int or value < 0:
            raise ValueError(
                f"Invalid logical input metric: {name}"
            )

    operation_counts = metrics.get(
        "operation_counts"
    )

    if (
        not isinstance(operation_counts, dict)
        or any(
            not isinstance(name, str)
            or not name
            or type(value) is not int
            or value <= 0
            for name, value in operation_counts.items()
        )
        or sum(operation_counts.values())
        != metrics["operation_count"]
    ):
        raise ValueError(
            "Inconsistent logical input operation counts"
        )


@dataclass(frozen=True)
class PhysicalResourceResult:
    """One evaluated physical resource scenario."""

    scenario_id: str
    logical_input_sha256: str
    assumptions: SurfaceCodeAssumptions

    _logical_input_json: str = field(repr=False)
    _model_result_json: str = field(repr=False)

    @property
    def logical_input(self) -> dict:
        return json.loads(
            self._logical_input_json
        )

    @property
    def model_result(self) -> dict:
        return json.loads(
            self._model_result_json
        )

    @property
    def status(self) -> str:
        return self.model_result["status"]

    def to_scenario_dict(self) -> dict:
        result = self.model_result

        return {
            "scenario_id": self.scenario_id,
            "assumptions": asdict(self.assumptions),
            "status": result["status"],
            "reason_code": result["reason_code"],
            "reason": result["reason"],
            "model_result": result,
        }

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "analysis_kind": (
                "physical_surface_code_resource_estimate"
            ),
            "resource_level": "physical",
            "logical_input_sha256": (
                self.logical_input_sha256
            ),
            "logical_input": self.logical_input,
            "methodology": _methodology(),
            **self.to_scenario_dict(),
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(
            self.to_dict(),
            indent=indent,
            sort_keys=True,
            allow_nan=False,
        )


@dataclass(frozen=True)
class PhysicalResourceStudyResult:
    """Ordered physical scenarios for one logical input."""

    study_id: str
    scenarios: tuple[PhysicalResourceResult, ...]

    @property
    def logical_input(self) -> dict:
        return self.scenarios[0].logical_input

    @property
    def logical_input_sha256(self) -> str:
        return self.scenarios[0].logical_input_sha256

    @property
    def summary(self) -> dict:
        feasible = sum(
            scenario.status == "OK"
            for scenario in self.scenarios
        )

        infeasible = sum(
            scenario.status == "INFEASIBLE"
            for scenario in self.scenarios
        )

        return {
            "scenario_count": len(self.scenarios),
            "feasible_count": feasible,
            "infeasible_count": infeasible,
        }

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "analysis_kind": (
                "physical_surface_code_scenario_study"
            ),
            "resource_level": "physical",
            "study_id": self.study_id,
            "logical_input_sha256": (
                self.logical_input_sha256
            ),
            "logical_input": self.logical_input,
            "methodology": _methodology(),
            "summary": self.summary,
            "scenarios": [
                scenario.to_scenario_dict()
                for scenario in self.scenarios
            ],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(
            self.to_dict(),
            indent=indent,
            sort_keys=True,
            allow_nan=False,
        )


def _evaluate(
    logical_input: dict,
    assumptions: SurfaceCodeAssumptions,
) -> PhysicalResourceResult:
    resources = logical_input["resources"]

    logical_sha256 = _digest(logical_input)

    scenario_id = _digest({
        "model_id": MODEL_ID,
        "logical_input_sha256": logical_sha256,
        "assumptions": asdict(assumptions),
    })

    try:
        model_result = evaluate_surface_code_scenario(
            logical_qubits=resources["logical_qubits"],
            t_count=resources["t_count"],
            t_depth_lower_bound=resources["t_depth"],
            t_depth_upper_bound=resources["t_depth"],
            clifford_count=resources["clifford_count"],
            assumptions=assumptions,
        )
    except OverflowError as exc:
        raise ValueError(
            "Physical scenario exceeds supported "
            "numerical range"
        ) from exc

    if model_result["status"] not in {
        "OK",
        "INFEASIBLE",
    }:
        raise ValueError(
            "Unknown physical scenario status"
        )

    if any(
        isinstance(value, float)
        and not math.isfinite(value)
        for value in model_result.values()
    ):
        raise ValueError(
            "Physical scenario contains nonfinite "
            "numerical values"
        )

    return PhysicalResourceResult(
        scenario_id=scenario_id,
        logical_input_sha256=logical_sha256,
        assumptions=assumptions,
        _logical_input_json=_canonical_json(
            logical_input
        ),
        _model_result_json=_canonical_json(
            model_result
        ),
    )


def estimate_physical_resources(
    logical: LogicalResourceResult,
    assumptions: SurfaceCodeAssumptions | None = None,
) -> PhysicalResourceResult:
    """
    Evaluate one conditional surface-code scenario.

    Valid but infeasible scenarios retain their diagnostics.
    Invalid logical inputs and assumptions raise exceptions.
    """

    _validate_logical_result(logical)

    if assumptions is None:
        assumptions = SurfaceCodeAssumptions()

    normalized = _normalize_assumptions(
        assumptions
    )

    return _evaluate(
        logical.to_dict(),
        normalized,
    )


def estimate_physical_scenarios(
    logical: LogicalResourceResult,
    scenarios: (
        list[SurfaceCodeAssumptions]
        | tuple[SurfaceCodeAssumptions, ...]
    ),
    *,
    max_scenarios: int = 64,
) -> PhysicalResourceStudyResult:
    """
    Evaluate an ordered set of physical assumptions
    against a single logical resource result.
    """

    _validate_logical_result(logical)

    if (
        type(max_scenarios) is not int
        or max_scenarios < 1
    ):
        raise ValueError(
            "max_scenarios must be a positive integer"
        )

    if not isinstance(scenarios, (tuple, list)):
        raise TypeError(
            "scenarios must be a list or tuple"
        )

    if not scenarios:
        raise ValueError(
            "At least one physical scenario is required"
        )

    if len(scenarios) > max_scenarios:
        raise ValueError(
            "Physical scenario limit exceeded"
        )

    normalized = tuple(
        _normalize_assumptions(assumptions)
        for assumptions in scenarios
    )

    assumption_ids = [
        _digest(asdict(assumptions))
        for assumptions in normalized
    ]

    if len(set(assumption_ids)) != len(assumption_ids):
        raise ValueError(
            "Duplicate physical scenarios are not allowed"
        )

    logical_input = logical.to_dict()

    results = tuple(
        _evaluate(
            logical_input,
            assumptions,
        )
        for assumptions in normalized
    )

    study_id = _digest({
        "model_id": MODEL_ID,
        "logical_input_sha256": _digest(logical_input),
        "scenario_ids": [
            scenario.scenario_id
            for scenario in results
        ],
    })

    return PhysicalResourceStudyResult(
        study_id=study_id,
        scenarios=results,
    )
