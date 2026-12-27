# Parameterized ECDLP physical resource analysis

## Scope and methodological assumptions

Conditional projections using the serial surface-code scenario model.
The recovery confidence target is 99% under independent, identical sequential execution assumptions.
The physical failure bound is composed additively with the synthesis-adjusted recovery interval.

## Dataset coverage

| Source dataset | Scenario records |
|---|---:|
| factory_recovery | 2,592 |
| hardware_recovery | 11,664 |
| reference_recovery | 20,640 |
| Total | 34,896 |

### Recovery certification

| Status | Configuration records |
|---|---:|
| CERTIFIED | 24,004 |
| NO_LOGICAL_CERTIFICATE | 1,910 |
| PHYSICALLY_INFEASIBLE | 8,982 |

Increased conservative shot bounds: 6,312.

![Recovery certification](recovery_certification_coverage.png)

## Matched resource comparisons

Percentages are medians of individual matched percentage changes, not changes between population-wide medians.
Each metric excludes pairs without a defined relative change.

| Dimension | From | To | Physical qubits | Single runtime | Recovery runtime | Recovery T-budget | Qubit-seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| factories | 1 | 2 | +2.78% | -41.51% | -41.51% | +0.00% | -39.89% |
| factories | 2 | 4 | +7.67% | -35.43% | -35.43% | +0.00% | -30.71% |
| factories | 4 | 8 | +14.12% | -27.43% | -27.43% | +0.00% | -17.58% |
| factories | 8 | 16 | +25.61% | -18.89% | -18.89% | +0.00% | +1.76% |
| factories | 16 | 32 | +41.74% | -11.64% | -11.64% | +0.00% | +25.02% |
| physical_error_rate | 0.0001 | 0.001 | +332.34% | +107.69% | +107.69% | +0.00% | +797.95% |
| physical_error_rate | 0.001 | 0.003 | +284.39% | +96.00% | +96.00% | +0.00% | +653.40% |
| cycle_time_us | 0.1 | 1 | +0.00% | +900.00% | +900.00% | +0.00% | +900.00% |
| cycle_time_us | 1 | 10 | +0.00% | +900.00% | +900.00% | +0.00% | +900.00% |
| residual_magic_error | 1e-10 | 1e-11 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| residual_magic_error | 1e-11 | 1e-12 | +0.00% | +0.00% | +0.00% | +0.00% | +0.00% |
| epsilon_per_rotation | 0.01 | 0.001 | +0.00% | +0.14% | -32.94% | -32.90% | -32.94% |
| epsilon_per_rotation | 0.001 | 0.0001 | +0.00% | +0.68% | -7.24% | -6.76% | -7.24% |

![Factory trade-offs](factory_resource_tradeoffs.png)

![Physical error sensitivity](physical_error_sensitivity.png)

![Cycle duration sensitivity](cycle_duration_sensitivity.png)

![Synthesis precision](physical_precision_tradeoffs.png)

### Recovery certification transitions

| Dimension | From | To | Transition | Records |
|---|---:|---:|---|---:|
| cycle_time_us | 0.1 | 1 | CERTIFIED->CERTIFIED | 3,474 |
| cycle_time_us | 0.1 | 1 | PHYSICALLY_INFEASIBLE->PHYSICALLY_INFEASIBLE | 414 |
| cycle_time_us | 1 | 10 | CERTIFIED->CERTIFIED | 3,474 |
| cycle_time_us | 1 | 10 | PHYSICALLY_INFEASIBLE->PHYSICALLY_INFEASIBLE | 414 |
| epsilon_per_rotation | 0.001 | 0.0001 | CERTIFIED->CERTIFIED | 1,216 |
| epsilon_per_rotation | 0.001 | 0.0001 | NO_LOGICAL_CERTIFICATE->NO_LOGICAL_CERTIFICATE | 160 |
| epsilon_per_rotation | 0.01 | 0.001 | CERTIFIED->CERTIFIED | 1,136 |
| epsilon_per_rotation | 0.01 | 0.001 | NO_LOGICAL_CERTIFICATE->CERTIFIED | 80 |
| epsilon_per_rotation | 0.01 | 0.001 | NO_LOGICAL_CERTIFICATE->NO_LOGICAL_CERTIFICATE | 160 |
| factories | 1 | 2 | CERTIFIED->CERTIFIED | 432 |
| factories | 2 | 4 | CERTIFIED->CERTIFIED | 432 |
| factories | 4 | 8 | CERTIFIED->CERTIFIED | 432 |
| factories | 8 | 16 | CERTIFIED->CERTIFIED | 432 |
| factories | 16 | 32 | CERTIFIED->CERTIFIED | 432 |
| physical_error_rate | 0.0001 | 0.001 | CERTIFIED->CERTIFIED | 3,474 |
| physical_error_rate | 0.0001 | 0.001 | PHYSICALLY_INFEASIBLE->PHYSICALLY_INFEASIBLE | 414 |
| physical_error_rate | 0.001 | 0.003 | CERTIFIED->CERTIFIED | 3,474 |
| physical_error_rate | 0.001 | 0.003 | PHYSICALLY_INFEASIBLE->PHYSICALLY_INFEASIBLE | 414 |
| residual_magic_error | 1e-11 | 1e-12 | CERTIFIED->CERTIFIED | 3,834 |
| residual_magic_error | 1e-11 | 1e-12 | PHYSICALLY_INFEASIBLE->CERTIFIED | 54 |
| residual_magic_error | 1e-10 | 1e-11 | CERTIFIED->CERTIFIED | 2,700 |
| residual_magic_error | 1e-10 | 1e-11 | PHYSICALLY_INFEASIBLE->CERTIFIED | 1,134 |
| residual_magic_error | 1e-10 | 1e-11 | PHYSICALLY_INFEASIBLE->PHYSICALLY_INFEASIBLE | 54 |

## Full-width physical scaling

Reference residual magic-state error: 1e-12.
Each field contributes 48 configurations under common hardware assumptions.

| Modulus | Field bits | Minimum qubits | Maximum qubits | Minimum runtime (h) | Median runtime (h) | Maximum runtime (h) |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 3 | 200,830 | 221,970 | 0.1921 | 0.3409 | 0.5816 |
| 7 | 3 | 207,172 | 228,312 | 0.1683 | 0.3036 | 0.5725 |
| 11 | 4 | 307,254 | 337,230 | 0.6804 | 1.3081 | 2.5333 |
| 17 | 5 | 364,708 | 466,240 | 1.9126 | 3.8689 | 7.8172 |
| 31 | 5 | 389,688 | 495,380 | 2.0586 | 4.4291 | 10.3155 |
| 61 | 6 | 556,574 | 606,112 | 8.7124 | 17.2801 | 53.5033 |
| 127 | 7 | 629,424 | 776,622 | 11.2313 | 27.8622 | 122.4722 |
| 251 | 8 | 864,034 | 941,360 | 37.6923 | 89.7751 | 1161.2001 |
| 257 | 9 | 924,550 | 1,129,548 | 50.6449 | 134.4469 | 2985.0580 |

Same-width field comparisons: 96.

![Physical qubit scaling](physical_qubit_scaling.png)

![Recovery runtime scaling](physical_recovery_runtime_scaling.png)

## Objective-specific factory selection

| Objective | Optimal factory counts | Configurations |
|---|---|---:|
| physical_qubit_seconds_99_percent_upper_bound | 8 | 240 |
| physical_qubit_seconds_99_percent_upper_bound | 16 | 192 |
| physical_runtime_s_99_percent_upper_bound | 16 | 6 |
| physical_runtime_s_99_percent_upper_bound | 32 | 426 |
| total_physical_qubits | 1 | 252 |
| total_physical_qubits | 2 | 120 |
| total_physical_qubits | 4 | 60 |

![Optimal factory counts](optimal_factory_selection.png)

## Physical Pareto optimization

All objectives are minimized:

- total_physical_qubits
- physical_runtime_s_99_percent_upper_bound
- physical_t_count_99_percent_upper_bound

| Scope | Groups | Certified | Non-dominated records | Unique vectors | Empty groups |
|---|---:|---:|---:|---:|---:|
| hardware_sensitivity | 243 | 10,422 | 450 | 225 | 18 |
| joint_circuit_factory | 9 | 2,592 | 102 | 51 | 0 |
| matched_factories | 432 | 2,592 | 2,380 | 2,380 | 0 |
| reference_hardware | 430 | 10,990 | 610 | 249 | 184 |

### Joint circuit and factory Pareto distribution

| Parameter | Value | Records |
|---|---|---:|
| architecture | exact_mcx | 102 |
| composition | controlled_copy | 102 |
| inversion_schedule | factorized | 102 |
| mcx_policy | rccx_chain | 102 |
| epsilon_per_rotation | 0.0001 | 56 |
| epsilon_per_rotation | 0.001 | 34 |
| epsilon_per_rotation | 0.01 | 12 |
| factories | 1 | 12 |
| factories | 2 | 18 |
| factories | 4 | 18 |
| factories | 8 | 18 |
| factories | 16 | 18 |
| factories | 32 | 18 |

![Joint physical Pareto front](joint_physical_pareto.png)

## Interpretation and limitations

- Physical resources are conditional model projections, not measured hardware performance.
- Residual magic-state error is exogenous; a concrete factory implementation is not established.
- The serial model excludes detailed routing, injection and orchestration overhead.
- Recovery budgets require valid physical failure bounds and independent repeated executions.
- A zero probability lower bound does not establish that recovery is impossible.
- Factory optima depend on the objective and workload.
- Pareto fronts retain equivalent objective vectors and exclude uncertified recovery costs.
- Cross-field comparisons are descriptive and policy-matched; they are not an asymptotic scaling law.
- Reference and sensitivity scenario overlap is intentional.
- No production-scale elliptic curve resource extrapolation is established by this study.
