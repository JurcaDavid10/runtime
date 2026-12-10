# Quantum Elliptic-Curve Point Addition — Resource Profiling

## Milestone 8.3.1

### Objective

Implement, validate and benchmark reversible elliptic-curve point addition by composing previously developed finite-field arithmetic circuits.

The evaluated elliptic curve is:

    E: y² = x³ + 2x + 2 mod 17

The generator is G = (5, 1), and the group order is 19.

The intended reversible transformation is:

    |P,Q,R> → |P,Q,R XOR F(P,Q)>

For finite points with distinct x-coordinates, F(P,Q) equals the elliptic-curve sum P + Q.

Both input points are preserved, and all intermediate registers are restored to zero.

### Implementation

Two architectures were implemented:

- Baseline arithmetic composition.
- Optimized RCCX arithmetic composition.

Both architectures reuse modular addition, subtraction, multiplication, dedicated squaring and dedicated inversion.

The implementation computes the affine slope, uncomputes its preparation registers, reuses those registers to calculate the output coordinates, copies the result using CNOT gates, and uncomputes the remaining intermediate calculations.

### Source Circuit Resources

| Architecture | Qubits | Depth | Operations |
|---|---:|---:|---:|
| Baseline | 55 | 4624 | 6154 |
| Optimized RCCX | 58 | 26257 | 35066 |

The measured source operation counts match the analytical predictions exactly.

### Correctness Validation

The toy elliptic curve contains 18 finite points and the point at infinity.

All 324 ordered finite-point pairs were evaluated for both architectures.

Of these pairs, 288 have distinct x-coordinates and 36 have equal x-coordinates.

Validation coverage:

- 576 distinct-x point-addition cases.
- 72 equal-x formula extension cases.
- 1296 source-circuit basis-state cases across clean and nonzero output initializations.
- 2592 fault-tolerant lowering validation cases.
- Input point preservation.
- Workspace and ancilla restoration.
- Relative-phase preservation.
- Inverse round-trip correctness.
- Nonzero output-register XOR behavior.
- Architecture equivalence on tested inputs.

Equal-x inputs are validated against the defined arithmetic formula extension, not against the complete elliptic-curve group law.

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
| Baseline | 0 | 305674 | 145050 |
| Baseline | 3 | 263103 | 144194 |
| Optimized RCCX | 0 | 234658 | 120270 |
| Optimized RCCX | 3 | 173396 | 104978 |

All five transpiler seeds produced identical compiled depth and CX counts within each configuration.

### Compiler Optimization Comparison

| Level | Depth reduction | CX reduction | Qubit increase |
|---|---:|---:|---:|
| L0 | 23.23% | 17.08% | 5.45% |
| L3 | 34.10% | 27.20% | 5.45% |

The manually optimized RCCX architecture improves compiled depth and CX count at the expense of three additional qubits.

### Compilation Runtime

The mean L3 transpilation times across the five seeds were:

- Baseline: 78.71 seconds.
- Optimized RCCX: 135.27 seconds.

The optimized RCCX circuit produced substantially lower compiled resource requirements despite requiring more classical compilation time.

Timing measurements depend on the execution environment and are not controlled estimates of algorithmic compilation complexity.

### Fault-Tolerant Logical Resources

| Architecture | MCX policy | Logical qubits | T-count | T-depth |
|---|---|---:|---:|---:|
| Baseline | CCX chain | 58 | 203056 | 104001 |
| Baseline | RCCX chain | 58 | 134464 | 83406 |
| Optimized RCCX | CCX chain | 61 | 158128 | 86908 |
| Optimized RCCX | RCCX chain | 61 | 134464 | 80632 |

### Logical Resource Optimization

| Policy | T-count reduction | T-depth reduction | Qubit increase |
|---|---:|---:|---:|
| CCX chain | 22.13% | 16.44% | 5.17% |
| RCCX chain | 0.00% | 3.33% | 5.17% |

Baseline point addition with RCCX-chain lowering provides the lowest logical qubit requirement while matching the optimized architecture's T-count.

The optimized RCCX architecture with RCCX-chain lowering provides the lowest estimated T-depth.

### Compositional Resource Prediction

The point-addition kernel uses the following arithmetic operations, including inverse applications used for uncomputation:

- Modular addition: 10 applications.
- Modular subtraction: 16 applications.
- Modular multiplication: 4 applications.
- Dedicated modular squaring: 2 applications.
- Dedicated modular inversion: 4 applications.
- Output CNOT gates: 10 applications.

The analytical T-count is:

    T_ECadd = 10*T_add + 16*T_sub + 4*T_mul
              + 2*T_square + 4*T_inv

| Architecture | Policy | Predicted | Measured | Error |
|---|---|---:|---:|---:|
| Baseline | CCX chain | 203056 | 203056 | 0% |
| Baseline | RCCX chain | 134464 | 134464 | 0% |
| Optimized RCCX | CCX chain | 158128 | 158128 | 0% |
| Optimized RCCX | RCCX chain | 134464 | 134464 | 0% |

All four compositional predictions match the measured T-counts exactly.

This validates the consistency of additive resource accounting under the selected decomposition methodology without additional cross-component T-gate optimization.

### Arithmetic Bottleneck Analysis

The following contributions apply to both architectures under RCCX-chain lowering.

| Arithmetic component | Applications | Total T-count | Contribution |
|---|---:|---:|---:|
| Multiplication | 4 | 68024 | 50.59% |
| Subtraction | 16 | 27392 | 20.37% |
| Addition | 10 | 17120 | 12.73% |
| Inversion | 4 | 15032 | 11.18% |
| Squaring | 2 | 6896 | 5.13% |
| Total | 36 | 134464 | 100% |

Modular multiplication is the largest T-count contributor in the evaluated point-addition architecture.

This finding provides a quantitative basis for prioritizing further arithmetic optimization.

### Key Findings

- Previously validated finite-field arithmetic circuits can be composed into a reversible elliptic-curve point-addition kernel.
- Arithmetic-level RCCX optimization remains beneficial when composing larger cryptographic circuits.
- The optimized architecture reduces compiled L3 depth by 34.10% and CX count by 27.20%.
- Compositional T-count estimation reproduces all four measured logical T-counts.
- Modular multiplication accounts for approximately half of the total T-count under RCCX-chain lowering.
- Compiler runtime, compiled circuit efficiency, logical qubits and logical T-depth represent distinct optimization objectives.
- Phase-aware monomial validation enables correctness testing of the evaluated large reversible circuits without allocating full statevectors.

### Regression Validation

- 171 passing tests.
- 28 passing subtests.
- 17 point-addition-specific tests.
- No observed regression failures in the executed suite.

The optional Qrisp integration test remains excluded.

### Limitations

The current circuit implements the affine addition formula for finite elliptic-curve points with distinct x-coordinates.

Equal-x inputs are handled through a reversible arithmetic extension and do not yet implement point doubling or addition to the point at infinity.

The current output is an out-of-place XOR encoding of the computed coordinates, rather than an in-place elliptic-curve group transformation.

Validation covers all ordered finite on-curve point pairs for two output-register initializations, rather than every possible 30-bit data-register encoding.

The underlying arithmetic includes toy-field-specific lookup and permutation constructions. Consequently, the resource measurements and arithmetic bottleneck distribution cannot be directly extrapolated to secp256k1.

Hardware-constrained compilation, physical surface-code resource estimation and globally optimal Clifford+T synthesis remain outside the scope of this benchmark.

### Next Step

Implement and benchmark reversible elliptic-curve point doubling, followed by complete group arithmetic with explicit point-at-infinity and exceptional-case handling.