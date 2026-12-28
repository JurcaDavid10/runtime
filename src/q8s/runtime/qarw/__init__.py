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

from .workflow_analysis import (
    verify_logical_report,
    verify_physical_study,
    analyze_physical_study,
    analyze_workflow_result,
)

from .snapshots import (
    VerifiedWorkflowSnapshot,
    verify_workflow_snapshot,
    load_workflow_snapshot,
)

from .reporting import (
    ScientificReportBundle,
    build_scientific_report_artifacts,
    export_scientific_report,
    verify_scientific_report,
)

from .scientific_figures import build_scientific_figures

from .mlflow_plan import (
    DEFAULT_EXPERIMENT_NAME,
    build_mlflow_publication_plan,
    verify_mlflow_publication_plan,
    prepare_mlflow_publication,
    summarize_mlflow_publication_plan,
)

from .mlflow_publication import (
    publish_mlflow_plan,
    verify_published_mlflow_plan,
)

__all__ = [
    "publish_mlflow_plan",
    "verify_published_mlflow_plan",
    "DEFAULT_EXPERIMENT_NAME",
    "build_mlflow_publication_plan",
    "verify_mlflow_publication_plan",
    "prepare_mlflow_publication",
    "summarize_mlflow_publication_plan",
    "build_scientific_figures",
    "ScientificReportBundle",
    "build_scientific_report_artifacts",
    "export_scientific_report",
    "verify_scientific_report",
    "VerifiedWorkflowSnapshot",
    "verify_workflow_snapshot",
    "load_workflow_snapshot",
    "verify_logical_report",
    "verify_physical_study",
    "analyze_physical_study",
    "analyze_workflow_result",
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
