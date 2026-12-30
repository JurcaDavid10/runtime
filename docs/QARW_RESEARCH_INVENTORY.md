# QARW Research Inventory

## Purpose

This document provides a navigable overview of the
research evidence produced during QARW development.
It complements the existing scientific reports and
software delivery documentation.

**Baseline commit:** `e8662b89b5884550d4aa9292575c9da040c9cb95`

## Inventory summary

| Metric | Value |
|---|---:|
| Benchmark families | 25 |
| Benchmark artifacts | 912 |
| Research input files | 3 |
| Historical research files | 915 |
| Historical research bytes | 596,554,573 |
| Readable manifests | 79 |
| Evidence candidates | 145 |
| Manifest backed families | 14 |
| Direct evidence families | 11 |
| Preexisting documentation files | 22 |
| Unified framework modules | 21 |
| Case study files | 9 |

## Research areas and benchmark families

### Quantum arithmetic

| Benchmark family | Artifacts | Candidates | Manifests |
|---|---:|---:|---:|
| [cryptographic_arithmetic](../benchmark_outputs/cryptographic_arithmetic) | 5 | 5 | 0 |
| [cryptographic_inversion](../benchmark_outputs/cryptographic_inversion) | 7 | 7 | 0 |
| [cryptographic_multiplication](../benchmark_outputs/cryptographic_multiplication) | 6 | 6 | 0 |
| [cryptographic_squaring](../benchmark_outputs/cryptographic_squaring) | 6 | 6 | 0 |
| [ecc_parameterized_arithmetic](../benchmark_outputs/ecc_parameterized_arithmetic) | 36 | 4 | 4 |
| [modular_add_17](../benchmark_outputs/modular_add_17) | 18 | 15 | 0 |

**Related documentation:**

- [CRYPTOGRAPHIC_ARITHMETIC_RESULTS.md](CRYPTOGRAPHIC_ARITHMETIC_RESULTS.md)
- [MODULAR_MULTIPLICATION_RESULTS.md](MODULAR_MULTIPLICATION_RESULTS.md)
- [MODULAR_SQUARING_RESULTS.md](MODULAR_SQUARING_RESULTS.md)
- [MODULAR_INVERSION_RESULTS.md](MODULAR_INVERSION_RESULTS.md)
- [PARAMETERIZED_ECDLP_RESEARCH_RESULTS.md](PARAMETERIZED_ECDLP_RESEARCH_RESULTS.md)

### Hardware-aware compilation

| Benchmark family | Artifacts | Candidates | Manifests |
|---|---:|---:|---:|
| [hardware_aware](../benchmark_outputs/hardware_aware) | 9 | 3 | 0 |

**Related documentation:**

- [HARDWARE_AWARE_RESULTS.md](HARDWARE_AWARE_RESULTS.md)
- [QARW_UNIFIED_PROFILING.md](QARW_UNIFIED_PROFILING.md)

### Compiler bottleneck analysis

| Benchmark family | Artifacts | Candidates | Manifests |
|---|---:|---:|---:|
| [compiler_bottlenecks](../benchmark_outputs/compiler_bottlenecks) | 1 | 1 | 0 |

**Related documentation:**

- [COMPILER_BOTTLENECK_RESULTS.md](COMPILER_BOTTLENECK_RESULTS.md)
- [QARW_UNIFIED_PROFILING.md](QARW_UNIFIED_PROFILING.md)

### Elliptic-curve arithmetic

| Benchmark family | Artifacts | Candidates | Manifests |
|---|---:|---:|---:|
| [ecc_complete_addition](../benchmark_outputs/ecc_complete_addition) | 45 | 17 | 0 |
| [ecc_double_scalar_multiplication](../benchmark_outputs/ecc_double_scalar_multiplication) | 165 | 6 | 16 |
| [ecc_parameterized_complete_addition](../benchmark_outputs/ecc_parameterized_complete_addition) | 50 | 3 | 2 |
| [ecc_parameterized_double_scalar_multiplication](../benchmark_outputs/ecc_parameterized_double_scalar_multiplication) | 23 | 3 | 2 |
| [ecc_parameterized_point_doubling](../benchmark_outputs/ecc_parameterized_point_doubling) | 3 | 1 | 1 |
| [ecc_parameterized_point_predicates](../benchmark_outputs/ecc_parameterized_point_predicates) | 3 | 1 | 1 |
| [ecc_parameterized_scalar_multiplication](../benchmark_outputs/ecc_parameterized_scalar_multiplication) | 24 | 3 | 2 |
| [ecc_point_addition](../benchmark_outputs/ecc_point_addition) | 7 | 7 | 0 |
| [ecc_point_doubling](../benchmark_outputs/ecc_point_doubling) | 7 | 7 | 0 |
| [ecc_scalar_multiplication](../benchmark_outputs/ecc_scalar_multiplication) | 200 | 4 | 20 |

**Related documentation:**

- [ECC_POINT_ADDITION_RESULTS.md](ECC_POINT_ADDITION_RESULTS.md)
- [ECC_POINT_DOUBLING_RESULTS.md](ECC_POINT_DOUBLING_RESULTS.md)
- [PARAMETERIZED_ECDLP_RESEARCH_RESULTS.md](PARAMETERIZED_ECDLP_RESEARCH_RESULTS.md)

### Quantum ECDLP

| Benchmark family | Artifacts | Candidates | Manifests |
|---|---:|---:|---:|
| [ecc_ecdlp](../benchmark_outputs/ecc_ecdlp) | 59 | 7 | 10 |
| [ecc_parameterized_ecdlp](../benchmark_outputs/ecc_parameterized_ecdlp) | 23 | 3 | 2 |
| [ecc_parameterized_ecdlp_fourier](../benchmark_outputs/ecc_parameterized_ecdlp_fourier) | 30 | 4 | 2 |

**Related documentation:**

- [PARAMETERIZED_ECDLP_RESEARCH_RESULTS.md](PARAMETERIZED_ECDLP_RESEARCH_RESULTS.md)

### Fault-tolerant resource estimation

| Benchmark family | Artifacts | Candidates | Manifests |
|---|---:|---:|---:|
| [ecc_parameterized_ecdlp_logical](../benchmark_outputs/ecc_parameterized_ecdlp_logical) | 60 | 5 | 7 |
| [ecc_parameterized_ecdlp_physical](../benchmark_outputs/ecc_parameterized_ecdlp_physical) | 61 | 9 | 4 |
| [fault_tolerant](../benchmark_outputs/fault_tolerant) | 5 | 5 | 0 |

**Related documentation:**

- [FAULT_TOLERANT_RESULTS.md](FAULT_TOLERANT_RESULTS.md)
- [ECDLP_PHYSICAL_RESOURCE_RESULTS.md](ECDLP_PHYSICAL_RESOURCE_RESULTS.md)
- [PARAMETERIZED_ECDLP_RESEARCH_RESULTS.md](PARAMETERIZED_ECDLP_RESEARCH_RESULTS.md)
- [PARAMETERIZED_ECDLP_PHYSICAL_MLFLOW.md](PARAMETERIZED_ECDLP_PHYSICAL_MLFLOW.md)
- [QARW_UNIFIED_RESOURCES.md](QARW_UNIFIED_RESOURCES.md)

### Literature benchmarking

| Benchmark family | Artifacts | Candidates | Manifests |
|---|---:|---:|---:|
| [ecc_ecdlp_literature](../benchmark_outputs/ecc_ecdlp_literature) | 59 | 13 | 6 |

**Related documentation:**

- [ECDLP_LITERATURE_BENCHMARKING.md](ECDLP_LITERATURE_BENCHMARKING.md)

## Unified QARW framework

- [Command-line interface](QARW_CLI.md)
- [Unified compiler profiling](QARW_UNIFIED_PROFILING.md)
- [Unified resource estimation](QARW_UNIFIED_RESOURCES.md)
- [Scientific reporting and MLflow](QARW_REPORTING_MLFLOW.md)
- [Research case studies](QARW_CASE_STUDIES.md)
- [Final software delivery](QARW_FINAL_DELIVERY.md)
- [Framework source code](../src/q8s/runtime/qarw)
- [Case-study implementations](../examples/qarw_case_studies)

## Machine-readable evidence index

The [machine-readable inventory](qarw_research_inventory.json) records every tracked
research artifact, its size and SHA-256 digest,
together with the selected evidence candidates.

The preceding delivery audit is documented in the
[delivery validation record](qarw_delivery_validation.json).

## Scope and limitations

- The inventory contains Git-tracked artifacts only.
- Evidence candidates are a navigation aid, not independently validated scientific conclusions.
- Artifact SHA-256 values describe the current inventory and do not revalidate every historical manifest declaration.
- Manifest readability is distinct from full manifest integrity verification.
- CSV headers and selected JSON files were checked for readability, not scientific correctness.
- Local-only benchmark outputs and MLflow storage are outside the file inventory.
- Artifact counts are not counts of independent experiments or research contributions.

This inventory introduces no new benchmark results.
No quantum circuits were reconstructed or executed,
and no MLflow publications were performed.
