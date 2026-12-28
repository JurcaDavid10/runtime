# QARW Command-Line Interface

## 1. Overview

QARW provides a unified command-line interface for
profiling supported Qiskit quantum circuits, performing
controlled compiler configuration studies and estimating
logical and conditional physical resources.

The interface reuses the existing QARW compiler profiling,
provenance, matched comparison and resource estimation
implementations.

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

## 8. Resource estimation workflows

The resources command performs logical resource
estimation and optional physical surface-code scenarios
without compiler profiling.

Create resources.json:

    {
      "schema_version": 1,
      "kind": "resources",
      "resources": {
        "logical": {
          "max_decomposition_levels": 32
        },
        "physical_scenarios": [
          {"factories": 1},
          {"factories": 4},
          {"factories": 0}
        ]
      }
    }

Execute:

    qarw resources \
        --circuit example.qasm \
        --config resources.json \
        --output resources_result.json

An empty resources object requests logical estimation
with default settings.

The same resources object can be included in an
existing profile or study request.

Combined workflows estimate logical resources once
from the provided circuit, independently of compiler
configurations.

Valid infeasible physical scenarios retain diagnostics
and do not constitute operational failures.

The resources command performs no transpilation or
quantum execution.

Detailed configuration fields, methodological
limitations and validation results are documented in
[Unified QARW Resource Estimation](QARW_UNIFIED_RESOURCES.md).

## 9. Output semantics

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
- Normalized workflow request.
- Compiler configurations.
- QProv records.
- Input and output circuit metrics.
- Compiler pass metrics and timing.
- Matched comparison statistics for studies.
- Configuration and plan identities.
- Optional logical resource estimates.
- Optional conditional physical resource scenarios.
- Resource report and physical scenario identities.

The normalized request is retained, rather than a
digest of the original JSON configuration file.

Measured compiler timing, timestamps and unique record
identifiers are not inherently deterministic.

## 10. Error handling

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

## 11. Scientific limitations

The current CLI provides compiler profiling and
comparative analysis without requesting quantum
circuit execution or explicit MLflow publication.

Topology-constrained circuit metrics do not establish
physical quantum computer resource requirements.

Cross-basis comparisons remain contextual under the
existing comparison policy.

Timing improvement comparisons are not performed.

Logical estimation requires supported exact
Clifford+T primitives or recursively expandable
definitions.

Physical resource results are conditional surface-code
model projections, not measured hardware performance.

The CLI does not perform arbitrary rotation synthesis.

Validation does not recursively establish logical
gate admissibility or evaluate physical feasibility.

See [Unified QARW Resource Estimation](QARW_UNIFIED_RESOURCES.md)
for the complete methodology and limitations.

## 12. Validation

### Milestone 9.3 checkpoint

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


### Milestone 9.4 checkpoint

- 324 dedicated unified QARW integration tests passed.
- 35 additional compatibility tests passed.
- 25 subtests passed.
- Zero failures.
- One existing dependency deprecation warning.

The installed wheel was verified with 14 QARW modules.

Standalone resource estimation, combined profiling,
combined studies, QPY and OpenQASM resource agreement,
deterministic resource output, source file provenance
and physical scenario identity were independently
verified.

Previously validated research artifacts remain unchanged.

The standalone resource command and optional combined
resource configuration are complete within the
documented methodological scope.

Milestone 9.4 detailed validation is recorded in
[Unified QARW Resource Estimation](QARW_UNIFIED_RESOURCES.md).

## Scientific reporting and publication — Milestone 9.5

The unified CLI additionally supports scientific report
generation, report verification and explicit verified
MLflow publication.

Generate a report from an existing workflow result:

    qarw report \
        --result workflow_result.json \
        --source workload.qpy \
        --report-dir scientific_report \
        --figures

Verify its contents:

    qarw verify-report \
        --report-dir scientific_report \
        --source workload.qpy

Generate an offline publication plan:

    qarw mlflow \
        --report-dir scientific_report \
        --plan-only

Explicitly publish the report:

    qarw mlflow \
        --report-dir scientific_report \
        --tracking-uri http://127.0.0.1:5002 \
        --publish

Verify the existing publication without modifying it:

    qarw mlflow \
        --report-dir scientific_report \
        --tracking-uri http://127.0.0.1:5002 \
        --verify-only

These commands preserve the original workflow snapshot
and do not repeat compiler profiling or execute quantum
circuits.

A reviewed publication plan can be pinned with the
optional expected-plan-sha256 argument.

Scientific report directories are immutable outputs.
Existing report directories and JSON output files
are not overwritten.

Operational JSON outputs must be outside the
scientific report directory.

For complete methodological definitions, publication
semantics, reproducibility guarantees and limitations,
see [Scientific Reporting and Verified MLflow Publication](QARW_REPORTING_MLFLOW.md).
