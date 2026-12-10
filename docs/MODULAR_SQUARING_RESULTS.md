# Quantum Modular Squaring — Resource Profiling

## Milestone 8.2.3

### Objective

Implement and compare general-purpose and specialized reversible modular squaring circuits over the finite field F17.

The intended reversible transformation is:

    |a,c> → |a,(c+a²) mod 17>

### Implementation

Four circuit architectures were implemented:

- Multiplier-based baseline.
- Multiplier-based optimized RCCX.
- Dedicated baseline.
- Dedicated optimized RCCX.

Multiplier-based squaring reuses the previously validated modular multiplier with a coherently computed auxiliary operand.

Dedicated squaring uses a reversible lookup circuit to compute the modular square, applies one modular addition, and uncomputes the temporary workspace.

### Source Circuit Resources

| Architecture | Qubits | Depth | Operations |
|---|---:|---:|---:|
| Square lookup component | 10 | 28 | 28 |
| Multiplier baseline | 20 | 784 | 812 |
| Multiplier RCCX | 23 | 2794 | 3592 |
| Dedicated baseline | 15 | 132 | 136 |
| Dedicated RCCX | 18 | 534 | 692 |

### Correctness Validation

All four architectures passed exhaustive phase-aware validation.

- 1156 valid arithmetic cases.
- 4096 source-circuit basis-state cases.
- 8192 fault-tolerant lowering validation cases.
- Input operand preservation.
- Workspace and ancilla restoration.
- Relative-phase preservation.
- Inverse round-trip correctness.
- Reversible extension validation.
- Architecture equivalence on valid finite-field inputs.
- Independent statevector superposition validation of the square lookup.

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
| Multiplier baseline | 0 | 39999 | 18552 |
| Multiplier baseline | 3 | 34689 | 18552 |
| Multiplier RCCX | 0 | 33568 | 16182 |
| Multiplier RCCX | 3 | 26110 | 14712 |
| Dedicated baseline | 0 | 7527 | 3440 |
| Dedicated baseline | 3 | 5886 | 3154 |
| Dedicated RCCX | 0 | 6228 | 2968 |
| Dedicated RCCX | 3 | 4174 | 2394 |

All five transpiler seeds produced identical depth and CX counts within each configuration.

### Fault-Tolerant Logical Resources

| Architecture | MCX policy | Logical qubits | T-count | T-depth |
|---|---|---:|---:|---:|
| Multiplier baseline | CCX chain | 23 | 25550 | 13039 |
| Multiplier baseline | RCCX chain | 23 | 17006 | 10622 |
| Multiplier RCCX | CCX chain | 25 | 21230 | 11659 |
| Multiplier RCCX | RCCX chain | 25 | 17006 | 10606 |
| Dedicated baseline | CCX chain | 18 | 5320 | 2724 |
| Dedicated baseline | RCCX chain | 18 | 3448 | 2118 |
| Dedicated RCCX | CCX chain | 21 | 4456 | 2334 |
| Dedicated RCCX | RCCX chain | 21 | 3448 | 2028 |

### Algorithm Specialization — Compiler Savings

The dedicated implementation was compared with multiplier-based squaring while holding the architecture variant constant.

| Variant | Level | Depth reduction | CX reduction | Qubit reduction |
|---|---:|---:|---:|---:|
| Baseline | 0 | 81.18% | 81.46% | 25.00% |
| Baseline | 3 | 83.03% | 83.00% | 25.00% |
| RCCX | 0 | 81.45% | 81.66% | 21.74% |
| RCCX | 3 | 84.01% | 83.73% | 21.74% |

### Algorithm Specialization — Logical Resource Savings

| Variant | Policy | T-count reduction | T-depth reduction | Qubit reduction |
|---|---|---:|---:|---:|
| Baseline | CCX chain | 79.18% | 79.11% | 21.74% |
| Baseline | RCCX chain | 79.72% | 80.06% | 21.74% |
| RCCX | CCX chain | 79.01% | 79.98% | 16.00% |
| RCCX | RCCX chain | 79.72% | 80.88% | 16.00% |

### Key Findings

- Dedicated modular squaring substantially reduces compiled and logical resource requirements relative to multiplier-based squaring.
- Algorithm specialization and circuit architecture optimization provide distinct resource savings.
- The dedicated RCCX architecture achieves the lowest compiled depth and CX count among the tested squaring circuits.
- Dedicated baseline squaring with RCCX-chain lowering minimizes logical qubits.
- Dedicated baseline and optimized RCCX architectures achieve the same T-count under RCCX-chain lowering.
- Dedicated squaring requires approximately twice the T-count of modular addition under RCCX-chain lowering.
- The best architecture depends on the selected optimization objective.

### Regression Validation

- 123 passing tests.
- 28 passing subtests.
- 27 squaring-specific tests.
- No observed regression failures in the executed suite.

The optional Qrisp integration test remains excluded.

### Limitations

The dedicated square lookup is specific to the toy finite field F17. Its measured resource savings cannot be generalized directly to 256-bit cryptographic fields.

The resource estimates depend on the selected compiler configuration and decomposition policies.

Hardware-constrained compilation, physical surface-code resource estimation, and globally optimal Clifford+T synthesis are outside the scope of this benchmark.

### Next Step

Implement reversible modular inversion as the final finite-field arithmetic primitive before proceeding to quantum elliptic-curve point addition and doubling.