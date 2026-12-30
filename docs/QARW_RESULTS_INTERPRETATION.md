# QARW Results Interpretation Guide

## 1. Purpose

This guide explains how to interpret the scientific outputs
produced by QARW.

It uses the verified generic circuit from the independent
[quick-start validation](QARW_QUICKSTART.md).

The example demonstrates that QARW is applicable to compatible
user-provided circuits and is not restricted to its specialized
cryptographic research workloads.

The reported observations are representative workflow results,
not universal performance guarantees.

## 2. Understanding the three resource levels

| Resource level | Principal question |
| --- | --- |
| Compiled | What circuit is produced under a selected compiler configuration? |
| Logical | What resources are required under the selected logical decomposition? |
| Physical | What resources does the selected fault-tolerant model project? |

These levels describe different representations and assumptions.

Compiled qubit counts, logical qubit counts and modeled physical
qubit counts must not be interpreted as interchangeable measures.

Similarly, classical compilation time is not quantum execution
time or modeled fault-tolerant runtime.

## 3. Generic circuit and experiment design

The source is the five-qubit
[generic circuit](../examples/qarw_case_studies/generic_circuit/workload.qasm).

It includes Hadamard, phase, CX and controlled-controlled-X
operations, including two consecutive identical CX gates.

The compiler study uses:

- Optimization levels 0 and 3.
- Two target gate bases.
- Transpiler seeds 42 and 101.
- Eight completed compiler configurations.
- One logical resource profile.
- Four conditional physical scenarios.

## 4. Compiler structural resource profile

| Configuration | Optimization | Basis | Seed | Qubits | Depth | Operations | Two-qubit gates |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | 0 | u, cx | 42 | 5 | 13 | 26 | 11 |
| C2 | 0 | u, cx | 101 | 5 | 13 | 26 | 11 |
| C3 | 0 | rz, sx, x, cx | 42 | 5 | 18 | 36 | 11 |
| C4 | 0 | rz, sx, x, cx | 101 | 5 | 18 | 36 | 11 |
| C5 | 3 | u, cx | 42 | 5 | 13 | 22 | 9 |
| C6 | 3 | u, cx | 101 | 5 | 13 | 22 | 9 |
| C7 | 3 | rz, sx, x, cx | 42 | 5 | 16 | 29 | 9 |
| C8 | 3 | rz, sx, x, cx | 101 | 5 | 16 | 29 | 9 |

![Compiler structural resource profile](assets/qarw_quickstart/compiler_structural_profile.png)

Each observation represents one compiler configuration.

Depth, total operation count and two-qubit gate count describe
the compiled circuit structure.

Results obtained under different gate bases are descriptive
observations and should not automatically be interpreted as
direct optimization improvements.

## 5. Controlled compiler comparisons

| Controlled contrast | Depth change | Operation change | Two-qubit gate change |
| --- | --- | --- | --- |
| C1 -> C5 | 0.00% | -15.38% | -18.18% |
| C2 -> C6 | 0.00% | -15.38% | -18.18% |
| C3 -> C7 | -11.11% | -19.44% | -18.18% |
| C4 -> C8 | -11.11% | -19.44% | -18.18% |

![Controlled compiler structural contrasts](assets/qarw_quickstart/compiler_controlled_contrasts.png)

Each controlled comparison changes the optimization level while
preserving the corresponding gate basis and seed.

Relative change is calculated as:

`100 * (alternative - baseline) / baseline`

Negative values indicate reductions, while positive values
indicate increases.

Unlike the positive-reduction convention used in some
historical QARW research reports, this figure uses signed change.

The two-qubit gate count decreases from 11 to 9, approximately
18.18 percent, in all four controlled comparisons.

Depth remains unchanged in the u/CX basis but decreases from
18 to 16 in the RZ/SX/X/CX basis.

Reducing operation count therefore does not necessarily reduce
circuit depth.

## 6. Compiler comparison boundaries

The example produces eight matched configuration pairs:

- Four controlled structural comparisons.
- Four contextual gate-basis comparisons.

The 56 comparison CSV rows represent individual metric
observations, not 56 independent compilation experiments.

Four seed groups are classified as structurally stable for
the observed configurations.

This does not establish stability for other circuits,
topologies, compiler versions or seed selections.

No compilation timing improvement is claimed.

## 7. Logical resource profile

| Logical metric | Value |
| --- | --- |
| Logical qubits | 5 |
| T-count, including T-dagger | 9 |
| Dependency-aware T-depth | 4 |
| Clifford count | 17 |
| Modeled magic-state demand | 9 |

![Logical resource profile](assets/qarw_quickstart/logical_resource_profile.png)

The logical decomposition contains 11 CX, 5 H, 1 S, 5 T
and 4 T-dagger gates.

The T-count includes T and T-dagger operations.

The dependency-aware T-depth represents four T layers
under the selected decomposition and scheduling methodology.

It is not a proof of globally minimal T-depth.

The five logical metric rows describe one resource profile,
not five logical experiments.

Logical estimation is performed on the original supported
circuit and is not repeated independently for every compiler
configuration in this study.

## 8. Conditional physical resource projections

| Scenario | Factories | Physical error rate | Code distance | Physical qubits | Modeled runtime (ms) | Status |
| --- | --- | --- | --- | --- | --- | --- |
| S1 | 1 | 0.001 | 11 | 5302 | 1.375 | OK |
| S2 | 4 | 0.001 | 11 | 13978 | 0.649 | OK |
| S3 | 4 | 0.0001 | 5 | 2842 | 0.295 | OK |
| S4 | 0 | 0.001 | N/A | N/A | N/A | INFEASIBLE |

![Conditional physical resource scenarios](assets/qarw_quickstart/physical_resource_scenarios.png)

The physical model conditions resource estimates on assumptions
including physical error rate, error budget, code distance,
surface-code cycle time and magic-state factory configuration.

The displayed runtime is a modeled serial runtime.

These values are not measurements from an operating quantum
computer and do not establish hardware execution feasibility
outside the selected model assumptions.

## 9. Controlled physical model comparisons

| Contrast | Changed assumption | Physical qubit change | Modeled runtime change |
| --- | --- | --- | --- |
| S1 -> S2 | Factory count | 163.64% | -52.80% |
| S2 -> S3 | Physical error rate | -79.67% | -54.55% |

![Controlled physical model contrasts](assets/qarw_quickstart/physical_controlled_contrasts.png)

Increasing the factory count from one to four increases the
modeled physical qubit requirement while reducing the modeled
serial runtime.

Reducing the assumed physical error rate from 0.001 to 0.0001
allows the model to select a smaller code distance in this
example, reducing both projected qubit requirements and runtime.

These results demonstrate conditional space-time trade-offs,
rather than universal hardware performance improvements.

## 10. Physical comparison eligibility

![Physical comparison classifications](assets/qarw_quickstart/physical_comparison_coverage.png)

The four scenarios produce six pairwise assessments:

| Classification | Assessments |
| --- | ---: |
| Controlled model contrast | 2 |
| Contextual multiple-assumption comparison | 1 |
| Unavailable due to an infeasible scenario | 3 |

Only controlled contrasts support the numerical comparisons
shown in the corresponding figure.

The 54 physical comparison CSV rows represent individual
metric records across the pairwise assessments.

A contextual comparison changes multiple assumptions and
does not isolate the effect of one parameter.

## 11. Understanding infeasible scenarios

Scenario S4 specifies zero magic-state factories while
the logical circuit requires T operations.

The selected model therefore classifies it as infeasible
with reason code `no_magic_factory`.

Unavailable physical estimates must remain unavailable.
They must not be replaced with zero qubits or zero runtime.

Model infeasibility does not establish that the quantum
circuit is mathematically invalid.

## 12. Scientific artifacts and reproducibility

The generated scientific report includes:

| Artifact | Purpose |
| --- | --- |
| compiler_runs.csv | Individual compiler configurations and metrics |
| compiler_comparisons.csv | Controlled and contextual compiler comparisons |
| logical_resources.csv | Logical resource metrics |
| logical_gate_counts.csv | Logical gate decomposition |
| physical_scenarios.csv | Conditional scenario results |
| physical_comparisons.csv | Physical comparison eligibility and metrics |
| scientific_report.md | Human-readable scientific report |
| summary.json | Consolidated analysis summary |
| report_manifest.json | Report integrity information |
| snapshot_verification.json | Workflow snapshot verification |
| figure_metadata.json | Figure coverage and interpretation scope |

The complete representative report contains 19 files,
including six scientific PNG figures.

The figures embedded in this guide are byte-identical copies
of the original independently generated report figures.

All 24 indexed quick-start artifacts were checked against
the [validation record](qarw_quickstart_validation.json).

Tested Git checkpoint: `31f0948ebcdb3071af4538f4fc92c39023bb6920`.

Workflow snapshot SHA-256:

`8ebbd8158889a1dc9c8c7a94544b1ee0e7c69223243a251436eef3b258d400bc`

The report was verified without repeating compiler execution
or performing quantum hardware execution.

The offline MLflow publication plan describes 14 planned runs.
Planning alone does not publish experiments or access an MLflow
tracking server.

## 13. Interpreting QARW research improvements

This generic example demonstrates the analysis methodology,
rather than the full cryptographic research results.

The specialized research demonstrates additional trade-offs
in modular arithmetic, elliptic-curve arithmetic, ECDLP
construction and conditional fault-tolerant resource estimation.

The [consolidated research findings](QARW_CONSOLIDATED_RESEARCH_FINDINGS.md)
provide representative numerical evidence for those workloads.

A reduction at one resource level must not automatically be
interpreted as a reduction at every other resource level.

The suitability of an architecture depends on the workload,
resource metric, compiler configuration and model assumptions.

## 14. Further documentation

- [Software architecture](QARW_ARCHITECTURE.md)
- [Capabilities and supported workflows](QARW_CAPABILITIES.md)
- [Quick-start guide](QARW_QUICKSTART.md)
- [CLI reference](QARW_CLI.md)
- [Research case studies](QARW_CASE_STUDIES.md)
- [Research inventory](QARW_RESEARCH_INVENTORY.md)
- [Consolidated scientific conclusions](QARW_SCIENTIFIC_CONCLUSIONS.md)
- [Limitations and threats to validity](QARW_LIMITATIONS_AND_VALIDITY.md)
