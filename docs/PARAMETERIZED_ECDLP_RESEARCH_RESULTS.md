# Parameterized Quantum ECDLP Resource Estimation

## 1. Research objective and scope

This study investigates the resource requirements of quantum
elliptic curve discrete logarithm recovery through a reproducible,
parameterized circuit construction and resource estimation workflow.

The objective is to examine how arithmetic architectures,
reversible workspace management, logical gate decomposition,
rotation synthesis precision and hypothetical fault-tolerant
hardware assumptions affect resource requirements and conservative
discrete logarithm recovery costs.

The study concerns bounded toy prime-field elliptic curves.
It does not establish an operational attack against production
elliptic curve cryptography or a production-scale resource estimate.

## 2. Mathematical problem

For an elliptic curve over a prime field, let G denote a generator
of a selected subgroup and Q a public point satisfying:

    Q = dG

The elliptic curve discrete logarithm problem is to determine d.

The parameterized quantum workflow uses two scalar registers
and a reversible arithmetic oracle associated with:

    kG + ellQ

The preparation stage initializes binary-domain superpositions
over the scalar registers. These domains must be distinguished
from exact uniform preparation over a general subgroup order.

The oracle is followed by inverse quantum Fourier transformations
and classical candidate recovery.

Synthetic public points with known reference discrete logarithms
are used for correctness evaluation.

## 3. Resource estimation workflow

The end-to-end workflow consists of:

1. Parameterized reversible modular arithmetic.
2. Elliptic curve point operations.
3. Reversible scalar multiplication.
4. Reversible double-scalar multiplication.
5. Pre-Fourier ECDLP preparation and oracle composition.
6. Inverse Fourier transformations and reference candidate recovery.
7. Logical Clifford+T resource estimation and rotation synthesis.
8. Conditional surface-code physical resource projection.
9. Integrated recovery probability and execution cost estimation.
10. Comparative scientific analysis and verified MLflow integration.

## 4. Resource provenance and evidence levels

Resource values in this study must be interpreted according
to how they were obtained.

| Evidence level | Interpretation |
|---|---|
| Direct source accounting | Circuit operations or resources obtained from explicitly constructed circuit components |
| Verified hierarchical composition | Resources derived from integrity-verified component measurements and composition rules |
| Ideal reference recovery | Classical reference probabilities and sampling for the modeled noise-free Fourier process |
| Logical resource estimation | Calibrated Clifford+T counts and compositional depth bounds for fixed decompositions |
| Physical resource projection | Conditional estimates under an explicit hypothetical surface-code hardware model |

Compositionally derived resource values must not be described
as full-circuit compiler measurements.

Ideal reference sampling must not be described as quantum
hardware execution.

Physical resource projections must not be described as measured
hardware requirements or demonstrated fault-tolerant execution.

## 5. Parameterized pre-Fourier ECDLP construction

The pre-Fourier study contains 688 configurations.

Preparation resources are directly measured, while arithmetic
oracle resources are derived from integrity-verified reversible
component resources.

Expanded source depths are conservative upper bounds.

This stage does not include Fourier processing, recovery
probability estimation, Clifford+T synthesis, hardware routing
or physical fault-tolerant overhead.

Source:

- [Pre-Fourier experiment manifest](../benchmark_outputs/ecc_parameterized_ecdlp/source/experiment_manifest.json)
- [Pre-Fourier comparative report](../benchmark_outputs/ecc_parameterized_ecdlp/comparison_reports/parameterized_ecdlp_resource_report.md)

## 6. Fourier processing and reference recovery

The Fourier study extends the pre-Fourier construction with
inverse Fourier transformations and classical reference recovery.

It uses ideal noise-free Fourier probabilities, a nearest-frequency
recovery heuristic and multinomial reference sampling.

| Dataset | Records |
|---|---:|
| Fourier recovery resources | 95 |
| Circuit resource records | 688 |
| Sampling runs | 360 |
| Sampling summaries | 72 |
| Extended-width trade-offs | 72 |
| Composite policy resource records | 6 |

Five seeds are used per sampling configuration.

These records distinguish different scientific quantities and
must not be added together as independent circuit experiments.

Classical recovery workload is accounted for separately.
Reference sampling does not establish actual hardware performance.

Source:

- [Fourier recovery manifest](../benchmark_outputs/ecc_parameterized_ecdlp_fourier/source/experiment_manifest.json)
- [Fourier recovery report](../benchmark_outputs/ecc_parameterized_ecdlp_fourier/comparison_reports/parameterized_ecdlp_fourier_recovery_report.md)

## 7. Logical Clifford+T resource estimation

The logical estimation stage uses a calibrated fixed-decomposition
resource model.

It accounts for logical qubits, Clifford operations, T gates and
compositional T-depth bounds.

The gate calibration study contains 54 configurations.

The end-to-end logical ECDLP study contains:

- 4,128 logical resource configurations.
- 30 QFT-width resource records.
- 432 full-width configurations included in the scaling analysis.

Clean lowering ancillas are reused compositionally under the
specified workspace assumptions.

The calibrated decompositions do not incorporate general
full-circuit compiler optimization or inter-gate cancellation.

Rotation synthesis candidates are selected according to T-count
within the calibrated candidate library. This does not establish
global optimality over arbitrary Clifford+T sequences.

Rotation errors are represented by conservative compositional
operator bounds.

T-depth bounds are not equivalent to exact optimized circuit
schedules.

Source:

- [Logical gate calibration](../benchmark_outputs/ecc_parameterized_ecdlp_logical/gate_calibration/experiment_manifest.json)
- [End-to-end logical resources](../benchmark_outputs/ecc_parameterized_ecdlp_logical/end_to_end_resources/experiment_manifest.json)
- [Logical resource analysis](../benchmark_outputs/ecc_parameterized_ecdlp_logical/comparison_reports/parameterized_ecdlp_logical_report.md)

## 8. Conditional physical fault-tolerant resource estimation

The physical study uses the model:

    surface_code_serial_scenario_v1

Its resource projections include modeled code distance,
physical data and factory resources, total physical qubits
and serial execution runtime.

The model does not establish the realizability of a particular
magic-state factory implementation.

Residual magic-state error is an exogenous assumption.
Gate and factory cycles are modeled serially.

Detailed routing, measurement, injection and orchestration
overheads are incomplete.

The failure budget applies to one modeled execution.

The hardware sensitivity study is restricted to full-width
scalar-register configurations.

| Physical study | Scenario records |
|---|---:|
| Reference scenarios | 20,640 |
| Hardware sensitivity | 11,664 |
| Factory trade-offs | 2,592 |
| Total | 34,896 |

Reference scenarios repeated across different studies are
intentionally retained. Scenario records should therefore
not be interpreted as independent unique physical executions.

## 9. Integrated recovery probability and execution costs

The integrated physical recovery analysis combines
synthesis-adjusted recovery intervals with a modeled
physical failure union bound.

No independence assumption is required between synthesis
and physical errors for this additive bound.

However, cumulative recovery costs assume independent,
identical sequential repetitions.

For a positive single-execution recovery probability lower
bound L, the independent-repeat probability guarantee is:

    P(recovery within n executions) >= 1 - (1 - L)^n

The study uses a 99% recovery confidence target under
these assumptions.

A zero lower bound does not establish that recovery is
impossible. It indicates that a finite conservative recovery
budget cannot be certified from that bound alone.

The analysis distinguishes three recovery statuses:

| Recovery status | Scenario records |
|---|---:|
| CERTIFIED | 24,004 |
| NO_LOGICAL_CERTIFICATE | 1,910 |
| PHYSICALLY_INFEASIBLE | 8,982 |
| Total | 34,896 |

Certification is conditional on the specified resource model,
recovery bounds and repetition assumptions.

Physical infeasibility refers to the tested model and
scenario, not a proof of impossibility on every conceivable
hardware architecture.

The physical analysis contains 34,294 analytical records
across 15 exported analytical datasets.

Source:

- [Reference physical scenarios](../benchmark_outputs/ecc_parameterized_ecdlp_physical/reference_scenarios/experiment_manifest.json)
- [Hardware sensitivity manifest](../benchmark_outputs/ecc_parameterized_ecdlp_physical/sensitivity/experiment_manifest.json)
- [Integrated recovery manifest](../benchmark_outputs/ecc_parameterized_ecdlp_physical/integrated_recovery/experiment_manifest.json)
- [Physical resource analysis](../benchmark_outputs/ecc_parameterized_ecdlp_physical/comparison_reports/parameterized_ecdlp_physical_report.md)

## 10. Quantitative experimental results

### 10.1 Pre-Fourier resource optimization

The pre-Fourier experiment contains 688 configurations
and 760 resource comparisons across nine prime fields.

The observed resource ranges are:

| Metric | Value |
|---|---:|
| Minimum circuit qubits | 61 |
| Maximum circuit qubits | 272 |
| Maximum expanded source operations | 231,702,151 |
| Maximum expanded source depth upper bound | 213,625,651 |
| Maximum composition operation reduction | 49.994033% |
| Maximum composition qubits saved | 19 |

Controlled-copy composition substantially reduces the
arithmetic workload relative to candidate-copy composition.

For representative full-width exact-MCX configurations:

| Modulus | Candidate-copy operations | Controlled-copy operations |
|---:|---:|---:|
| 5 | 209,477 | 106,253 |
| 17 | 2,255,279 | 1,131,239 |
| 61 | 6,366,663 | 3,188,487 |
| 127 | 9,269,567 | 4,641,391 |
| 257 | 42,236,199 | 21,128,463 |

These are expanded source-operation counts, not uniformly
weighted logical gate costs or physical execution times.

All 344 matched dense and identity-skipping resource pairs
agree for the primary reference workloads.

This follows from the selected nonzero reference points
belonging to odd prime-order subgroups, in which
power-of-two multiples do not become the identity.

The absence of savings is workload-specific and does not
establish that identity skipping is generally ineffective.

Supporting visualizations:

- [Composition resource savings](../benchmark_outputs/ecc_parameterized_ecdlp/comparison_reports/composition_savings.png)
- [Full-width source operation scaling](../benchmark_outputs/ecc_parameterized_ecdlp/comparison_reports/full_width_source_operation_scaling.png)

### 10.2 Fourier recovery probability

The Fourier study evaluates ideal subgroup-domain
references and binary-register implementations.

| Modulus | Ideal recovery (%) | Full width (%) | Extended width (%) |
|---:|---:|---:|---:|
| 5 | 85.7143 | 53.6027 | 67.8982 |
| 7 | 80.0000 | 60.8482 | 68.5550 |
| 11 | 94.1176 | 75.7117 | 84.3385 |
| 17 | 94.7368 | 75.6957 | 83.9494 |
| 31 | 95.6522 | 72.7169 | 80.4472 |
| 61 | 98.3051 | 63.4390 | 79.9430 |
| 127 | 99.0826 | 68.9902 | 81.1163 |
| 251 | 99.5816 | 63.8883 | 81.1891 |
| 257 | 99.6283 | 81.1784 | 89.8487 |

Increasing both scalar-register widths improves the
ideal verified recovery probability for every evaluated
primary reference curve.

The improvement ranges from approximately 7.71 to
17.30 percentage points.

However, increasing register width also introduces
additional arithmetic stages and source operations.

For the selected exact-MCX, controlled-copy,
identity-skipping construction, the following matched
changes illustrate the trade-off:

| Modulus | Per-execution operations | Expected cumulative operations | 99% recovery operation budget |
|---:|---:|---:|---:|
| 5 | +33.3368% | +5.2635% | +11.1140% |
| 17 | +20.0001% | +8.2020% | -9.9999% |
| 61 | +16.6670% | -7.4186% | -29.9998% |
| 127 | +14.2860% | -2.7986% | -14.2855% |
| 251 | +12.5000% | -11.4730% | -32.5000% |
| 257 | +11.1112% | +0.3891% | +11.1112% |

Negative values indicate reduced cumulative source
operations relative to the original full-width workload.

Consequently, a more expensive individual execution can
reduce cumulative recovery cost, but this improvement is
not universal.

### 10.3 Seeded recovery validation

The reference sampling experiment contains 360 runs
across four shot budgets.

| Shots per run | Recovered runs | Total runs | Mean absolute probability error (pp) |
|---:|---:|---:|---:|
| 1 | 65 | 90 | 12.1434 |
| 10 | 90 | 90 | 4.2050 |
| 100 | 90 | 90 | 1.4294 |
| 1000 | 90 | 90 | 0.6069 |

The declining probability estimation error is consistent
with convergence toward the reference distribution.

These experiments use seeded multinomial reference
sampling, not execution on quantum hardware.

The supplementary order-eight subgroup experiment also
demonstrates that generalized congruence recovery can
increase verified recovery probability from 50% to 87.5%.

The corresponding expected classical candidate
verifications increase from 0.5 to 1.5 per sample.

Thus, classical post-processing introduces a separate
resource trade-off.

Supporting visualizations:

- [Recovery probability scaling](../benchmark_outputs/ecc_parameterized_ecdlp_fourier/comparison_reports/recovery_probability_scaling.png)
- [Sampling convergence](../benchmark_outputs/ecc_parameterized_ecdlp_fourier/comparison_reports/sampling_convergence.png)
- [Extended-width resource trade-offs](../benchmark_outputs/ecc_parameterized_ecdlp_fourier/comparison_reports/extended_width_resource_tradeoffs.png)

### 10.4 End-to-end logical resource estimates

The logical study contains 4,128 configurations,
8,256 matched comparisons and 432 full-width
resource configurations.

| Logical metric | Minimum | Maximum |
|---|---:|---:|
| Logical qubits | 67 | 279 |
| T-count | 282,818 | 1,483,980,246 |
| Clifford count | 366,797 | 1,715,157,357 |
| T-depth lower bound | 4,041 | 5,455,810 |
| T-depth upper bound | 174,616 | 846,761,114 |

These are calibrated, unsimplified logical resource
estimates rather than optimized hardware transpilation
results.

The extrema are marginal resource ranges and need not
belong to the same configuration.

### 10.5 Matched logical optimization effects

Positive percentages represent resource reductions.
Negative percentages represent resource increases.

| Alternative | Qubits | T-count | Clifford count | T-depth upper bound |
|---|---:|---:|---:|---:|
| clean_rccx | -2.59% | +11.34% | +10.59% | -22.66% |
| controlled_copy | +7.67% | +49.87% | +49.89% | +49.91% |
| skip_identity | +0.00% | +0.00% | +0.00% | +0.00% |
| rccx_chain | +0.00% | +11.56% | +10.77% | +8.88% |

The percentages summarize median matched resource
changes across the evaluated configurations.

Controlled-copy composition provides the strongest
reported median T-count reduction among these
individual optimization comparisons.

The clean-RCCX architecture illustrates a trade-off:
its median T-count decreases while its median qubit
requirement and T-depth upper bound increase.

Architecture effects also depend on the selected MCX
lowering policy.

| Composition | Lowering policy | Median T-count reduction from clean RCCX |
|---|---|---:|
| candidate_copy | ccx_chain | 36.96% |
| candidate_copy | rccx_chain | 0.00% |
| controlled_copy | ccx_chain | 36.83% |
| controlled_copy | rccx_chain | 0.00% |

This interaction demonstrates why source-level
architecture rankings cannot automatically be
interpreted as logical or physical resource rankings.

### 10.6 Representative logical scaling

The following data use a common evaluated policy:

- exact_mcx architecture.
- controlled_copy composition.
- skip_identity stage policy.
- rccx_chain lowering.
- Factorized inversion.
- Per-rotation synthesis tolerance of 0.0001.

| Modulus | Field bits | Logical qubits | T-count | Fourier T-share (%) | Recovery lower bound |
|---:|---:|---:|---:|---:|---:|
| 5 | 3 | 71 | 926,826 | 8.4560 | 0.535905 |
| 7 | 3 | 74 | 1,051,686 | 7.4520 | 0.608360 |
| 11 | 4 | 99 | 5,252,750 | 9.1107 | 0.756393 |
| 17 | 5 | 122 | 14,112,930 | 3.3909 | 0.756234 |
| 31 | 5 | 132 | 15,138,670 | 3.1612 | 0.726445 |
| 61 | 6 | 167 | 46,379,118 | 1.7226 | 0.633254 |
| 127 | 7 | 192 | 74,694,758 | 1.6050 | 0.688313 |
| 251 | 8 | 233 | 186,708,662 | 0.8992 | 0.636798 |
| 257 | 9 | 251 | 419,322,066 | 0.5342 | 0.809124 |

Arithmetic dominates the T-count for these representative
configurations, particularly at the larger tested fields.

The Fourier contribution is workload-dependent and
does not decrease monotonically across every field.

Same-width comparisons further demonstrate that field
bit width alone does not determine resource costs.

| Moduli | Matched pairs | Median qubit ratio | Median T-count ratio |
|---|---:|---:|---:|
| 5 to 7 | 432 | 1.039217 | 1.146187 |
| 17 to 31 | 480 | 1.078433 | 1.075135 |

Different curve and subgroup parameters contribute
to these observed differences.

No asymptotic complexity law is inferred from this
finite collection of toy reference curves.

### 10.7 Synthesis precision and cumulative recovery cost

Rotation synthesis tolerance affects both the logical
gate count and the certified recovery probability.

| Epsilon | Configurations | Positive certified bounds | No finite shot bound |
|---:|---:|---:|---:|
| 0.01 | 1,376 | 1,136 | 240 |
| 0.001 | 1,376 | 1,216 | 160 |
| 0.0001 | 1,376 | 1,216 | 160 |

The representative full-width precision comparison
reported for the largest tested field demonstrates
the difference between single-execution optimization
and cumulative recovery optimization.

| Epsilon | Single-run T-count | Recovery lower bound | 99% shot bound | Certified T-budget |
|---:|---:|---:|---:|---:|
| 0.01 | 417,155,994 | 0.086164 | 52 | 21,692,111,688 |
| 0.001 | 417,529,602 | 0.702082 | 4 | 1,670,118,408 |
| 0.0001 | 419,322,066 | 0.809124 | 3 | 1,257,966,198 |

The most precise tested synthesis configuration has
a slightly larger single-execution T-count, but a
substantially smaller certified cumulative T-budget.

Across 1,376 matched precision groups:

| Best tested precision for certified T-budget | Groups |
|---|---:|
| 0.0001 | 786 |
| 0.001 | 254 |
| 0.01 | 48 |
| All three tested precisions tied | 128 |
| No finite certified recovery bound | 160 |

Therefore, the highest tested synthesis precision is
not universally optimal.

Supporting visualizations:

- [Matched logical optimization reductions](../benchmark_outputs/ecc_parameterized_ecdlp_logical/comparison_reports/matched_optimization_reductions.png)
- [Logical resource scaling](../benchmark_outputs/ecc_parameterized_ecdlp_logical/comparison_reports/full_width_logical_scaling.png)
- [Fourier T-count contribution](../benchmark_outputs/ecc_parameterized_ecdlp_logical/comparison_reports/fourier_t_share.png)
- [Precision and recovery trade-off](../benchmark_outputs/ecc_parameterized_ecdlp_logical/comparison_reports/precision_recovery_tradeoff.png)

## 11. Physical resource sensitivity

### 11.1 Recovery certification coverage

The integrated physical recovery experiment contains
34,896 scenario records.

| Recovery status | Records | Percentage |
|---|---:|---:|
| CERTIFIED | 24,004 | 68.79% |
| PHYSICALLY_INFEASIBLE | 8,982 | 25.74% |
| NO_LOGICAL_CERTIFICATE | 1,910 | 5.47% |

For 6,312 scenario records, physical error accounting
increases the conservative recovery shot bound.

The records represent evaluated scenarios, not
independent experimental subjects. Intentional overlap
between reference and sensitivity studies is retained.

### 11.2 Physical error-rate sensitivity

All percentage changes in this section are medians
of individual matched relative changes.

Pairs without a defined relative change are excluded
from the corresponding metric calculation.

| Physical error-rate change | Physical qubits | Single runtime | Recovery runtime | Recovery qubit-seconds |
|---|---:|---:|---:|---:|
| 0.0001 to 0.001 | +332.34% | +107.69% | +107.69% | +797.95% |
| 0.001 to 0.003 | +284.39% | +96.00% | +96.00% | +653.40% |

Increasing the assumed physical error rate substantially
increases modeled fault-tolerant overhead.

These increases are conditional on the selected
surface-code model and evaluated hardware assumptions.

Changing cycle duration from 0.1 to 1 microsecond,
or from 1 to 10 microseconds, increases the modeled
runtime by 900%, with no change in physical qubits.

This is a deterministic consequence of the model's
duration dependence, not a measured hardware result.

### 11.3 Residual magic-state error

Reducing the assumed residual magic-state error can
change physical recovery certification.

Changing the residual error from 1e-10 to 1e-11
produces 1,134 transitions from physical infeasibility
to certified recovery.

A further reduction from 1e-11 to 1e-12 produces
54 additional infeasible-to-certified transitions in
the matched sensitivity study.

The median relative resource changes are zero among
pairs for which the corresponding changes are defined.

This does not imply that residual magic-state fidelity
is unimportant. Its principal observed effect in these
comparisons is a change in certification feasibility.

Residual magic-state error is an exogenous assumption,
not a demonstrated performance level of a concrete
distillation factory.

### 11.4 Factory resource trade-offs

| Factory-count change | Physical qubits | Recovery runtime | Recovery qubit-seconds |
|---|---:|---:|---:|
| 1 to 2 | +2.78% | -41.51% | -39.89% |
| 2 to 4 | +7.67% | -35.43% | -30.71% |
| 4 to 8 | +14.12% | -27.43% | -17.58% |
| 8 to 16 | +25.61% | -18.89% | +1.76% |
| 16 to 32 | +41.74% | -11.64% | +25.02% |

Increasing factory count reduces modeled runtime,
but introduces additional reserved physical qubits.

The marginal runtime improvements diminish in these
matched comparisons as factory count increases.

For the 432 full-width logical configurations in
the factory study, the best tested choices depend
on the selected optimization objective.

| Objective | Best tested factory count | Configurations |
|---|---:|---:|
| Minimum certified recovery qubit-seconds | 8 | 240 |
| Minimum certified recovery qubit-seconds | 16 | 192 |
| Minimum certified recovery runtime | 16 | 6 |
| Minimum certified recovery runtime | 32 | 426 |
| Minimum physical qubits | 1 | 252 |
| Minimum physical qubits | 2 | 120 |
| Minimum physical qubits | 4 | 60 |

Recovery objectives in this table use the modeled
99% confidence upper bounds.

No single factory count minimizes all objectives
across the evaluated workloads.

### 11.5 Physical synthesis precision effects

| Epsilon transition | Single runtime | Recovery runtime | Recovery T-budget | Recovery qubit-seconds |
|---|---:|---:|---:|---:|
| 0.01 to 0.001 | +0.14% | -32.94% | -32.90% | -32.94% |
| 0.001 to 0.0001 | +0.68% | -7.24% | -6.76% | -7.24% |

The matched median results demonstrate that improved
synthesis precision can reduce cumulative physical
recovery cost despite increasing the runtime of an
individual execution.

The first precision transition also produces 80
transitions from no logical certificate to certified
physical recovery in the evaluated comparison set.

### 11.6 Full-width physical qubit estimates

The reference scaling analysis contains 48 full-width
configurations per field under common hardware
assumptions and residual magic-state error of 1e-12.

| Modulus | Field bits | Minimum modeled physical qubits | Maximum modeled physical qubits |
|---:|---:|---:|---:|
| 5 | 3 | 200,830 | 221,970 |
| 7 | 3 | 207,172 | 228,312 |
| 11 | 4 | 307,254 | 337,230 |
| 17 | 5 | 364,708 | 466,240 |
| 31 | 5 | 389,688 | 495,380 |
| 61 | 6 | 556,574 | 606,112 |
| 127 | 7 | 629,424 | 776,622 |
| 251 | 8 | 864,034 | 941,360 |
| 257 | 9 | 924,550 | 1,129,548 |

These values are conditional projections for the
implemented toy-curve workloads.

They are not minimum theoretical requirements for
ECDLP, nor hardware measurements, nor estimates for
production cryptographic curves.

Supporting visualizations:

- [Physical error-rate sensitivity](../benchmark_outputs/ecc_parameterized_ecdlp_physical/comparison_reports/physical_error_sensitivity.png)
- [Factory resource trade-offs](../benchmark_outputs/ecc_parameterized_ecdlp_physical/comparison_reports/factory_resource_tradeoffs.png)
- [Physical precision trade-offs](../benchmark_outputs/ecc_parameterized_ecdlp_physical/comparison_reports/physical_precision_tradeoffs.png)
- [Physical qubit scaling](../benchmark_outputs/ecc_parameterized_ecdlp_physical/comparison_reports/physical_qubit_scaling.png)
- [Physical recovery runtime scaling](../benchmark_outputs/ecc_parameterized_ecdlp_physical/comparison_reports/physical_recovery_runtime_scaling.png)
- [Recovery certification coverage](../benchmark_outputs/ecc_parameterized_ecdlp_physical/comparison_reports/recovery_certification_coverage.png)

## 12. Multi-objective optimization

### 12.1 Logical Pareto analysis

| Objective scope | Eligible | Nondominated | Unique frontier vectors | Excluded |
|---|---:|---:|---:|---:|
| Single execution | 4,128 | 516 | 222 | 0 |
| Certified 99% recovery | 3,568 | 190 | 79 | 560 |

The nondominated logical configurations use the
exact_mcx architecture, controlled_copy composition
and rccx_chain lowering policy within the reported
objective scopes.

Equivalent objective vectors preserve the matching
job identities.

Missing finite recovery certificates exclude records
from certified recovery optimization.

They do not establish that successful recovery
is impossible.

### 12.2 Physical Pareto analysis

The physical Pareto analysis jointly minimizes:

- Total modeled physical qubits.
- Certified 99% recovery runtime upper bound.
- Certified 99% recovery T-count upper bound.

| Scope | Groups | Certified records | Nondominated records | Unique vectors | Empty groups |
|---|---:|---:|---:|---:|---:|
| Hardware sensitivity | 243 | 10,422 | 450 | 225 | 18 |
| Joint circuit and factory | 9 | 2,592 | 102 | 51 | 0 |
| Matched factories | 432 | 2,592 | 2,380 | 2,380 | 0 |
| Reference hardware | 430 | 10,990 | 610 | 249 | 184 |

The 102 joint circuit-and-factory nondominated records
use exact_mcx, controlled_copy, factorized inversion
and rccx_chain lowering.

All three evaluated synthesis tolerances and all six
evaluated factory counts occur on these joint fronts.

This establishes that the optimal tested physical
configuration depends on the selected resource
objectives and workload.

Pareto optimality is restricted to the evaluated
candidate sets. It establishes neither global
optimality nor theoretical lower resource bounds.

Supporting visualizations:

- [Logical Pareto coverage](../benchmark_outputs/ecc_parameterized_ecdlp_logical/comparison_reports/pareto_coverage.png)
- [Joint physical Pareto front](../benchmark_outputs/ecc_parameterized_ecdlp_physical/comparison_reports/joint_physical_pareto.png)
- [Objective-specific factory selection](../benchmark_outputs/ecc_parameterized_ecdlp_physical/comparison_reports/optimal_factory_selection.png)

## 13. Scientific contributions

The parameterized ECDLP workflow contributes:

1. A configurable reversible elliptic curve arithmetic
   and ECDLP resource profiling pipeline.

2. A separation between direct resource measurement,
   verified component composition, mathematical
   probability references and conditional projections.

3. Matched comparisons of arithmetic architectures,
   composition strategies and logical lowering policies.

4. Integration of Fourier recovery probability with
   circuit resource accounting.

5. Calibrated Clifford-T estimates with explicit
   compositional T-depth bounds.

6. Integration of synthesis error with conservative
   recovery probability and repetition-cost bounds.

7. Conditional surface-code resource estimation across
   hardware and factory parameter scenarios.

8. Analysis of objective-specific optimization and
   nondominated resource configurations.

9. Integrity-verified experimental artifacts and
   idempotent MLflow publication.

These contributions describe the implemented software
and experimental methodology. They do not constitute
a claim that the underlying quantum algorithms or
fault-tolerance techniques are newly invented.

## 14. Methodological limitations

### 14.1 Mathematical and cryptographic scope

The experimental workloads use small prime-field
elliptic curves and synthetic reference public keys.

The largest evaluated prime field is F257, with
nine field bits.

The selected reference curves do not constitute a
statistically representative sample of all elliptic
curves or cryptographic parameter choices.

No experimental resource estimate is established
for production 256-bit elliptic curves.

### 14.2 Circuit construction and resource accounting

Large resource configurations use hierarchical
composition linked to verified component resources.

Functional correctness tests and direct circuit
validation cover selected finite configurations.

They do not establish exhaustive equivalence of
every possible parameterized circuit.

Source-operation counts are not directly equivalent
to synthesized Clifford-T counts, transpiled
hardware gate counts or execution durations.

The logical study uses fixed unsimplified
decompositions and a factorized inversion schedule.

T-depth bounds are compositional estimates,
not optimized complete-circuit schedules.

### 14.3 Recovery probability and synthesis

Exact subgroup-domain Fourier references are
mathematical baselines.

Binary-register preparation does not generally
produce the same subgroup-domain distribution.

Recovery uses the evaluated classical
post-processing policies.

The seeded sampling results are derived from
reference distributions, not hardware execution.

Rotation synthesis is restricted to the calibrated
candidate library.

The synthesis-adjusted recovery bounds assume ideal
state preparation and arithmetic oracle behavior.

A zero certified lower bound does not establish
zero actual recovery probability.

### 14.4 Physical estimation

The surface-code model uses conditional hardware
parameters and a serial execution assumption.

Detailed lattice-surgery scheduling, routing,
state injection, measurement, decoding and
classical orchestration are not fully modeled.

Residual magic-state error is supplied externally.
A concrete factory design achieving each assumed
error rate and throughput has not been validated.

Physical qubit-seconds assume constant reservation
of the modeled physical resources.

The modeled recovery cost is a conditional resource
projection rather than a complete engineering
estimate of a realizable fault-tolerant machine.

### 14.5 Repetition and statistical interpretation

Certified cumulative recovery budgets require the
assumption of independent identical executions.

The additive physical failure bound must apply
to the synthesized execution being analyzed.

Independence between synthesis and physical errors
is not required by the additive union-bound method.

Matched comparisons isolate the selected parameter
among otherwise matched recorded configurations.

Cross-field comparisons also vary mathematical
curve and subgroup characteristics.

Reported resource extrema are marginal.
They must not be interpreted as one jointly optimal
configuration unless a corresponding record exists.

The scenario records contain repeated reference
conditions across separate experiments.

Percentages and quantiles are descriptive summaries
of the evaluated datasets, not estimates of a
universal distribution of quantum hardware costs.

## 15. Reproducibility and traceability

### 15.1 Version-controlled evidence

The physical analysis checkpoint is commit c338cdc.

The verified parameterized ECDLP MLflow integration
checkpoint is commit 1e54df0.

Both checkpoints belong to the
feature/crypto-resource-profiler branch.

The committed evidence includes experiment manifests,
CSV and JSON datasets, report manifests, generated
scientific reports, visualizations and MLflow receipts.

The complete methodology and resource definitions
should be interpreted together with these artifacts.

### 15.2 Verified physical snapshot

The validated physical snapshot SHA-256 identifier is:

49be0e6e3be04fdd4f6f13ae8bdb263d5e2bad89e4945c188d2e0ef2b99504bc

The integrity-verification stage reports:

| Verification category | Count |
|---|---:|
| Input hash declarations | 368 |
| Source hash declarations | 218 |
| Output hash declarations | 55 |
| Total hash declarations | 641 |
| Unique files hashed | 202 |
| Integrated recovery records | 34,896 |
| CSV/JSON dataset pairs | 22 |

Repeated hash declarations may refer to the same
source file through different manifest relationships.

Integrity verification establishes consistency with
the recorded manifests. It does not independently
prove the scientific correctness of every assumption
or resource model.

### 15.3 Local snapshot verification

From the repository root, activate the project virtual
environment and run:

    python import_ecc_parameterized_ecdlp_physical_mlflow.py \
        --validate-only

The expected validated snapshot contains 34,896
integrated recovery records, 684 grouped configuration
runs and one consolidated summary run.

This command validates the existing committed
snapshot without publishing MLflow runs.

### 15.4 MLflow experiment planning

Before publication, inspect the deterministic import
plan:

    python import_ecc_parameterized_ecdlp_physical_mlflow.py \
        --plan-only \
        --tracking-uri http://127.0.0.1:5002

Expected group counts:

| Dataset | Grouped runs |
|---|---:|
| Reference recovery | 90 |
| Hardware recovery | 486 |
| Factory recovery | 108 |
| Consolidated summary | 1 |
| Total | 685 |

The plan contains 65,832 grouped metric values and
59 consolidated snapshot artifacts.

The group statistics are marginal summaries.
Raw scenario records remain available as artifacts.

### 15.5 Verified and idempotent publication

The MLflow experiment is:

QARW-ECC-Parameterized-ECDLP-Physical-Resources

The original and repeated publication receipts
report:

| Metric | Initial import | Repeat import |
|---|---:|---:|
| Created runs | 685 | 0 |
| Skipped runs | 0 | 685 |
| Verified run record artifacts | 685 | 685 |
| Verified snapshot artifacts | 59 | 59 |
| Observed importer runtime (seconds) | 129.44 | 69.79 |

Both imports reference the same physical snapshot
and consolidated summary run.

The repeat import verifies existing artifacts
without creating duplicate runs.

To repeat publication against a running local tracking
server without overwriting the committed receipts:

    receipt_directory="$(mktemp -d)"

    python import_ecc_parameterized_ecdlp_physical_mlflow.py \
        --publish \
        --tracking-uri http://127.0.0.1:5002 \
        --receipt "$receipt_directory/repeat_receipt.json"

The exact created and skipped run counts depend on
the selected tracking backend's existing contents.

### 15.6 Local experiment identifiers

The validated local experiment ID is:

210831236554042310

The validated local consolidated summary run ID is:

12c062ae9fb9465f876d817161a3c1fc

These are backend-local identifiers.

The snapshot hash, rather than a particular local
MLflow run ID, provides the portable identity of
the verified experimental snapshot.

Supporting evidence:

- [MLflow integration methodology](PARAMETERIZED_ECDLP_PHYSICAL_MLFLOW.md)
- [Initial publication receipt](../benchmark_outputs/ecc_parameterized_ecdlp_physical/mlflow_import/initial_receipt.json)
- [Repeated publication receipt](../benchmark_outputs/ecc_parameterized_ecdlp_physical/mlflow_import/repeat_receipt.json)

## 16. Conclusions

The parameterized ECDLP experiments demonstrate the
importance of evaluating quantum resource requirements
across multiple abstraction levels.

An optimization that improves source-level gate
counts does not necessarily minimize logical depth,
physical qubits or cumulative recovery cost.

Algorithmic recovery probability, rotation synthesis
precision and modeled physical failure probabilities
can substantially affect the resource budget required
to reach a specified recovery confidence.

The evaluated factory and Pareto experiments also
demonstrate that hardware resource allocation depends
on the optimization objective.

QARW provides a traceable experimental framework
for characterizing these relationships within the
implemented reference workloads.

The reported evidence supports comparative resource
profiling and methodological evaluation on toy
elliptic curves.

It does not establish production cryptographic attack
costs, practical quantum hardware feasibility or
security thresholds for deployed cryptocurrencies.

## 17. Final integration and validation checkpoint

Validation date: 2026-12-27.

Validated implementation and documentation checkpoint:
1e3c1b8, on branch feature/crypto-resource-profiler.

### 17.1 Repository regression testing

The supported repository test suite was executed using:

    python -m pytest -q \
        --ignore-glob='*qrisp*' \
        --durations=15 \
        -ra

| Metric | Result |
|---|---:|
| Passed tests | 1,562 |
| Passed subtests | 226 |
| Failed tests | 0 |
| Skipped tests | 2 |
| Warnings | 1 |
| Pytest duration (seconds) | 5,497.46 |
| Maximum resident memory (GiB) | 8.86 |

Qrisp-related tests were excluded from this regression.

The two skipped tests require explicit activation of
extended full-width ECC validation.

The single warning concerns a deprecated OpenTelemetry
module imported through FastAPI.

The regression includes the computationally expensive
parameterized elliptic curve arithmetic and optimized
RCCX tests.

### 17.2 Cross-stage artifact integrity

The final integrity audit covers the committed
parameterized arithmetic and ECDLP benchmark manifests.

| Verification category | Result |
|---|---:|
| Manifests verified | 27 |
| Initial standard hash declarations verified | 1,896 |
| Additional historical-format declarations verified | 28 |
| Combined verified hash declarations | 1,924 |
| Remaining errors | 0 |
| Historical implementation fallbacks | 0 |

Three earlier arithmetic manifests use nested source
hash maps or source-directory-relative filenames.

Their original declaration formats were handled
explicitly without modifying the historical manifests,
source artifacts or benchmark outputs.

All additional implementation hashes matched the
current repository files.

The separate physical snapshot validation also
confirmed all 641 recorded hash declarations across
202 unique files.

These physical snapshot declarations overlap the
cross-stage audit and must not be added to its total
as independent hash declarations.

### 17.3 Independent scientific consistency verification

Numerical verification independently checked logical
configuration identities, physical scenario coverage,
source record relationships, probability bounds and
cumulative recovery budgets.

| Verification category | Records |
|---|---:|
| End-to-end logical configurations | 4,128 |
| Full-width logical configurations | 432 |
| Reference physical recovery records | 20,640 |
| Hardware sensitivity recovery records | 11,664 |
| Factory recovery records | 2,592 |
| Integrated recovery records | 34,896 |
| Certified recovery budgets | 24,004 |
| Increased conservative shot bounds | 6,312 |

The independent checks reproduced the stored
probability-bound arithmetic, repetition counts,
runtime budgets, T-count budgets and physical
qubit-second budgets for certified records.

The aggregate recovery status counts also matched
the consolidated scientific report.

These checks establish numerical consistency under
the documented assumptions. They do not independently
validate the physical hardware model.

### 17.4 Independent optimization verification

The factory selections and physical Pareto fronts
were independently reconstructed directly from the
integrated recovery records.

| Verification category | Result |
|---|---:|
| Factory selection groups | 432 |
| Individual factory objective evaluations | 1,296 |
| Physical Pareto comparison groups | 1,114 |
| Nondominated physical records | 3,542 |
| Physical Pareto summary scopes | 4 |

| Pareto scope | Groups | Nondominated records | Unique vectors |
|---|---:|---:|---:|
| Reference hardware | 430 | 610 | 249 |
| Hardware sensitivity | 243 | 450 | 225 |
| Matched factories | 432 | 2,380 | 2,380 |
| Joint circuit and factory | 9 | 102 | 51 |

The independent verification used direct pairwise
dominance comparisons over the recorded objectives.

All reported frontier memberships, equivalent
configuration multiplicities, group statistics and
aggregate physical Pareto summaries were reproduced.

### 17.5 Independent live MLflow verification

The final live tracking backend verification was
performed directly through MLflow's tracking client,
without invoking the importer or creating new runs.

| Verification category | Result |
|---|---:|
| Parsed publication receipts | 2 |
| Identical publication run mappings | 685 |
| Active and finished snapshot runs | 685 |
| Grouped record artifacts verified | 684 |
| Summary record identity verified | 1 |
| Consolidated snapshot artifacts hash-verified | 59 |
| Report output artifacts hash-verified | 41 |
| Recovered source configuration records | 34,896 |
| Grouped metric values counted | 65,832 |
| New runs created during verification | 0 |
| Verification duration (seconds) | 69.15 |

Every recovered configuration record matched the
corresponding committed integrated recovery record.

Group-level configuration and recovery status counts
were independently checked against the live metrics.

The grouped metric value count provides a coverage
check; this final independent audit did not separately
recompute every logged marginal statistic.

The earlier publication receipts established
idempotent import behavior.

The independent live verification additionally
established the availability and integrity of the
published research artifacts.

### 17.6 Completion statement

Milestone 8.7.3 completes the implemented
parameterized ECDLP resource estimation workflow,
including logical resource profiling, synthesis-aware
recovery bounds, conditional physical resource
estimation, hardware sensitivity analysis,
multi-objective optimization, MLflow integration
and consolidated scientific documentation.

All executed regression checks and final integrity,
numerical consistency and live MLflow verification
checks passed.

The independent final audits were performed using
read-only verification commands against the
committed datasets and local MLflow experiment.

The completion statement is restricted to the
implemented and evaluated toy-curve workloads,
the documented resource models and the supported
test environment.

Production-scale cryptographic resource estimation,
real fault-tolerant hardware execution and optional
extended test configurations remain outside this
completion checkpoint.
