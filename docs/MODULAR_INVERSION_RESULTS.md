# Quantum Modular Inversion — Resource Profiling

## Milestone 8.2.4

### Objective

Implement and compare reversible arithmetic-based and dedicated modular inversion circuits over the finite field F17.

The intended reversible transformation is:

    |a,c> → |a,(c+f(a)) mod 17>

For nonzero field elements, f(a) is the multiplicative inverse of a. For zero, f(0)=0 is a circuit convention rather than a mathematical inverse.

### Implementation

Four circuit architectures were implemented:

- Arithmetic-based baseline.
- Arithmetic-based optimized RCCX.
- Dedicated baseline.
- Dedicated optimized RCCX.

Arithmetic-based inversion uses Fermat's little theorem to compute a^15 mod 17. The exponentiation chain computes a^2, a^3, a^6 and a^12 before accumulating a^15 into the output register and uncomputing all intermediate powers.

Dedicated inversion computes the inverse through a reversible lookup, applies modular addition, and uncomputes the lookup workspace.

### Source Circuit Resources

| Architecture | Qubits | Depth | Operations |
|---|---:|---:|---:|
| Inverse lookup | 10 | 33 | 33 |
| Arithmetic baseline | 35 | 2762 | 3222 |
| Arithmetic RCCX | 38 | 11205 | 14898 |
| Dedicated baseline | 15 | 142 | 146 |
| Dedicated RCCX | 18 | 544 | 702 |

### Correctness Validation

All four architectures passed exhaustive phase-aware validation.

- 1088 valid nonzero inversion cases.
- 68 zero-input convention cases.
- 4096 source-circuit basis-state cases.
- 8192 fault-tolerant lowering validation cases.
- Input operand preservation.
- Intermediate register and ancilla restoration.
- Relative-phase preservation.
- Inverse round-trip correctness.
- Reversible extension validation.
- Architecture equivalence on valid field encodings.
- Independent statevector superposition validation of the inverse lookup.

### Compiler Benchmark Configuration

- Modulus: 17
- Register width: 5
- Basis gates: U/CX
- Connectivity: unrestricted
- Optimization levels: 0 and 3
- Transpiler seeds: 42, 101, 202, 303, 404
- Qiskit version: 2.1.2
- Compiler benchmark runs: 40

### Compiler Results

| Architecture | Level | Depth | CX count |
|---|---:|---:|---:|
| Arithmetic baseline | 0 | 166354 | 77624 |
| Arithmetic baseline | 3 | 142656 | 77064 |
| Arithmetic RCCX | 0 | 129649 | 62100 |
| Arithmetic RCCX | 3 | 90575 | 52515 |
| Dedicated baseline | 0 | 8212 | 3738 |
| Dedicated baseline | 3 | 6295 | 3365 |
| Dedicated RCCX | 0 | 6936 | 3258 |
| Dedicated RCCX | 3 | 4580 | 2588 |

All five transpiler seeds produced identical depth and CX counts within each evaluated configuration.

### Fault-Tolerant Logical Resources

| Architecture | MCX policy | Logical qubits | T-count | T-depth |
|---|---|---:|---:|---:|
| Arithmetic baseline | CCX chain | 38 | 108570 | 55458 |
| Arithmetic baseline | RCCX chain | 38 | 71706 | 44563 |
| Arithmetic RCCX | CCX chain | 41 | 90426 | 48973 |
| Arithmetic RCCX | RCCX chain | 41 | 71706 | 43970 |
| Dedicated baseline | CCX chain | 18 | 5810 | 2974 |
| Dedicated baseline | RCCX chain | 18 | 3758 | 2308 |
| Dedicated RCCX | CCX chain | 21 | 4946 | 2584 |
| Dedicated RCCX | RCCX chain | 21 | 3758 | 2218 |

### Algorithm Specialization — Compiler Savings

| Variant | Level | Depth reduction | CX reduction | Qubit reduction |
|---|---:|---:|---:|---:|
| Baseline | 0 | 95.06% | 95.18% | 57.14% |
| Baseline | 3 | 95.59% | 95.63% | 57.14% |
| RCCX | 0 | 94.65% | 94.75% | 52.63% |
| RCCX | 3 | 94.94% | 95.07% | 52.63% |

### Algorithm Specialization — Logical Resource Savings

| Variant | Policy | T-count reduction | T-depth reduction | Qubit reduction |
|---|---|---:|---:|---:|
| Baseline | CCX chain | 94.65% | 94.64% | 52.63% |
| Baseline | RCCX chain | 94.76% | 94.82% | 52.63% |
| RCCX | CCX chain | 94.53% | 94.72% | 48.78% |
| RCCX | RCCX chain | 94.76% | 94.96% | 48.78% |

### Compositional Resource Prediction

Arithmetic-based inversion contains six squaring applications and three multiplication applications, including inverse operations used for uncomputation.

The predicted T-count is:

    T_inversion = 6 * T_squaring + 3 * T_multiplication

| Architecture | Policy | Predicted | Measured | Error |
|---|---|---:|---:|---:|
| Baseline | CCX chain | 108570 | 108570 | 0% |
| Baseline | RCCX chain | 71706 | 71706 | 0% |
| Optimized RCCX | CCX chain | 90426 | 90426 | 0% |
| Optimized RCCX | RCCX chain | 71706 | 71706 | 0% |

All four analytical predictions match the experimental measurements exactly under the evaluated decomposition methodology.

This supports compositional T-count estimation for larger arithmetic workloads when decomposition policies remain consistent and no additional cross-component T-gate optimization is applied.

T-depth and logical qubit requirements require separate consideration of register dependencies, scheduling and workspace reuse.

### Key Findings

- Arithmetic-based inversion is the most expensive finite-field arithmetic workload evaluated so far.
- Dedicated inversion achieves approximately 95% reductions in several compiled and logical resource metrics.
- Dedicated baseline and optimized RCCX architectures achieve the same T-count under RCCX-chain lowering.
- Dedicated baseline inversion minimizes logical qubits among the evaluated inversion designs.
- Analytical T-count predictions match measured values in all four arithmetic inversion configurations.
- Algorithm selection, circuit architecture and decomposition policies significantly influence quantum resource requirements.

### Regression Validation

- 154 passing tests.
- 28 passing subtests.
- 31 inversion-specific tests.
- No observed regression failures in the executed suite.

The optional Qrisp integration test remains excluded.

### Limitations

The dedicated inverse lookup is specific to the toy finite field F17.

The arithmetic-based implementation also uses toy-field-specific squaring and multiplication components and is not a fully scalable 256-bit inversion algorithm.

The resource measurements cannot be directly extrapolated to secp256k1.

Zero-input handling is a reversible circuit convention and does not eliminate the need to handle exceptional elliptic-curve point operations.

Hardware-constrained compilation, physical surface-code resource estimation and globally optimal Clifford+T synthesis are outside the scope of this benchmark.

### Next Step

Compose the validated finite-field arithmetic primitives into reversible elliptic-curve point addition and point doubling circuits.