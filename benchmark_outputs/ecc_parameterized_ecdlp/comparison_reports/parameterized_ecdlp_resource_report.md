# Parameterized pre-Fourier ECDLP resources

## Benchmark coverage

- Configurations: 688
- Comparisons: 760
- Prime-field moduli: 5, 7, 11, 17, 31, 61, 127, 251, 257
- Two arithmetic architectures.
- Two complete-addition composition strategies.
- Dense and identity-skipping stage policies.

## Global resource results

- Minimum qubits: 61
- Maximum qubits: 272
- Maximum expanded source operations: 231,702,151
- Maximum expanded source depth upper bound: 213,625,651
- Maximum composition operation reduction: 49.994033%
- Maximum composition qubits saved: 19

## Full-width resource comparison

| p | Architecture | Composition | Scalar widths | Qubits | Source operations | Depth upper bound |
|---:|---|---|---|---:|---:|---:|
| 5 | exact_mcx | candidate_copy | 3+3 | 72 | 209,477 | 127,211 |
| 5 | exact_mcx | controlled_copy | 3+3 | 65 | 106,253 | 64,283 |
| 5 | clean_rccx | candidate_copy | 3+3 | 78 | 498,773 | 371,279 |
| 5 | clean_rccx | controlled_copy | 3+3 | 71 | 251,069 | 186,431 |
| 7 | exact_mcx | candidate_copy | 3+3 | 75 | 233,607 | 135,093 |
| 7 | exact_mcx | controlled_copy | 3+3 | 68 | 118,311 | 68,229 |
| 7 | clean_rccx | candidate_copy | 3+3 | 81 | 570,327 | 429,345 |
| 7 | clean_rccx | controlled_copy | 3+3 | 74 | 286,887 | 215,505 |
| 11 | exact_mcx | candidate_copy | 5+5 | 101 | 989,019 | 587,029 |
| 11 | exact_mcx | controlled_copy | 5+5 | 92 | 497,619 | 294,829 |
| 11 | clean_rccx | candidate_copy | 5+5 | 108 | 2,733,979 | 2,112,029 |
| 11 | clean_rccx | controlled_copy | 5+5 | 99 | 1,370,579 | 1,057,669 |
| 17 | exact_mcx | candidate_copy | 5+5 | 125 | 2,255,279 | 1,500,089 |
| 17 | exact_mcx | controlled_copy | 5+5 | 114 | 1,131,239 | 751,449 |
| 17 | clean_rccx | candidate_copy | 5+5 | 133 | 7,283,479 | 6,096,109 |
| 17 | clean_rccx | controlled_copy | 5+5 | 122 | 3,645,839 | 3,049,869 |
| 31 | exact_mcx | candidate_copy | 5+5 | 135 | 2,302,365 | 1,381,055 |
| 31 | exact_mcx | controlled_copy | 5+5 | 124 | 1,154,805 | 692,015 |
| 31 | clean_rccx | candidate_copy | 5+5 | 143 | 8,051,645 | 6,656,795 |
| 31 | clean_rccx | controlled_copy | 5+5 | 132 | 4,030,245 | 3,330,515 |
| 61 | exact_mcx | candidate_copy | 6+6 | 171 | 6,366,663 | 3,929,475 |
| 61 | exact_mcx | controlled_copy | 6+6 | 158 | 3,188,487 | 1,966,851 |
| 61 | clean_rccx | candidate_copy | 6+6 | 180 | 24,334,695 | 20,787,891 |
| 61 | clean_rccx | controlled_copy | 6+6 | 167 | 12,173,799 | 10,397,139 |
| 127 | exact_mcx | candidate_copy | 7+7 | 197 | 9,269,567 | 5,661,333 |
| 127 | exact_mcx | controlled_copy | 7+7 | 182 | 4,641,391 | 2,833,221 |
| 127 | clean_rccx | candidate_copy | 7+7 | 207 | 39,565,231 | 33,958,273 |
| 127 | clean_rccx | controlled_copy | 7+7 | 192 | 19,791,183 | 16,983,329 |
| 251 | exact_mcx | candidate_copy | 8+8 | 239 | 22,286,697 | 13,435,641 |
| 251 | exact_mcx | controlled_copy | 8+8 | 222 | 11,152,169 | 6,721,337 |
| 251 | clean_rccx | candidate_copy | 8+8 | 250 | 98,467,689 | 85,688,569 |
| 251 | clean_rccx | controlled_copy | 8+8 | 233 | 49,245,737 | 42,850,489 |
| 257 | exact_mcx | candidate_copy | 9+9 | 258 | 42,236,199 | 31,344,921 |
| 257 | exact_mcx | controlled_copy | 9+9 | 239 | 21,128,463 | 15,675,993 |
| 257 | clean_rccx | candidate_copy | 9+9 | 270 | 208,531,935 | 192,263,085 |
| 257 | clean_rccx | controlled_copy | 9+9 | 251 | 104,278,455 | 96,137,037 |

## State preparation

Preparation initializes the accumulator at the canonical point at infinity and applies independent Hadamard gates to both scalar registers.

Its source operation count is exactly `1 + k_bits + ell_bits`, with preparation depth one.

## Identity-stage optimization

All 344 dense/skip-identity resource pairs agree. The selected nonzero reference generators and public keys belong to odd prime-order subgroups. Consequently, power-of-two multiples do not become the identity.

## Extended scalar widths

Extending each scalar register by one bit adds exactly two qubits and quadruples the binary input-domain size. The additional arithmetic workload depends on the selected curve and construction.

The binary-register domain is not an exact uniform subgroup-domain preparation. Increasing register width does not in itself establish discrete logarithm recovery probabilities.

## Visualizations

![full_width_qubit_scaling.png](full_width_qubit_scaling.png)

![full_width_source_operation_scaling.png](full_width_source_operation_scaling.png)

![fixed_width_source_operation_scaling.png](fixed_width_source_operation_scaling.png)

![preparation_overhead.png](preparation_overhead.png)

![composition_savings.png](composition_savings.png)

![extended_width_cost.png](extended_width_cost.png)

![binary_domain_coverage.png](binary_domain_coverage.png)

## Limitations

- Toy prime-field curves only.
- Pre-Fourier oracle resources only.
- No quantum Fourier transform or sampling.
- No discrete logarithm recovery probability estimates.
- No hardware transpilation or routing.
- No Clifford-T synthesis.
- No physical fault-tolerant resource estimates.
- Expanded source depth is a conservative upper bound.
- Large oracle resource counts are derived from integrity-verified component measurements.
- Functional equivalence has been tested on selected small explicitly constructed circuits.
