# QARW Scientific Positioning and Contributions

## 1. Project purpose

QARW is a reusable quantum circuit and compiler resource
analysis workflow developed on top of the Qubernetes runtime.

It provides an integrated environment for investigating
quantum circuit construction, compilation, logical
fault-tolerant resources and conditional physical resource
scenarios.

Its research implementation uses reversible modular
arithmetic and toy elliptic-curve cryptographic workloads
to investigate architecture selection, compiler behavior,
decomposition policies, resource trade-offs and scalability.

The framework is not restricted to the predefined
cryptographic examples: supported user-provided Qiskit
circuits can also be analyzed through the public Python API
and command-line interface, subject to input and estimator
compatibility requirements.

## 2. Research motivation

Quantum circuit improvements are frequently dependent on
the resource metric, compilation target, decomposition
strategy and execution model being considered.

An architecture with lower compiled circuit depth may
require additional qubits or exhibit an unchanged logical
T-count under a matched fault-tolerant decomposition.

Similarly, the compiler bottleneck may change when
connectivity constraints are introduced, while the
preferred physical resource configuration may depend on
whether the objective is minimizing physical qubits,
runtime or space-time resource usage.

QARW addresses the practical need to investigate these
relationships through an integrated, reproducible workflow
that preserves the semantics of each resource level.

## 3. Upstream foundations and external dependencies

QARW is developed as a research extension of:

- [Qubernetes runtime](https://github.com/qubernetes-dev/runtime)

The research implementation is maintained in:

- [QARW development repository](https://github.com/JurcaDavid10/runtime)
- Development branch: `feature/crypto-resource-profiler`

The existing runtime architecture provides the integration
foundation. QARW's unified interfaces also reuse established
QProv provenance and historical profiling components.

Qiskit provides quantum circuit representations,
transpilation and supporting quantum computing functionality.

MLflow provides experiment tracking infrastructure.

Matplotlib supports scientific visualization.

QARW does not claim ownership of these external frameworks,
their native algorithms or their existing functionality.

The QARW contribution is the research implementation,
controlled benchmarking methodology, integrated resource
analysis workflow, provenance-preserving reporting and
validated experimental evidence developed within this project.

## 4. Principal contributions

### C1. Unified multi-level resource analysis

QARW integrates distinct representations of quantum resources:

- Source circuit resource accounting.
- Compiled circuit resource measurement.
- Logical Clifford+T resource estimation.
- Conditional physical surface-code resource estimation.

The workflow preserves resource-level distinctions instead
of treating these metrics as interchangeable measurements.

Supporting evidence: findings QARW-F06, QARW-F10 and QARW-F13.

Documentation:

- [Unified compiler profiling](QARW_UNIFIED_PROFILING.md)
- [Unified resource estimation](QARW_UNIFIED_RESOURCES.md)

### C2. Reversible quantum arithmetic research

The project implements, validates and compares reversible
modular arithmetic architectures, including addition,
subtraction, multiplication, squaring and inversion.

The research demonstrates workload-dependent improvements
and resource trade-offs between baseline and alternative
implementations.

Specialized toy-field lookup constructions provide useful
experimental comparisons but do not establish equivalent
advantages for production-size fields.

Supporting evidence: QARW-F01 through QARW-F06 and QARW-F16.

### C3. Hardware-aware compilation and compiler bottlenecks

The compiler profiling workflow exposes gate counts,
circuit depth, connectivity effects, compilation stages,
per-pass timing and controlled multi-seed comparisons.

The experimental results demonstrate that both resource
requirements and dominant compiler bottlenecks change
with compilation conditions.

Supporting evidence: QARW-F07 and QARW-F08.

Documentation:

- [Hardware-aware results](HARDWARE_AWARE_RESULTS.md)
- [Compiler bottleneck results](COMPILER_BOTTLENECK_RESULTS.md)

### C4. Elliptic-curve and bounded ECDLP research

The project extends arithmetic research into elliptic-curve
point operations, scalar multiplication, double-scalar
multiplication and bounded quantum ECDLP workloads.

The parameterized studies investigate different toy fields,
circuit compositions, decomposition policies and
Fourier-stage resource and recovery trade-offs.

These studies are intended for methodological investigation
rather than production-scale cryptographic attack prediction.

Supporting evidence: QARW-F09 through QARW-F17.

Documentation:

- [Parameterized ECDLP research](PARAMETERIZED_ECDLP_RESEARCH_RESULTS.md)

### C5. Scalability-aware resource analysis

Memory guards, explicit configuration statuses and
hierarchical composition-based accounting support research
on workloads that may exceed available classical compilation
or simulation resources.

Missing, aborted and unmeasured configurations remain
distinguishable from completed measurements.

Hierarchical resource counts and compositional bounds
are explicitly distinguished from directly compiled
circuit measurements.

Supporting evidence: QARW-F11, QARW-F12 and QARW-F14.

### C6. Conditional physical resources and trade-offs

QARW provides conditional surface-code scenarios with
configurable hardware and error-correction assumptions.

The research investigates physical resource requirements,
recovery constraints, hardware sensitivity and magic-state
factory trade-offs.

These projections are not measurements of actual
quantum hardware performance.

Supporting evidence: QARW-F18 through QARW-F20.

Documentation:

- [Fault-tolerant resources](FAULT_TOLERANT_RESULTS.md)
- [ECDLP physical resources](ECDLP_PHYSICAL_RESOURCE_RESULTS.md)

### C7. Reproducible and reusable research workflow

The project provides:

- An installable Python package.
- A public Python API.
- A command-line interface.
- Validated workflow configurations.
- Structured research artifacts and comparison reports.
- Scientific visualizations.
- Content-addressed manifests.
- Explicit and idempotent MLflow publication.
- Read-only publication verification.
- Reproducible end-to-end case studies.

The software delivery audit includes independent
distribution verification and preservation of historical
research artifacts.

The research inventory contains
915
historical research files across
25
benchmark families.

The consolidated research findings document contains
20 representative findings.

Documentation:

- [Command-line interface](QARW_CLI.md)
- [Scientific reporting and MLflow](QARW_REPORTING_MLFLOW.md)
- [Research case studies](QARW_CASE_STUDIES.md)
- [Final software delivery](QARW_FINAL_DELIVERY.md)
- [Research inventory](QARW_RESEARCH_INVENTORY.md)
- [Consolidated findings](QARW_CONSOLIDATED_RESEARCH_FINDINGS.md)

## 5. Positioning relative to ECDLP literature

The existing literature benchmarking dataset contains:

| Metric | Value |
|---|---:|
| Registered sources | 9 |
| Sources represented by observations | 8 |
| Normalized observations | 195 |
| Logical observations | 132 |
| Physical observations | 63 |
| Logical comparability assessments | 1795 |
| Contextual-only logical assessments | 1795 |
| Directly comparable logical pairs | 0 |

A registered source without extracted observations is
`chevignard_2026`; it is not counted as an observed source.

The QARW-specific logical comparison evaluates
4128 estimated configurations,
including
432
full-width configurations, over toy prime fields
of 3 to 9 bits.

The physical literature positioning includes
432
selected full-width reference configurations
using the `surface_code_serial_scenario_v1` model.

These reference configurations represent a selected subset
of the larger research scenario datasets.

Published literature and QARW-generated evidence remain
distinct in origin, scope and interpretation.

All seven logical literature sources in the QARW-specific
comparison are classified as contextual-only.

Known field-domain overlap is absent in that comparison.
Differences in field sizes, gate decomposition, resource
semantics, execution contracts and physical assumptions
prevent unsupported numerical comparisons.

No cross-source numerical ranking or production-scale
prediction is established.

The contribution of the literature benchmarking is therefore
structured methodological comparison, contextualization
and identification of comparability constraints, rather
than a claim of numerical superiority.

Supporting evidence:

- [Literature benchmarking](ECDLP_LITERATURE_BENCHMARKING.md)
- [Consolidated literature summary](../benchmark_outputs/ecc_ecdlp_literature/consolidated/summary_metrics.json)
- [Logical comparability summary](../benchmark_outputs/ecc_ecdlp_literature/logical_comparability/comparability_summary.json)
- [QARW logical comparison](../benchmark_outputs/ecc_ecdlp_literature/qarw_comparison/comparison_summary.json)
- [QARW physical summary](../benchmark_outputs/ecc_ecdlp_literature/physical_comparison/qarw_physical_summary.json)
- [Scientific literature report summary](../benchmark_outputs/ecc_ecdlp_literature/scientific_reports/scientific_report_summary.json)

## 6. Contribution boundaries

QARW should be positioned as a research and engineering
framework for reproducible, multi-level quantum resource
analysis.

The demonstrated contribution does not imply:

- Automatic optimization of arbitrary quantum circuits.
- Universal numerical superiority over existing algorithms.
- Novelty of every individual algorithm or estimation technique.
- Production-scale ECDLP attack predictions.
- Experimentally measured physical quantum hardware performance.
- Unrestricted support for every quantum instruction or SDK.
- Direct equivalence between source, compiled, logical
  and physical resource metrics.

The scientific contribution arises from the validated
research implementations, controlled comparisons,
integration architecture, reproducible methodology and
documented findings established within the current
QARW research scope.

## 7. Positioning conclusion

QARW provides a reusable environment for investigating
how quantum circuit architecture, compilation constraints,
decomposition policies and hardware assumptions affect
resource requirements.

Its value is the integration of these analysis dimensions
with scientifically traceable evidence, rather than a
guarantee that one architecture or configuration will
universally outperform another.

This document describes the current QARW project
checkpoint and does not establish a final boundary
for future dissertation research.
