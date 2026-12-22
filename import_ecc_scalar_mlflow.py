"""Publish the validated ECC scalar multiplication study to MLflow.

No workers or quantum circuits are constructed. A content-addressed snapshot
and configuration key make repeated imports idempotent. Guard-aborted jobs
contain only observed guard metrics, never invented circuit resources.
"""

import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
from time import time

from benchmark_ecc_scalar_multiplication import OUTPUT_ROOT, write_json
from benchmark_ecc_scalar_compiler import OPERATION, RESOURCE_FIELDS as COMPILER_FIELDS
from benchmark_ecc_scalar_logical import RESOURCE_FIELDS as LOGICAL_FIELDS
from report_ecc_scalar_multiplication import (
    FIGURES, GIB, load_study, summarize, sha256,
)


EXPERIMENT = "QARW-ECC-Scalar-Multiplication-Resources"
SCHEMA_VERSION = 1
DEFAULT_TRACKING_URI = "http://127.0.0.1:5000"
STAGES = ("construction", "compiler", "logical", "components")
RESOURCE_METRICS = {
    "construction": (
        "source_qubits", "source_depth", "source_operations",
        "construction_seconds", "metric_extraction_seconds",
    ),
    "compiler": tuple(key for key in COMPILER_FIELDS if key in {
        "source_qubits", "source_depth", "source_operations", "compiled_qubits",
        "compiled_depth", "compiled_operations", "cx_count", "u_count",
        "two_qubit_depth", "transpilation_seconds",
    }),
    "logical": tuple(key for key in LOGICAL_FIELDS if key in {
        "source_qubits", "source_depth", "source_operations", "lowered_qubits",
        "lowered_depth", "lowered_operations", "added_clean_ancillas", "logical_qubits",
        "t_count", "t_depth", "clifford_count", "magic_states", "construction_seconds",
        "source_metric_seconds", "lowering_seconds", "lowered_metric_seconds",
        "estimation_seconds",
    }),
    "components": (
        "source_qubits", "source_depth", "source_operations", "lowered_qubits",
        "lowered_depth", "lowered_operations", "added_clean_ancillas", "logical_qubits",
        "t_count", "t_depth", "clifford_count", "magic_states", "construction_seconds",
        "lowering_seconds", "profiling_seconds",
    ),
}


@dataclass
class RunSpec:
    key: str
    name: str
    stage: str
    status: str
    params: dict
    metrics: dict
    tags: dict
    record: dict
    # (local file, artifact directory, expected SHA-256)
    artifacts: tuple = ()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical_hash(value):
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_snapshot(root, report_dir):
    """Revalidate all resource inputs, reporting hashes, and summary content."""
    root, report_dir = Path(root), Path(report_dir)
    study = load_study(root)
    manifest_path = report_dir / "report_manifest.json"
    manifest = read_json(manifest_path)
    require(manifest.get("stage") == "scalar_comparison_report"
            and manifest.get("operation") == OPERATION
            and manifest.get("status") == "complete"
            and manifest.get("figure_count") == len(FIGURES),
            "Incompatible or incomplete comparison report")
    require(manifest["input_sha256"] == study["input_hashes"],
            "Report input hashes disagree with validated study")
    expected_names = set(FIGURES) | {"summary_metrics.json"}
    outputs = manifest["output_sha256"]
    require(set(outputs) == expected_names, "Unexpected report artifact set")
    for name in sorted(outputs):
        require(sha256(report_dir / name) == outputs[name], f"Report hash mismatch: {name}")
    summary = summarize(study)
    require(read_json(report_dir / "summary_metrics.json") == summary,
            "Report summary disagrees with validated study")
    snapshot_data = {
        "schema_version": SCHEMA_VERSION,
        "inputs": study["input_hashes"],
        "outputs": outputs,
        "report_manifest_sha256": sha256(manifest_path),
    }
    snapshot = canonical_hash(snapshot_data)
    artifacts = []
    for relative, digest in sorted(study["input_hashes"].items()):
        path = Path(relative)
        require(not path.is_absolute() and ".." not in path.parts, "Invalid input artifact path")
        artifacts.append((root / path, (Path("datasets") / path.parent).as_posix(), digest))
    for name, digest in sorted(outputs.items()):
        artifacts.append((report_dir / name, "reports", digest))
    artifacts.append((manifest_path, "reports", snapshot_data["report_manifest_sha256"]))
    return study, summary, snapshot, tuple(artifacts)


def scalar_param(value):
    if isinstance(value, (list, dict, tuple)):
        return json.dumps(value, separators=(",", ":"), sort_keys=True)
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def metric_values(row, fields):
    output = {}
    for key in fields:
        value = row.get(key)
        if value is not None:
            require(type(value) in (float, int) and math.isfinite(value),
                    f"Invalid numeric metric: {key}")
            output[key] = value
    return output


def guard_metrics(job):
    values = metric_values(job, (
        "peak_rss_bytes", "minimum_available_bytes", "elapsed_seconds", "effective_timeout_seconds",
    ))
    if "peak_rss_bytes" in values:
        values["peak_rss_gib"] = values["peak_rss_bytes"] / GIB
    if "minimum_available_bytes" in values:
        values["minimum_available_gib"] = values["minimum_available_bytes"] / GIB
    return values


def configuration_spec(stage, job, resource, study):
    status = job["status"]
    require((resource is not None) == (status == "measured"), "Measurement status mismatch")
    params = {
        "operation": OPERATION, "benchmark_stage": stage, "architecture": job["architecture"],
        "measurement_status": status, "field_modulus": 17, "curve_order": 19,
        "base_point": [5, 1],
    }
    for key in ("scalar_bits", "optimization_level", "seed", "mcx_policy"):
        if key in job:
            params[key] = job[key]
    if stage == "compiler":
        params["basis_gates"] = ["u", "cx"]
    limits = study["manifests"][stage].get("guard_limits", {})
    for key in ("memory_limit_bytes", "reserve_bytes", "timeout_seconds", "poll_interval_seconds"):
        if key in limits:
            params[f"guard_{key}"] = limits[key]
    metrics = guard_metrics(job)
    record = {"stage": stage, "job": job, "resource": resource}
    tags = {"qarw.guard_status": job["guard_status"]}
    if resource is not None:
        metrics.update(metric_values(resource, RESOURCE_METRICS[stage]))
        for key in ("qiskit_version", "decomposition_method", "method"):
            if key in resource:
                params[key] = resource[key]
        if stage == "logical":
            empirical = next(row for row in study["empirical"] if row["job_id"] == job["job_id"])
            composition = study["composition"][job["job_id"]]
            record.update(empirical_prediction=empirical, composition_prediction=composition)
            params["empirical_model_subset"] = empirical["model_subset"]
            tags["qarw.empirical_prediction_status"] = empirical["prediction_status"]
            tags["qarw.composition_prediction_status"] = composition["prediction_status"]
            for name in ("logical_qubits", "t_count", "t_depth"):
                metrics[f"empirical_predicted_{name}"] = empirical[f"predicted_{name}"]
                metrics[f"empirical_error_{name}"] = empirical[f"error_{name}"]
            metrics["composition_exact_metrics"] = composition["matched_metric_count"]
            metrics["composition_expected_metrics"] = composition["expected_metric_count"]
    spec = RunSpec(
        key=f"{stage}:{job['job_id']}", name=f"{stage}_{job['job_id']}",
        stage=stage, status=status,
        params={key: scalar_param(value) for key, value in params.items()},
        metrics=metrics, tags=tags, record=record,
    )
    return spec


def make_specs(study, summary, snapshot, artifacts):
    specs = []
    for stage in STAGES:
        for key, job in study["jobs"][stage].items():
            resource = study[stage].get(key)
            specs.append(configuration_spec(stage, job, resource, study))

    metrics = {}
    for stage, coverage in summary["coverage"].items():
        for key in ("planned", "measured", "peak_rss_gib_measured",
                    "peak_rss_gib_all_attempts", "worker_elapsed_seconds_all_attempts"):
            if coverage[key] is not None:
                metrics[f"{stage}_{key}"] = coverage[key]
        for status, count in coverage["status_counts"].items():
            metrics[f"{stage}_{status}_count"] = count
    for level in summary["compiler_matched_changes"]:
        opt_level = level["optimization_level"]
        for key, value in level.items():
            if key != "optimization_level" and type(value) in (float, int):
                metrics[f"compiler_L{opt_level}_{key}"] = value
    for family in ("empirical", "composition"):
        for key, value in summary[family].items():
            if type(value) in (float, int):
                metrics[f"{family}_{key}"] = value
    metrics["figure_count"] = len(FIGURES)
    specs.append(RunSpec(
        key="summary:study", name=f"study_summary_{snapshot[:12]}", stage="summary",
        status="validated", params={
            "operation": OPERATION, "benchmark_stage": "summary", "measurement_status": "validated",
            **{key: scalar_param(value) for key, value in summary["scope"].items()},
        }, metrics=metrics, tags={}, record={"summary": summary, "snapshot_sha256": snapshot},
        artifacts=artifacts,
    ))
    require(len({spec.key for spec in specs}) == len(specs), "Duplicate planned import key")
    return specs


def expected_tags(spec, snapshot):
    return {
        "mlflow.runName": spec.name,
        "qarw.snapshot_sha256": snapshot,
        "qarw.import_key": spec.key,
        "qarw.stage": spec.stage,
        "qarw.measurement_status": spec.status,
        "qarw.import_schema": str(SCHEMA_VERSION),
        **spec.tags,
    }


def plan_summary(specs, snapshot, experiment, tracking_uri):
    return {
        "experiment": experiment, "tracking_uri": tracking_uri,
        "snapshot_sha256": snapshot, "planned_runs": len(specs),
        "stage_counts": dict(Counter(spec.stage for spec in specs)),
        "measurement_status_counts": {
            stage: dict(Counter(spec.status for spec in specs if spec.stage == stage))
            for stage in (*STAGES, "summary")
        },
    }


def existing_runs(client, experiment_id, snapshot):
    found = {}
    token = None
    while True:
        page = client.search_runs(
            experiment_ids=[experiment_id],
            filter_string=f"tags.`qarw.snapshot_sha256` = '{snapshot}'",
            max_results=1000, page_token=token,
        )
        for run in page:
            key = run.data.tags.get("qarw.import_key")
            require(key and key not in found, f"Missing or duplicate MLflow import key: {key}")
            found[key] = run
        token = getattr(page, "token", None)
        if not token:
            return found


def verify_run(run, spec, snapshot):
    run_id = run.info.run_id
    require(run.info.status == "FINISHED" and run.data.tags.get("qarw.import_complete") == "true",
            f"Existing run is incomplete: {run_id}; inspect it before reimporting")
    for key, value in expected_tags(spec, snapshot).items():
        require(run.data.tags.get(key) == value, f"Existing run tag mismatch: {run_id}/{key}")
    for key, value in spec.params.items():
        require(run.data.params.get(key) == value, f"Existing run param mismatch: {run_id}/{key}")
    require(set(run.data.metrics) == set(spec.metrics),
            f"Existing run metric names mismatch: {run_id}")
    for key, value in spec.metrics.items():
        actual = run.data.metrics.get(key)
        require(actual is not None and math.isclose(actual, value, rel_tol=1e-12, abs_tol=1e-12),
                f"Existing run metric mismatch: {run_id}/{key}")


def verify_artifacts(client, run_id, spec):
    """Check that the server lists the expected uploaded files."""
    groups = {"benchmark": {"benchmark/configuration.json"}}
    for path, directory, _digest in spec.artifacts:
        groups.setdefault(directory, set()).add(f"{directory}/{Path(path).name}")
    for directory, paths in groups.items():
        actual = {item.path for item in client.list_artifacts(run_id, path=directory)
                  if not item.is_dir}
        require(paths <= actual, f"Missing MLflow artifacts: {run_id}/{directory}")


def publish(client, entity_types, specs, snapshot, experiment_name):
    """Preflight existing runs; create only missing configuration keys.

    Failed/incomplete runs intentionally block automatic retry. This avoids
    silently treating a partial artifact upload as a completed benchmark.
    """
    Metric, Param, RunTag = entity_types
    experiment = client.get_experiment_by_name(experiment_name)
    experiment_id = (
        client.create_experiment(experiment_name) if experiment is None
        else experiment.experiment_id
    )
    found = existing_runs(client, experiment_id, snapshot)
    expected = {spec.key: spec for spec in specs}
    require(set(found) <= set(expected), "Unexpected MLflow import keys for this snapshot")
    # Verify existing run state before creating any missing runs.
    for key, run in found.items():
        verify_run(run, expected[key], snapshot)
        verify_artifacts(client, run.info.run_id, expected[key])

    results = []
    for spec in specs:
        if spec.key in found:
            run_id = found[spec.key].info.run_id
            results.append({"key": spec.key, "run_id": run_id, "action": "skipped"})
            continue
        tags = expected_tags(spec, snapshot)
        run = client.create_run(experiment_id, tags=tags)
        run_id = run.info.run_id
        try:
            timestamp = int(time()*1000)
            client.log_batch(
                run_id,
                params=[Param(key, value) for key, value in spec.params.items()],
                metrics=[Metric(key, float(value), timestamp, 0) for key, value in spec.metrics.items()],
                tags=[RunTag("qarw.import_complete", "false")],
            )
            with tempfile.TemporaryDirectory() as temporary:
                record_path = Path(temporary) / "configuration.json"
                write_json(record_path, spec.record)
                client.log_artifact(run_id, str(record_path), artifact_path="benchmark")
            for path, directory, digest in spec.artifacts:
                require(sha256(path) == digest, f"Input changed during import: {path}")
                client.log_artifact(run_id, str(path), artifact_path=directory)
            client.set_tag(run_id, "qarw.import_complete", "true")
            client.set_terminated(run_id, status="FINISHED")
            verify_run(client.get_run(run_id), spec, snapshot)
            verify_artifacts(client, run_id, spec)
        except Exception:
            # Preserve the failed import in MLflow for inspection; do not
            # create a replacement automatically.
            try:
                client.set_tag(run_id, "qarw.import_complete", "false")
                client.set_terminated(run_id, status="FAILED")
            except Exception:
                pass
            raise
        results.append({"key": spec.key, "run_id": run_id, "action": "created"})
        print(f"Imported {spec.key}: {run_id}", flush=True)

    return {
        "experiment_id": experiment_id, "snapshot_sha256": snapshot,
        "created": sum(row["action"] == "created" for row in results),
        "skipped": sum(row["action"] == "skipped" for row in results),
        "runs": results,
        "summary_run_id": next(row["run_id"] for row in results if row["key"] == "summary:study"),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=OUTPUT_ROOT)
    parser.add_argument("--report-dir", type=Path)
    parser.add_argument("--tracking-uri", default=os.environ.get("MLFLOW_TRACKING_URI", DEFAULT_TRACKING_URI))
    parser.add_argument("--experiment", default=EXPERIMENT)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args(argv)
    report_dir = args.report_dir or args.input_root / "comparison_reports"
    try:
        if args.receipt is not None and args.receipt.exists():
            raise FileExistsError(f"Receipt already exists: {args.receipt}")
        study, summary, snapshot, artifacts = load_snapshot(args.input_root, report_dir)
        specs = make_specs(study, summary, snapshot, artifacts)
        plan = plan_summary(specs, snapshot, args.experiment, args.tracking_uri)
        if args.plan_only:
            print(json.dumps(plan, indent=2))
            return 0
        # MLflow is required only for publishing, not local validation/planning.
        from mlflow.tracking import MlflowClient
        from mlflow.entities import Metric, Param, RunTag

        client = MlflowClient(tracking_uri=args.tracking_uri)
        result = publish(client, (Metric, Param, RunTag), specs, snapshot, args.experiment)
        if args.receipt is not None:
            args.receipt.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.receipt, {**plan, **result})
        print(f"Experiment: {args.experiment} (ID {result['experiment_id']})")
        print(f"Snapshot: {snapshot}")
        print(f"Created: {result['created']}")
        print(f"Skipped: {result['skipped']}")
        print(f"Summary run ID: {result['summary_run_id']}")
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
