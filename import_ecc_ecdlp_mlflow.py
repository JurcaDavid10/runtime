"""Import validated modulo-17 ECDLP research resources into MLflow."""

import argparse
import json
import os
import tempfile

from collections import Counter
from pathlib import Path

from import_ecc_scalar_mlflow import (
    RunSpec,
    canonical_hash,
    scalar_param,
    metric_values,
    existing_runs,
    verify_run,
    publish,
)

from consolidate_ecc_ecdlp_resources import (
    require,
    read_verified,
    sha256_file,
)

from report_ecc_ecdlp_resources import (
    FIGURES,
    ROOT,
    OUTPUT_ROOT as REPORT_ROOT,
    load_snapshot as load_report_study,
    make_summary,
)


EXPERIMENT = "QARW-ECC-ECDLP-Resources"

DEFAULT_TRACKING_URI = "http://127.0.0.1:5002"

SCHEMA_VERSION = 1

STAGES = (
    "source",
    "compiler",
    "logical",
    "sampling",
    "summary",
)

SOURCE_METRICS = (
    "source_qubits",
    "source_clbits",
    "oracle_source_operations",
    "preparation_operations",
    "fourier_operations",
    "measurement_operations",
    "unitary_source_operations",
    "measured_source_operations",
    "unitary_depth_lower_bound",
    "unitary_depth_upper_bound",
    "measured_depth_lower_bound",
    "measured_depth_upper_bound",
    "unitary_overhead_operations",
    "unitary_overhead_percent",
)

COMPILER_KNOWN_METRICS = (
    "oracle_source_qubits",
    "oracle_source_depth",
    "oracle_source_operations",
    "oracle_attempt_count",
    "preparation_compiled_operations",
    "fourier_compiled_operations",
    "measurement_operations",
)

COMPILER_TOTAL_METRICS = (
    "oracle_compiled_operations",
    "oracle_compiled_depth",
    "oracle_cx_count",
    "oracle_u_count",
    "compiled_qubits",
    "compiled_operations",
    "compiled_depth_lower_bound",
    "compiled_depth_upper_bound",
    "cx_count",
    "u_count",
    "measured_program_operations",
)

LOGICAL_METRICS = (
    "logical_qubits",
    "oracle_t_count",
    "oracle_t_depth",
    "oracle_clifford_count",
    "qft_t_count",
    "qft_t_depth",
    "qft_clifford_count",
    "preparation_clifford_count",
    "measurement_operations",
    "t_count",
    "t_depth_lower_bound",
    "t_depth_upper_bound",
    "clifford_count",
    "magic_states",
    "fourier_t_overhead_percent",
    "rotation_error_bound",
    "two_register_operator_error_bound",
)

SAMPLING_METRICS = (
    "shots",
    "verified_count",
    "rejected_count",
    "uninformative_count",
    "verified_candidate_probability",
    "rejected_candidate_probability",
    "uninformative_probability",
    "distinct_samples",
)

COMMON_PARAMS = (
    "architecture",
    "k_bits",
    "ell_bits",
    "total_scalar_bits",
    "field_modulus",
    "curve_order",
    "base_g",
    "base_q",
    "point_bits",
    "qiskit_version",
    "optimization_level",
    "seed",
    "basis_gates",
    "mcx_policy",
    "epsilon_per_rotation",
    "oracle_job_id",
    "fourier_job_id",
    "oracle_status",
    "oracle_metric_kind",
    "count_method",
    "depth_method",
    "missing_denominators",
    "full_circuit_constructed",
    "joint_compilation_performed",
)


def load_snapshot(root, report_dir):
    """Validate the complete ECDLP research snapshot."""

    root = Path(root)
    report_dir = Path(report_dir)

    study = load_report_study(root)
    summary = make_summary(study)

    manifest_path = report_dir / "report_manifest.json"

    raw, manifest_digest = read_verified(manifest_path)

    manifest = json.loads(raw)

    require(
        manifest["operation"] == "ecdlp_mod17"
        and manifest["stage"] == "comparative_reporting"
        and manifest["full_arithmetic_circuit_constructed"] is False
        and manifest["joint_compilation_performed"] is False,
        "Incompatible ECDLP report manifest",
    )

    require(
        manifest["input_sha256"] == study["input_sha256"],
        "Report input provenance mismatch",
    )

    outputs = manifest["output_sha256"]

    require(
        set(outputs) == {*FIGURES, "summary_metrics.json"},
        "Unexpected report artifact set",
    )

    for name, digest in outputs.items():
        read_verified(report_dir / name, digest)

    require(
        json.loads(
            (report_dir / "summary_metrics.json").read_text()
        ) == summary,
        "Report summary differs from validated resource data",
    )

    snapshot = canonical_hash({
        "schema_version": SCHEMA_VERSION,
        "operation": "ecdlp_mod17",
        "inputs": manifest["input_sha256"],
        "outputs": outputs,
        "report_manifest_sha256": manifest_digest,
    })

    artifacts = []

    for relative, digest in sorted(
        manifest["input_sha256"].items()
    ):
        path = Path(relative)

        require(
            not path.is_absolute()
            and ".." not in path.parts,
            f"Invalid artifact path: {relative}",
        )

        artifacts.append((
            root / path,
            (Path("datasets") / path.parent).as_posix(),
            digest,
        ))

    for name, digest in sorted(outputs.items()):
        artifacts.append((
            report_dir / name,
            "reports",
            digest,
        ))

    artifacts.append((
        manifest_path,
        "reports",
        manifest_digest,
    ))

    return study, summary, snapshot, tuple(artifacts)


def stringify_params(params):
    return {
        key: scalar_param(value)
        for key, value in params.items()
        if value is not None
    }


def base_params(stage, status):
    return {
        "operation": "ecdlp_mod17",
        "benchmark_stage": stage,
        "measurement_status": status,
        "field_modulus": 17,
        "curve_order": 19,
        "base_g": [5, 1],
        "base_q": [0, 6],
    }


def resource_spec(stage, row):
    require(
        stage in ("source", "compiler", "logical"),
        f"Unsupported resource stage: {stage}",
    )

    status = (
        row.get("measurement_status", "composed_prediction")
        if stage == "source"
        else row["status"]
    )

    params = base_params(stage, status)

    params.update({
        key: row[key]
        for key in COMMON_PARAMS
        if key in row
    })

    tags = {}

    if stage == "source":

        metrics = metric_values(row, SOURCE_METRICS)

        tags["qarw.resource_provenance"] = (
            "source_component_composition"
        )

    elif stage == "compiler":

        metrics = metric_values(
            row,
            COMPILER_KNOWN_METRICS,
        )

        totals = metric_values(
            row,
            COMPILER_TOTAL_METRICS,
        )

        # "Measured program" in the resource table means
        # the program with measurement instructions attached.
        # It does not mean that the whole circuit was executed.
        if "measured_program_operations" in totals:

            totals["program_operations_including_measurements"] = (
                totals.pop("measured_program_operations")
            )

        if status == "composed_measured_components":

            require(
                row["oracle_metric_kind"] == "measured",
                "Compiler measurement provenance mismatch",
            )

            metrics.update(totals)

        elif status == "composed_l0_extrapolation":

            require(
                row["oracle_metric_kind"]
                == "unvalidated_extrapolation"
                and row["optimization_level"] == 0,
                "Invalid compiler extrapolation provenance",
            )

            metrics.update({
                f"predicted_{key}": value
                for key, value in totals.items()
            })

        elif status == "unmeasured_no_prediction":

            require(
                not totals,
                "Unavailable compiler configuration has totals",
            )

        else:

            raise ValueError(f"Unknown compiler status: {status}")

        tags.update({
            "qarw.oracle_status": row["oracle_status"],
            "qarw.resource_provenance": row["oracle_metric_kind"],
            "qarw.joint_compilation": "false",
        })

    else:

        metrics = metric_values(row, LOGICAL_METRICS)

        require(
            status in ("validated", "unmet_precision"),
            "Unexpected logical resource status",
        )

        if status == "unmet_precision":

            require(
                all(
                    key not in metrics
                    for key in (
                        "t_count",
                        "clifford_count",
                        "magic_states",
                        "t_depth_lower_bound",
                        "t_depth_upper_bound",
                        "qft_t_count",
                    )
                ),
                "Unmet precision contains complete logical totals",
            )

        tags.update({
            "qarw.resource_provenance": (
                "validated_component_composition"
            ),
            "qarw.precision_status": status,
        })

    return RunSpec(
        key=f"{stage}:{row['job_id']}",
        name=f"{stage}_{row['job_id']}",
        stage=stage,
        status=status,
        params=stringify_params(params),
        metrics=metrics,
        tags=tags,
        record={
            "stage": stage,
            "resource": row,
        },
    )


def sampling_spec(report, row):
    status = (
        "verified_recovery"
        if row["recovered"]
        else "no_verified_recovery"
    )

    params = base_params("sampling", status)

    params.update({
        "domain_size": report["domain_size"],
        "sampling_method": report["method"],
        "shots": row["shots"],
        "seed": row["seed"],
        "recovered_scalar": row["recovered_scalar"],
        "recovered": row["recovered"],
        "execution_scope": "conditional_scalar_statevector",
    })

    metrics = metric_values(row, SAMPLING_METRICS)

    metrics.update({
        "max_reference_probability_error": report[
            "max_reference_probability_error"
        ],
        "theoretical_verified_probability": report[
            "theoretical"
        ]["verified_candidate_probability"],
        "theoretical_rejected_probability": report[
            "theoretical"
        ]["rejected_candidate_probability"],
        "theoretical_uninformative_probability": report[
            "theoretical"
        ]["uninformative_probability"],
    })

    identity = f"shots{row['shots']}_seed{row['seed']}"

    return RunSpec(
        key=f"sampling:{identity}",
        name=f"sampling_{identity}",
        stage="sampling",
        status=status,
        params=stringify_params(params),
        metrics=metrics,
        tags={
            "qarw.resource_provenance": "simulated_sampling",
            "qarw.hardware_execution": "false",
        },
        record={
            "stage": "sampling",
            "method": report["method"],
            "theoretical": report["theoretical"],
            "resource": row,
        },
    )


def summary_spec(summary, snapshot, artifacts):
    metrics = metric_values(summary, (
        "source_configurations",
        "sampling_runs",
        "sampling_total_shots",
        "sampling_verified_recoveries",
        "sampling_reference_error",
    ))

    for stage in ("compiler", "logical"):

        for status, count in summary[
            f"{stage}_status_counts"
        ].items():

            metrics[f"{stage}_{status}_count"] = count

    for row in summary["full_width_principal_comparisons"]:

        prefix = (
            f"eps_{row['epsilon_per_rotation']:.0e}"
            .replace("-", "_")
        )

        for architecture in ("baseline", "optimized_rccx"):

            for metric, value in row[architecture].items():

                metrics[
                    f"{prefix}_{architecture}_{metric}"
                ] = value

        for metric, reduction in row[
            "reduction_percent"
        ].items():

            metrics[
                f"{prefix}_{metric}_reduction_percent"
            ] = reduction

        metrics[
            f"{prefix}_fourier_operator_error_bound"
        ] = row["fourier_operator_error_bound"]

    for row in summary["sampling_summary"]:

        prefix = f"sampling_{row['shots_per_run']}"

        for field in (
            "verified_probability",
            "rejected_probability",
            "uninformative_probability",
            "verified_frequency_min",
            "verified_frequency_max",
        ):
            metrics[f"{prefix}_{field}"] = row[field]

    metrics["figure_count"] = len(FIGURES)

    metrics["snapshot_artifact_count"] = len(artifacts)

    params = base_params("summary", "validated")

    params.update({
        "report_precision": summary["report_precision"],
        "sampling_method": summary["sampling_method"],
        "full_arithmetic_circuit_constructed": False,
        "joint_compilation_performed": False,
        "hardware_execution": False,
    })

    return RunSpec(
        key="summary:study",
        name=f"ecdlp_summary_{snapshot[:12]}",
        stage="summary",
        status="validated",
        params=stringify_params(params),
        metrics=metrics,
        tags={
            "qarw.resource_provenance": "validated_study_summary",
        },
        record={
            "summary": summary,
            "snapshot_sha256": snapshot,
        },
        artifacts=artifacts,
    )


def make_specs(study, summary, snapshot, artifacts):
    specs = []

    for stage in ("source", "compiler", "logical"):

        specs.extend(
            resource_spec(stage, row)
            for row in study[stage]
        )

    specs.extend(
        sampling_spec(study["sampling"], row)
        for row in study["sampling"]["runs"]
    )

    specs.append(
        summary_spec(summary, snapshot, artifacts)
    )

    require(
        len({spec.key for spec in specs}) == len(specs),
        "Duplicate planned MLflow import key",
    )

    return specs


def plan_summary(specs, snapshot, experiment, tracking_uri):
    return {
        "experiment": experiment,
        "tracking_uri": tracking_uri,
        "snapshot_sha256": snapshot,
        "planned_runs": len(specs),
        "stage_counts": dict(Counter(
            spec.stage for spec in specs
        )),
        "measurement_status_counts": {
            stage: dict(Counter(
                spec.status
                for spec in specs
                if spec.stage == stage
            ))
            for stage in STAGES
        },
    }


def verify_downloaded_artifacts(client, run_id, spec):
    """Verify actual server-side artifact contents."""

    with tempfile.TemporaryDirectory() as temporary:

        downloaded = Path(client.download_artifacts(
            run_id,
            "benchmark/configuration.json",
            temporary,
        ))

        require(
            json.loads(downloaded.read_text()) == spec.record,
            f"Downloaded configuration mismatch: {run_id}",
        )

        for path, directory, digest in spec.artifacts:

            relative = (
                Path(directory) / Path(path).name
            ).as_posix()

            downloaded = Path(client.download_artifacts(
                run_id,
                relative,
                temporary,
            ))

            require(
                sha256_file(downloaded) == digest,
                f"Downloaded artifact hash mismatch: {relative}",
            )


def publish_verified(
    client,
    entity_types,
    specs,
    snapshot,
    experiment_name,
):
    """Publish only missing runs after verifying existing contents."""

    expected = {
        spec.key: spec for spec in specs
    }

    experiment = client.get_experiment_by_name(
        experiment_name
    )

    # Do not publish anything if an existing run is corrupted.
    if experiment is not None:

        found = existing_runs(
            client,
            experiment.experiment_id,
            snapshot,
        )

        require(
            set(found) <= set(expected),
            "Unexpected existing import keys",
        )

        for key, run in found.items():

            verify_run(run, expected[key], snapshot)

            verify_downloaded_artifacts(
                client,
                run.info.run_id,
                expected[key],
            )

    result = publish(
        client,
        entity_types,
        specs,
        snapshot,
        experiment_name,
    )

    # Re-download newly uploaded artifacts and verify their content.
    for row in result["runs"]:

        if row["action"] != "created":
            continue

        run_id = row["run_id"]

        try:

            verify_downloaded_artifacts(
                client,
                run_id,
                expected[row["key"]],
            )

        except Exception:

            try:

                client.set_tag(
                    run_id,
                    "qarw.import_complete",
                    "false",
                )

                client.set_terminated(
                    run_id,
                    status="FAILED",
                )

            except Exception:
                pass

            raise

    result["verified_configuration_artifacts"] = len(specs)

    result["verified_snapshot_artifacts"] = sum(
        len(spec.artifacts) for spec in specs
    )

    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--input-root",
        type=Path,
        default=ROOT,
    )

    parser.add_argument("--report-dir", type=Path)

    parser.add_argument(
        "--tracking-uri",
        default=os.environ.get(
            "MLFLOW_TRACKING_URI",
            DEFAULT_TRACKING_URI,
        ),
    )

    parser.add_argument(
        "--experiment",
        default=EXPERIMENT,
    )

    parser.add_argument(
        "--plan-only",
        action="store_true",
    )

    parser.add_argument(
        "--receipt",
        type=Path,
    )

    args = parser.parse_args(argv)

    report_dir = (
        args.report_dir
        or args.input_root / "ecc_ecdlp/comparison_reports"
    )

    try:

        if args.receipt is not None and args.receipt.exists():

            raise FileExistsError(
                f"Receipt already exists: {args.receipt}"
            )

        study, summary, snapshot, artifacts = load_snapshot(
            args.input_root,
            report_dir,
        )

        specs = make_specs(
            study,
            summary,
            snapshot,
            artifacts,
        )

        plan = plan_summary(
            specs,
            snapshot,
            args.experiment,
            args.tracking_uri,
        )

        if args.plan_only:

            print(json.dumps(plan, indent=2))

            return 0

        from mlflow.tracking import MlflowClient
        from mlflow.entities import Metric, Param, RunTag

        client = MlflowClient(
            tracking_uri=args.tracking_uri
        )

        result = publish_verified(
            client,
            (Metric, Param, RunTag),
            specs,
            snapshot,
            args.experiment,
        )

        if args.receipt is not None:

            args.receipt.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with args.receipt.open("x") as handle:

                json.dump(
                    {**plan, **result},
                    handle,
                    indent=2,
                    allow_nan=False,
                )

                handle.write("\n")

        print()
        print(
            f"Experiment: {args.experiment} "
            f"(ID {result['experiment_id']})"
        )

        print("Snapshot:", snapshot)
        print("Created:", result["created"])
        print("Skipped:", result["skipped"])
        print("Summary run ID:", result["summary_run_id"])

        print(
            "Verified configuration artifacts:",
            result["verified_configuration_artifacts"],
        )

        print(
            "Verified snapshot artifacts:",
            result["verified_snapshot_artifacts"],
        )

        return 0

    except (OSError, ValueError, TypeError, KeyError) as exc:

        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
