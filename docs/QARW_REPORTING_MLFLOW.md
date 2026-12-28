# QARW Scientific Reporting and Verified MLflow Publication

## 1. Overview

Milestone 9.5 integrates the previously established
compiler profiling, logical resource estimation and
conditional physical resource estimation capabilities
into a reproducible scientific reporting workflow.

The unified workflow provides:

- Verified workflow snapshot admission.
- Controlled compiler and physical resource comparisons.
- Scientific Markdown reports.
- Structured JSON and CSV research artifacts.
- Optional scientific visualizations.
- Content-addressed report manifests.
- Deterministic MLflow publication plans.
- Explicit, verified and idempotent publication.
- Read-only publication verification.

The reporting and publication stages do not repeat
compiler profiling or execute quantum circuits.

Physical scenario results are reconciled against
the existing conditional resource model.

## 2. Installation

From the repository root:

    python -m pip install -e ".[qiskit,matplotlib]"

MLflow is used through the existing runtime tracking
dependency. Matplotlib is required when generating
or reproducing scientific figures.

Inspect the available commands:

    qarw --help

The unified command-line interface provides:

    qarw validate
    qarw profile
    qarw study
    qarw resources
    qarw report
    qarw verify-report
    qarw mlflow

The equivalent module entry point is:

    python -m q8s.runtime.qarw --help

## 3. Complete research workflow

An existing QARW workflow result can be generated with
the profile, study or resources command.

For example:

    qarw study \
        --circuit workload.qpy \
        --config study.json \
        --output workflow_result.json

Generate a scientific report:

    qarw report \
        --result workflow_result.json \
        --source workload.qpy \
        --report-dir scientific_report \
        --figures

The source argument is optional. When provided, its
byte count and SHA-256 identity are independently
checked against the recorded circuit provenance.

The figures flag is optional. Text-only reports
can be generated without Matplotlib rendering.

The report directory must not already exist.

Verify the generated report:

    qarw verify-report \
        --report-dir scientific_report \
        --source workload.qpy

An optional JSON output can be supplied:

    qarw verify-report \
        --report-dir scientific_report \
        --output verification.json

CLI operational outputs must remain outside the
scientific report directory.

Existing files are not overwritten.

## 4. Scientific comparison policy

Compiler structural comparisons require compatible
controlled configurations and matched metric semantics.

Multi-seed compiler observations remain associated
with their original configurations and provenance.

Compiler wall time is a host-side compilation
measurement and is not quantum execution runtime.

Compiler timing improvement comparisons are not
established by the scientific reporting workflow.

Logical resource estimates describe supported exact
Clifford+T circuit implementations.

Logical T-depth is dependency-aware and is not a
claim of globally optimal scheduling.

Physical resource comparisons are performed only for
feasible scenarios with exactly one changed hardware
or model assumption.

Multiple changed assumptions are contextual-only.

Infeasible physical scenarios retain their original
diagnostics and do not receive fabricated physical
qubit or runtime values.

Relative changes with undefined baselines are
explicitly distinguished from zero-percent changes.

Compiler, logical and physical resource levels are
not numerically ranked against one another.

## 5. Workflow snapshot verification

A workflow snapshot preserves the original serialized
QARW result, including compiler observations, resource
estimates and configuration provenance.

Snapshot verification checks:

- Supported workflow schema.
- Normalized configuration structure.
- Compiler observation consistency.
- Existing controlled comparison decisions.
- Logical resource consistency.
- Physical model reconciliation.
- Source circuit metadata.
- Optional original source file bytes.

A canonical SHA-256 identity identifies the admitted
workflow payload.

This identity establishes content identity, not
independent authentication of scientific authorship
or correctness of the original circuit measurements.

## 6. Scientific report artifacts

A complete combined study may contain the following
core research artifacts:

- workflow_result.json
- workflow_analysis.json
- snapshot_verification.json
- summary.json
- scientific_report.md
- compiler_runs.csv
- compiler_comparisons.csv
- logical_resources.csv
- logical_gate_counts.csv
- physical_scenarios.csv
- physical_comparisons.csv

Optional scientific visualizations include:

- compiler_structural_profile.png
- compiler_controlled_contrasts.png
- logical_resource_profile.png
- physical_resource_scenarios.png
- physical_comparison_coverage.png
- physical_controlled_contrasts.png
- figure_metadata.json

Artifact coverage depends on the admitted workflow
and available authorized comparison evidence.

The report_manifest.json file records the SHA-256
identity and byte count of every report artifact.

The manifest also identifies the workflow snapshot
and the complete scientific report.

The manifest is not included recursively in its own
artifact inventory.

Verification checks artifact integrity and regenerates
the expected report contents in a compatible software
and rendering environment.

PNG byte reproducibility may depend on Matplotlib,
font availability, rendering dependencies and platform.

## 7. MLflow publication planning

Generate an offline publication plan:

    qarw mlflow \
        --report-dir scientific_report \
        --plan-only

The default experiment is:

    QARW-Unified-Resource-Analysis

An alternative experiment name can be supplied with:

    --experiment-name

Plan-only mode does not contact the MLflow tracking
server and does not create experiments or runs.

A tracking URI must not be supplied in plan-only mode.

The publication plan establishes deterministic
identities for individual compiler configurations,
logical profiles, physical scenarios and the
consolidated scientific report summary.

Exact observations are retained in JSON artifacts.

Scalar metric projections exclude unavailable,
nonfinite and unsafe large integer values.

Integers exceeding the conservative binary64
safe-integer range are omitted from MLflow scalar
metrics without changing their exact artifact values.

## 8. Explicit MLflow publication

Publication requires an explicit mode and tracking URI.

Start or connect to an existing MLflow tracking server.

Publish the verified report:

    qarw mlflow \
        --report-dir scientific_report \
        --publish \
        --tracking-uri http://127.0.0.1:5002

To require an independently reviewed publication
plan identity, additionally supply:

    --expected-plan-sha256 PLAN_SHA256

Replace PLAN_SHA256 with the exact 64-character
lowercase SHA-256 value returned by plan-only mode.

The publisher verifies the local report and plan
before performing tracking operations.

Existing runs are checked for:

- Deterministic publication identity.
- Active lifecycle state.
- Completed publication status.
- Scientific result status.
- Parameter and tag consistency.
- Scalar metric inventory and values.
- Metric history consistency.
- Exact artifact inventory.
- Actual downloaded artifact bytes.

Previously verified runs are reused.

A complete valid publication creates no additional
runs when the same plan is published again.

A valid partial publication without its final summary
can resume by publishing missing observations.

Duplicate, failed, deleted or inconsistent publication
runs are detected and rejected rather than overwritten.

Publication assumes a single writer per report.
Concurrent independent publication is not guaranteed
to provide atomic exactly-once behavior.

A failed upload may leave a failed tracking run that
requires explicit operator review.

## 9. Read-only MLflow verification

Verify the existing publication:

    qarw mlflow \
        --report-dir scientific_report \
        --verify-only \
        --tracking-uri http://127.0.0.1:5002

Read-only verification does not create experiments,
create runs, update metrics or upload artifacts.

The report summary run includes the entire scientific
report bundle, including the report manifest.

MLflow FINISHED status indicates successful
publication of the observation.

A scientifically infeasible physical scenario can
therefore have FINISHED publication status while
retaining its INFEASIBLE scientific result status.

Operational publication receipts may be written to
a separate directory using the CLI output option.

Tracking IDs and receipts are environment-specific
and are not part of the immutable scientific report.

## 10. Python API

The following operations are available through
q8s.runtime.qarw:

- analyze_workflow_result
- verify_workflow_snapshot
- load_workflow_snapshot
- analyze_physical_study
- build_scientific_report_artifacts
- build_scientific_figures
- export_scientific_report
- verify_scientific_report
- build_mlflow_publication_plan
- verify_mlflow_publication_plan
- prepare_mlflow_publication
- summarize_mlflow_publication_plan
- publish_mlflow_plan
- verify_published_mlflow_plan

The API exposes the same verified analysis,
reporting and publication mechanisms used by
the packaged command-line interface.

## 11. Verified demonstration

The integrated demonstration uses a three-qubit
circuit containing H, CCX and T operations.

The compiler study includes two optimization
levels and two matched transpiler seeds.

The verified observations comprise:

- Four completed compiler configurations.
- One logical resource profile.
- Four physical resource scenarios.
- Three feasible physical scenarios.
- One infeasible physical scenario.
- Two controlled compiler structural contrasts.
- Two controlled physical model contrasts.

The original logical resource profile contains:

- Three logical qubits.
- Eight T gates.
- T-depth of five.
- Nine Clifford gates.
- Eight logical magic states.

The physical model illustrates conditional
resource and runtime trade-offs under different
factory counts and physical error rates.

These projections are not measurements of actual
quantum hardware performance.

The complete report contains 18 research artifacts
and six scientific figures, plus its report manifest.

Its MLflow publication contains:

- Four compiler configuration runs.
- One logical resource profile run.
- Four physical scenario runs.
- One report summary run.
- Ten total runs.
- Thirty-nine run artifacts.
- One hundred and thirteen scalar metrics.

Initial live publication created ten runs.

Repeated publication created zero additional runs.

Read-only verification preserved all ten run identities
and independently verified their artifacts and metrics.

Verified workflow snapshot SHA-256:

5c5efe108328b77f100e21942c46a651f6bf8b84ea536612b90ee9822eb1d2f0

Verified scientific report SHA-256:

677ba6f9ed80f6e7bd3fc59e381ec2579a4b4dad69b9eb85dce36c7d07c3b987

Verified MLflow publication plan SHA-256:

c8b573e88c875fdcff18592bce0d1759a8556cc24144a96e80d51b2efb56c72a

Local experiment:

QARW-Unified-Resource-Analysis

Local experiment ID:

901886872282844704

Local summary run ID:

aa9390224df04fb090f19b2d9e607ed3

The experiment and summary identifiers document
the validated development tracking environment.
They are not portable configuration defaults.

## 12. Integration validation

Dedicated Milestone 9.5 validation:

- Controlled workflow analysis: 34 tests.
- Workflow snapshot verification: 32 tests.
- Scientific reporting: 22 tests.
- Scientific visualizations: 18 tests.
- MLflow publication planning: 22 tests.
- MLflow publication integration: 15 tests.
- Reporting and publication CLI: 22 tests.

Total new integration tests: 165.

The complete unified QARW integration suite contains
489 passing tests with zero failures and one existing
dependency deprecation warning.

Live publication and independent artifact verification
were successfully completed against the existing
local MLflow tracking server.

The packaged development CLI reproduced the same
verified scientific report and publication plan
without repeating compiler execution.

The existing 118-run ECDLP literature benchmarking
experiment was preserved throughout publication.

Historical research datasets and literature
benchmarking artifacts remain unchanged.

## 13. Final packaging and compatibility regression

The final targeted compatibility regression completed
with the following results:

- 894 tests passed.
- 43 subtests passed.
- Zero failures.
- One existing dependency deprecation warning.
- Pytest execution time: 43.71 seconds.

The regression includes the complete unified QARW
integration suite, literature benchmarking tests,
legacy compiler analysis and visualization tests,
logical fault-tolerant resource estimation tests and
physical surface-code scenario validation.

The distributable wheel was successfully built:

q8s_runtime-0.3.0-py3-none-any.whl

SHA-256 of the audited wheel:

111f6704a8e60fa7d1152be8b3df8a180eb3d5a95bcd6256a70b0c6740b65b8e

The wheel audit verified:

- All 21 QARW package modules.
- The qarw console-script entry point.
- All seven packaged CLI commands.
- Independent installation into temporary storage.
- Execution outside the development repository.
- Scientific report generation and verification.
- Exact reproduction of the verified report identity.
- Exact reproduction of the publication plan identity.
- Read-only verification of the live MLflow publication.
- Isolated initial publication of ten observations.
- Repeated publication creating zero additional runs.
- Independent artifact and metric verification.

The wheel audit uses the existing development
dependency environment. A fresh dependency-resolution
environment and a new full repository-wide regression
are outside this milestone's validation scope.

The audited wheel hash identifies the specific built
artifact and is not a claim of byte-reproducible
wheel construction across environments.

## 14. Historical scientific reproducibility

The previously verified literature benchmarking
snapshot remains unchanged:

884dd7aa27293977b9556a6cbc9231e8ce962aca259916ef0199018d320a69d7

Its verified MLflow publication plan also remains
unchanged:

306636a6eb27dc331a11ac386a1da084a4753d7ee623d85ccec9048a54c82728

Independent read-only verification confirmed:

- 118 historical MLflow runs.
- 118 configuration artifacts.
- 176 additional artifacts.
- Zero newly created runs.
- Original summary run identity preserved.

The previous logical and physical resource estimator
implementations, literature research inputs and
historical benchmarking datasets remain unchanged.

## 15. Milestone closure

Milestone 9.5 is complete within its documented
scientific, methodological and software scope.

The unified QARW framework now supports reusable
quantum circuit profiling, controlled compiler studies,
logical resource estimation, conditional physical
resource estimation, reproducible scientific
reporting and verified MLflow publication.

These capabilities are accessible through both the
packaged Python API and the command-line interface.

The framework preserves the methodological
distinctions between compiler observations,
logical resource estimates and conditional
physical projections.

No unsupported production-scale attack prediction,
cross-resource-level numerical ranking or actual
quantum hardware performance claim is established.

Generated demonstration reports, temporary wheel
builds, local tracking storage and environment-specific
publication receipts are not included in this commit.
