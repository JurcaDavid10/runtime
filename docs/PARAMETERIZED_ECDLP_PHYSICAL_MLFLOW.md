# Parameterized ECDLP Physical Resource MLflow Integration

## Milestone

Milestone 8.7.3F integrates the verified parameterized ECDLP
physical resource study with the QARW MLflow experiment tracker.

## Experiment

QARW-ECC-Parameterized-ECDLP-Physical-Resources

The integration reuses the established QARW RunSpec and
publish_verified implementations, including deterministic run
identification, idempotent imports and downloaded artifact
integrity verification.

## Dataset scope

| Dataset | Configurations | Grouped runs |
|---|---:|---:|
| Reference recovery | 20,640 | 90 |
| Hardware recovery | 11,664 | 486 |
| Factory recovery | 2,592 | 108 |
| Total | 34,896 | 684 |

A consolidated summary run brings the total to 685 MLflow runs.

Each configuration group is identified by its recovery dataset,
hardware scenario, field modulus and arithmetic architecture.

Individual configuration records are preserved in group artifacts.

## Scientific metric semantics

Logical resource statistics include all applicable configurations.

Physical resource projections are aggregated only over physically
feasible configurations. Conservative physical recovery cost bounds
are aggregated only over certified configurations.

Numeric distributions include minimum, median, maximum and
available-value count. Missing estimates are not replaced with zero.

Marginal distribution statistics do not represent jointly optimal
configurations.

## Recovery certification

| Status | Configurations |
|---|---:|
| CERTIFIED | 24,004 |
| PHYSICALLY_INFEASIBLE | 8,982 |
| NO_LOGICAL_CERTIFICATE | 1,910 |

The study records 65,832 group-level scientific metric values.

These results represent conditional model-based physical resource
projections and not actual quantum hardware execution.

The physical model is surface_code_serial_scenario_v1, using
additive physical failure union bounds and independent sequential
identical executions for the recovery cost estimates.

The source manifests retain the hardware assumptions, provenance,
confidence levels and model limitations. Results from the bounded
tested fields must not be interpreted as measured resource costs
for production-size cryptographic curves.

## Integrity and reproducibility

Before constructing any MLflow runs, the importer verifies:

- Four experiment/report manifests.
- 641 declared SHA-256 integrity checks covering 202 unique files.
- All 22 CSV/JSON dataset pairs and their record counts.
- Unique integrated recovery configuration identifiers.
- One-to-one coverage of physical source configurations.
- Consistency of recovery status counts and report summaries.
- Deterministic grouping and complete configuration preservation.

The consolidated summary run contains 59 snapshot artifacts,
including all four manifests, datasets, analytical reports and
scientific visualizations.

Snapshot SHA-256:

49be0e6e3be04fdd4f6f13ae8bdb263d5e2bad89e4945c188d2e0ef2b99504bc

## Usage

Validate without publishing:

    python import_ecc_parameterized_ecdlp_physical_mlflow.py \
        --validate-only

Construct the complete import plan:

    python import_ecc_parameterized_ecdlp_physical_mlflow.py \
        --plan-only

Publish to an existing MLflow tracking server:

    python import_ecc_parameterized_ecdlp_physical_mlflow.py \
        --publish \
        --tracking-uri http://127.0.0.1:5002

An optional --receipt path records the publication outcome.

## Verified import results

Validated on macOS, Python 3.10.22, MLflow 3.17.2.

| Verification | Initial import | Repeat import |
|---|---:|---:|
| Created runs | 685 | 0 |
| Skipped runs | 0 | 685 |
| Verified run record artifacts | 685 | 685 |
| Verified snapshot artifacts | 59 | 59 |
| Runtime (seconds) | 129.44 | 69.79 |

Both imports returned the same snapshot and summary run ID.

The repeat import verified existing contents without creating
duplicate MLflow runs.

## Local experiment reference

The validated local MLflow experiment ID is 210831236554042310.

The consolidated summary run ID is:

12c062ae9fb9465f876d817161a3c1fc

These identifiers refer to the local tracking backend and are not
portable identifiers for other MLflow installations.
