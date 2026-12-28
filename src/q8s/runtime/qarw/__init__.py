"""Unified interfaces for QARW quantum resource profiling."""

from .config import CompilationConfig
from .comparisons import analyze_profiling_study
from .profiling import profile_circuit
from .results import ProfilingResult
from .topology import CouplingTopology

from .study import (
    ProfileStudyResult,
    build_compilation_matrix,
    compilation_configuration_id,
    profile_configurations,
)

from .inputs import CircuitInput, load_circuit
from .requests import (
    ProfilingRequest,
    parse_compilation_configuration,
    parse_profiling_request,
    load_profiling_request,
    run_profiling_request,
)

from .logical_resources import (
    LogicalResourceConfig,
    LogicalResourceResult,
    estimate_logical_resources,
)

from .physical_resources import (
    SurfaceCodeAssumptions,
    PhysicalResourceResult,
    PhysicalResourceStudyResult,
    estimate_physical_resources,
    estimate_physical_scenarios,
)

from .workflow import (
    ResourceEstimationRequest,
    ResourceEstimationResult,
    WorkflowRequest,
    WorkflowResult,
    parse_surface_code_assumptions,
    parse_resource_estimation_request,
    parse_workflow_request,
    load_workflow_request,
    run_resource_estimation_request,
    run_workflow_request,
)

__all__ = [
    "ResourceEstimationRequest",
    "ResourceEstimationResult",
    "WorkflowRequest",
    "WorkflowResult",
    "parse_surface_code_assumptions",
    "parse_resource_estimation_request",
    "parse_workflow_request",
    "load_workflow_request",
    "run_resource_estimation_request",
    "run_workflow_request",
    "SurfaceCodeAssumptions",
    "PhysicalResourceResult",
    "PhysicalResourceStudyResult",
    "estimate_physical_resources",
    "estimate_physical_scenarios",
    "LogicalResourceConfig",
    "LogicalResourceResult",
    "estimate_logical_resources",
    "CompilationConfig",
    "CouplingTopology",
    "ProfilingResult",
    "profile_circuit",
    "ProfileStudyResult",
    "build_compilation_matrix",
    "compilation_configuration_id",
    "profile_configurations",
    "analyze_profiling_study",
    "CircuitInput",
    "load_circuit",
    "ProfilingRequest",
    "parse_compilation_configuration",
    "parse_profiling_request",
    "load_profiling_request",
    "run_profiling_request",
]
