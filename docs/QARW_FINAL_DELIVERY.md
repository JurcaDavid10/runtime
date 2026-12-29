# QARW Final Software Delivery

Validated on 29 December 2026.

## 1. Project overview

QARW is a quantum circuit and compiler resource analysis
workflow developed on top of the Qubernetes runtime project.

It integrates circuit input validation, compiler profiling,
hardware-aware compilation studies, logical resource
estimation, conditional physical resource estimation,
scientific reporting and verified MLflow publication.

The research implementation also includes reversible modular
arithmetic, elliptic curve arithmetic, bounded ECDLP workloads,
resource scaling studies and literature benchmarking.

Repository:

https://github.com/JurcaDavid10/runtime

Development branch:

    feature/crypto-resource-profiler

Upstream project:

https://github.com/qubernetes-dev/runtime

The packaged command-line interface is named qarw.
It follows the q8s.runtime package version, currently 0.3.0.

## 2. Independently validated environment

The final software audit was performed using:

| Component | Version |
|---|---|
| Operating system architecture | macOS ARM64 |
| Python | 3.10.22 |
| QARW / q8s.runtime | 0.3.0 |
| Qiskit | 2.1.2 |
| Qiskit Aer | 0.17.2 |
| MLflow | 3.17.2 |
| Matplotlib | 3.10.9 |
| NumPy | 2.2.6 |
| Pytest | 9.1.1 |

The validated environment contains 105 recorded dependency
constraints:

[Validated dependency constraints](../constraints/qarw-macos-arm64-py310.txt).

These constraints document the independently tested environment.
They are not a universal cross-platform dependency lockfile.

## 3. Installation

Clone the project:

```bash
git clone \
    --single-branch \
    --branch feature/crypto-resource-profiler \
    https://github.com/JurcaDavid10/runtime.git

cd runtime
```

Using a compatible Python 3.10 installation, create an isolated
environment:

```bash
python3.10 -m venv .venv

source .venv/bin/activate

python --version
```

Build the distribution wheel:

```bash
python -m pip wheel \
    --no-deps \
    --wheel-dir dist \
    .
```

For the validated macOS ARM64 environment, install the wheel
with the recorded constraints:

```bash
python -m pip install \
    --constraint constraints/qarw-macos-arm64-py310.txt \
    "dist/q8s_runtime-0.3.0-py3-none-any.whl[qiskit,matplotlib]" \
    mlflow pytest
```

Verify the installation:

```bash
python -m pip check

qarw --version

qarw --help
```

The package can also be accessed using:

```bash
python -m q8s.runtime.qarw --help
```

Other environments require their own dependency compatibility
and regression validation.

## 4. Unified command-line interface

The installed package exposes seven top-level commands:

| Command | Purpose |
|---|---|
| validate | Validate circuit and workflow configuration |
| profile | Profile one compiler configuration |
| study | Execute and compare compiler configurations |
| resources | Estimate logical and physical resources |
| report | Generate a verified scientific report |
| verify-report | Verify an existing scientific report |
| mlflow | Plan, publish or verify an MLflow research snapshot |

Supported circuit input formats include OpenQASM 2 and QPY,
subject to the requirements of the selected workflow and
resource estimation implementation.

## 5. Quick research demonstration

From the repository root, execute all four case studies:

```bash
OUTPUT_ROOT="$(mktemp -d)"

python -m examples.qarw_case_studies.run \
    --output-dir "$OUTPUT_ROOT/case_studies"
```

The runner produces:

- A generic quantum circuit study.
- An exact CCX-chain modular arithmetic study.
- A clean RCCX modular arithmetic study.
- A controlled elliptic curve point-negation study.

It generates verified scientific reports, numerical comparisons,
scientific figures and MLflow publication plans.

The complete workflow runs offline and does not automatically
publish results to a live MLflow server.

The case-study runner is repository-local. The repository
checkout is required to access its example circuits,
configurations and workload generators.

## 6. Example standalone CLI workflow

Run a study using the supplied generic circuit:

```bash
OUTPUT_ROOT="$(mktemp -d)"

CIRCUIT="examples/qarw_case_studies/generic_circuit/workload.qasm"

CONFIG="examples/qarw_case_studies/generic_circuit/study.json"

qarw validate \
    --circuit "$CIRCUIT" \
    --config "$CONFIG"

qarw study \
    --circuit "$CIRCUIT" \
    --config "$CONFIG" \
    --output "$OUTPUT_ROOT/workflow_result.json"

qarw report \
    --result "$OUTPUT_ROOT/workflow_result.json" \
    --source "$CIRCUIT" \
    --report-dir "$OUTPUT_ROOT/scientific_report" \
    --figures

qarw verify-report \
    --report-dir "$OUTPUT_ROOT/scientific_report" \
    --source "$CIRCUIT"

qarw mlflow \
    --report-dir "$OUTPUT_ROOT/scientific_report" \
    --plan-only \
    --output "$OUTPUT_ROOT/publication_plan.json"
```

Outputs are not overwritten automatically.

## 7. MLflow publication

MLflow publication is an explicit operation, separate from
offline circuit analysis and scientific report generation.

Publication plans identify the reviewed report and its
expected research observations.

The publication implementation supports verification of
existing observations and idempotent publication.

An active tracking server is required for live publication
or remote verification, but not for offline analysis and
publication planning.

For complete publication instructions, see
[QARW Scientific Reporting and MLflow](QARW_REPORTING_MLFLOW.md).

The historical local MLflow tracking store is not included
automatically in a fresh GitHub checkout. Access to that
store is required to reverify its original run identities.

## 8. Scientific reproducibility

The corrected distribution independently reproduced all
four demonstration workloads.

| Workload | Logical qubits | T-count | T-depth | Clifford count |
|---|---:|---:|---:|---:|
| Generic circuit | 5 | 9 | 4 | 17 |
| Exact CCX chain | 19 | 3010 | 1514 | 3588 |
| Clean RCCX | 19 | 1990 | 1194 | 2568 |
| ECC controlled point negation | 18 | 263 | 156 | 371 |

The corrected independent reproduction completed in
40.06 seconds.

The audit verified:

- Four complete research workflows.
- 32 compiler configurations.
- 16 physical resource scenarios.
- 12 feasible and four infeasible physical scenarios.
- 24 scientific figures.
- 24 scientific data tables containing 528 rows.
- 56 planned MLflow runs.
- 188 planned MLflow run artifacts.

All reproduced scientific table values matched the reference
results except the explicitly excluded non-deterministic
compiler wall-time and recorded pass-time fields.

Regenerated QPY identities, execution snapshot identities
and measured timings need not be identical between runs.

## 9. Independent distribution validation

Original audited source commit:

    66c01ef68894a757d372d9a2693c967ff59c234e

Original distribution SHA-256:

    0eed1337cf5bd05aeadc1ee72f79fc8081e254fdb3efe37cf679bbaef15c29de

Corrected audited source commit:

    7139c670e498988e1427ae420f99f3622db0d463

Corrected distribution SHA-256:

    87a6224ce1a975b2f7893140e90e77bce21c82a9e69366f0223b1e6b39f7479b

Distribution filename:

    q8s_runtime-0.3.0-py3-none-any.whl

Both distributions were built from independently cloned
GitHub checkouts and installed into isolated environments.

The archive integrity, packaged QARW source modules,
dependency compatibility and seven CLI command entry points
were verified.

The corrected distribution additionally verified the
modified Qiskit autologging integration module.

The recorded wheel digests identify the actual audited
distribution files. Independently rebuilt wheels are not
required to have identical archive bytes.

## 10. Final regression audit

The original broad regression collected 2443 tests.

Its execution stopped after detecting an interoperability
failure between the upstream Qiskit MLflow autologging
integration and QARW's compiler provenance callback.

Original regression result:

- 1994 passed tests.
- One failed test.
- Two skipped tests.
- 446 tests not executed before termination.
- 225 passed subtests.
- Execution time: 5571.57 seconds.

The failure was reproduced independently and corrected.

The correction preserved caller-supplied compiler callbacks,
allowed offline execution without an active MLflow run,
and improved autologging test isolation.

The corrected checkpoint collected 2448 tests.

The corrected independent regression selection completed with:

- 761 passed tests.
- Zero failed tests.
- 19 passed subtests.
- Execution time: 102.14 seconds.

The same 761-test selection was repeated successfully in
the development environment in 100.62 seconds.

The corrected selection covers the previously unfinished
tests, new tests, unified QARW tests and relevant integration
and reporting test families.

Run the exact preserved regression selection:

```bash
python -m pytest -q \
    @docs/qarw_delivery_regression_selection.txt
```

The complete corrected 2448-test suite was not rerun.
The remaining 1687 tests outside the corrected selection
were covered by the original checkpoint's regression.
The audit therefore spans two source checkpoints and must
not be represented as one complete corrected-commit test run.

Optional Qrisp tests were excluded from broad collection.
The observed OpenTelemetry deprecation warning was
non-blocking.

## 11. Historical research integrity

The final audit compared 915 committed historical research
files across the original independent checkout, corrected
independent checkout and development repository.

All 596554573 bytes were verified as unchanged.

The interoperability correction did not modify the scientific
datasets, core QARW algorithms, resource estimators or
case-study configurations included in the audited paths.

## 12. Historical MLflow verification

The corrected distribution independently verified five
existing unified QARW research publications.

| Publication | Runs | Metrics | Run artifacts |
|---|---:|---:|---:|
| Milestone 9.5 reference | 10 | 113 | 39 |
| Generic circuit | 14 | 149 | 47 |
| Exact CCX arithmetic | 14 | 149 | 47 |
| Clean RCCX arithmetic | 14 | 149 | 47 |
| ECC point negation | 14 | 149 | 47 |
| Total | 66 | 709 | 227 |

Experiment:

    QARW-Unified-Resource-Analysis

Verified historical experiment ID:

    901886872282844704

All original run identities were preserved.

The read-only verification created zero additional runs.

The original Milestone 9.5 report was successfully recovered
from its published MLflow artifacts and verified against
its historical publication plan.

These results describe the original verified development
tracking environment rather than a newly generated store.

## 13. Research limitations

QARW reports circuit and compiler resource measurements
within the scope of its supported inputs, compilation
configurations and estimation methods.

Logical resource estimation depends on the supported
logical gate representation and synthesis policies.

Physical surface-code resource estimates are conditional
model projections, not measurements from actual
fault-tolerant quantum hardware.

Compiler optimization and physical estimation comparisons
must respect their documented configuration and assumption
boundaries.

The modular arithmetic and elliptic curve case studies
demonstrate reversible constructions and resource analysis
on bounded research workloads.

They do not demonstrate practical attacks on production
cryptographic systems or real-world cryptocurrency keys.

Cross-platform compatibility and unrestricted support for
every possible circuit or external framework have not
been independently established.

## 14. Further documentation

- [Command-line interface](QARW_CLI.md)
- [Unified compiler profiling](QARW_UNIFIED_PROFILING.md)
- [Unified resource estimation](QARW_UNIFIED_RESOURCES.md)
- [Scientific reporting and MLflow](QARW_REPORTING_MLFLOW.md)
- [Research case studies](QARW_CASE_STUDIES.md)
- [Delivery validation record](qarw_delivery_validation.json)
- [Exact regression selection](qarw_delivery_regression_selection.txt)

The project delivery documentation preserves the distinction
between validated scientific results, software regression
evidence and model-dependent research conclusions.

Milestone 9.7 closes the software development and delivery
audit within the documented validation scope.
