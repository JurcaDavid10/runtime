# Parameterized ECC scalar multiplication

## Experimental scope

- Curve configurations: 10
- Architectures: exact_mcx, clean_rccx.
- Compositions: candidate_copy, controlled_copy.
- Stage policies: dense, skip_identity.
- Inversion schedule: factorized.
- Resource configurations: 592.
- Optimization comparisons: 472.

## Resource ranges

- Qubits: 60–262.
- Maximum expanded source operations: 115,851,062.

## Composition optimization

- Qubits saved: 7–19.
- Maximum source-operation reduction: 49.994048%.

## Identity-stage optimization

- Maximum source-operation reduction: 87.501109%.
- This maximum is a deliberately selected low-order-point scenario.
- Identity skipping is based on precomputed classical addends, not quantum scalar values.

## Largest-field full-width results

| Architecture | Composition | Scalar bits | Qubits | Source operations | Depth upper bound |
|---|---|---:|---:|---:|---:|
| clean_rccx | candidate_copy | 9 | 261 | 104,265,953 | 96,131,537 |
| clean_rccx | controlled_copy | 9 | 242 | 52,139,213 | 48,068,513 |
| exact_mcx | candidate_copy | 9 | 249 | 21,118,085 | 15,672,455 |
| exact_mcx | controlled_copy | 9 | 230 | 10,564,217 | 7,837,991 |

## Methodology and limitations

- Point negation was directly measured.
- Translation and scalar multiplication counts were derived using verified hierarchical composition.
- Independent explicit circuit comparisons were performed on selected small fields.
- Expanded source counts are exact within the defined source leaf-gate accounting policy.
- Derived depth values are conservative upper bounds, not exact circuit or hardware depths.
- Source gate counts across different architectures are not normalized logical gate costs.
- No Clifford-T synthesis or hardware routing.
- No physical fault-tolerant resource estimation.
- No extrapolation to production cryptographic curves.

## Visualizations

![full_width_qubit_scaling.png](full_width_qubit_scaling.png)

![full_width_source_operation_scaling.png](full_width_source_operation_scaling.png)

![fixed_width_source_operation_scaling.png](fixed_width_source_operation_scaling.png)

![scalar_width_scaling.png](scalar_width_scaling.png)

![composition_savings.png](composition_savings.png)

![identity_stage_optimization.png](identity_stage_optimization.png)
