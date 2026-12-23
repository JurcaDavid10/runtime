"""Publish the validated ECC double-scalar study to MLflow.

Measured resources, aborted attempts, deferred configurations and
compiler predictions remain distinguishable. Publishing reuses the
existing content-addressed, idempotent scalar study infrastructure.
"""

import argparse
import json
import os

from collections import Counter
from pathlib import Path

from benchmark_ecc_scalar_multiplication import write_json

from benchmark_ecc_double_scalar_multiplication import OUTPUT_ROOT

from benchmark_ecc_double_scalar_compiler import OPERATION

from consolidate_ecc_double_scalar_compiler import PREDICTION_METRICS

from report_ecc_double_scalar_multiplication import (
    FIGURES,
    load_study,
    summarize,
    sha256,
)

from import_ecc_scalar_mlflow import (
    RunSpec,
    SCHEMA_VERSION,
    RESOURCE_METRICS,
    require,
    canonical_hash,
    read_json,
    scalar_param,
    metric_values,
    guard_metrics,
    publish,
)


EXPERIMENT = "QARW-ECC-Double-Scalar-Multiplication-Resources"

DEFAULT_TRACKING_URI = "http://127.0.0.1:5002"

STAGES = (
    "construction",
    "compiler",
    "logical",
    "components",
    "compiler_prediction",
    "summary",
)


def load_snapshot(root, report_dir):
    """Revalidate the complete study and report artifact hashes."""

    root = Path(root)
    report_dir = Path(report_dir)

    study = load_study(root)

    manifest_path = report_dir / "report_manifest.json"

    manifest = read_json(manifest_path)

    require(
        manifest.get("stage") == "double_scalar_comparison_report"
        and manifest.get("operation") == OPERATION
        and manifest.get("status") == "complete"
        and manifest.get("figure_count") == len(FIGURES),
        "Incompatible or incomplete comparison report.",
    )

    require(
        manifest["input_sha256"] == study["input_hashes"],
        "Report input hashes disagree with validated study.",
    )

    outputs = manifest["output_sha256"]

    require(
        set(outputs) == set(FIGURES) | {"summary_metrics.json"},
        "Unexpected report artifact set.",
    )

    for name, digest in outputs.items():

        require(
            sha256(report_dir / name) == digest,
            f"Report hash mismatch: {name}",
        )

    summary = summarize(study)

    require(
        read_json(report_dir / "summary_metrics.json") == summary,
        "Report summary disagrees with validated study.",
    )

    snapshot_data = {
        "schema_version": SCHEMA_VERSION,
        "operation": OPERATION,
        "inputs": study["input_hashes"],
        "outputs": outputs,
        "report_manifest_sha256": sha256(manifest_path),
    }

    snapshot = canonical_hash(snapshot_data)

    artifacts = []

    for relative, digest in sorted(
        study["input_hashes"].items()
    ):

        path = Path(relative)

        require(
            not path.is_absolute()
            and ".." not in path.parts,
            f"Invalid artifact path: {relative}",
        )

        require(
            sha256(root / path) == digest,
            f"Input hash mismatch: {relative}",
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
        snapshot_data["report_manifest_sha256"],
    ))

    return study, summary, snapshot, tuple(artifacts)


def common_params(stage, job, status):

    params = {
        "operation": OPERATION,
        "benchmark_stage": stage,
        "architecture": job["architecture"],
        "measurement_status": status,
        "field_modulus": 17,
        "curve_order": 19,
        "base_g": [5, 1],
        "base_q": [0, 6],
    }

    for key in (
        "k_bits",
        "ell_bits",
        "total_scalar_bits",
        "optimization_level",
        "seed",
        "mcx_policy",
    ):

        if key in job:

            params[key] = job[key]

    if stage in ("compiler", "compiler_prediction"):

        params["basis_gates"] = ["u", "cx"]

    return params


def attempt_spec(stage, job, resource, study):

    status = job["status"]

    require(
        (resource is not None) == (status == "measured"),
        f"Resource/status mismatch: {job['job_id']}",
    )

    if status == "measured":

        require(
            job["guard_status"] == "completed"
            and job["return_code"] == 0,
            f"Invalid measured attempt: {job['job_id']}",
        )

    source_run = Path(job["source_run"]).name

    params = common_params(stage, job, status)

    params["source_run"] = source_run

    params["evidence_type"] = (
        "measurement" if resource is not None
        else "attempt_record"
    )

    for key in ("memory_limit_bytes", "reserve_bytes"):

        if key in job:

            params[f"guard_{key}"] = job[key]

    metrics = guard_metrics(job)

    record = {
        "stage": stage,
        "job": job,
        "resource": resource,
    }

    tags = {
        "qarw.guard_status": job["guard_status"],
        "qarw.evidence_type": params["evidence_type"],
    }

    if resource is not None:

        metrics.update(
            metric_values(
                resource,
                RESOURCE_METRICS[stage],
            )
        )

        for key in (
            "qiskit_version",
            "decomposition_method",
            "method",
        ):

            if key in resource:

                params[key] = resource[key]

        if stage == "logical":

            composition = study["composition"][job["job_id"]]

            record["composition_prediction"] = composition

            tags["qarw.composition_prediction_status"] = (
                composition["prediction_status"]
            )

            metrics["composition_exact_metrics"] = (
                composition["matched_metric_count"]
            )

            metrics["composition_expected_metrics"] = (
                composition["expected_metric_count"]
            )

            for metric in (
                "logical_qubits",
                "t_count",
                "t_depth",
                "clifford_count",
            ):

                metrics[f"composition_predicted_{metric}"] = (
                    composition[f"predicted_{metric}"]
                )

                metrics[f"composition_error_{metric}"] = (
                    composition[f"error_{metric}"]
                )

    return RunSpec(
        key=f"{stage}:{source_run}:{job['job_id']}",
        name=f"{stage}_{job['job_id']}_{source_run}",
        stage=stage,
        status=status,
        params={
            key: scalar_param(value)
            for key, value in params.items()
        },
        metrics=metrics,
        tags=tags,
        record=record,
    )


def deferred_spec(job):

    require(
        job["status"] == "not_attempted_policy"
        and job["attempt_count"] == 0,
        "Invalid deferred configuration.",
    )

    params = common_params(
        "compiler",
        job,
        "not_attempted_policy",
    )

    params["evidence_type"] = "policy_deferred"

    return RunSpec(
        key=f"compiler:deferred:{job['job_id']}",
        name=f"compiler_deferred_{job['job_id']}",
        stage="compiler",
        status="not_attempted_policy",
        params={
            key: scalar_param(value)
            for key, value in params.items()
        },
        metrics={},
        tags={
            "qarw.evidence_type": "policy_deferred",
        },
        record={
            "stage": "compiler",
            "job": job,
            "resource": None,
        },
    )


def prediction_spec(rows):

    require(
        len(rows) == len(PREDICTION_METRICS)
        and {row["metric"] for row in rows}
        == set(PREDICTION_METRICS),
        "Incomplete or duplicate compiler prediction metrics.",
    )

    first = rows[0]

    kind = first["prediction_kind"]

    require(
        kind in (
            "calibration",
            "held_out_validation",
            "unmeasured_extrapolation",
        ),
        "Invalid compiler prediction classification.",
    )

    require(
        first["optimization_level"] == 0,
        "Unexpected non-L0 prediction.",
    )

    for row in rows:

        require(
            all(
                row[key] == first[key]
                for key in (
                    "job_id",
                    "architecture",
                    "k_bits",
                    "ell_bits",
                    "total_scalar_bits",
                    "optimization_level",
                    "seed",
                    "model",
                    "calibration_job_id",
                    "prediction_kind",
                )
            ),
            "Compiler prediction metadata mismatch.",
        )

    params = common_params(
        "compiler_prediction",
        first,
        kind,
    )

    params.update(
        evidence_type="prediction",
        prediction_kind=kind,
        model=first["model"],
        calibration_job_id=first["calibration_job_id"],
    )

    metrics = {}

    for row in rows:

        metric = row["metric"]

        if kind == "unmeasured_extrapolation":

            require(
                row["measured_value"] is None
                and row["absolute_error"] is None
                and row["relative_error_percent"] is None,
                "Extrapolation contains invented measurements.",
            )

        else:

            require(
                row["measured_value"] is not None,
                "Measured prediction comparison lacks reference.",
            )

        for field in (
            "predicted_value",
            "measured_value",
            "absolute_error",
            "relative_error_percent",
        ):

            value = row[field]

            if value is not None:

                prefix = (
                    "reference_measured"
                    if field == "measured_value"
                    else "predicted"
                    if field == "predicted_value"
                    else field
                )

                metrics[f"{prefix}_{metric}"] = value

    return RunSpec(
        key=f"compiler_prediction:{first['job_id']}",
        name=f"prediction_{first['job_id']}",
        stage="compiler_prediction",
        status=kind,
        params={
            key: scalar_param(value)
            for key, value in params.items()
        },
        metrics=metrics,
        tags={
            "qarw.evidence_type": "prediction",
            "qarw.prediction_kind": kind,
        },
        record={
            "stage": "compiler_prediction",
            "predictions": rows,
        },
    )


def make_specs(study, summary, snapshot, artifacts):

    specs = []

    for stage in (
        "construction",
        "compiler",
        "logical",
        "components",
    ):

        for job in study["attempts"][stage]:

            resource = (
                study[stage][job["job_id"]]
                if job["status"] == "measured"
                else None
            )

            specs.append(
                attempt_spec(
                    stage,
                    job,
                    resource,
                    study,
                )
            )

    for job in study["compiler_status"].values():

        if job["status"] == "not_attempted_policy":

            specs.append(deferred_spec(job))

    grouped_predictions = {}

    for row in study["compiler_predictions"]:

        grouped_predictions.setdefault(
            row["job_id"],
            [],
        ).append(row)

    for rows in grouped_predictions.values():

        specs.append(prediction_spec(rows))

    metrics = {}

    for stage, coverage in summary["coverage"].items():

        for key, value in coverage.items():

            if type(value) in (int, float):

                metrics[f"{stage}_{key}"] = value

        for status, count in coverage["attempt_status_counts"].items():

            metrics[f"{stage}_{status}_attempt_count"] = count

    for status, count in summary[
        "compiler_configuration_status_counts"
    ].items():

        metrics[f"compiler_configuration_{status}_count"] = count

    for family in (
        "composition",
        "compiler_l0_prediction",
    ):

        for key, value in summary[family].items():

            if type(value) in (int, float):

                metrics[f"{family}_{key}"] = value

    metrics["figure_count"] = len(FIGURES)

    specs.append(
        RunSpec(
            key="summary:study",
            name=f"study_summary_{snapshot[:12]}",
            stage="summary",
            status="validated",
            params={
                "operation": OPERATION,
                "benchmark_stage": "summary",
                "measurement_status": "validated",
                **{
                    key: scalar_param(value)
                    for key, value in summary["scope"].items()
                },
            },
            metrics=metrics,
            tags={
                "qarw.evidence_type": "study_summary",
            },
            record={
                "summary": summary,
                "snapshot_sha256": snapshot,
            },
            artifacts=artifacts,
        )
    )

    require(
        len({spec.key for spec in specs}) == len(specs),
        "Duplicate planned import key.",
    )

    return specs


def plan_summary(
    specs,
    snapshot,
    experiment,
    tracking_uri,
):

    return {
        "experiment": experiment,
        "tracking_uri": tracking_uri,
        "snapshot_sha256": snapshot,
        "planned_runs": len(specs),
        "stage_counts": dict(
            Counter(spec.stage for spec in specs)
        ),
        "measurement_status_counts": {
            stage: dict(
                Counter(
                    spec.status
                    for spec in specs
                    if spec.stage == stage
                )
            )
            for stage in STAGES
        },
    }


def main(argv=None):

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--input-root",
        type=Path,
        default=OUTPUT_ROOT,
    )

    parser.add_argument(
        "--report-dir",
        type=Path,
    )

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
        or args.input_root / "comparison_reports"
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

        result = publish(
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

            write_json(
                args.receipt,
                {**plan, **result},
            )

        print(
            f"Experiment: {args.experiment} "
            f"(ID {result['experiment_id']})"
        )

        print(f"Snapshot: {snapshot}")
        print(f"Created: {result['created']}")
        print(f"Skipped: {result['skipped']}")
        print(f"Summary run ID: {result['summary_run_id']}")

        return 0

    except (OSError, ValueError, TypeError, KeyError) as exc:

        parser.error(str(exc))


if __name__ == "__main__":

    raise SystemExit(main())
