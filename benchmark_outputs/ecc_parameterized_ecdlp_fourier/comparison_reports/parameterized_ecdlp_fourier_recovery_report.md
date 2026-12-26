# Parameterized ECDLP Fourier recovery resource analysis

## Benchmark coverage

- Nine primary prime-field reference curves.
- 95 ideal and binary Fourier reference configurations.
- 688 measured quantum circuit resource configurations.
- 360 seeded sampling runs.
- Supplementary order-eight subgroup policy comparison.

## Recovery probability

| p | Ideal (%) | Full (%) | Extended (%) | Gain (pp) |
|---:|---:|---:|---:|---:|
| 5 | 85.7143 | 53.6027 | 67.8982 | 14.2956 |
| 7 | 80.0000 | 60.8482 | 68.5550 | 7.7068 |
| 11 | 94.1176 | 75.7117 | 84.3385 | 8.6268 |
| 17 | 94.7368 | 75.6957 | 83.9494 | 8.2537 |
| 31 | 95.6522 | 72.7169 | 80.4472 | 7.7303 |
| 61 | 98.3051 | 63.4390 | 79.9430 | 16.5040 |
| 127 | 99.0826 | 68.9902 | 81.1163 | 12.1261 |
| 251 | 99.5816 | 63.8883 | 81.1891 | 17.3008 |
| 257 | 99.6283 | 81.1784 | 89.8487 | 8.6703 |

## Complete measured circuit resources

- Minimum qubits: 61
- Maximum qubits: 272
- Maximum measured source operations: 231,702,291
- Maximum measured source depth upper bound: 213,625,672

## Extended scalar-register trade-offs

Selected construction: exact-MCX, controlled-copy, skip-identity.

| p | Per-run change (%) | Expected cumulative change (%) | 99% recovery budget change (%) |
|---:|---:|---:|---:|
| 5 | +33.3368 | +5.2635 | +11.1140 |
| 7 | +33.3353 | +18.3460 | +6.6682 |
| 11 | +20.0023 | +7.7275 | -9.9983 |
| 17 | +20.0001 | +8.2020 | -9.9999 |
| 31 | +20.0004 | +8.4693 | -9.9997 |
| 61 | +16.6670 | -7.4186 | -29.9998 |
| 127 | +14.2860 | -2.7986 | -14.2855 |
| 251 | +12.5000 | -11.4730 | -32.5000 |
| 257 | +11.1112 | +0.3891 | +11.1112 |

Negative changes indicate reduced cumulative source operations relative to the original full-width circuit.

The expected cumulative source workload equals the per-execution source-operation count divided by the ideal single-sample verified recovery probability.

The fixed-budget workload multiplies the per-execution source-operation count by the minimum independent executions needed for the target recovery probability.

## Seeded sampling

| Shots per run | Recovered runs | Total runs | Mean absolute probability error (pp) |
|---:|---:|---:|---:|
| 1 | 65 | 90 | 12.1434 |
| 10 | 90 | 90 | 4.2050 |
| 100 | 90 | 90 | 1.4294 |
| 1000 | 90 | 90 | 0.6069 |

## Composite subgroup recovery

For the exact order-eight subgroup, generalized congruence recovery increases the verified probability from 50% to 87.5%, while increasing the expected classical candidate verifications from 0.5 to 1.5 per sample.

## Visualizations

![recovery_probability_scaling.png](recovery_probability_scaling.png)

![symmetric_width_recovery.png](symmetric_width_recovery.png)

![sampling_convergence.png](sampling_convergence.png)

![extended_width_resource_tradeoffs.png](extended_width_resource_tradeoffs.png)

![full_width_measured_resource_scaling.png](full_width_measured_resource_scaling.png)

![shot_budget_comparison.png](shot_budget_comparison.png)

![composite_policy_comparison.png](composite_policy_comparison.png)

![resource_recovery_tradeoff.png](resource_recovery_tradeoff.png)

## Limitations

- Toy elliptic curves and selected reference public keys.
- Ideal noise-free quantum probability distributions.
- Exact subgroup-domain references are mathematical baselines, not binary-register circuit implementations.
- Nearest-frequency post-processing heuristic.
- Reference multinomial sampling rather than hardware execution.
- Five seeds per sampling configuration.
- Source gate counts are not uniformly weighted logical or physical gate costs.
- Expanded arithmetic depth is a conservative upper bound.
- Independent identical execution assumption for cumulative recovery budgets.
- Classical candidate verification cost is accounted for separately from quantum source operations.
- No Clifford-T rotation synthesis or physical fault-tolerant resource estimation.
- No direct extrapolation to production cryptographic key sizes.
