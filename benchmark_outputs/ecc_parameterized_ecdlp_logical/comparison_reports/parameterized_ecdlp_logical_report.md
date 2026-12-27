# Parameterized ECDLP Logical Resource Analysis

## Experimental coverage

- Logical configurations: 4,128.
- Prime fields: 9.
- Moduli: 5, 7, 11, 17, 31, 61, 127, 251, 257
- Matched binary comparisons: 8,256.
- Full-width scaling points: 432.
- Matched same-width comparisons: 912.
- Precision comparisons: 4,128.

## Resource ranges

| Metric | Minimum | Maximum |
|---|---:|---:|
| logical_qubits | 67 | 279 |
| t_count | 282,818 | 1,483,980,246 |
| clifford_count | 366,797 | 1,715,157,357 |
| t_depth_lower_bound | 4,041 | 5,455,810 |
| t_depth_upper_bound | 174,616 | 846,761,114 |

## Matched optimization comparisons

Positive percentages indicate resource reductions.
Negative percentages indicate resource increases.
Medians summarize the evaluated configurations.

| Alternative | Qubits | T-count | Clifford | T-depth UB |
|---|---:|---:|---:|---:|
| clean_rccx | -2.59% | +11.34% | +10.59% | -22.66% |
| controlled_copy | +7.67% | +49.87% | +49.89% | +49.91% |
| skip_identity | +0.00% | +0.00% | +0.00% | +0.00% |
| rccx_chain | +0.00% | +11.56% | +10.77% | +8.88% |

## Representative full-width scaling

Policy: exact_mcx, controlled_copy, skip_identity, rccx_chain, epsilon=1e-4.

| Modulus | Field bits | Qubits | T-count | Fourier T-share | Recovery lower bound |
|---:|---:|---:|---:|---:|---:|
| 5 | 3 | 71 | 926,826 | 8.4560% | 0.535905 |
| 7 | 3 | 74 | 1,051,686 | 7.4520% | 0.608360 |
| 11 | 4 | 99 | 5,252,750 | 9.1107% | 0.756393 |
| 17 | 5 | 122 | 14,112,930 | 3.3909% | 0.756234 |
| 31 | 5 | 132 | 15,138,670 | 3.1612% | 0.726445 |
| 61 | 6 | 167 | 46,379,118 | 1.7226% | 0.633254 |
| 127 | 7 | 192 | 74,694,758 | 1.6050% | 0.688313 |
| 251 | 8 | 233 | 186,708,662 | 0.8992% | 0.636798 |
| 257 | 9 | 251 | 419,322,066 | 0.5342% | 0.809124 |

## Same-width cross-field comparisons

| Moduli | Matched pairs | Median qubit ratio | Median T-count ratio |
|---|---:|---:|---:|
| 5 -> 7 | 432 | 1.039217 | 1.146187 |
| 17 -> 31 | 480 | 1.078433 | 1.075135 |

## Precision and recovery-cost analysis

| Epsilon | Configurations | Positive certified bounds | No finite shot bound |
|---|---:|---:|---:|
| 1e-02 | 1,376 | 1,136 | 240 |
| 1e-03 | 1,376 | 1,216 | 160 |
| 1e-04 | 1,376 | 1,216 | 160 |

### Minimum certified 99% recovery T-budget

| Best tested precision | Configuration groups |
|---|---:|
| No finite certified bound | 160 |
| 1e-04 | 786 |
| 1e-03 | 254 |
| 1e-02 | 48 |
| 1e-02, 1e-03, 1e-04 | 128 |

## Pareto analysis

| Objective scope | Eligible | Nondominated | Frontier vectors | Excluded |
|---|---:|---:|---:|---:|
| single_execution | 4,128 | 516 | 222 | 0 |
| certified_recovery_99 | 3,568 | 190 | 79 | 560 |

Equivalent objective vectors preserve all matching job IDs.

## Interpretation of results

### Architecture and lowering interactions

| Composition | MCX lowering | Median T-count reduction from clean RCCX |
|---|---|---:|
| candidate_copy | ccx_chain | +36.96% |
| candidate_copy | rccx_chain | +0.00% |
| controlled_copy | ccx_chain | +36.83% |
| controlled_copy | rccx_chain | +0.00% |

### Representative precision trade-off

| Epsilon | Single-run T-count | Recovery lower bound | Shots for 99% confidence | Certified T-budget |
|---:|---:|---:|---:|---:|
| 1e-02 | 417,155,994 | 0.086164 | 52 | 21,692,111,688 |
| 1e-03 | 417,529,602 | 0.702082 | 4 | 1,670,118,408 |
| 1e-04 | 419,322,066 | 0.809124 | 3 | 1,257,966,198 |

### Nondominated optimization policies

- single_execution:
  - architecture: exact_mcx
  - composition: controlled_copy
  - mcx_policy: rccx_chain
- certified_recovery_99:
  - architecture: exact_mcx
  - composition: controlled_copy
  - mcx_policy: rccx_chain

These findings apply only to the evaluated workloads and selected objective functions.

## Methodological limitations

- These are unsimplified logical resource estimates, not physical hardware measurements.
- T-depth upper bounds are not measured execution depths.
- Recovery bounds assume ideal preparation and oracle, with synthesis-only error.
- Recovery budgets assume independent serial repetitions.
- Missing finite bounds do not prove recovery impossible.
- Matched pairs isolate one selected optimization parameter.
- Cross-field comparisons also vary curve and subgroup parameters.
- No extrapolation to production 256-bit curves is performed.
- The inversion schedule is fixed in the evaluated dataset.
- Identity-stage skipping gives no savings in these workloads.
- Pareto optimality is limited to tested configurations and selected objectives.

## Scientific visualizations

- [Matched optimization reductions](matched_optimization_reductions.png)
- [Full-width logical resource scaling](full_width_logical_scaling.png)
- [Full-width T-depth bounds](full_width_depth_bounds.png)
- [Fourier T-count contribution](fourier_t_share.png)
- [Same-width field resource comparisons](same_width_modulus_ratios.png)
- [Synthesis precision and recovery cost](precision_recovery_tradeoff.png)
- [Precision minimizing certified recovery cost](precision_selection_99.png)
- [Pareto analysis coverage](pareto_coverage.png)
- [Representative Pareto objective projections](pareto_full_width_p257.png)
