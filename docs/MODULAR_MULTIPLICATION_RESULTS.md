# Quantum Modular Multiplication — Resource Profiling

## Milestone 8.2.2

### Objective

Extend QARW's cryptographic arithmetic infrastructure by implementing and profiling reversible modulo-17 multiply-accumulate circuits.

### Implementation

The circuit implements the reversible transformation:

    |a,b,c> → |a,b,(c+ab) mod 17>

Both baseline and optimized RCCX architectures use reversible shift-and-add multiplication.

Each circuit contains five modular adder applications, four modular doubling operations, four inverse doubling operations and reversible workspace computation and uncomputation.

### Source Circuit Resources

| Architecture | Qubits | Depth | Operations |
|---|---:|---:|---:|
| Modular doubler | 5 | 44 | 44 |
| Baseline multiplier | 20 | 782 | 802 |
| Optimized RCCX multiplier | 23 | 2792 | 3582 |

### Correctness Validation

Both architectures were exhaustively validated across all 32768 data-register basis states with clean workspace qubits.

Validation includes:

- 9826 valid arithmetic cases across both architectures.
- 65536 total source-circuit basis-state cases.
- 131072 additional fault-tolerant lowering validation cases.
- Input operand preservation.
- Workspace and ancilla restoration.
- Relative-phase preservation.
- Reversible extension and inverse round-trip correctness.
- Baseline and optimized architecture equivalence.
- Independent statevector superposition validation of modular doubling.

### Compiler Benchmark Configuration

- Modulus: 17
- Register width: 5
- Basis gates: U/CX
- Connectivity: unrestricted
- Optimization levels: 0 and 3
- Transpiler seeds: 42, 101, 202, 303, 404
- Qiskit version: 2.1.2
- Multi-seed benchmark runs: 20

### Compiler Results

| Architecture | Level | Depth | CX count |
|---|---:|---:|---:|
| Baseline | 0 | 39831 | 18464 |
| Baseline | 3 | 34479 | 18445 |
| Optimized RCCX | 0 | 32875 | 15796 |
| Optimized RCCX | 3 | 25065 | 14194 |

At optimization level 3, the optimized RCCX architecture reduces circuit depth by 27.30% and CX count by 23.05%.

All five seeds produced identical depth and CX counts within each tested configuration.

### Fault-Tolerant Logical Resources

| Architecture | MCX policy | Logical qubits | T-count | T-depth |
|---|---|---:|---:|---:|
| Baseline | CCX chain | 23 | 25550 | 13039 |
| Baseline | RCCX chain | 23 | 17006 | 10622 |
| Optimized RCCX | CCX chain | 25 | 21230 | 11659 |
| Optimized RCCX | RCCX chain | 25 | 17006 | 10606 |

The maximum observed T-count reduction is 33.44%, while the maximum observed T-depth reduction is 18.66%, relative to baseline CCX-chain lowering.

### Key Findings

- Modular multiplication substantially increases resource requirements relative to modular addition and subtraction.
- RCCX optimization remains effective for composed arithmetic workloads.
- Relative compiler optimization benefits decrease compared with standalone modular addition and subtraction.
- MCX decomposition policy significantly influences fault-tolerant resource estimates.
- Baseline RCCX-chain lowering achieves the same T-count as the manually optimized RCCX architecture while requiring two fewer logical qubits.
- The optimized RCCX architecture achieves a slightly lower T-depth.
- Modular doubling is a candidate for further optimization.

### Regression Validation

- 96 passing tests
- 28 passing subtests
- 15 multiplication-specific tests
- No observed regression failures in the executed suite

The optional Qrisp integration test remains excluded because Qrisp is not installed.

### Limitations

The experiments use a toy finite field and unrestricted compiler connectivity. Physical surface-code estimates are not included.

The modular doubler is implemented using a field-specific reversible permutation and is not designed as a scalable 256-bit arithmetic implementation.

The measured logical resources depend on the selected decomposition policies and do not represent globally optimal Clifford+T resource counts.

### Next Step

Implement reversible modular squaring and modular inversion as the remaining finite-field arithmetic primitives required for elliptic-curve point operations.