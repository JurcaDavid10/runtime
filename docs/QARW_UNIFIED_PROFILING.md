# QARW Unified Compiler Profiling Framework

## 1. Scope

Milestone 9.2 introduces a reusable profiling interface
within the installable q8s.runtime package.

The integration layer reuses existing circuit resource
profiling, compiler analysis, stage identification and
QProv provenance implementations.

Existing standalone cryptographic experiments,
benchmark runners, scientific datasets and literature
benchmarking artifacts remain unchanged.

## 2. Public API

The integration package is:

    q8s.runtime.qarw

Public interfaces:

- CompilationConfig
- CouplingTopology
- ProfilingResult
- ProfileStudyResult
- profile_circuit
- build_compilation_matrix
- compilation_configuration_id
- profile_configurations
- analyze_profiling_study

## 3. Single-circuit profiling

Example:

    from qiskit import QuantumCircuit
    from q8s.runtime.qarw import (
        CompilationConfig,
        profile_circuit,
    )

    circuit = QuantumCircuit(3)
    circuit.h(0)
    circuit.cx(0, 1)

    result = profile_circuit(
        circuit,
        CompilationConfig(
            optimization_level=3,
            basis_gates=("u", "cx"),
            seed_transpiler=42,
        ),
    )

    print(result.output_metrics)
    print(result.to_json())

The profiling result preserves source and transpiled
circuit metrics, compiler pass history, compiler
bottleneck statistics and QProv provenance.

The live transpiled circuit remains accessible through
the compiled_circuit attribute.

JSON serialization excludes the live circuit object.

No quantum circuit execution or explicit MLflow
publication is requested by the profiling function.

Existing externally enabled autologging integrations
may still instrument compiler operations.

## 4. Hardware topology configuration

CouplingTopology describes abstract directed qubit
connectivity.

The explicitly declared topology width is preserved,
including qubits without incident edges.

Topology edges are validated and are not implicitly
symmetrized.

Topology-constrained compilation optionally accepts
an initial logical-to-physical qubit layout.

Effective initial and final layout information is
recorded using Qiskit's transpilation layout interface.

The topology is not treated as a calibrated quantum
computer or a physical fault-tolerant resource model.

## 5. Multi-configuration profiling

The compilation matrix supports combinations of:

- Compiler optimization levels.
- Gate basis sets.
- Abstract coupling topologies.
- Compiler seeds.

Individual CompilationConfig objects additionally
support explicit initial layouts.

Configuration identities are deterministic SHA-256
digests of canonical configuration representations.

The ordered configuration plan has an independent
SHA-256 identity.

This plan identity describes the configuration list,
not the input circuit or complete measured result.

Profiling studies execute sequentially and retain
structured records rather than every live compiled
circuit.

Duplicate configurations are rejected.

The default study limit is 64 configurations.

This limit bounds configuration count, but does not
constitute an individual circuit memory guard.

By default, profiling failures propagate to the caller.
An optional record policy preserves ordinary failures
without assigning fabricated resource metrics.

MemoryError is never suppressed.

## 6. Matched compiler comparisons

Consolidated analysis verifies configuration identities,
configuration plan identity, record ordering, input
metric consistency and compiler provenance metrics.

Numerical structural comparisons require one changed
configuration dimension and a shared explicit seed.

Supported controlled comparison dimensions include:

- Optimization level.
- Abstract hardware topology.
- Initial layout.

Different gate bases remain descriptively comparable,
but do not authorize numerical improvement ratios
through this comparison policy.

Timing improvement comparisons are not performed.

Failed configurations remain explicitly unavailable
for numerical comparison.

Multiple simultaneous configuration changes are not
treated as isolated single-factor effects.

## 7. Multi-seed analysis

Seed groups retain all compiler settings except the seed.

The analysis computes observed structural metric minima,
maxima, means, medians and population standard deviations.

Unseeded configurations are excluded from seeded
stability statistics.

Incomplete or insufficient seed coverage is preserved.

Timing statistics remain separate from structural
resource statistics.

Reported stability is conditional on the tested circuit,
configurations, compiler version and selected seeds.

It is not a universal determinism or statistical
significance claim.

## 8. Verified demonstration study

Validation environment:

- Apple Silicon macOS.
- Python 3.10.22.
- Qiskit 2.1.2.

A four-qubit demonstration circuit was profiled under:

- Four optimization levels.
- Two gate basis sets.
- Two topology conditions.
- Two compiler seeds: 42 and 101.

Results:

- 32 completed configurations.
- Zero failed configurations.
- 16 observed stable seed groups.
- 80 matched single-factor comparisons.
- 48 optimization-level comparisons.
- 16 topology comparisons.
- 16 contextual gate-basis comparisons.
- 64 authorized numerical structural comparisons.
- Zero timing improvement comparisons.

Configuration plan SHA-256:

90b0a1c0729772079232dd96f22ea720f26413cf7b1378b4ffb855b5ed8749b8

This demonstration is a bounded compiler profiling
study and does not establish cryptographic-scale
performance or physical hardware execution costs.

## 9. Validation

Dedicated integration tests:

- Core profiling interface: 37 passed.
- Topology-aware profiling: 32 passed.
- Multi-configuration studies: 27 passed.
- Consolidated study analysis: 17 passed.

Total dedicated tests: 113 passed.

Combined compatibility regression, including existing
resource profiler, compiler analysis and compiler
visualization tests: 123 passed.

No test failures.

One existing dependency deprecation warning.

## 10. Scope of the original profiling milestone

Milestone 9.2 established compatible Qiskit circuit
profiling and controlled compiler configuration studies.

The unified command-line interface was subsequently
introduced in Milestone 9.3.

Logical fault-tolerant resource estimation and
conditional physical resource estimation were
integrated in Milestone 9.4.

See:

- [QARW command-line interface](QARW_CLI.md)
- [Unified resource estimation](QARW_UNIFIED_RESOURCES.md)

Consolidated scientific reporting and explicit,
verified MLflow study publication are integrated
in Milestone 9.5.

See [Scientific Reporting and Verified MLflow Publication](QARW_REPORTING_MLFLOW.md).

Previously verified scientific experiments and
literature benchmarking datasets remain independent
and unchanged.

Milestone 9.2 is complete within this defined scope.
