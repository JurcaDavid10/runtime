# QARW versus published ECDLP literature

## Scope

This analysis compares resource-estimation methodologies.
QARW results describe independently implemented toy workloads.
Published observations retain their source-specific semantics.
This is not a production-scale resource extrapolation.

## Evidence coverage

| Measurement | Count |
|---|---:|
| Qarw configuration count | 4,128 |
| Qarw full width configuration count | 432 |
| Literature source count | 7 |
| Literature profile count | 51 |
| Literature observation count | 132 |
| Shared metric label observation count | 60 |
| T depth related observation count | 9 |
| Unknown field width observation count | 8 |
| Known domain overlap observation count | 0 |

## QARW logical resource coverage

The following ranges describe QARW configurations only.

| Metric | Minimum | Maximum |
|---|---:|---:|
| logical_qubits | 67 | 279 |
| t_count | 282,818 | 1,483,980,246 |
| clifford_count | 366,797 | 1,715,157,357 |
| t_depth_lower_bound | 4,041 | 5,455,810 |
| t_depth_upper_bound | 174,616 | 846,761,114 |

## Literature methodology coverage

| Source | Observations | Profiles | Field widths |
|---|---:|---:|---|
| [babbush_2026](https://arxiv.org/abs/2603.28846v2) | 4 | 2 | 256 |
| [garn_kan_2025](https://arxiv.org/abs/2503.02984v2) | 40 | 20 | 163, 233, 283, 571 |
| [haner_2020](https://arxiv.org/abs/2001.09580v1) | 45 | 9 | 256, 384, 521 |
| [litinski_2023](https://arxiv.org/abs/2306.08585v1) | 4 | 4 | 256 |
| [luo_2026](https://arxiv.org/abs/2607.13816v3) | 2 | 1 | 256 |
| [roetteler_2017](https://arxiv.org/abs/1706.06752v3) | 21 | 7 | 110, 160, 192, 224, 256, 384, 521 |
| [schrottenloher_2026](https://arxiv.org/abs/2606.02235v1) | 16 | 8 | 256, unknown |

### babbush_2026

Registered study scope: Cryptographic-scale ECDLP resource estimation, responsible-disclosure verification and security mitigation.

Reported metrics: logical_qubits, toffoli_count.

Shared metric names: logical_qubits.

Restrictions: different_evidence_and_workload_contexts, no_established_equivalent_execution_contract, no_known_shared_field_domain, source_specific_resource_definitions.

Classification: contextual only.

### garn_kan_2025

Registered study scope: Binary-field ECDLP logical and physical resource estimation for alternative fault-tolerant architectures.

Reported metrics: cnot_count, logical_qubits, toffoli_count.

Shared metric names: logical_qubits.

Restrictions: different_evidence_and_workload_contexts, different_or_unknown_field_type, no_established_equivalent_execution_contract, no_known_shared_field_domain, non_single_execution_scope_present, source_specific_resource_definitions.

Classification: contextual only.

### haner_2020

Registered study scope: Elliptic curve circuit optimization and logical resource trade-offs.

Reported metrics: circuit_depth, clifford_count, logical_qubits, t_count, t_depth.

Shared metric names: clifford_count, logical_qubits, t_count.

Restrictions: different_evidence_and_workload_contexts, no_established_equivalent_execution_contract, no_known_shared_field_domain, source_specific_resource_definitions.

Classification: contextual only.

### litinski_2023

Registered study scope: ECDLP resource estimation with active-volume architectures and amortized computational costs.

Reported metrics: logical_qubits, toffoli_count.

Shared metric names: logical_qubits.

Restrictions: different_evidence_and_workload_contexts, no_established_equivalent_execution_contract, no_known_shared_field_domain, non_single_execution_scope_present, source_specific_resource_definitions.

Classification: contextual only.

### luo_2026

Registered study scope: Space-efficient reversible arithmetic and prime-field ECDLP logical resource estimation.

Reported metrics: logical_qubits, toffoli_count.

Shared metric names: logical_qubits.

Restrictions: different_evidence_and_workload_contexts, no_established_equivalent_execution_contract, no_known_shared_field_domain, source_specific_resource_definitions.

Classification: contextual only.

### roetteler_2017

Registered study scope: Prime-field ECDLP circuit resource estimation and reversible arithmetic.

Reported metrics: logical_qubits, toffoli_count, toffoli_depth.

Shared metric names: logical_qubits.

Restrictions: different_evidence_and_workload_contexts, no_established_equivalent_execution_contract, no_known_shared_field_domain, source_specific_resource_definitions.

Classification: contextual only.

### schrottenloher_2026

Registered study scope: Prime-field point addition circuit optimization and logical ECDLP resource estimation.

Reported metrics: logical_qubits, toffoli_count.

Shared metric names: logical_qubits.

Restrictions: different_evidence_and_workload_contexts, no_established_equivalent_execution_contract, no_known_shared_field_domain, non_single_execution_scope_present, source_specific_resource_definitions, unknown_literature_field_width.

Classification: contextual only.

## Scientific interpretation

- QARW provides explicit reversible arithmetic construction,
  calibrated Clifford+T resource estimates and matched
  optimization experiments on its implemented workloads.
- Published studies provide complementary circuit and resource
  estimates under their respective mathematical and execution
  assumptions.
- Shared metric names indicate reporting overlap, not numerical
  metric equivalence.
- QARW T-depth bounds are distinct from a published T-depth
  estimate.
- Prime-field and binary-field circuit costs are not pooled.
- Component, batch and amortized costs retain their scopes.
- QARW recovery bounds are conditional and are not physical
  hardware measurements.
- No cross-source resource ratios, rankings or production-scale
  predictions are calculated.

## Conclusion

QARW contributes a reproducible framework for investigating
resource accounting and optimization choices on reference
ECDLP workloads. The literature provides a broader scientific
context without establishing numerical equivalence to those
workloads.
