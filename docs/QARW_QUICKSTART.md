# QARW Installation and Quick-Start Guide

## 1. Overview

QARW provides an integrated workflow for quantum circuit
resource analysis, compiler profiling, logical estimation,
conditional physical modeling and scientific reporting.

This guide demonstrates a complete workflow starting from
a fresh GitHub repository checkout.

No quantum hardware access or active MLflow server is
required for the main quick-start workflow.

## 2. Prerequisites

- Git.
- Python 3.10 or newer.
- Python virtual environment support.
- Internet access for the initial installation.
- Adequate local disk space.

The independent validation used Python 3.10.22 and
Qiskit 2.1.2 on macOS.

The commands use macOS/Linux shell syntax. Windows users
must adapt virtual environment activation and shell
commands to their environment.

## 3. Clone the repository

```bash
mkdir QARW_quickstart
cd QARW_quickstart

git clone \
    --depth 1 \
    --single-branch \
    --branch feature/crypto-resource-profiler \
    https://github.com/JurcaDavid10/runtime.git \
    runtime

git -C runtime log -1 --oneline
```

The development branch contains the QARW research
extension of the Qubernetes runtime.

## 4. Create an isolated Python environment

```bash
python3 --version
python3 -m venv .venv

source .venv/bin/activate
```

A dedicated environment avoids modifying the system
Python environment or unrelated projects.

## 5. Install QARW

```bash
cd runtime

python -m pip install \
    ".[qiskit,matplotlib]" \
    "qiskit==2.1.2"

python -m pip check

cd ..
```

This performs a regular non-editable installation.

Qiskit is explicitly pinned to the validated version.
Other dependency versions are resolved by pip.

The full MLflow server package is not required for
the offline quick-start workflow.

## 6. Verify the installation

```bash
qarw --version
qarw --help
```

The validated package reports `qarw 0.3.0`.

Verify the Python API:

```bash
python -c "import q8s.runtime.qarw as q; print(q.__file__)"
```

The installed package should resolve inside the intended
virtual environment.

An alternative CLI entry point is:

```bash
python -m q8s.runtime.qarw --help
```

## 7. Prepare the example circuit

From the `QARW_quickstart` directory:

```bash
CIRCUIT="runtime/examples/qarw_case_studies/generic_circuit/workload.qasm"

CONFIG="runtime/examples/qarw_case_studies/generic_circuit/study.json"

mkdir results

python -m json.tool "$CONFIG"
```

Example files:

- [Generic circuit](../examples/qarw_case_studies/generic_circuit/workload.qasm)
- [Study configuration](../examples/qarw_case_studies/generic_circuit/study.json)

The study defines eight compiler configurations,
one logical resource profile and four physical scenarios.

## 8. Validate the circuit and request

```bash
qarw validate \
    --circuit "$CIRCUIT" \
    --config "$CONFIG" \
    --output results/validation.json
```

Input validation checks the supported circuit and
request representation. It is not a formal proof of
algorithmic correctness.

## 9. Execute the resource analysis

```bash
qarw study \
    --circuit "$CIRCUIT" \
    --config "$CONFIG" \
    --output results/workflow.json
```

The study investigates optimization levels, gate bases
and transpiler seeds.

Logical estimation operates on the original supplied
circuit, independently of the compiler configurations.

Conditional physical estimates depend on the configured
surface-code scenario assumptions.

## 10. Generate a scientific report

```bash
qarw report \
    --result results/workflow.json \
    --report-dir results/report \
    --source "$CIRCUIT" \
    --figures \
    --output results/report_receipt.json
```

The report directory must not already exist.

The `--figures` option generates scientific PNG
visualizations of selected results.

Reporting operates on existing workflow results without
repeating the original compiler study.

## 11. Verify the scientific report

```bash
qarw verify-report \
    --report-dir results/report \
    --source "$CIRCUIT" \
    --output results/verification.json
```

This verifies the report using the implemented
artifact-integrity and consistency checks.

The original source file enables source-byte verification.

## 12. Generate an offline MLflow publication plan

```bash
qarw mlflow \
    --report-dir results/report \
    --experiment-name QARW-Quickstart-Validation \
    --plan-only \
    --output results/mlflow_plan.json

python -m json.tool results/mlflow_plan.json
```

Plan-only mode does not connect to MLflow or publish
experiment observations.

The plan records the planned runs, artifact identities
and deterministic publication plan identity.

## 13. Optional live MLflow publication

Live publication requires an accessible MLflow
tracking service.

If such a service is already running, review the
offline publication plan and specify its identity.

The tracking URI below is an example and must be
adapted to the actual running service.

```bash
TRACKING_URI="http://127.0.0.1:5002"

PLAN_SHA256="$(python -c \
    'import json; print(json.load(open("results/mlflow_plan.json"))["result"]["plan_sha256"])')"
```

Explicitly publish the reviewed plan:

```bash
qarw mlflow \
    --report-dir results/report \
    --experiment-name QARW-Quickstart-Validation \
    --tracking-uri "$TRACKING_URI" \
    --expected-plan-sha256 "$PLAN_SHA256" \
    --publish \
    --output results/publication_receipt.json
```

Verify the existing publication:

```bash
qarw mlflow \
    --report-dir results/report \
    --experiment-name QARW-Quickstart-Validation \
    --tracking-uri "$TRACKING_URI" \
    --expected-plan-sha256 "$PLAN_SHA256" \
    --verify-only \
    --output results/publication_verification.json
```

Live publication was not repeated during this independent
installation validation. Previous integration validation
covers publication and verification.

See [QARW CLI documentation](QARW_CLI.md).

## 14. Inspect generated results

| Output | Purpose |
| --- | --- |
| `validation.json` | Circuit and request validation |
| `workflow.json` | Resource study results |
| `report_receipt.json` | Report generation receipt |
| `verification.json` | Report verification result |
| `mlflow_plan.json` | Offline experiment publication plan |
| `report/` | Scientific reports, tables, figures and manifests |

Within the report directory:

- `compiler_runs.csv`: compiler measurements.
- `compiler_comparisons.csv`: controlled comparisons.
- `logical_resources.csv`: logical resource records.
- `logical_gate_counts.csv`: expanded gate accounting.
- `physical_scenarios.csv`: conditional physical estimates.
- `physical_comparisons.csv`: physical scenario comparisons.
- `scientific_report.md`: consolidated report.
- `report_manifest.json`: artifact integrity information.
- PNG files: scientific visualizations.

A single logical profile may produce several separate
resource metric records. CSV row counts must therefore
not automatically be interpreted as independent profiles.

## 15. Use your own circuit

Replace the example circuit with a compatible OpenQASM 2
or trusted QPY circuit.

Adapt a copied JSON configuration to the desired analysis.

Compatible Qiskit QuantumCircuit objects can also be
analyzed through the Python API.

For circuits with unsupported logical operations,
compiler-only profiling may remain available.

See:

- [Capabilities and supported workflows](QARW_CAPABILITIES.md)
- [Unified compiler profiling](QARW_UNIFIED_PROFILING.md)
- [Unified resource estimation](QARW_UNIFIED_RESOURCES.md)

## 16. Troubleshooting

| Problem | Suggested action |
| --- | --- |
| CLI command not found | Activate the correct virtual environment |
| Package import error | Confirm the Python interpreter and package installation |
| Dependency conflict | Inspect `python -m pip check` |
| Unsupported logical operation | Review estimator compatibility or use compiler-only profiling |
| Invalid request | Inspect the JSON configuration and use `qarw validate` |
| Existing output file | Choose a new output filename |
| Existing report directory | Choose a new report directory |
| Infeasible physical scenario | Inspect model diagnostics and assumptions |
| MLflow connection failure | Verify the tracking URI or use offline plan-only mode |

QARW does not overwrite existing output files.

Physical model infeasibility must not automatically be
interpreted as circuit invalidity.

## 17. Independent installation validation

The quick-start workflow was independently validated on
2026-12-30 using Git commit:

`31f0948ebcdb3071af4538f4fc92c39023bb6920`

| Component | Verified version |
| --- | --- |
| Python | 3.10.22 |
| q8s.runtime | 0.3.0 |
| Qiskit | 2.1.2 |
| Qiskit Aer | 0.17.2 |
| Matplotlib | 3.10.9 |
| MLflow Skinny | 3.18.2 |

| Validation result | Observed value |
| --- | ---: |
| Public API exports | 53 |
| Compiler configurations | 8 |
| Logical profiles | 1 |
| Logical resource CSV rows | 5 |
| Physical scenarios | 4 |
| Scientific report files | 19 |
| PNG figures | 6 |
| Generated evidence artifacts indexed | 24 |

The complete representative analysis, reporting,
verification and offline publication-planning workflow
completed successfully using a separate non-editable
installation.

The original development repository and environment
were preserved.

See the
[quick-start validation record](qarw_quickstart_validation.json)
for the recorded environment and evidence digests.

This representative validation does not reproduce every
historical benchmark or certify every operating system.

## 18. Further documentation

- [Project architecture](QARW_ARCHITECTURE.md)
- [Capabilities](QARW_CAPABILITIES.md)
- [CLI reference](QARW_CLI.md)
- [Research case studies](QARW_CASE_STUDIES.md)
- [Consolidated scientific findings](QARW_CONSOLIDATED_RESEARCH_FINDINGS.md)
- [Limitations and threats to validity](QARW_LIMITATIONS_AND_VALIDITY.md)
