"""Unified compiler and resource estimation workflow."""

from __future__ import annotations

import json

from dataclasses import asdict, dataclass
from pathlib import Path

from .logical_resources import (
    LogicalResourceConfig,
    LogicalResourceResult,
    estimate_logical_resources,
)

from .physical_resources import (
    SurfaceCodeAssumptions,
    PhysicalResourceStudyResult,
    estimate_physical_scenarios,
    _normalize_assumptions,
)

from .requests import (
    ProfilingRequest,
    parse_profiling_request,
    run_profiling_request,
    _validate_object,
    _unique_json_object,
    _reject_json_constant,
)

from .results import ProfilingResult
from .study import ProfileStudyResult


DEFAULT_MAX_SCENARIOS = 64

_ASSUMPTION_FIELDS = (
    "physical_error_rate",
    "failure_budget",
    "cycle_time_us",
    "factories",
    "factory_patches",
    "factory_steps",
    "residual_magic_error",
    "extra_data_patches_per_qubit",
    "threshold",
    "prefactor",
    "max_distance",
)


@dataclass(frozen=True)
class ResourceEstimationRequest:
    """Logical estimation with optional physical scenarios."""

    logical: LogicalResourceConfig = LogicalResourceConfig()

    physical_scenarios: tuple[
        SurfaceCodeAssumptions, ...
    ] = ()

    max_scenarios: int = DEFAULT_MAX_SCENARIOS

    def __post_init__(self):
        if not isinstance(
            self.logical,
            LogicalResourceConfig,
        ):
            raise TypeError(
                "logical must be a LogicalResourceConfig"
            )

        if (
            type(self.max_scenarios) is not int
            or self.max_scenarios < 1
        ):
            raise ValueError(
                "max_scenarios must be a positive integer"
            )

        if not isinstance(
            self.physical_scenarios,
            (list, tuple),
        ):
            raise ValueError(
                "physical_scenarios must be a list or tuple"
            )

        if len(self.physical_scenarios) > self.max_scenarios:
            raise ValueError(
                "Physical scenario limit exceeded"
            )

        scenarios = tuple(
            _normalize_assumptions(assumptions)
            for assumptions in self.physical_scenarios
        )

        if len(set(scenarios)) != len(scenarios):
            raise ValueError(
                "Duplicate physical scenarios are not allowed"
            )

        object.__setattr__(
            self,
            "physical_scenarios",
            scenarios,
        )

    def to_dict(self) -> dict:
        return {
            "logical": self.logical.to_dict(),
            "physical_scenarios": [
                asdict(assumptions)
                for assumptions in self.physical_scenarios
            ],
            "max_scenarios": self.max_scenarios,
        }


@dataclass(frozen=True)
class WorkflowRequest:
    """A profiling request, resource request, or both."""

    profiling: ProfilingRequest | None = None

    resources: ResourceEstimationRequest | None = None

    def __post_init__(self):
        if (
            self.profiling is None
            and self.resources is None
        ):
            raise ValueError(
                "A workflow requires at least one operation"
            )

        if (
            self.profiling is not None
            and not isinstance(
                self.profiling,
                ProfilingRequest,
            )
        ):
            raise TypeError(
                "profiling must be a ProfilingRequest"
            )

        if (
            self.resources is not None
            and not isinstance(
                self.resources,
                ResourceEstimationRequest,
            )
        ):
            raise TypeError(
                "resources must be a ResourceEstimationRequest"
            )

    @property
    def kind(self) -> str:
        if self.profiling is None:
            return "resources"

        return self.profiling.kind

    @property
    def configurations(self) -> tuple:
        if self.profiling is None:
            return ()

        return self.profiling.configurations

    def to_dict(self) -> dict:
        if self.profiling is None:
            payload = {
                "schema_version": 1,
                "kind": "resources",
            }
        else:
            payload = self.profiling.to_dict()

        if self.resources is not None:
            payload["resources"] = (
                self.resources.to_dict()
            )

        return payload


@dataclass(frozen=True)
class ResourceEstimationResult:
    """Logical result and optional physical scenario study."""

    logical: LogicalResourceResult

    physical: PhysicalResourceStudyResult | None = None

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "analysis_kind": "source_circuit_resource_estimation",
            "circuit_scope": "provided_circuit",
            "execution_performed": False,
            "logical": self.logical.to_dict(),
            "physical": (
                self.physical.to_dict()
                if self.physical is not None
                else None
            ),
        }


@dataclass(frozen=True)
class WorkflowResult:
    """Completed compiler and resource analysis results."""

    kind: str

    profiling: ProfilingResult | ProfileStudyResult | None

    resources: ResourceEstimationResult | None

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "analysis_kind": "unified_qarw_workflow",
            "kind": self.kind,
            "execution_performed": False,
            "profiling": (
                self.profiling.to_dict()
                if self.profiling is not None
                else None
            ),
            "resources": (
                self.resources.to_dict()
                if self.resources is not None
                else None
            ),
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(
            self.to_dict(),
            indent=indent,
            sort_keys=True,
            allow_nan=False,
        )


def parse_surface_code_assumptions(value):
    """Parse assumptions through the existing model validator."""

    _validate_object(
        value,
        name="surface-code assumptions",
        allowed=_ASSUMPTION_FIELDS,
    )

    return _normalize_assumptions(
        SurfaceCodeAssumptions(**value)
    )


def parse_resource_estimation_request(value):
    """Parse a nested resource estimation configuration."""

    _validate_object(
        value,
        name="resource estimation request",
        allowed=(
            "logical",
            "physical_scenarios",
            "max_scenarios",
        ),
    )

    logical = value.get("logical", {})

    _validate_object(
        logical,
        name="logical resource configuration",
        allowed=("max_decomposition_levels",),
    )

    scenarios = value.get(
        "physical_scenarios",
        [],
    )

    limit = value.get(
        "max_scenarios",
        DEFAULT_MAX_SCENARIOS,
    )

    if (
        type(limit) is not int
        or limit < 1
    ):
        raise ValueError(
            "max_scenarios must be a positive integer"
        )

    if not isinstance(scenarios, (list, tuple)):
        raise ValueError(
            "physical_scenarios must be a list"
        )

    if len(scenarios) > limit:
        raise ValueError(
            "Physical scenario limit exceeded"
        )

    return ResourceEstimationRequest(
        logical=LogicalResourceConfig(**logical),
        physical_scenarios=tuple(
            parse_surface_code_assumptions(entry)
            for entry in scenarios
        ),
        max_scenarios=limit,
    )


def parse_workflow_request(value):
    """Parse a versioned unified QARW workflow request."""

    if not isinstance(value, dict):
        raise ValueError(
            "Workflow request must be a JSON object"
        )

    schema_version = value.get(
        "schema_version"
    )

    if (
        type(schema_version) is not int
        or schema_version != 1
    ):
        raise ValueError(
            "Unsupported or missing schema_version"
        )

    kind = value.get("kind")

    if kind == "resources":
        _validate_object(
            value,
            name="standalone resource request",
            allowed=(
                "schema_version",
                "kind",
                "resources",
            ),
            required=("resources",),
        )

        return WorkflowRequest(
            resources=parse_resource_estimation_request(
                value["resources"]
            ),
        )

    if kind not in ("profile", "study"):
        raise ValueError(
            "kind must be 'profile', 'study' or 'resources'"
        )

    profiling_data = dict(value)

    if "resources" in profiling_data:
        resources = parse_resource_estimation_request(
            profiling_data.pop("resources")
        )
    else:
        resources = None

    profiling = parse_profiling_request(
        profiling_data
    )

    return WorkflowRequest(
        profiling=profiling,
        resources=resources,
    )


def load_workflow_request(path):
    """Load strict JSON with duplicate-field protection."""

    value = json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=_unique_json_object,
        parse_constant=_reject_json_constant,
    )

    return parse_workflow_request(value)


def run_resource_estimation_request(
    circuit,
    request,
) -> ResourceEstimationResult:
    """Estimate logical resources once, then physical scenarios."""

    if not isinstance(
        request,
        ResourceEstimationRequest,
    ):
        raise TypeError(
            "Expected a ResourceEstimationRequest"
        )

    logical = estimate_logical_resources(
        circuit,
        request.logical,
    )

    physical = None

    if request.physical_scenarios:
        physical = estimate_physical_scenarios(
            logical,
            request.physical_scenarios,
            max_scenarios=request.max_scenarios,
        )

    return ResourceEstimationResult(
        logical=logical,
        physical=physical,
    )


def run_workflow_request(
    circuit,
    request,
) -> WorkflowResult:
    """
    Run all requested analyses on the provided circuit.

    Resource estimation is performed once, independently
    of compiler configurations. Invalid logical estimation
    inputs fail before compilation begins.
    """

    if not isinstance(request, WorkflowRequest):
        raise TypeError(
            "Expected a WorkflowRequest"
        )

    resources = None
    profiling = None

    if request.resources is not None:
        resources = run_resource_estimation_request(
            circuit,
            request.resources,
        )

    if request.profiling is not None:
        profiling = run_profiling_request(
            circuit,
            request.profiling,
        )

    return WorkflowResult(
        kind=request.kind,
        profiling=profiling,
        resources=resources,
    )
