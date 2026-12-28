# Consolidated ECDLP Literature Benchmarking

## 1. Research scope

This report integrates source-reviewed published ECDLP resource observations with independently developed QARW logical and physical reference resource models.

The comparison distinguishes methodological relevance from numerical equivalence. QARW reference workloads are not production elliptic curves.

## 2. Research coverage

| Measurement | Count |
|---|---:|
| Registered literature sources | 9 |
| Represented literature sources | 8 |
| Total literature observations | 195 |
| Logical observations | 132 |
| Physical observations | 63 |
| Logical profile count | 51 |
| Physical profile count | 57 |
| Logical pairwise assessment count | 1,795 |
| Physical pairwise assessment count | 1,233 |
| Logical variant pair count | 18 |
| Logical variant metric assessment count | 63 |
| Controlled physical contrast count | 4 |

### Published source coverage

| Source | Logical | Physical | Total | Evidence coverage |
|---|---:|---:|---:|---|
| babbush_2026 | 4 | 3 | 7 | all_admitted_observations_reviewed |
| chevignard_2026 | 0 | 0 | 0 | no_observations |
| garn_kan_2025 | 40 | 36 | 76 | all_admitted_observations_reviewed |
| haner_2020 | 45 | 0 | 45 | all_admitted_observations_reviewed |
| litinski_2023 | 4 | 20 | 24 | all_admitted_observations_reviewed |
| luo_2026 | 2 | 0 | 2 | all_admitted_observations_reviewed |
| roetteler_2017 | 21 | 0 | 21 | all_admitted_observations_reviewed |
| schrottenloher_2026 | 16 | 0 | 16 | all_admitted_observations_reviewed |
| webber_2022 | 0 | 4 | 4 | all_admitted_observations_reviewed |

Registered sources without admitted quantitative observations are retained in the source coverage inventory.

## 3. Logical resource observations and architecture variants

The logical analysis contains 1795 same-metric pairwise assessments.

All logical variant metric assessments remain descriptive and contextual. No numerical improvement ratios or dominance claims are inferred from incomplete execution contracts.

The logical variant evidence dataset retains individual reported values, normalized relations, source editions, scenario identifiers and pairwise restriction reasons.

## 4. Physical resource and hardware comparisons

The physical analysis preserves distinctions between single-execution, batch and amortized resource scopes.

Only explicitly authorized source-specific contrasts may produce descriptive numerical ratios.

| Changed dimension | Left constraint | Right constraint | Left reported qubits | Right reported qubits | Ratio |
|---|---|---|---:|---:|---:|
| maximum_runtime_constraint | 1 day | 1 hour | 13 million | 317 million | 24.3846 |
| maximum_runtime_constraint | 1 day | 10 minutes | 13 million | 1.9 billion | 146.154 |
| physical_error_rate | 1e-3 | 1e-4 | 317 million | 33 million | 0.104101 |
| maximum_runtime_constraint | 1 hour | 10 minutes | 317 million | 1.9 billion | 5.99369 |

These are ratios of approximate published estimates, not independently reproduced hardware measurements.

## 5. QARW logical reference model

- Logical configurations: 4,128.
- Full-width configurations: 432.
- Finite conservative logical recovery bounds: 3,568.
- Prime-field widths: [3, 4, 5, 6, 7, 8, 9].

| Resource | Minimum | Maximum |
|---|---:|---:|
| `clifford_count` | 366,797 | 1,715,157,357 |
| `logical_qubits` | 67 | 279 |
| `t_count` | 282,818 | 1,483,980,246 |
| `t_depth_lower_bound` | 4,041 | 5,455,810 |
| `t_depth_upper_bound` | 174,616 | 846,761,114 |

## 6. QARW physical reference model

- Physical model: `surface_code_serial_scenario_v1`.
- Full-width physical reference configurations: 432.
- Finite recovery resource bounds: 432.
- Target recovery confidence: 99%.

| Resource | Minimum | Median | Maximum |
|---|---:|---:|---:|
| `code_distance` | 23 | 27 | 31 |
| `serial_runtime_s` | 98.7918 | 3,981.72 | 203,065 |
| `t_count` | 851,334 | 2.93532e+07 | 1.33523e+09 |
| `total_physical_qubits` | 200,830 | 476,439 | 1.12955e+06 |
| `physical_qubit_seconds_99_percent_upper_bound` | 1.25538e+08 | 8.22059e+09 | 1.21384e+13 |
| `physical_runtime_s_99_percent_upper_bound` | 605.962 | 17,839.4 | 1.07462e+07 |
| `physical_shots_99_percent_upper_bound` | 3 | 5 | 57 |
| `physical_t_count_99_percent_upper_bound` | 5.25843e+06 | 1.36308e+08 | 7.06526e+10 |

The physical reference dataset corresponds to the selected full-width QARW cohort. Logical and physical counts must not be summed as independent workload configurations.

## 7. Methodological conclusions and limitations

- Published observations and QARW reference results have different workload and resource semantics.
- Unknown execution contracts prohibit unsupported numerical logical resource comparisons.
- Hardware assumptions and recovery models are preserved rather than silently harmonized.
- Single execution, amortized runtime and recovery-adjusted cost bounds remain separate.
- Recovery cost bounds are conditional on the adopted probability model.
- No cross-source performance ranking is established.
- No production-scale extrapolation is performed.
- QARW results are not measurements of deployed quantum hardware or practical cryptographic attack costs.

The scientific contribution is an independently developed and reproducible resource-analysis framework with explicit comparison semantics, traceable published evidence and conservative validation restrictions.

## 8. Scientific visualizations

### Literature Source Coverage

![Published observation coverage by registered source. Counts represent evidence availability, not performance.](literature_source_coverage.png)

Published observation coverage by registered source. Counts represent evidence availability, not performance.

### Workload Field Domains

![Known field domains only. QARW reference configurations and literature observations are distinct evidence units.](workload_field_domains.png)

Known field domains only. QARW reference configurations and literature observations are distinct evidence units.

### Comparison Restrictions

![Logical and physical comparison decisions under their respective semantic policies.](comparison_restrictions.png)

Logical and physical comparison decisions under their respective semantic policies.

### Logical Variant Evidence

![Source-linked logical architecture variant coverage. All metric assessments remain contextual.](logical_variant_evidence.png)

Source-linked logical architecture variant coverage. All metric assessments remain contextual.

### Logical Reported Profiles

![Descriptive reported Häner 256-bit resource profiles. No numerical improvement ratio or dominance conclusion.](logical_reported_profiles.png)

Descriptive reported Häner 256-bit resource profiles. No numerical improvement ratio or dominance conclusion.

### Controlled Hardware Contrasts

![Webber published approximate resource estimates under explicitly matched logical circuit inputs.](controlled_hardware_contrasts.png)

Webber published approximate resource estimates under explicitly matched logical circuit inputs.

### Qarw Physical Resource Scaling

![Modeled QARW physical resource medians and configuration ranges for the full-width reference cohort.](qarw_physical_resource_scaling.png)

Modeled QARW physical resource medians and configuration ranges for the full-width reference cohort.

### Qarw Execution Recovery

![Separate median single-execution and 99 percent confidence recovery runtime estimates. The medians are not paired ratios.](qarw_execution_recovery.png)

Separate median single-execution and 99 percent confidence recovery runtime estimates. The medians are not paired ratios.

### Hardware Assumption Coverage

![Reported hardware assumption coverage. Missing and explicitly unknown values remain distinct in the dataset.](hardware_assumption_coverage.png)

Reported hardware assumption coverage. Missing and explicitly unknown values remain distinct in the dataset.
