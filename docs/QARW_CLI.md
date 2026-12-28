# QARW Command-Line Interface

## 1. Overview

QARW provides a unified command-line interface for
profiling supported Qiskit quantum circuits and performing
controlled compiler configuration studies.

The interface reuses the existing QARW compiler profiling,
provenance and matched comparison implementations.

## 2. Installation

From the QARW repository root:

    python -m pip install -e ".[qiskit,matplotlib]"

For an existing development environment containing the
required dependencies:

    python -m pip install -e . \
        --no-deps \
        --no-build-isolation

The validated development environment uses:

- Python 3.10.22.
- Qiskit 2.1.2.
- Qiskit Aer 0.17.2.
- MLflow 3.17.2.
- Matplotlib 3.10.9.

Verify the installation:

    qarw --version
    qarw --help

The CLI can also be accessed using:

    python -m q8s.runtime.qarw --help

The CLI version follows the q8s.runtime package version,
currently 0.3.0.

## 3. Supported circuit input formats

- OpenQASM 2 files with the .qasm extension.
- Trusted local Qiskit QPY files with the .qpy extension.

QPY input must contain exactly one QuantumCircuit.

External OpenQASM include directories are not enabled.

OpenQASM 3 input is outside the current supported scope.

Each loaded source file is associated with its filename,
format, raw byte count and SHA-256 digest.

## 4. Example quantum circuit

Create an example.qasm file:

    OPENQASM 2.0;
    include "qelib1.inc";
    qreg q[3];
    h q[0];
    cx q[0],q[1];
    ccx q[0],q[1],q[2];

## 5. Single-profile configuration

Create profile.json:

    {
      "schema_version": 1,
      "kind": "profile",
      "configuration": {
        "optimization_level": 3,
        "basis_gates": ["u", "cx"],
        "seed_transpiler": 42
      }
    }

Validate the inputs:

    qarw validate \
        --circuit example.qasm \
        --config profile.json

Run profiling:

    qarw profile \
        --circuit example.qasm \
        --config profile.json \
        --output profile_result.json

Validation checks input loading, JSON configuration
structure and basic topology compatibility.

It does not compile the circuit or guarantee that
the requested target basis is supported by Qiskit.

## 6. Multi-configuration studies

Create study.json:

    {
      "schema_version": 1,
      "kind": "study",
      "matrix": {
        "optimization_levels": [0, 1, 2, 3],
        "basis_gate_sets": [
          ["u", "cx"],
          ["rz", "sx", "x", "cx"]
        ],
        "seeds": [42, 101]
      },
      "max_configurations": 64,
      "on_error": "raise"
    }

Execute the study:

    qarw study \
        --circuit example.qasm \
        --config study.json \
        --output study_result.json

This configuration matrix defines 16 profiling runs.

The default study limit is 64 configurations.

The study limit does not constitute a circuit memory
guard.

Studies execute sequentially.

The output includes matched structural comparisons
and multi-seed statistics.

## 7. Explicit topology configuration

A single configuration may include:

    {
      "optimization_level": 3,
      "basis_gates": ["u", "cx"],
      "seed_transpiler": 42,
      "topology": {
        "num_qubits": 3,
        "edges": [
          [0, 1],
          [1, 0],
          [1, 2],
          [2, 1]
        ]
      },
      "initial_layout": [0, 1, 2]
    }

Topologies represent abstract directed qubit connectivity.

They do not represent calibrated quantum hardware.

Initial layouts explicitly map the input logical qubits.

Studies can specify individual configurations instead
of a Cartesian matrix by using the configurations field.

## 8. Output semantics

The CLI supports JSON output to standard output:

    qarw profile \
        --circuit example.qasm \
        --config profile.json \
        --output -

Omitting --output also selects standard output.

When an output file is requested, its parent directory
must already exist.

Existing output files are never overwritten.

Completed files are published using a temporary file
and exclusive hard-link creation.

File publication therefore requires a local filesystem
supporting hard-link creation.

JSON results preserve:

- Source circuit file provenance.
- Normalized profiling request.
- Compiler configurations.
- QProv records.
- Input and output circuit metrics.
- Compiler pass metrics and timing.
- Matched comparison statistics for studies.
- Configuration and plan identities.

The normalized request is retained, rather than a
digest of the original JSON configuration file.

Measured compiler timing, timestamps and unique record
identifiers are not inherently deterministic.

## 9. Error handling

Exit codes:

- 0: Successful operation.
- 1: Input, validation or operational error.
- 2: Invalid command-line arguments.
- 3: Study results retained with failed configurations.
- 130: User interruption.

With on_error set to raise, studies stop at the first
profiling exception.

With on_error set to record, ordinary failed
configurations are retained explicitly without
invented resource observations.

The CLI returns code 3 when recorded configuration
failures occur.

## 10. Scientific limitations

The current CLI provides compiler profiling and
comparative analysis without requesting quantum
circuit execution or explicit MLflow publication.

Topology-constrained circuit metrics do not establish
physical quantum computer resource requirements.

Cross-basis comparisons remain contextual under the
existing comparison policy.

Timing improvement comparisons are not performed.

The logical and physical resource estimation
capabilities will be integrated in the next milestone.

## 11. Validation

Dedicated integration validation:

- Unified profiling: 113 passing tests.
- Configuration and circuit input loading: 37 passing tests.
- Command-line interface: 17 passing tests.

Total dedicated integration tests: 167 passed.

Combined profiling compatibility regression:

- 177 tests passed.
- Zero failures.
- One existing dependency deprecation warning.

The installed CLI was independently exercised for
validation, single-profile and study commands.

Output overwrite protection was verified.

The distributable wheel was built and its package
contents and qarw console-script entry point verified.

The wheel was installed into temporary storage and
the packaged profiling command successfully executed
using the existing development dependency environment.

Previously verified scientific experiments and
literature benchmarking datasets remain unchanged.

Milestone 9.3 is complete within this defined scope.
