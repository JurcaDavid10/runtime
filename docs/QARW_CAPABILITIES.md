# QARW Capabilities and Supported Analysis Workflows

## 1. Overview

QARW is a reusable quantum circuit and compiler resource
analysis workflow developed on top of the Qubernetes runtime.

It helps researchers investigate how circuit construction,
compiler configurations, logical decomposition policies and
physical modeling assumptions influence quantum resource
requirements.

The project provides three complementary capability groups:

- General-purpose analysis of compatible quantum circuits.
- Specialized reversible cryptographic research workloads.
- Scientific reporting, verification and experiment tracking.

QARW is a resource analysis and research workflow rather
than a universal quantum circuit optimizer or a physical
quantum execution platform.

The inspected software reports version `0.3.0` through the
inherited runtime package version.

See [Project architecture](QARW_ARCHITECTURE.md).

## 2. Selecting an analysis workflow

| Research objective | QARW capability | Principal interface |
| --- | --- | --- |
| Check whether a circuit and request can be loaded | Input validation | `qarw validate` |
| Investigate one compilation configuration | Compiler profiling | `qarw profile` |
| Compare compiler settings | Controlled configuration studies | `qarw study` |
| Investigate connectivity overhead | Hardware-aware profiling | `qarw profile` or `qarw study` |
| Identify compiler bottlenecks | Stage and pass profiling | Compiler profiling API |
| Estimate logical resources | Clifford+T resource estimation | `qarw resources` or Python API |
| Estimate conditional physical resources | Surface-code scenario modeling | `qarw resources` or Python API |
| Analyze compiler and logical resources together | Unified workflow | `qarw profile` or `qarw study` with resources |
| Generate scientific evidence | Verified reports and visualizations | `qarw report` |
| Inspect an existing scientific report | Artifact verification | `qarw verify-report` |
| Track research experiments | Deterministic MLflow publication | `qarw mlflow` |
| Investigate specialized cryptographic workloads | Research implementations | Benchmark scripts and case studies |

The selected workflow determines the relevant input,
configuration, resource metrics and compatibility requirements.

## 3. Supported quantum circuit inputs

The unified command-line interface supports:

- OpenQASM 2 files with the `.qasm` extension.
- Trusted local Qiskit QPY files with the `.qpy` extension.

A QPY input must contain exactly one QuantumCircuit.

Compatible Qiskit QuantumCircuit objects can also be
supplied directly through the Python API.

For loaded circuit files, QARW preserves:

- Source filename.
- Circuit format.
- Raw byte count.
- SHA-256 digest.

The following restrictions apply:

- OpenQASM 3 is outside the current supported scope.
- External OpenQASM include directories are not enabled.
- QPY input should originate from a trusted source.
- Successful circuit loading does not establish
  compatibility with every resource estimator.

The presence of other SDK integrations in the inherited
runtime does not establish equivalent support in the
unified QARW analysis interface.

See [QARW CLI documentation](QARW_CLI.md).

## 4. Input validation and configuration

QARW accepts versioned JSON workflow requests.

The validation interface checks the supplied circuit
and the requested workflow configuration.

The supported request structure depends on the selected
analysis type.

Validation provides an opportunity to identify invalid
inputs before launching an analysis.

Input validation is not a formal proof of algorithmic
correctness and does not guarantee that a large circuit
can be analyzed within the available classical resources.

Principal command:

```bash
qarw validate --help
```

## 5. Single-circuit compiler profiling

Compiler profiling investigates the transformation
of a supplied circuit under a selected configuration.

The configuration can specify factors including:

- Optimization level.
- Target gate basis.
- Transpiler seed.
- Hardware connectivity constraints.

The resulting analysis provides source and compiled
resource metrics, compiler-stage and pass profiling,
and associated configuration provenance.

Representative metrics include:

- Circuit qubit count.
- Circuit depth.
- Operation counts.
- Two-qubit operation counts and depth.
- Classical compilation timing.

Compiler execution time is distinct from quantum
execution time.

Principal command:

```bash
qarw profile --help
```

Public Python API:

- `CompilationConfig`
- `ProfilingResult`
- `profile_circuit`

See [Unified compiler profiling](QARW_UNIFIED_PROFILING.md).

## 6. Controlled multi-configuration studies

QARW can investigate a circuit across multiple
compilation configurations.

The study interface supports controlled variation of:

- Optimization levels.
- Gate bases.
- Transpiler seeds.
- Supported topology configurations.

Matched comparisons help isolate the influence of a
selected experimental factor.

Multi-seed analysis provides information about the
variation of measured resources across the tested seeds.

Configuration limits bound the number of requested
study configurations.

They do not guarantee that individual compiler jobs
will fit within the available memory or runtime budget.

Principal command:

```bash
qarw study --help
```

Public Python API:

- `build_compilation_matrix`
- `profile_configurations`
- `analyze_profiling_study`

## 7. Hardware-aware compilation

QARW supports explicit connectivity constraints
through its compilation and topology configuration.

Hardware-aware profiling can investigate the effect
of constrained connectivity on compilation resources.

The existing research includes unrestricted,
linear, grid and heavy-hex connectivity comparisons.

These are compilation targets or modeled connectivity
constraints rather than evidence of physical executions.

A smaller compiled gate count does not independently
establish better hardware fidelity or execution success.

## 8. Compiler bottleneck analysis

QARW extends aggregate resource profiling with
compiler-stage and compiler-pass analysis.

This allows researchers to investigate which parts
of the compilation process contribute to the
observed classical compilation overhead.

The analysis can help distinguish layout-related,
routing-related and optimization-related behavior
where these stages occur in the selected pipeline.

Historical results demonstrate that dominant compiler
bottlenecks can change when topology and gate-basis
constraints change.

Compiler bottlenecks remain dependent on the circuit,
compiler configuration, implementation and execution
environment.

## 9. Logical fault-tolerant resource estimation

The unified logical estimator analyzes the original
supplied circuit independently of compiler settings.

It does not need to transpile or execute the circuit.

The supported logical resource metrics include:

- Allocated logical qubits.
- T-count.
- Dependency-aware T-depth.
- Clifford count.
- Logical magic-state demand.
- Expanded primitive gate counts.

Supported primitive gates and declared composite
gate definitions are recursively validated.

The default recursive decomposition limit is 32,
with accepted integer values from 1 through 128.

The estimator rejects unsupported rotations,
unresolved parameters, classical dependencies and
unsupported operations.

Arbitrary rotation synthesis is outside the current
unified estimator scope.

Specialized historical research implementations may
use additional synthesis methodologies that are not
automatically exposed through the unified estimator.

Composite gate definitions are evaluated as their
declared implementations. Resource estimation does
not independently establish functional equivalence.

The reported T-depth is dependency-aware rather than
a globally optimized schedule.

Public Python API:

- `LogicalResourceConfig`
- `LogicalResourceResult`
- `estimate_logical_resources`

## 10. Conditional physical resource estimation

Physical resource estimation consumes compatible
logical resource results and surface-code assumptions.

The unified physical estimator uses the model:

`surface_code_serial_scenario_v1`

The model estimates conditional resources including:

- Physical qubits.
- Surface-code distance.
- Data and factory patch accounting.
- Active factory count.
- Magic-state production batches.
- Modeled cycles and runtime.
- Idealized T-layer time.
- Failure-budget accounting.

Representative configurable assumptions include:

| Assumption | Default |
| --- | ---: |
| Physical error rate | 0.001 |
| Failure budget | 0.01 |
| Surface-code cycle time | 1 microsecond |
| Available factories | 4 |
| Factory patches | 11 |
| Factory steps | 11 |
| Residual magic-state error | 1e-7 |
| Extra data patches per logical qubit | 1 |
| Threshold | 0.01 |
| Prefactor | 0.1 |
| Maximum code distance | 99 |

These values are model assumptions, not measured
properties of a specific quantum computer.

The physical model does not establish an optimized
hardware-level execution schedule.

Public Python API:

- `SurfaceCodeAssumptions`
- `estimate_physical_resources`
- `estimate_physical_scenarios`

## 11. Physical scenario studies and infeasibility

QARW can evaluate multiple physical scenarios for
one compatible logical resource result.

Researchers can investigate the influence of
different hardware-model assumptions and factory
configurations on estimated physical requirements.

The default physical scenario limit is 64.

Equivalent duplicate assumptions are rejected after
normalization, and scenario order is preserved.

Valid but infeasible scenarios are retained with
explicit diagnostic information.

Current infeasibility reason codes include:

- `no_magic_factory`
- `magic_budget_exhausted`
- `distance_limit_exceeded`

Infeasible scenarios do not receive fabricated
physical-qubit counts or runtime estimates.

Invalid logical inputs and invalid assumptions
raise errors rather than becoming infeasible scenarios.

Principal command:

```bash
qarw resources --help
```

See
[Unified resource estimation](QARW_UNIFIED_RESOURCES.md).

## 12. Combined analysis workflows

QARW can combine compiler profiling and resource
estimation within a single versioned workflow request.

The compiler and logical analysis paths remain
scientifically distinct.

When resource estimation is included in a compiler
configuration study, the logical estimation operates
on the original circuit and is performed once rather
than once per compiler configuration.

Invalid logical estimation inputs fail before the
combined workflow begins compilation.

This avoids interpreting the logical estimates
as results of independent gate-basis transpilation runs.

Public Python API:

- `WorkflowRequest`
- `WorkflowResult`
- `parse_workflow_request`
- `run_workflow_request`

## 13. Generic circuit case study

The tracked generic circuit example demonstrates
that the unified QARW workflow is not restricted
to cryptographic algorithms.

Example files:

- [Generic circuit](../examples/qarw_case_studies/generic_circuit/workload.qasm)
- [Study configuration](../examples/qarw_case_studies/generic_circuit/study.json)

The study investigates:

- Optimization levels 0 and 3.
- Two gate-basis configurations.
- Transpiler seeds 42 and 101.
- One logical resource profile.
- Four conditional physical scenarios.

The compiler matrix contains eight configurations.

The physical scenarios investigate different physical
error rates and factory availability, including a
configuration with zero available factories.

The example demonstrates the relationship between
compiler studies, logical resources, physical modeling
and verified scientific reporting.

## 14. Specialized cryptographic research capabilities

The research implementation extends beyond the
generic circuit example.

| Research area | Implemented investigation |
| --- | --- |
| Reversible modular arithmetic | Addition, subtraction and multiplication |
| Specialized arithmetic | Dedicated squaring and inversion |
| Hardware-aware arithmetic | Connectivity and compiler configuration comparisons |
| Elliptic-curve arithmetic | Point addition, doubling and complete addition |
| Composed ECC workloads | Scalar and double-scalar multiplication |
| Bounded ECDLP | Reversible oracle, Fourier integration and recovery analysis |
| Parameterized construction | Resource studies across additional small prime fields |
| Logical estimation | Decomposition and non-Clifford resource comparisons |
| Physical estimation | Conditional hardware and factory sensitivity studies |
| Literature benchmarking | Contextual comparison with published resource estimates |

The specialized workloads are available through the
research implementation, individual benchmark scripts
and representative case-study workflows.

They are not all individual subcommands of the
unified CLI.

The research inventory covers 25 benchmark families.

The existing results demonstrate architecture-specific
improvements and resource trade-offs within their
documented experimental scope.

See:

- [Research inventory](QARW_RESEARCH_INVENTORY.md)
- [Consolidated findings](QARW_CONSOLIDATED_RESEARCH_FINDINGS.md)
- [Scientific conclusions](QARW_SCIENTIFIC_CONCLUSIONS.md)

## 15. Reusable research case studies

The provided case-study runner demonstrates four
workloads across three research categories.

| Case selection | Workload |
| --- | --- |
| `generic` | User-supplied OpenQASM 2 example |
| `arithmetic` | Exact CCX-chain and clean RCCX modulo-17 adders |
| `ecc` | Controlled reversible toy elliptic-curve point negation |
| `all` | All four workloads |

The case-study runner operates offline.

It produces and verifies scientific reports and
generates MLflow publication plans.

It does not automatically publish experiments
to a live MLflow tracking server.

See:

- [Case-study execution guide](../examples/qarw_case_studies/README.md)
- [Research case studies](QARW_CASE_STUDIES.md)

## 16. Scientific reporting and verification

Completed compatible workflow results can be converted
into verified scientific reports.

The reporting interface operates on existing workflow
result JSON rather than executing the original
compiler study again.

Optional scientific PNG visualizations can be included.

Original source-file bytes can be independently
verified when the corresponding source file is supplied.

Principal commands:

```bash
qarw report --help

qarw verify-report --help
```

The report destination must be a new directory.

The CLI does not overwrite existing output files.

Report verification establishes the integrity and
internal consistency covered by the implemented
verification methodology.

It is not a new independent quantum hardware experiment.

## 17. MLflow experiment tracking

QARW separates scientific analysis from experiment
publication.

The MLflow interface supports three explicit modes.

| Mode | Purpose |
| --- | --- |
| `--plan-only` | Build and verify a publication plan without connecting to MLflow |
| `--publish` | Publish missing verified experiment observations |
| `--verify-only` | Verify existing publication without modifying it |

Publication operates on a verified scientific report.

The user can specify a destination experiment,
an explicit tracking URI and a required publication
plan SHA-256 identity.

A previously reviewed publication plan can therefore
be checked before publication.

Publication and verification do not require the
original compiler experiments to be repeated.

Principal command:

```bash
qarw mlflow --help
```

## 18. Current capability boundaries

The current QARW delivery does not establish:

- Support for every quantum circuit format.
- Logical estimation of arbitrary unsupported rotations.
- Compatibility with every possible quantum operation.
- Automatic optimization of arbitrary algorithms.
- Guaranteed analysis of arbitrarily large circuits
  within limited classical memory.
- Production-scale ECDLP feasibility.
- Actual quantum hardware execution performance.
- Universal superiority of one architecture or
  physical resource configuration.
- Direct numerical comparability with every
  published scientific resource estimate.

These limitations define the scope of the current
implementation and its scientific interpretation.

See
[Limitations and threats to validity](QARW_LIMITATIONS_AND_VALIDITY.md).

## 19. Recommended documentation path

Users interested in the internal implementation
should begin with the project architecture.

Users interested in analyzing their own circuits
should consult the CLI and unified resource
estimation documentation.

Researchers interested in the demonstrated scientific
workloads should consult the case studies, research
inventory and consolidated findings.

The existing documentation provides complementary
technical, practical and scientific perspectives
on the same QARW project.
