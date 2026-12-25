# QARW Parameterized Modular Arithmetic Resource Report

## Experimental coverage

- 90 source configurations.
- 180 validated logical resource configurations.
- 72 additional inverse component profiles.
- 36 verified hierarchical inversion configurations.

## Comparison coverage

- architecture comparisons: 90.
- policy comparisons: 90.
- squaring comparisons: 36.
- same width comparisons: 40.
- inversion relative costs: 36.

## Architecture and decomposition observations

- Clean RCCX T-count equality across policies: 45/45.
- Architecture T-count equality under RCCX-chain: 45/45.

Equality of T-count does not imply equality of every resource metric.

## Largest tested field: modulus 257

| Operation | Architecture | Policy | Qubits | T-count | T-depth LB | T-depth UB |
|---|---|---|---:|---:|---:|---:|
| addition | exact_mcx | ccx_chain | 31 | 20272 | 10282 | 10282 |
| addition | exact_mcx | rccx_chain | 31 | 12868 | 7540 | 7540 |
| addition | clean_rccx | ccx_chain | 31 | 12868 | 7540 | 7540 |
| addition | clean_rccx | rccx_chain | 31 | 12868 | 7540 | 7540 |
| subtraction | exact_mcx | ccx_chain | 31 | 20272 | 10278 | 10278 |
| subtraction | exact_mcx | rccx_chain | 31 | 12868 | 7539 | 7539 |
| subtraction | clean_rccx | ccx_chain | 31 | 12868 | 7539 | 7539 |
| subtraction | clean_rccx | rccx_chain | 31 | 12868 | 7539 | 7539 |
| multiplication | exact_mcx | ccx_chain | 43 | 274568 | 138960 | 138960 |
| multiplication | exact_mcx | rccx_chain | 43 | 170840 | 98124 | 98124 |
| multiplication | clean_rccx | ccx_chain | 43 | 170840 | 98124 | 98124 |
| multiplication | clean_rccx | rccx_chain | 43 | 170840 | 98124 | 98124 |
| squaring | exact_mcx | ccx_chain | 32 | 139916 | 70912 | 70912 |
| squaring | exact_mcx | rccx_chain | 32 | 87824 | 51118 | 51118 |
| squaring | clean_rccx | ccx_chain | 32 | 87824 | 51118 | 51118 |
| squaring | clean_rccx | rccx_chain | 32 | 87824 | 51118 | 51118 |
| inversion | exact_mcx | ccx_chain | 124 | 3606232 | 138960 | 1826514 |
| inversion | exact_mcx | rccx_chain | 124 | 2254576 | 98124 | 1304389 |
| inversion | clean_rccx | ccx_chain | 124 | 2254576 | 98124 | 1304389 |
| inversion | clean_rccx | rccx_chain | 124 | 2254576 | 98124 | 1304389 |

## Execution telemetry

- Total worker runtime: 279.741 seconds.
- Maximum observed worker RSS: 392.78 MiB.

Worker measurements describe the original classical benchmarking session.
They are not quantum execution times or physical quantum memory estimates.

## Methodology and limitations

- Direct logical counts use exact supported Clifford+T gate definitions.
- Hierarchical inversion counts are reconstructed from verified components.
- Inversion T-depth is reported as lower and upper bounds.
- Comparisons use matched moduli, operations, architectures and policies.
- Primary curves cover field widths from three to nine bits.
- Same-width controls distinguish modulus-dependent construction costs.
- Logical resources are not physical fault-tolerant resource estimates.
- The arithmetic is validated for a bounded toy-field catalog.
- No extrapolation to cryptographic-scale curves is performed.
