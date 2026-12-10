# Quantum Elliptic-Curve Point Doubling — Resource Profiling

## Milestone 8.3.2

### Objective

Implement, validate and benchmark reversible elliptic-curve point doubling using previously developed finite-field arithmetic circuits.

The evaluated elliptic curve is:

    E: y² = x³ + 2x + 2 mod 17

The generator is G = (5, 1), and the group order is 19.

The intended reversible transformation is:

    |P,R,0> → |P,R XOR F(P),0>

For valid finite points, F(P) equals 2P.

The input point is preserved, and all intermediate registers are restored to zero.

### Implementation

Two architectures were implemented:

- Baseline arithmetic composition.
- Optimized RCCX arithmetic composition.

Both architectures reuse modular addition, subtraction, multiplication, dedicated squaring and dedicated inversion.

The affine doubling formulas are:

    lambda = (3*x1² + 2) * inverse(2*y1) mod 17

    x3 = lambda² - 2*x1 mod 17

    y3 = lambda * (x1 - x3) - y1 mod 17

The implementation uses compute–uncompute operations and workspace reuse to minimize the number of simultaneously allocated intermediate registers.

### Source Circuit Resources

| Architecture | Qubits | Depth | Operations |
|---|---:|---:|---:|
| Baseline | 45 | 6552 | 7566 |
| Optimized RCCX | 48 | 32455 | 43150 |

The measured source operation counts match the analytical predictions exactly.

### Correctness Validation

All 18 finite points on the evaluated elliptic curve have nonzero y-coordinates. Consequently, the doubling denominator is nonzero for every valid finite point.

Validation coverage:

- 36 valid finite-point doubling cases across both architectures.
- 289 finite-field coordinate pairs per architecture.
- 34 zero-denominator formula extension cases.
- 1156 source-circuit basis-state cases across clean and nonzero output initializations.
- 2312 fault-tolerant lowering validation cases.
- Input point preservation.
- Workspace and ancilla restoration.
- Relative-phase preservation.
- Inverse round-trip correctness.
- Nonzero output-register XOR behavior.
- Architecture equivalence on tested inputs.

Off-curve coordinate pairs are validated against the defined arithmetic formula extension rather than the elliptic-curve group law.

### Compiler Benchmark Configuration

- Modulus: 17
- Curve coefficients: a = 2, b = 2
- Group order: 19
- Coordinate register width: 5
- Basis gates: U/CX
- Connectivity: unrestricted
- Optimization levels: 0 and 3
- Transpiler seeds: 42, 101, 202, 303, 404
- Qiskit version: 2.1.2
- Compiler benchmark runs: 20

### Compiler Results

| Architecture | Level | Depth | CX count |
|---|---:|---:|---:|
| Baseline | 0 | 384727 | 182040 |
| Baseline | 3 | 330268 | 180712 |
| Optimized RCCX | 0 | 295513 | 150550 |
| Optimized RCCX | 3 | 216241 | 130511 |

All five transpiler seeds produced identical depth and CX counts within each evaluated configuration.

### Compiler Optimization Comparison

| Level | Depth reduction | CX reduction | Qubit increase |
|---|---:|---:|---:|
| L0 | 23.19% | 17.30% | 6.67% |
| L3 | 34.53% | 27.78% | 6.67% |

The manually optimized RCCX architecture improves compiled resources at the expense of three additional qubits.

### Compilation Runtime

Mean L3 transpilation times:

| Workload | Baseline | Optimized RCCX |
|---|---:|---:|
| Point addition | 78.71 s | 135.27 s |
| Point doubling | 139.30 s | 85.54 s |

For point doubling, the optimized RCCX architecture reduced mean compilation runtime by approximately 38.60%.

For point addition, the optimized architecture required longer compilation times.

These results demonstrate that compiler runtime and resulting quantum circuit efficiency are distinct optimization objectives.

Timing measurements are environment-dependent and do not establish controlled estimates of algorithmic compilation complexity.

### Fault-Tolerant Logical Resources

| Architecture | MCX policy | Logical qubits | T-count | T-depth |
|---|---|---:|---:|---:|
| Baseline | CCX chain | 48 | 255920 | 131087 |
| Baseline | RCCX chain | 48 | 168896 | 104546 |
| Optimized RCCX | CCX chain | 51 | 200624 | 109715 |
| Optimized RCCX | RCCX chain | 51 | 168896 | 101003 |

### Logical Resource Optimization

| Policy | T-count reduction | T-depth reduction | Qubit increase |
|---|---:|---:|---:|
| CCX chain | 21.61% | 16.30% | 6.25% |
| RCCX chain | 0.00% | 3.39% | 6.25% |

Baseline point doubling with RCCX-chain lowering provides the lowest logical qubit requirement while matching the optimized architecture's T-count.

The optimized RCCX architecture with RCCX-chain lowering provides the lowest estimated T-depth.

### Compositional Resource Prediction

The point-doubling kernel uses the following arithmetic operations, including inverse applications used for uncomputation:

- Modular addition: 22 applications.
- Modular subtraction: 8 applications.
- Modular multiplication: 4 applications.
- Dedicated modular squaring: 10 applications.
- Dedicated modular inversion: 4 applications.
- Standalone X gates: 4 applications.
- Output CNOT gates: 10 applications.

The analytical T-count is:

    T_ECdouble = 22*T_add + 8*T_sub + 4*T_mul
                 + 10*T_square + 4*T_inv

Standalone X and CNOT gates contribute zero T gates.

| Architecture | Policy | Predicted | Measured | Error |
|---|---|---:|---:|---:|
| Baseline | CCX chain | 255920 | 255920 | 0% |
| Baseline | RCCX chain | 168896 | 168896 | 0% |
| Optimized RCCX | CCX chain | 200624 | 200624 | 0% |
| Optimized RCCX | RCCX chain | 168896 | 168896 | 0% |

All four compositional predictions match the measured T-counts exactly.

The project has now confirmed 12 compositional T-count predictions across arithmetic-based inversion, EC point addition and EC point doubling.

The exact agreement validates consistent additive resource accounting under the selected decomposition methodology without additional cross-component T-gate optimization.

### Arithmetic Bottleneck Analysis

The following contributions apply to both architectures under RCCX-chain lowering.

| Arithmetic component | Applications | Total T-count | Contribution |
|---|---:|---:|---:|
| Multiplication | 4 | 68024 | 40.28% |
| Addition | 22 | 37664 | 22.30% |
| Squaring | 10 | 34480 | 20.41% |
| Inversion | 4 | 15032 | 8.90% |
| Subtraction | 8 | 13696 | 8.11% |
| Total | 48 | 168896 | 100% |

Modular multiplication remains the largest individual T-count contributor.

However, repeated modular squaring and addition significantly increase the total cost of the selected point-doubling implementation compared with point addition.

### EC Point Addition versus Point Doubling

| Resource | Addition | Doubling |
|---|---:|---:|
| Baseline source qubits | 55 | 45 |
| Optimized source qubits | 58 | 48 |
| Baseline L3 depth | 263103 | 330268 |
| Optimized L3 depth | 173396 | 216241 |
| Baseline L3 CX count | 144194 | 180712 |
| Optimized L3 CX count | 104978 | 130511 |
| T-count under RCCX-chain lowering | 134464 | 168896 |
| Baseline logical qubits | 58 | 48 |
| Optimized logical qubits | 61 | 51 |
| Optimized RCCX-chain T-depth | 80632 | 101003 |

The doubling architecture requires ten fewer qubits but 25.61% more T gates under RCCX-chain lowering.

The additional 34432 T gates are explained by differences in arithmetic usage:

| Arithmetic component | Additional T gates |
|---|---:|
| Addition | +20544 |
| Subtraction | -13696 |
| Multiplication | 0 |
| Squaring | +27584 |
| Inversion | 0 |
| Total | +34432 |

This is a property of the evaluated circuit architectures rather than an inherent complexity relationship between elliptic-curve addition and doubling.

### Key Findings

- Both affine point addition and point doubling are implemented using composed reversible finite-field arithmetic.
- The RCCX architecture reduces point-doubling L3 depth by 34.53% and CX count by 27.78%.
- The selected point-doubling implementation requires fewer logical qubits but more T gates than point addition.
- All four point-doubling compositional T-count predictions match measured resources.
- Multiplication remains the largest T-count contributor.
- Repeated squaring is responsible for most of the net T-count increase relative to point addition.
- Workspace reuse creates measurable space–time trade-offs.
- Compiler runtime and resulting circuit efficiency must be considered separately.

### Regression Validation

- 188 passing tests.
- 28 passing subtests.
- 17 point-doubling-specific tests.
- No observed regression failures in the executed suite.

The optional Qrisp integration test remains excluded.

### Limitations

The current circuit supports valid finite points on the evaluated toy elliptic curve.

The point at infinity is not yet encoded.

Zero-denominator inputs outside the valid curve domain are handled through the defined reversible arithmetic extension.

The implementation uses an out-of-place XOR output rather than an in-place elliptic-curve group transformation.

Validation covers all valid finite-field coordinate pairs for two output-register initializations, rather than every possible data-register encoding.

The underlying arithmetic includes toy-field-specific lookup and permutation constructions. Resource measurements cannot be directly extrapolated to secp256k1.

Hardware-constrained compilation, physical surface-code resource estimation and globally optimal Clifford+T synthesis remain outside the scope of this benchmark.

### Next Step

Implement complete reversible elliptic-curve group arithmetic with explicit point-at-infinity encoding, exceptional-case handling, coherent operation selection and clean workspace restoration.