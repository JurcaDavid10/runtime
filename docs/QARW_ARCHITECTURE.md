# QARW Project Architecture

## 1. Purpose

QARW is a modular quantum circuit and compiler resource
analysis workflow developed as a research extension of
the Qubernetes runtime.

The project combines a reusable analysis framework with
validated reversible cryptographic workloads and
structured scientific evidence.

This document describes the architecture of the current
implementation, including its public interfaces,
analysis components, workflow orchestration,
scientific verification and experiment publication.

The architectural inspection is based on the committed
implementation identified below.

Implementation checkpoint: `d71e5568e11b40c77b704554f35697fea2b95501`.

## 2. Upstream foundations

QARW is developed on top of the existing
[Qubernetes runtime](https://github.com/qubernetes-dev/runtime).

The research extension is maintained in the
[QARW development repository](https://github.com/JurcaDavid10/runtime)
on the `feature/crypto-resource-profiler` branch.

QARW integrates and extends existing runtime components
rather than replacing the complete upstream architecture.

The unified public analysis package is located at:

`src/q8s/runtime/qarw/`

Relevant lower-level provenance, compiler-analysis and
fault-tolerant estimation components are located at:

`src/q8s/runtime/qprov/`

The profiling implementation also reuses Qiskit
integration helpers under:

`src/q8s/runtime/mlflow/qiskit/`

Qiskit provides circuit representations and compilation
functionality. MLflow provides experiment tracking,
while Matplotlib supports scientific figure generation.

## 3. Overall component architecture

The project separates circuit and configuration input,
analysis execution, scientific result verification,
reporting and experiment publication.

```mermaid
flowchart TD
    A["User-provided quantum circuits"] --> C["Circuit inputs and configuration"]
    B["QARW research workloads"] --> C
    I["CLI or Python API"] --> C
    C --> W["Unified workflow orchestration"]
    W --> P["Compiler profiling"]
    W --> L["Logical resource estimation"]
    L --> F["Conditional physical estimation"]
    P --> R["Structured results and analysis"]
    L --> R
    F --> R
    R --> V["Verified workflow snapshot"]
    V --> D["Scientific reports and figures"]
    D --> M["MLflow publication plan"]
    M --> T["MLflow tracking"]
```

The arrows represent conceptual data and control flow,
not a requirement to execute every analysis component
for every request.

Compiler profiling and logical resource estimation
are separate analysis paths.

Conditional physical resource estimation consumes
logical resource results and physical model assumptions.

Reporting and publication operate on completed,
verified artifacts rather than requiring repetition
of the original analysis.

## 4. Unified QARW package

The unified package contains 21 Python modules.
They are grouped below by their principal responsibility.

### Public interfaces and input configuration

| Module | Responsibility |
| --- | --- |
| [`__init__.py`](../src/q8s/runtime/qarw/__init__.py) | Public Python API exports |
| [`__main__.py`](../src/q8s/runtime/qarw/__main__.py) | Python module execution entry point |
| [`cli.py`](../src/q8s/runtime/qarw/cli.py) | Main command-line interface |
| [`report_cli.py`](../src/q8s/runtime/qarw/report_cli.py) | Reporting and publication commands |
| [`inputs.py`](../src/q8s/runtime/qarw/inputs.py) | Circuit loading and input provenance |
| [`config.py`](../src/q8s/runtime/qarw/config.py) | Compilation configuration |
| [`topology.py`](../src/q8s/runtime/qarw/topology.py) | Explicit connectivity constraints |
| [`requests.py`](../src/q8s/runtime/qarw/requests.py) | Versioned profiling requests |

### Analysis and workflow execution

| Module | Responsibility |
| --- | --- |
| [`profiling.py`](../src/q8s/runtime/qarw/profiling.py) | Single-configuration compiler profiling |
| [`results.py`](../src/q8s/runtime/qarw/results.py) | Structured compiler profiling results |
| [`study.py`](../src/q8s/runtime/qarw/study.py) | Bounded multi-configuration studies |
| [`comparisons.py`](../src/q8s/runtime/qarw/comparisons.py) | Matched comparisons and seed statistics |
| [`logical_resources.py`](../src/q8s/runtime/qarw/logical_resources.py) | Logical fault-tolerant estimation |
| [`physical_resources.py`](../src/q8s/runtime/qarw/physical_resources.py) | Conditional surface-code estimation |
| [`workflow.py`](../src/q8s/runtime/qarw/workflow.py) | Unified analysis orchestration |
| [`workflow_analysis.py`](../src/q8s/runtime/qarw/workflow_analysis.py) | Verified comparative workflow analysis |

### Verification, reporting and publication

| Module | Responsibility |
| --- | --- |
| [`snapshots.py`](../src/q8s/runtime/qarw/snapshots.py) | Verification of completed workflow snapshots |
| [`reporting.py`](../src/q8s/runtime/qarw/reporting.py) | Deterministic scientific report generation |
| [`scientific_figures.py`](../src/q8s/runtime/qarw/scientific_figures.py) | Scientific visualization generation |
| [`mlflow_plan.py`](../src/q8s/runtime/qarw/mlflow_plan.py) | Deterministic MLflow publication planning |
| [`mlflow_publication.py`](../src/q8s/runtime/qarw/mlflow_publication.py) | Verified MLflow publication |

## 5. QProv and lower-level integration

The QProv directory contains six Python modules
relevant to the underlying runtime architecture.

| Module | Responsibility |
| --- | --- |
| [`record.py`](../src/q8s/runtime/qprov/record.py) | Quantum circuit and compilation provenance |
| [`compiler_analysis.py`](../src/q8s/runtime/qprov/compiler_analysis.py) | Compiler pass and bottleneck analysis |
| [`compiler_graphs.py`](../src/q8s/runtime/qprov/compiler_graphs.py) | Compiler-oriented visualization components |
| [`graphs.py`](../src/q8s/runtime/qprov/graphs.py) | Provenance visualization components |
| [`fault_tolerant_resources.py`](../src/q8s/runtime/qprov/fault_tolerant_resources.py) | Logical fault-tolerant resource estimation |
| [`surface_code_resources.py`](../src/q8s/runtime/qprov/surface_code_resources.py) | Conditional physical surface-code modeling |

The unified profiling implementation directly imports
compiler-pass analysis and provenance records from QProv.

Logical estimation directly reuses the QProv
fault-tolerant resource estimator.

Physical estimation directly reuses the QProv
surface-code scenario evaluator.

The QProv visualization modules are associated runtime
components. They are distinct from the unified scientific
figure-generation module.

The unified compiler profiling implementation also
directly reuses the existing runtime resource-profiler
and staged-transpiler helpers.

Reuse of modules within the runtime MLflow integration
namespace does not imply that offline compiler profiling
requires active MLflow experiment publication.

## 6. Public interfaces

QARW exposes two principal entry points:

- The Python package `q8s.runtime.qarw`.
- The `qarw` command-line application.

The command-line application is registered through
the project's packaging configuration.

It can also be accessed using:

```bash
python -m q8s.runtime.qarw --help
```

### Command-line interface

| Command | Responsibility |
| --- | --- |
| `qarw validate` | Validate circuit and workflow configuration |
| `qarw profile` | Run a single compiler profiling configuration |
| `qarw study` | Run and analyze a compiler configuration study |
| `qarw resources` | Estimate logical and physical resources |
| `qarw report` | Generate a verified scientific report |
| `qarw verify-report` | Verify an existing scientific report |
| `qarw mlflow` | Plan, publish or verify an MLflow research snapshot |

### Representative public Python API

The following public symbols are exported through
`q8s.runtime.qarw`.

The table is a capability-oriented selection rather
than an exhaustive API reference.

**Circuit input and configuration**

- `CircuitInput`
- `load_circuit`
- `CompilationConfig`
- `CouplingTopology`

**Compiler profiling**

- `profile_circuit`
- `ProfilingResult`
- `profile_configurations`
- `ProfileStudyResult`
- `build_compilation_matrix`
- `analyze_profiling_study`

**Logical estimation**

- `LogicalResourceConfig`
- `LogicalResourceResult`
- `estimate_logical_resources`

**Physical estimation**

- `SurfaceCodeAssumptions`
- `PhysicalResourceResult`
- `PhysicalResourceStudyResult`
- `estimate_physical_resources`
- `estimate_physical_scenarios`

**Workflow orchestration**

- `WorkflowRequest`
- `WorkflowResult`
- `load_workflow_request`
- `run_workflow_request`
- `run_resource_estimation_request`

**Scientific verification and reporting**

- `VerifiedWorkflowSnapshot`
- `verify_workflow_snapshot`
- `export_scientific_report`
- `verify_scientific_report`
- `build_scientific_figures`

**MLflow publication**

- `build_mlflow_publication_plan`
- `verify_mlflow_publication_plan`
- `publish_mlflow_plan`
- `verify_published_mlflow_plan`

The inspected package exports 53 public symbols.

See [QARW CLI documentation](QARW_CLI.md) for
command-specific configuration and usage details.

## 7. Circuit inputs and configuration

The circuit-input layer is responsible for loading
supported local circuit files and preserving input
provenance.

User-provided Qiskit circuits may also be analyzed
through compatible Python interfaces.

Compilation configuration is separated from
hardware topology representation.

Profiling requests describe the requested analysis
and its configuration.

This separation allows circuit inputs to be reused
across controlled compiler configurations without
embedding all experimental settings in the circuit
construction code.

Input compatibility requirements depend on the
selected analysis and resource estimator.

## 8. Compiler profiling and comparative studies

Single-configuration compiler profiling is provided
by `profile_circuit`.

It combines circuit resource analysis with Qiskit
transpilation, compiler-stage and pass profiling,
and structured provenance records.

`profile_configurations` provides multi-configuration
profiling within the implemented configuration limits.

The study layer supports controlled variation of
compiler settings and comparison configurations.

The comparison layer analyzes compatible results
and supports multi-seed resource statistics.

The workflow preserves the distinction between:

- Source circuit resources.
- Compiled circuit resources.
- Classical compiler execution time.
- Compiler-stage and pass behavior.
- Topology and configuration metadata.

See the
[unified compiler profiling documentation](QARW_UNIFIED_PROFILING.md).

## 9. Logical and physical resource estimation

The logical estimation layer provides resource
analysis under supported fault-tolerant gate
decomposition and lowering policies.

The unified logical estimator reuses the existing
QProv fault-tolerant resource-estimation components.

The physical layer consumes logical resource results
and selected surface-code scenario assumptions.

It produces conditional physical resource estimates
rather than measured quantum hardware results.

Multiple physical scenarios can be evaluated to
investigate the effects of model parameters and
resource objectives.

The workflow-analysis layer verifies and analyzes the
logical and physical results while preserving the
semantics of the underlying resource metrics.

See the
[unified resource estimation documentation](QARW_UNIFIED_RESOURCES.md).

## 10. Unified workflow orchestration

The workflow layer combines the supported compiler
profiling and resource estimation paths.

Its request objects represent configuration and
analysis requirements.

Its result objects preserve the outcomes of the
requested analysis components.

Standalone analysis capabilities remain available
through their respective public interfaces.

Unified workflow execution does not imply that
a compiled circuit must be supplied to the logical
estimator.

The architecture preserves the distinction between
compiler-level and fault-tolerant resource analysis.

## 11. Verification, scientific reporting and publication

QARW separates completed analysis artifacts from
subsequent report generation and MLflow publication.

```mermaid
flowchart TD
    A["Completed workflow artifacts"] --> B["Snapshot verification"]
    B --> C["Verified workflow snapshot"]
    C --> D["Scientific report and figures"]
    D --> E["Scientific report verification"]
    E --> F["Deterministic publication plan"]
    F --> G["Plan-only inspection"]
    F --> H["Explicit MLflow publication"]
    F --> I["Existing MLflow publication verification"]
```

The snapshot layer verifies completed workflow
artifacts before admitting them into subsequent
scientific reporting.

The reporting layer produces deterministic structured
reports and scientific visualizations.

The publication-planning layer builds a deterministic
plan from verified scientific reports.

The MLflow publication layer separates publication
from verification of previously published results.

This separation supports provenance, traceability
and repeatable publication without unnecessarily
re-executing the original circuit analysis.

## 12. Research workload architecture

QARW uses reversible cryptographic workloads to
investigate quantum resource requirements at
increasing levels of computational composition.

The research implementation covers:

- Modular addition, subtraction and multiplication.
- Dedicated squaring and inversion.
- Elliptic-curve point operations.
- Complete elliptic-curve addition.
- Scalar and double-scalar multiplication.
- Bounded ECDLP oracle and Fourier integration.
- Parameterized arithmetic and elliptic-curve studies.
- Conditional physical fault-tolerant estimation.

Historical and specialized benchmark scripts provide
the detailed experimental research implementation.

The unified analysis framework provides reusable
interfaces for supported circuit analysis and
structured reporting.

A specialized benchmark workflow is not necessarily
exposed as an automatic circuit generator through
the unified CLI.

The case-study examples are located under:

`examples/qarw_case_studies/`

| Tracked example file |
| --- |
| [`README.md`](../examples/qarw_case_studies/README.md) |
| [`elliptic_curve/generate_workload.py`](../examples/qarw_case_studies/elliptic_curve/generate_workload.py) |
| [`elliptic_curve/study.json`](../examples/qarw_case_studies/elliptic_curve/study.json) |
| [`generic_circuit/study.json`](../examples/qarw_case_studies/generic_circuit/study.json) |
| [`generic_circuit/workload.qasm`](../examples/qarw_case_studies/generic_circuit/workload.qasm) |
| [`quantum_arithmetic/exact_mcx_synthesis.py`](../examples/qarw_case_studies/quantum_arithmetic/exact_mcx_synthesis.py) |
| [`quantum_arithmetic/generate_workloads.py`](../examples/qarw_case_studies/quantum_arithmetic/generate_workloads.py) |
| [`quantum_arithmetic/study.json`](../examples/qarw_case_studies/quantum_arithmetic/study.json) |
| [`run.py`](../examples/qarw_case_studies/run.py) |

The example collection includes a generic circuit,
quantum arithmetic studies and an elliptic-curve
case study.

See the
[case-study guide](../examples/qarw_case_studies/README.md)
for the corresponding execution methodology.

## 13. Repository organization

The following layout highlights the principal
QARW-specific areas within the larger runtime
repository.

```text
runtime/
├── src/q8s/runtime/
│   ├── qarw/                 Unified analysis framework
│   ├── qprov/                Provenance and resource analysis
│   └── mlflow/qiskit/        Qiskit integration helpers
├── examples/
│   └── qarw_case_studies/    Reusable case-study examples
├── tests/                    Automated validation
├── benchmark_outputs/        Preserved research results
├── research_inputs/          Scientific research inputs
├── docs/                     Technical and scientific documentation
├── pyproject.toml            Package configuration
└── README.md                 Repository entry documentation
```

The repository additionally contains specialized
benchmarking, comparison, reporting and experiment
import scripts.

The layout is an architectural overview and does
not enumerate every inherited runtime component
or historical research file.

## 14. Scientific evidence and test architecture

QARW preserves the relationship between implementation,
configuration, scientific results and validation evidence.

Automated tests cover circuit correctness,
configuration handling, compiler profiling,
logical and physical resource estimation,
workflow verification, reporting and publication.

Benchmark artifacts retain the results of the
historical research studies.

The research inventory provides the SHA-256 evidence
index used for artifact-integrity verification.

The consolidated findings and scientific conclusions
interpret these artifacts within their documented scope.

Relevant documentation:

- [Research inventory](QARW_RESEARCH_INVENTORY.md)
- [Consolidated findings](QARW_CONSOLIDATED_RESEARCH_FINDINGS.md)
- [Scientific contributions](QARW_SCIENTIFIC_CONTRIBUTIONS.md)
- [Scientific conclusions](QARW_SCIENTIFIC_CONCLUSIONS.md)
- [Delivery validation record](qarw_delivery_validation.json)

## 15. Extension points

The modular separation of analysis responsibilities
provides several potential extension areas.

| Extension area | Relevant components |
| --- | --- |
| Additional circuit input handling | `inputs`, `requests` |
| Compiler targets and topology configurations | `config`, `topology`, `profiling` |
| Additional controlled comparisons | `study`, `comparisons` |
| Logical resource estimation methods | `logical_resources`, QProv estimators |
| Physical resource modeling | `physical_resources`, QProv surface-code model |
| Workflow integration | `workflow`, `workflow_analysis` |
| Scientific report extensions | `snapshots`, `reporting`, `scientific_figures` |
| Experiment tracking extensions | `mlflow_plan`, `mlflow_publication` |

These are architectural extension areas rather than
claims that arbitrary third-party components can
already be registered without implementation work.

Future integrations must preserve configuration
validation, metric semantics, correctness checks
and scientific provenance.

## 16. Architecture boundaries

QARW provides a reusable analysis workflow within
its supported circuit and configuration scope.

Its architecture does not imply:

- Universal support for every quantum circuit operation.
- Automatic optimization of arbitrary quantum algorithms.
- Direct physical execution of all modeled scenarios.
- Production-scale ECDLP feasibility.
- Direct numerical comparability between all
  published scientific resource estimates.

For the complete scientific interpretation boundaries,
see [Limitations and threats to validity](QARW_LIMITATIONS_AND_VALIDITY.md).
