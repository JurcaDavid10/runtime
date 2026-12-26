# Parameterized ECC double-scalar multiplication

## Experimental scope

- Curve configurations: 10.
- Resource configurations: 896.
- Optimization comparisons: 1792.
- Architectures: exact_mcx and clean_rccx.
- Compositions: candidate_copy and controlled_copy.
- Stage policies: dense and skip_identity.
- Inversion schedule: factorized.
- Workloads: synthetic same-subgroup, mixed-order and order-two/infinity.

## Resource ranges

- Qubits: 61–272.
- Maximum expanded source operations: 231,702,130.

## Workspace optimization

- Workspace qubits saved: 52–233.
- Maximum workspace qubit reduction: 47.902870%.
- The comparison baseline uses one common accumulator but separate temporary workspaces.
- Expanded source operation counts are unchanged between these workspace allocations.

## Composition and identity-stage optimization

- Maximum controlled-copy source reduction: 49.994040%.
- Maximum identity-stage source reduction: 93.750594%.
- The identity optimization maximum is obtained using a deliberately selected exceptional workload.

## Largest-field full-width results

| Architecture | Composition | k bits | ell bits | Shared qubits | Separate qubits | Qubits saved | Source operations | Depth upper bound |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| clean_rccx | candidate_copy | 9 | 9 | 270 | 503 | 233 | 208,531,916 | 192,263,084 |
| clean_rccx | controlled_copy | 9 | 9 | 251 | 465 | 214 | 104,278,436 | 96,137,036 |
| exact_mcx | candidate_copy | 9 | 9 | 258 | 479 | 221 | 42,236,180 | 31,344,920 |
| exact_mcx | controlled_copy | 9 | 9 | 239 | 441 | 202 | 21,128,444 | 15,675,992 |

## Methodology and limitations

- All double-scalar source counts are derived from verified controlled-translation resources.
- Selected small-field constructions have been independently expanded for accounting validation.
- The separate-workspace baseline was explicitly constructed for selected small-field configurations.
- Derived source depths are conservative upper bounds rather than exact transpiled depths.
- Source operation counts across distinct architectures are not normalized logical costs.
- Same-subgroup base-point pairs are generated using known classical multipliers.
- Identity skipping uses known classical addends, not quantum scalar values.
- Toy prime-field curves only.
- No Clifford-T synthesis or hardware routing.
- No physical fault-tolerant resource estimation.
- No extrapolation to production cryptographic curves.

## Visualizations

![full_width_qubit_scaling.png](full_width_qubit_scaling.png)

![full_width_source_operation_scaling.png](full_width_source_operation_scaling.png)

![fixed_width_source_operation_scaling.png](fixed_width_source_operation_scaling.png)

![symmetric_scalar_width_scaling.png](symmetric_scalar_width_scaling.png)

![shared_workspace_scaling.png](shared_workspace_scaling.png)

![composition_savings.png](composition_savings.png)

![identity_stage_optimization.png](identity_stage_optimization.png)
