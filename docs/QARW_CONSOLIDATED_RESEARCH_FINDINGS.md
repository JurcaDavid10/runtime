# QARW Consolidated Research Findings

## Purpose and methodology

This report consolidates representative numerical findings from the verified QARW research evidence.

Research baseline: `e8662b89b5884550d4aa9292575c9da040c9cb95`.

Source artifacts were checked against the SHA-256 digests in the [research inventory](QARW_RESEARCH_INVENTORY.md).

Percentage reductions are calculated as 100 × (baseline − alternative) / baseline.
Negative reductions indicate increased resources.

Selected findings: **20**.

Verified source artifacts: **19**.

## QARW-F01 — Modular addition

**Resource level:** `compiled`

Toy field F17; optimization level 3; five seeds.

| Metric | Baseline | Alternative | Reduction (%) |
| --- | --- | --- | --- |
| Circuit qubits | 10 | 13 | -30 |
| Compiled depth | 3,307 | 1,664 | 49.682492 |
| CX count | 1,794 | 1,050 | 41.471572 |
| Two-qubit depth | 1,725 | 911 | 47.188406 |

**Interpretation:** The optimized architecture reduces compiled resources while using additional circuit qubits.

**Evidence:** [arithmetic_summary.csv](../benchmark_outputs/cryptographic_arithmetic/arithmetic_summary.csv)

## QARW-F02 — Modular subtraction

**Resource level:** `compiled`

Toy field F17; optimization level 3; five seeds.

| Metric | Baseline | Alternative | Reduction (%) |
| --- | --- | --- | --- |
| Circuit qubits | 10 | 13 | -30 |
| Compiled depth | 3,035 | 1,645 | 45.799012 |
| CX count | 1,764 | 1,050 | 40.47619 |
| Two-qubit depth | 1,567 | 894 | 42.948309 |

**Interpretation:** The optimized architecture reduces compiled resources while using additional circuit qubits.

**Evidence:** [arithmetic_summary.csv](../benchmark_outputs/cryptographic_arithmetic/arithmetic_summary.csv)

## QARW-F03 — Modular multiplication

**Resource level:** `compiled`

Toy field F17; optimization level 3; five seeds.

| Metric | Baseline | Alternative | Reduction (%) |
| --- | --- | --- | --- |
| Circuit qubits | 20 | 23 | -15 |
| Compiled depth | 34,479 | 25,065 | 27.303576 |
| CX count | 18,445 | 14,194 | 23.046896 |
| Two-qubit depth | 17,983 | 13,300 | 26.041261 |

**Interpretation:** Arithmetic-level architecture improvements depend on the workload.

**Evidence:** [multiplication_summary.csv](../benchmark_outputs/cryptographic_multiplication/multiplication_summary.csv)

## QARW-F04 — Dedicated modular squaring

**Resource level:** `compiled`

F17; multiplier-based versus dedicated lookup squaring; matched RCCX variant and level 3.

| Metric | Baseline | Alternative | Reduction (%) |
| --- | --- | --- | --- |
| Circuit qubits | 23 | 18 | 21.73913 |
| Compiled depth | 26,110 | 4,174 | 84.013788 |
| CX count | 14,712 | 2,394 | 83.727569 |
| Two-qubit depth | 13,830 | 2,213 | 83.998554 |

**Interpretation:** The dedicated toy-field implementation reduces depth, CX count and circuit qubits. The result does not establish large-field scalability.

**Evidence:** [squaring_summary.csv](../benchmark_outputs/cryptographic_squaring/squaring_summary.csv)

## QARW-F05 — Dedicated modular inversion

**Resource level:** `compiled`

F17; arithmetic exponentiation versus dedicated reversible lookup; baseline variants at level 3.

| Metric | Baseline | Alternative | Reduction (%) |
| --- | --- | --- | --- |
| Circuit qubits | 35 | 15 | 57.142857 |
| Compiled depth | 142,656 | 6,295 | 95.587287 |
| CX count | 77,064 | 3,365 | 95.633499 |
| Two-qubit depth | 74,117 | 3,277 | 95.578612 |

**Interpretation:** The dedicated lookup has substantially smaller resources for this small field. No asymptotic advantage is claimed.

**Evidence:** [inversion_summary.csv](../benchmark_outputs/cryptographic_inversion/inversion_summary.csv)

## QARW-F06 — Multiplication under a matched logical decomposition

**Resource level:** `logical`

F17; exact recursive gate definitions; matched RCCX-chain lowering policy.

| Metric | Baseline | Alternative | Reduction (%) |
| --- | --- | --- | --- |
| Logical qubits | 23 | 25 | -8.695652 |
| T-count | 17,006 | 17,006 | 0 |
| T-depth | 10,622 | 10,606 | 0.150631 |

**Interpretation:** Compiled gate improvements do not necessarily translate into T-count reductions.

**Evidence:** [multiplication_logical_resources.csv](../benchmark_outputs/cryptographic_multiplication/multiplication_logical_resources.csv)

## QARW-F07 — Hardware-aware architecture comparison

**Resource level:** `compiled`

Matched topology; five runs per architecture.

| Topology | Baseline CX | Optimized CX | Reduction (%) |
| --- | --- | --- | --- |
| grid_4x4 | 3,314.4 | 2,305 | 30.454984 |
| heavy_hex_19 | 4,576.6 | 2,532.4 | 44.666346 |
| linear_16 | 5,100.2 | 3,088.2 | 39.449433 |
| unrestricted | 1,824 | 1,050 | 42.434211 |

**Interpretation:** Connectivity changes compilation overhead. The optimized architecture retains an absolute CX-count advantage across the tested topologies.

**Evidence:** [hardware_aware_summary.csv](../benchmark_outputs/hardware_aware/hardware_aware_summary.csv)

## QARW-F08 — Compiler bottleneck changes

**Resource level:** `compiler_profiling`

Baseline circuit; 30 profiling runs across two connectivity configurations and three gate bases.

| Topology | Basis | Runs | Mean depth | Slowest pass | Dominant stage |
| --- | --- | --- | --- | --- | --- |
| linear_16 | CX | 5 | 6,028 | SabreLayout: 5 | layout: 5 |
| linear_16 | CZ | 5 | 7,876.8 | SabreLayout: 5 | layout: 5 |
| linear_16 | ECR | 5 | 8,280.2 | SabreLayout: 5 | layout: 5 |
| unrestricted | CX | 5 | 3,375 | MinimumPoint: 5 | optimization: 5 |
| unrestricted | CZ | 5 | 3,375 | MinimumPoint: 5 | optimization: 5 |
| unrestricted | ECR | 5 | 3,519 | MinimumPoint: 5 | optimization: 5 |

**Interpretation:** Optimization dominates the unrestricted cases, whereas layout dominates the linear-topology cases. Circuit metrics alone do not reveal these bottlenecks.

**Evidence:** [compiler_comparison.csv](../benchmark_outputs/compiler_bottlenecks/multiseed_baseline/compiler_comparison.csv)

## QARW-F09 — Complete elliptic-curve point addition

**Resource level:** `compiled`

Toy curve over F17; level 3; five seeds.

| Metric | Baseline | Alternative | Reduction (%) |
| --- | --- | --- | --- |
| Circuit qubits | 74 | 77 | -4.054054 |
| Compiled depth | 1,192,484 | 790,362 | 33.721375 |
| CX count | 652,982 | 477,056 | 26.941937 |
| Two-qubit depth | 618,492 | 419,713 | 32.1393 |

**Interpretation:** Arithmetic optimization benefits propagate to complete point addition under the tested compiler settings.

**Evidence:** [complete_addition_summary.csv](../benchmark_outputs/ecc_complete_addition/full/complete_addition_summary.csv)

## QARW-F10 — Complete point addition with matched lowering

**Resource level:** `logical`

Matched RCCX-chain lowering of complete point addition.

| Metric | Baseline | Alternative | Reduction (%) |
| --- | --- | --- | --- |
| Logical qubits | 77 | 80 | -3.896104 |
| T-count | 607,628 | 607,628 | 0 |
| T-depth | 376,267 | 363,622 | 3.360645 |

**Interpretation:** The T-count is identical despite different compiled depth, logical width and T-depth.

**Evidence:** [complete_addition_logical_resources.csv](../benchmark_outputs/ecc_complete_addition/full/complete_addition_logical_resources.csv)

## QARW-F11 — Scalar multiplication coverage

**Resource level:** `benchmark_coverage`

Fixed toy curve; documented classical memory guards and benchmark execution policies.

| Stage | Planned | Measured | Coverage (%) |
| --- | --- | --- | --- |
| construction | 10 | 10 | 100 |
| compiler | 20 | 16 | 80 |
| logical | 20 | 20 | 100 |

**Interpretation:** Compilation becomes increasingly constrained. Missing compiler configurations are not treated as measured results.

**Evidence:** [summary_metrics.json](../benchmark_outputs/ecc_scalar_multiplication/comparison_reports/summary_metrics.json)

## QARW-F12 — Double-scalar multiplication coverage

**Resource level:** `benchmark_coverage`

Fixed toy curve; documented classical memory guards and benchmark execution policies.

| Stage | Planned | Measured | Coverage (%) |
| --- | --- | --- | --- |
| construction | 10 | 10 | 100 |
| compiler | 20 | 6 | 30 |
| logical | 20 | 20 | 100 |

**Interpretation:** Compilation becomes increasingly constrained. Missing compiler configurations are not treated as measured results.

**Evidence:** [summary_metrics.json](../benchmark_outputs/ecc_double_scalar_multiplication/comparison_reports/summary_metrics.json)

## QARW-F13 — Full-width toy ECDLP logical comparison

**Resource level:** `logical`

F17 toy curve; full-width registers; combined architecture and lowering-policy comparison.

| Metric | Baseline | Alternative | Reduction (%) |
| --- | --- | --- | --- |
| logical_qubits | 87 | 90 | -3.448276 |
| t_count | 18,510,714 | 12,268,794 | 33.720579 |
| t_depth_lower_bound | 9,428,150 | 7,284,130 | 22.740622 |
| t_depth_upper_bound | 9,457,862 | 7,313,842 | 22.669183 |
| clifford_count | 23,376,231 | 17,134,311 | 26.701995 |

**Interpretation:** Combined architecture and decomposition choices reduce estimated T-count and T-depth bounds, with an increase in logical qubits.

**Evidence:** [summary_metrics.json](../benchmark_outputs/ecc_ecdlp/comparison_reports/summary_metrics.json)

## QARW-F14 — Parameterized complete-addition composition

**Resource level:** `source_resource_accounting`

Separate compact-construction verification and composition comparison results.

| Metric | Value |
| --- | --- |
| Compact workers completed | 20 |
| Composition comparisons | 20 |
| Verified identical records | 17 |
| Qubit savings range | 7, 19 |
| Source operation reduction range (%) | 49.42258, 49.996193 |

**Interpretation:** Compact construction supports bounded resource accounting. Source-level counts are not compiled or physical resource measurements.

**Evidence:** [construction_summary.json](../benchmark_outputs/ecc_parameterized_complete_addition/construction_comparison/construction_summary.json)

## QARW-F15 — Fourier register-width recovery trade-off

**Resource level:** `ideal_reference_and_source_resources`

Selected toy case toy_p251_a2_b34; ideal reference probabilities and modeled source costs.

| Metric | Full width | Extended width |
| --- | --- | --- |
| Qubits | 222 | 224 |
| Verified probability | 0.638883 | 0.811891 |
| Source operations per run | 11,152,265 | 12,546,295 |
| Modeled shots at 99% confidence | 5 | 3 |
| Modeled source operations at 99% confidence | 55,761,325 | 37,638,885 |

**Interpretation:** Increasing per-run resource cost can reduce modeled aggregate cost under a fixed recovery objective. This is a selected scenario, not a universal result.

**Evidence:** [summary_metrics.json](../benchmark_outputs/ecc_parameterized_ecdlp_fourier/comparison_reports/summary_metrics.json)

## QARW-F16 — Parameterized arithmetic resource coverage

**Resource level:** `logical`

Parameterized toy-field arithmetic dataset.

| Metric | Value |
| --- | --- |
| Source configurations | 90 |
| Logical configurations | 180 |
| Matched RCCX-chain architecture comparisons | 45 |
| Matched comparisons with equal T-count | 45 |

**Interpretation:** Equal T-counts under matched lowering demonstrate that architecture and decomposition must be analyzed jointly.

**Evidence:** [summary_metrics.json](../benchmark_outputs/ecc_parameterized_arithmetic/comparison_reports/summary_metrics.json)

## QARW-F17 — Parameterized ECDLP logical coverage

**Resource level:** `logical`

Parameterized toy prime-field ECDLP studies.

| Metric | Value |
| --- | --- |
| Logical configurations | 4,128 |
| Field moduli | 5, 7, 11, 17, 31, 61, 127, 251, 257 |
| Matched comparisons | 8,256 |

**Interpretation:** The dataset enables controlled comparisons across toy field sizes, architectures and synthesis policies. It does not establish production-size resource scaling.

**Evidence:** [summary_metrics.json](../benchmark_outputs/ecc_parameterized_ecdlp_logical/comparison_reports/summary_metrics.json)

## QARW-F18 — Surface-code cycle-time sensitivity

**Resource level:** `conditional_physical_projection`

Matched baseline cycle-time scenarios on the F17 toy curve; epsilon per rotation 0.001.

| Metric | Fast cycle | Slow cycle |
| --- | --- | --- |
| Cycle time (microseconds) | 0.1 | 10 |
| Code distance | 25 | 25 |
| Physical qubits | 277,278 | 277,278 |
| Modeled serial runtime (seconds) | 231.978535 | 23,197.8535 |

**Interpretation:** Hardware timing assumptions change conditional runtime projections, without necessarily changing physical-qubit requirements.

**Evidence:** [summary_metrics.json](../benchmark_outputs/ecc_ecdlp/physical_resources/comparison_reports/summary_metrics.json)

## QARW-F19 — Physical-recovery scenario classification

**Resource level:** `conditional_physical_projection`

Model-dependent integrated physical-recovery scenarios.

| Status | Configurations | Share (%) |
| --- | --- | --- |
| CERTIFIED | 24,004 | 68.787254 |
| NO_LOGICAL_CERTIFICATE | 1,910 | 5.473407 |
| PHYSICALLY_INFEASIBLE | 8,982 | 25.73934 |

**Interpretation:** Certification and feasibility statuses describe the modeled assumptions, not demonstrated quantum hardware feasibility.

**Evidence:** [summary_metrics.json](../benchmark_outputs/ecc_parameterized_ecdlp_physical/comparison_reports/summary_metrics.json)

## QARW-F20 — Objective-dependent magic-state factory choices

**Resource level:** `conditional_physical_projection`

Factory choices among the tested modeled configurations.

| Objective | Selected factory counts | Configurations |
| --- | --- | --- |
| physical_qubit_seconds_99_percent_upper_bound | 8 | 240 |
| physical_qubit_seconds_99_percent_upper_bound | 16 | 192 |
| physical_runtime_s_99_percent_upper_bound | 16 | 6 |
| physical_runtime_s_99_percent_upper_bound | 32 | 426 |
| total_physical_qubits | 1 | 252 |
| total_physical_qubits | 2 | 120 |
| total_physical_qubits | 4 | 60 |

**Interpretation:** Factory selection depends on the objective. Minimum qubits, runtime and physical qubit-seconds need not select the same configuration.

**Evidence:** [factory_choice_summary.json](../benchmark_outputs/ecc_parameterized_ecdlp_physical/comparison_reports/factory_choice_summary.json)

## Overall findings

- Circuit architecture and compiler optimization both influence compiled resources.
- Logical decomposition choices can change or eliminate apparent architecture-level advantages.
- Connectivity affects circuit resources and the dominant compiler bottleneck.
- Hierarchical resource accounting supports analysis of workloads constrained by classical memory.
- Recovery objectives influence the appropriate register width and modeled total resource cost.
- Physical resource estimates depend on hardware assumptions and the optimization objective.

QARW provides a reusable framework for identifying and documenting these trade-offs. It does not guarantee resource reductions for arbitrary circuits.

## Limitations

- Results are representative selections, not an exhaustive republication of all historical benchmark results.
- Source counts, compiled circuit metrics, logical estimates and physical projections have different semantics.
- A positive resource reduction means fewer resources. A negative reduction means an increase.
- Specialized lookup results over small fields do not establish large-field asymptotic advantages.
- Compiler coverage limitations and memory-guard aborts must not be treated as successful measurements.
- Conditional sampling and recovery models do not demonstrate execution on real quantum hardware.
- Physical projections depend on error-correction, hardware timing, factory and error-budget assumptions.

Detailed source selections and full numerical records are available in the [machine-readable findings](qarw_consolidated_research_findings.json).

No benchmark execution or MLflow publication was performed to produce this consolidation.
