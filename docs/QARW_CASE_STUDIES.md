# QARW Reproducible Research Case Studies

## 1. Overview

Milestone 9.6 demonstrates the complete integrated QARW
research workflow across three case studies comprising
four independently analyzed quantum workloads.

The examples reuse the existing compiler profiling,
logical estimation, conditional physical estimation,
scientific reporting and MLflow publication interfaces.

No independent resource estimation engine is introduced.

## 2. Installation and execution

Execute the examples from the root of the runtime repository
using an environment containing QARW and its required
Qiskit and Matplotlib dependencies.

    python -m pip install -e ".[qiskit,matplotlib]"

Inspect the available runner options:

    python -m examples.qarw_case_studies.run --help

Execute all case studies:

    python -m examples.qarw_case_studies.run \
        --output-dir benchmark_outputs/qarw_case_studies/demo

The output directory must not already exist. Existing
research outputs are never overwritten.

A specific case study can be selected using:

    --case generic
    --case arithmetic
    --case ecc

The default selection is all.

The optional --no-figures argument disables scientific PNG
generation while retaining scientific report generation
and verification.

The runner does not publish to MLflow. No running tracking
server is required.

These examples are repository-local research demonstrations
and are not additional commands in the packaged QARW CLI.

## 3. Research workflow

For each selected workload, the runner:

1. Constructs or copies the input circuit.
2. Performs applicable circuit correctness checks.
3. Copies the matched versioned study configuration.
4. Validates the circuit and configuration.
5. Executes compiler profiling and resource estimation.
6. Generates and verifies a scientific report.
7. Constructs an offline MLflow publication plan.
8. Records the results in a consolidated summary.

The individual scientific reports retain their existing
QARW manifests and provenance guarantees.

The consolidated summary records workflow coverage,
logical and physical results, report identities, source
file identities and publication plan identities.

It does not replace the independently verified reports.

## 4. Matched experimental configuration

Every workload uses:

- Compiler optimization levels 0 and 3.
- Compiler bases u/cx and rz/sx/x/cx.
- Transpiler seeds 42 and 101.
- Eight compiler configurations.
- Exact logical resource estimation.
- Four conditional physical resource scenarios.

The physical scenarios use:

| Physical error rate | Configured factories |
|---:|---:|
| 0.001 | 1 |
| 0.001 | 4 |
| 0.0001 | 4 |
| 0.001 | 0 |

All other physical model parameters retain the same
validated configuration.

The zero-factory scenario demonstrates infeasibility
handling when logical magic states are required.

## 5. Generic quantum circuit

The generic case study supplies a five-qubit OpenQASM 2
circuit containing Clifford gates, T gates, entangling
operations and a redundant gate pair.

It demonstrates ordinary user-supplied circuit analysis
and matched compiler optimization comparisons.

Within the u/cx basis, optimization level 3 reduces the
operation count from 26 to 22 and CX count from 11 to 9.

Within the rz/sx/x/cx basis, the operation count decreases
from 36 to 29 and depth decreases from 18 to 16.

These observations are controlled within-basis contrasts.
Different compiler bases remain contextual-only.

## 6. Quantum arithmetic

The arithmetic case study compares two implementations
of reversible modulo-17 addition.

The exact_mcx source contains 13 allocated qubits.
Its generic recursive MCX definitions are not directly
compatible with the unified exact Clifford+T policy.

The example-local preparation function replaces closed
multicontrolled X gates with explicit exact Toffoli chains.

An operation with k controls, for k >= 3, uses k - 2
additional clean ancillas and 2k - 3 Toffoli gates.

The workspace is reused across operations and is returned
to zero through explicit uncomputation.

For the supplied workload, six additional clean ancillas
are allocated, producing a 19-qubit exact_ccx_chain
implementation.

All 8192 source computational-basis inputs are checked
with the added workspace initialized to zero. The
prepared circuit must preserve the original output
basis state and phase, including workspace cleanup.

The clean_rccx implementation is directly compatible
with the existing exact logical estimation policy and
also uses 19 allocated qubits.

For unchanged circuits, the generator preserves identical
source and workload QPY bytes.

The QARW report analyzes the prepared supplied workload,
not the original undecomposed MCX representation.

The separate preparation.json records the transformation,
allocated workspace, verification scope and source and
prepared circuit identities.

No arbitrary rotation approximation is performed.

## 7. Elliptic-curve case study

The ECC workload implements controlled reversible point
negation on the toy curve over F_17:

    y^2 = x^3 + 2x + 2

The existing clean_rccx architecture is reused.

The curve contains 19 canonical points, including the
point at infinity.

Each canonical point is verified for both control values,
giving 38 controlled basis-input checks against the
independent classical ECC reference.

The correctness verification checks output agreement,
phase preservation, clean workspace and inverse round-trip
behavior.

The workload is an 18-qubit reversible ECC arithmetic
primitive.

It is not a full elliptic-curve discrete logarithm
algorithm or a production-scale cryptographic attack.

## 8. Verified development reference results

These observations were obtained using Python 3.10.22
and Qiskit 2.1.2 on the development Mac environment.

### Logical resource estimates

| Workload | Logical qubits | T-count | T-depth | Clifford count |
|---|---:|---:|---:|---:|
| Generic circuit | 5 | 9 | 4 | 17 |
| Arithmetic exact CCX chain | 19 | 3010 | 1514 | 3588 |
| Arithmetic clean RCCX | 19 | 1990 | 1194 | 2568 |
| ECC controlled negation | 18 | 263 | 156 | 371 |

### Compiler observations

The following observations use the u/cx basis and
matched transpiler seeds.

| Workload | L0 depth | L3 depth | L0 CX | L3 CX |
|---|---:|---:|---:|---:|
| Generic circuit | 13 | 13 | 11 | 9 |
| Arithmetic exact CCX chain | 3866 | 3659 | 2604 | 2564 |
| Arithmetic clean RCCX | 2886 | 1717 | 1584 | 1116 |
| ECC controlled negation | 378 | 243 | 211 | 162 |

All 32 compiler configurations completed, and all 16
matched seed groups were structurally stable.

### Conditional physical projections

Selected scenario: physical error rate 0.001 and four
configured factories, with all other assumptions fixed.

| Workload | Modeled physical qubits | Modeled runtime (s) |
|---|---:|---:|
| Generic circuit | 13978 | 0.000649 |
| Arithmetic exact CCX chain | 49622 | 0.252977 |
| Arithmetic clean RCCX | 49622 | 0.170612 |
| ECC controlled negation | 37716 | 0.020400 |

Each workload produced three feasible physical scenarios
and one infeasible no-factory scenario.

These values are conditional projections from the
existing surface-code resource model, not hardware
performance measurements.

The table describes separate workloads and does not
establish a performance ranking between different
computational problems.

## 9. Scientific report and publication coverage

The verified development execution produced:

- Three research case studies.
- Four independently verified scientific reports.
- 32 compiler configuration observations.
- Four logical resource profiles.
- 16 modeled physical scenarios.
- 12 feasible and four infeasible physical scenarios.
- 72 scientific report artifacts, excluding manifests.
- 24 scientific figures.

The four published MLflow plans contain:

- 32 compiler configuration runs.
- Four logical resource profile runs.
- 16 physical scenario runs.
- Four scientific report summary runs.
- 56 total verified runs.
- 596 verified scalar metrics.
- 188 verified run artifacts.

Repeated publication created zero additional runs.

The historical Milestone 9.5 reference demonstration
remained available, giving 66 observed runs in the
development QARW unified experiment.

## 10. Explicit MLflow publication

Review the publication_plan.json associated with an
individual generated report before publishing it.

For example, assuming the default experiment name:

    REPORT=benchmark_outputs/qarw_case_studies/demo/generic/scientific_report
    PLAN=benchmark_outputs/qarw_case_studies/demo/generic/publication_plan.json

Extract and review the plan identity:

    PLAN_SHA=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["result"]["plan_sha256"])' "$PLAN")

Publish explicitly using an existing tracking server:

    qarw mlflow \
        --report-dir "$REPORT" \
        --tracking-uri http://127.0.0.1:5002 \
        --expected-plan-sha256 "$PLAN_SHA" \
        --publish

Verify the publication without modifying it:

    qarw mlflow \
        --report-dir "$REPORT" \
        --tracking-uri http://127.0.0.1:5002 \
        --expected-plan-sha256 "$PLAN_SHA" \
        --verify-only

Repeat publication to verify idempotence if required.

For automated orchestration, the --output argument
writes structured JSON receipts to a new file without
requiring terminal output parsing.

Operational receipts must remain outside the immutable
scientific report directory.

The tracking URI is a local development example, not
a mandatory portable server address.

## 11. Reproducibility and limitations

The case studies intentionally preserve distinct
resource levels:

- Compiler observations depend on the transpiler
  configuration and supplied circuit.
- Logical estimates operate on the original supplied
  workload, independently of compiler optimization.
- Physical estimates are conditional model projections.

The runner does not perform quantum hardware execution.

The exact logical estimator rejects unsupported
rotations and incompatible composite gate definitions.

External circuit preparation must be explicit, verified
and accounted for in the supplied circuit width.

QPY serialization and execution-specific outputs may
produce different file identities across regenerations.

A verified snapshot identity refers to a particular
set of recorded source and artifact bytes. Reproducing
the methodology and resource observations does not
require pretending that separately generated files
have identical SHA-256 identities.

Generated demonstration outputs, tracking stores and
environment-specific operational receipts are excluded
from the repository delivery.

## 12. Automated validation

The case study regression suite is available through:

    python -m pytest -q tests/test_qarw_case_studies.py

The initial development validation passed all 20 tests.

The tests cover:

- Matched study configuration identity.
- Exact MCX preparation across multiple control widths.
- Reusable clean ancillary workspace.
- Unsupported circuit rejection.
- Complete offline workflow reproduction.
- Logical reference resource regression.
- Serialized arithmetic and ECC correctness.
- Unchanged QPY source identity.
- Existing output directory rejection.
- Invalid case selection rejection.

The complete offline demonstration was reproduced
successfully in approximately 39.74 seconds in the
development environment, with 32 compiler configurations
and 56 planned MLflow runs.

No live publication was performed during reproduction.

## 13. Final validation checkpoint

The expanded Milestone 9.6 regression suite completed with:

- 938 passed tests.
- 87 passed subtests.
- Zero failures.
- One existing dependency deprecation warning.
- 71.23 seconds of test execution time.

The previously verified QARW implementations, resource
estimators, research inputs and benchmark output datasets
remain unchanged.

The four verified historical publication plan identities
are recorded below.

| Workload | Publication plan SHA-256 |
|---|---|
| Generic circuit | 23ee0355d8f58a8d27b54bc8f5de5cb73dc72d1c535f267f8ba5a7129e8eb705 |
| Arithmetic exact CCX chain | bd7ab8dd660c131b645be265a9fe6a5084cac5f924d6128ef28ee5b148e7c339 |
| Arithmetic clean RCCX | d2085b2cdbeeedfec517eddb906051fda0ea2faedf6eefa001df1a3c0d2a9616 |
| ECC controlled negation | ab99336e12fb144686bb558e215af7dce75f088b5c2209b337ffcbb5719f6bc3 |

These identities document the verified historical
development snapshots and are not required identities
for independently regenerated example workloads.

All four publications were independently verified.
Repeated publication created zero additional runs.

Milestone 9.6 is complete within this documented scope.
