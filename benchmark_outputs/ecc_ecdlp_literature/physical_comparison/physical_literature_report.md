# Physical ECDLP Literature Benchmarking

## Scope and evidence

This analysis compares published physical resource estimates with independently developed QARW reference resource models.

The QARW results describe toy prime-field workloads under a serial surface-code scenario. They are modeled resource estimates, not physical hardware measurements.

## Published physical resource coverage

| Source | Observations | Scenarios | Comparison status |
|---|---:|---:|---|
| babbush_2026 | 3 | 3 | contextual_only |
| garn_kan_2025 | 36 | 36 | contextual_only |
| litinski_2023 | 20 | 14 | contextual_only |
| webber_2022 | 4 | 4 | contextual_only |

## Physical comparison restrictions

- Physical observations: 63
- Physical profiles: 57
- Same-metric pairwise assessments: 1233
- Authorized within-source numerical contrasts: 4
- Cross-source rankings: none.
- Production-scale extrapolations: none.

## Controlled published hardware contrasts

Ratios below describe reported approximate point estimates under explicitly matched source-specific inputs. They are not exact physical measurements.

| Changed dimension | Left reported value | Right reported value | Right/left ratio |
|---|---:|---:|---:|
| maximum_runtime_constraint | 13 million | 317 million | 24.3846 |
| maximum_runtime_constraint | 13 million | 1.9 billion | 146.154 |
| physical_error_rate | 317 million | 33 million | 0.104101 |
| maximum_runtime_constraint | 317 million | 1.9 billion | 5.99369 |

## QARW physical reference dataset

- Model: `surface_code_serial_scenario_v1`.
- Full-width reference configurations: 432.
- Finite recovery cost bounds: 432.
- Recovery confidence target: 99%.
- Field widths: [3, 4, 5, 6, 7, 8, 9].
- Reference scenarios: {'magic_1e-12': 432}.

### Single modeled execution

| Resource | Minimum | Median | Maximum |
|---|---:|---:|---:|
| `total_physical_qubits` | 200,830 | 476,439 | 1.12955e+06 |
| `serial_runtime_s` | 98.7918 | 3,981.72 | 203,065 |
| `code_distance` | 23 | 27 | 31 |
| `t_count` | 851,334 | 2.93532e+07 | 1.33523e+09 |

### Conservative recovery cost bounds

| Resource | Minimum | Median | Maximum |
|---|---:|---:|---:|
| `physical_shots_99_percent_upper_bound` | 3 | 5 | 57 |
| `physical_runtime_s_99_percent_upper_bound` | 605.962 | 17,839.4 | 1.07462e+07 |
| `physical_qubit_seconds_99_percent_upper_bound` | 1.25538e+08 | 8.22059e+09 | 1.21384e+13 |
| `physical_t_count_99_percent_upper_bound` | 5.25843e+06 | 1.36308e+08 | 7.06526e+10 |

The recovery bounds are conditional on the adopted probability and repeated-execution model.

## Methodological conclusions

QARW and the published literature use different workload domains, hardware models, scheduling assumptions and recovery semantics.

Single-execution runtime, amortized runtime, maximum runtime constraints and confidence-adjusted recovery costs must not be interpreted interchangeably.

All QARW-to-literature source comparisons remain contextual. The analysis establishes methodological relevance without claiming reproduction of cryptographic-scale attack costs.
