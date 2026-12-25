# Conditional ECDLP physical resource analysis

Conditional ECDLP surface-code scenarios on the toy curve over F_17.

These estimates use validated component-composed logical resources, not a constructed full ECDLP circuit or a demonstrated hardware architecture.

Total scenario records (including repeated controls): 2100.

## Scenario coverage

| Experiment | Feasible in model | Infeasible | Not evaluated |
|---|---:|---:|---:|
| reference_scenarios | 48 | 48 | 24 |
| factory_tradeoffs | 288 | 0 | 72 |
| hardware_sensitivity | 738 | 558 | 324 |

## Minimum tested space-time cost

Full-width 5+5, CCX policy, epsilon 0.001; among the tested factory counts.

| Architecture | Factories | Physical qubits | Runtime (s) | Modeled qubit-seconds |
|---|---:|---:|---:|---:|
| baseline | 8 | 337,230 | 1683.480 | 567,719,833.94 |
| optimized_rccx | 8 | 344,724 | 1345.224 | 463,730,868.90 |

## Limitations

- Surface-code model parameters and residual factory fidelity are hypothetical.
- The serial model does not establish a routed, parallel, or executable physical schedule.
- Rotation synthesis approximation is separate from the modeled failure budget.
- Unmet logical precision remains unavailable, not physically infeasible.
- Results are not extrapolated to real-world cryptographic curve sizes.

## Figures

- [scenario_coverage.png](scenario_coverage.png)
- [architecture_tradeoffs.png](architecture_tradeoffs.png)
- [factory_scaling.png](factory_scaling.png)
- [factory_pareto_space_time.png](factory_pareto_space_time.png)
- [physical_error_sensitivity.png](physical_error_sensitivity.png)
- [magic_error_feasibility.png](magic_error_feasibility.png)
- [cycle_time_scaling.png](cycle_time_scaling.png)
