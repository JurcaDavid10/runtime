"""Validate the parameterized ECDLP physical study and plan grouped MLflow runs."""

import argparse
import csv
import hashlib
import json
import math
import os
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import median

EXPERIMENT = "QARW-ECC-Parameterized-ECDLP-Physical-Resources"
DEFAULT_ROOT = Path("benchmark_outputs/ecc_parameterized_ecdlp_physical")
MODEL = "surface_code_serial_scenario_v1"

RECOVERY_SOURCES = {
    "reference_recovery": "physical_scenarios",
    "hardware_recovery": "hardware_sensitivity",
    "factory_recovery": "factory_tradeoffs",
}

STATUSES = (
    "CERTIFIED",
    "NO_LOGICAL_CERTIFICATE",
    "PHYSICALLY_INFEASIBLE",
)

STAGES = {
    "reference_scenarios": (
        "logical_inputs",
        "physical_scenarios",
    ),
    "sensitivity": (
        "hardware_sensitivity",
        "factory_tradeoffs",
    ),
    "integrated_recovery": tuple(RECOVERY_SOURCES),
    "comparison_reports": (
        "adjacent_field_comparisons",
        "comparison_summary",
        "factory_choice_summary",
        "factory_choices",
        "field_scaling_summary",
        "full_width_scaling",
        "matched_comparisons_cycle_time_us",
        "matched_comparisons_epsilon_per_rotation",
        "matched_comparisons_factories",
        "matched_comparisons_physical_error_rate",
        "matched_comparisons_residual_magic_error",
        "physical_pareto_fronts",
        "physical_pareto_groups",
        "physical_pareto_summary",
        "recovery_transitions",
    ),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical_sha256(value):
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()

    with Path(path).open("rb") as handle:
        for chunk in iter(
            lambda: handle.read(1024 * 1024), b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def safe_path(base, name):
    candidate = (base / name).resolve()

    require(
        candidate.is_relative_to(base),
        f"Path escapes base: {name}",
    )

    return candidate


def read_json(path):
    with path.open() as handle:
        return json.load(handle)


def job_ids(rows, dataset, field="job_id"):
    result = set()

    for row in rows:
        value = row.get(field)

        require(
            isinstance(value, str) and value,
            f"Invalid {field}: {dataset}",
        )

        require(
            value not in result,
            f"Duplicate {field} in {dataset}: {value}",
        )

        result.add(value)

    return result


@dataclass
class Snapshot:
    snapshot_id: str
    manifests: dict
    verified_counts: dict
    unique_files_hashed: int
    recovery_rows: dict


def load_snapshot(repo_root=Path("."), root=DEFAULT_ROOT):
    repo_root = Path(repo_root).resolve()
    root = safe_path(repo_root, Path(root))

    cache = {}
    manifest_hashes = {}
    manifests = {}
    verified = Counter()
    physical_ids = {}
    recovery_rows = {}

    def digest(path):
        require(path.is_file(), f"Missing file: {path}")

        if path not in cache:
            cache[path] = sha256_file(path)

        return cache[path]

    for stage, datasets in STAGES.items():
        directory = root / stage

        filename = (
            "report_manifest.json"
            if stage == "comparison_reports"
            else "experiment_manifest.json"
        )

        manifest_path = directory / filename
        path_key = manifest_path.relative_to(repo_root).as_posix()

        manifest_hashes[path_key] = digest(manifest_path)
        manifest = read_json(manifest_path)

        require(
            isinstance(manifest, dict),
            f"Invalid manifest: {stage}",
        )

        require(
            manifest.get("model") == MODEL,
            f"Unexpected model: {stage}",
        )

        manifests[stage] = manifest

        for section in (
            "input_sha256",
            "source_sha256",
            "output_sha256",
        ):
            entries = manifest.get(section)

            require(
                isinstance(entries, dict) and entries,
                f"Missing hash section: {stage}/{section}",
            )

            base = (
                directory
                if section == "output_sha256"
                else repo_root
            )

            for name, expected in sorted(entries.items()):
                path = safe_path(base, name)

                require(
                    digest(path) == expected,
                    f"Hash mismatch: {path}",
                )

                verified[section] += 1

        counts = manifest.get("dataset_counts")

        require(
            isinstance(counts, dict)
            and set(counts) == set(datasets),
            f"Unexpected dataset inventory: {stage}",
        )

        for dataset in datasets:
            expected = counts[dataset]

            require(
                type(expected) is int and expected >= 0,
                f"Invalid dataset count: {dataset}",
            )

            csv_name = f"{dataset}.csv"
            json_name = f"{dataset}.json"

            require(
                {csv_name, json_name}
                <= manifest["output_sha256"].keys(),
                f"Dataset missing output hashes: {dataset}",
            )

            with (directory / csv_name).open(newline="") as handle:
                reader = csv.reader(handle)

                require(
                    next(reader, None),
                    f"Missing CSV header: {dataset}",
                )

                csv_count = sum(1 for _ in reader)

            rows = read_json(directory / json_name)

            require(
                isinstance(rows, list)
                and all(isinstance(row, dict) for row in rows),
                f"Invalid JSON dataset: {dataset}",
            )

            require(
                csv_count == len(rows) == expected,
                f"Dataset count mismatch: {dataset}",
            )

            if dataset in RECOVERY_SOURCES.values():
                physical_ids[dataset] = job_ids(
                    rows, dataset
                )

            elif dataset in RECOVERY_SOURCES:
                job_ids(rows, dataset)

                ids = job_ids(
                    rows,
                    dataset,
                    "source_physical_job_id",
                )

                require(
                    ids == physical_ids[RECOVERY_SOURCES[dataset]],
                    f"Physical source coverage mismatch: {dataset}",
                )

                recovery_rows[dataset] = rows

    recovery_counts = {
        name: len(rows)
        for name, rows in recovery_rows.items()
    }

    report = manifests["comparison_reports"]

    require(
        report.get("source_dataset_counts") == recovery_counts,
        "Report/recovery dataset counts differ",
    )

    require(
        "summary_metrics.json" in report["output_sha256"],
        "Summary metrics missing output hash",
    )

    summary = read_json(
        root / "comparison_reports/summary_metrics.json"
    )

    require(
        summary.get("source_dataset_counts") == recovery_counts,
        "Summary/recovery dataset counts differ",
    )

    require(
        summary.get("source_configuration_count")
        == sum(recovery_counts.values()),
        "Summary configuration count differs",
    )

    require(
        report.get("analytical_record_count")
        == summary.get("analytical_record_count")
        == sum(report["dataset_counts"].values()),
        "Analytical record count differs",
    )

    observed = Counter(
        row.get("recovery_status")
        for rows in recovery_rows.values()
        for row in rows
    )

    require(
        set(observed) <= set(STATUSES),
        "Unexpected recovery status",
    )

    require(
        summary.get("recovery_status_counts")
        == {
            status: observed[status]
            for status in STATUSES
        },
        "Recovery status counts differ",
    )

    return Snapshot(
        snapshot_id=canonical_sha256(manifest_hashes),
        manifests=manifests,
        verified_counts=dict(verified),
        unique_files_hashed=len(cache),
        recovery_rows=recovery_rows,
    )


@dataclass
class GroupSpec:
    key: tuple
    rows: tuple

    @property
    def group_id(self):
        return canonical_sha256(self.key)

    @property
    def metrics(self):
        counts = Counter(
            row["recovery_status"]
            for row in self.rows
        )

        return {
            "configuration_count": len(self.rows),
            **{
                f"{status.lower()}_count": counts[status]
                for status in STATUSES
            },
        }


def make_groups(snapshot):
    groups = defaultdict(list)

    for dataset, rows in snapshot.recovery_rows.items():
        for row in rows:
            sid = row.get("scenario_id")
            modulus = row.get("modulus")
            architecture = row.get("architecture")

            require(
                isinstance(sid, str)
                and sid
                and type(modulus) is int
                and modulus > 0
                and isinstance(architecture, str)
                and architecture,
                f"Missing/invalid group dimensions: "
                f"{dataset}/{row['job_id']}",
            )

            groups[
                (dataset, sid, modulus, architecture)
            ].append(row)

    specs = [
        GroupSpec(
            key,
            tuple(
                sorted(
                    rows,
                    key=lambda row: row["job_id"],
                )
            ),
        )
        for key, rows in sorted(groups.items())
    ]

    require(
        sum(len(group.rows) for group in specs)
        == sum(
            len(rows)
            for rows in snapshot.recovery_rows.values()
        ),
        "Grouping lost records",
    )

    return specs



GROUP_ASSUMPTIONS = (
    "field_bits",
    "physical_error_rate",
    "cycle_time_us",
    "factories",
    "residual_magic_error",
    "failure_budget",
    "confidence",
)

LOGICAL_METRICS = (
    "logical_qubits",
    "clifford_count",
    "t_count",
    "t_depth_lower_bound",
    "t_depth_upper_bound",
    "ideal_recovery_probability",
    "logical_recovery_probability_lower_bound",
    "logical_recovery_probability_upper_bound",
    "logical_shots_99_percent_upper_bound",
)

FEASIBLE_METRICS = (
    "code_distance",
    "total_physical_qubits",
    "serial_runtime_s",
    "modeled_failure_union_bound",
    "physical_recovery_probability_lower_bound",
    "physical_recovery_probability_upper_bound",
)

CERTIFIED_METRICS = (
    "physical_expected_runtime_s_upper_bound",
    "physical_expected_shots_upper_bound",
    "physical_expected_t_count_upper_bound",
    "physical_shots_99_percent_upper_bound",
    "physical_runtime_s_99_percent_upper_bound",
    "physical_t_count_99_percent_upper_bound",
    "physical_qubit_seconds_99_percent_upper_bound",
    "additional_shots_99_percent",
)


def scientific_parameters(group):
    dataset, scenario, modulus, architecture = group.key

    parameters = {
        "operation": "ecdlp_parameterized",
        "benchmark_stage": dataset,
        "record_granularity": "scenario_modulus_architecture",
        "scenario_id": scenario,
        "modulus": modulus,
        "architecture": architecture,
        "model": MODEL,
        "hardware_execution": False,
        "resource_provenance": "conditional_model_projection",
    }

    for field in GROUP_ASSUMPTIONS:
        values = {
            row.get(field)
            for row in group.rows
        }

        require(
            len(values) == 1 and None not in values,
            f"Missing or mixed group assumption: "
            f"{field}/{group.key}",
        )

        value = next(iter(values))

        require(
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value),
            f"Invalid group assumption: {field}/{group.key}",
        )

        parameters[field] = value

    return parameters


def add_distributions(metrics, rows, fields, prefix):
    for field in fields:
        values = [
            value
            for row in rows
            if isinstance(
                (value := row.get(field)),
                (int, float),
            )
            and not isinstance(value, bool)
            and math.isfinite(value)
        ]

        key = f"{prefix}{field}"

        metrics[f"{key}_available_count"] = len(values)

        if values:
            metrics[f"{key}_min"] = min(values)
            metrics[f"{key}_median"] = median(values)
            metrics[f"{key}_max"] = max(values)


def scientific_metrics(group):
    require(
        all(
            row.get("physical_status") in ("OK", "INFEASIBLE")
            for row in group.rows
        ),
        f"Unexpected physical status: {group.key}",
    )

    feasible = [
        row
        for row in group.rows
        if row["physical_status"] == "OK"
    ]

    certified = [
        row
        for row in group.rows
        if row["recovery_status"] == "CERTIFIED"
    ]

    require(
        all(
            row["physical_status"] == "OK"
            for row in certified
        ),
        f"Certified row is not physically feasible: {group.key}",
    )

    metrics = dict(group.metrics)

    metrics.update({
        "physical_status_ok_count": len(feasible),
        "physical_status_infeasible_count":
            len(group.rows) - len(feasible),
        "certified_fraction":
            len(certified) / len(group.rows),
        "certified_increased_shot_bound_count": sum(
            row.get("shot_bound_increased") is True
            for row in certified
        ),
    })

    add_distributions(
        metrics,
        group.rows,
        LOGICAL_METRICS,
        "",
    )

    add_distributions(
        metrics,
        feasible,
        FEASIBLE_METRICS,
        "feasible_",
    )

    add_distributions(
        metrics,
        certified,
        CERTIFIED_METRICS,
        "certified_",
    )

    return metrics


def group_payload(group, snapshot_id):
    return {
        "key": f"group:{group.group_id}",
        "params": scientific_parameters(group),
        "metrics": scientific_metrics(group),
        "record": {
            "snapshot_sha256": snapshot_id,
            "group_sha256": group.group_id,
            "population": "integrated_recovery",
            "rows": list(group.rows),
        },
    }



DEFAULT_TRACKING_URI = "http://127.0.0.1:5002"
SCHEMA_VERSION = 1


def collect_snapshot_artifacts(
    snapshot,
    repo_root=Path("."),
    root=DEFAULT_ROOT,
):
    repo_root = Path(repo_root).resolve()
    root = safe_path(repo_root, Path(root))

    artifacts = []
    manifest_hashes = {}

    for stage in STAGES:
        directory = root / stage

        target = (
            "reports"
            if stage == "comparison_reports"
            else stage
        )

        manifest_name = (
            "report_manifest.json"
            if stage == "comparison_reports"
            else "experiment_manifest.json"
        )

        manifest_path = directory / manifest_name
        digest = sha256_file(manifest_path)

        manifest_hashes[
            manifest_path.relative_to(repo_root).as_posix()
        ] = digest

        artifacts.append((
            manifest_path,
            target,
            digest,
        ))

        outputs = snapshot.manifests[stage]["output_sha256"]

        for name, expected in sorted(outputs.items()):
            path = safe_path(directory, name)

            require(
                sha256_file(path) == expected,
                f"Artifact changed after validation: {path}",
            )

            relative = path.relative_to(directory)

            artifact_dir = (
                target
                if relative.parent == Path(".")
                else f"{target}/{relative.parent.as_posix()}"
            )

            artifacts.append((
                path,
                artifact_dir,
                expected,
            ))

    require(
        canonical_sha256(manifest_hashes)
        == snapshot.snapshot_id,
        "Manifest changed after validation",
    )

    require(
        len({
            (directory, path.name)
            for path, directory, _ in artifacts
        }) == len(artifacts),
        "Duplicate snapshot artifact destination",
    )

    return tuple(artifacts)


def make_specs(
    snapshot,
    groups,
    repo_root=Path("."),
    root=DEFAULT_ROOT,
):
    from import_ecc_scalar_mlflow import RunSpec
    from import_ecc_ecdlp_mlflow import stringify_params

    artifacts = collect_snapshot_artifacts(
        snapshot,
        repo_root,
        root,
    )

    specs = []
    totals = Counter()
    stage_counts = Counter()
    stage_rows = Counter()

    summary_metric_keys = (
        "configuration_count",
        "certified_count",
        "no_logical_certificate_count",
        "physically_infeasible_count",
        "physical_status_ok_count",
        "physical_status_infeasible_count",
        "certified_increased_shot_bound_count",
    )

    for group in groups:
        dataset, scenario, modulus, architecture = group.key

        payload = group_payload(
            group,
            snapshot.snapshot_id,
        )

        canonical_sha256(payload)

        metrics = payload["metrics"]

        totals.update({
            key: metrics[key]
            for key in summary_metric_keys
        })

        stage_counts[dataset] += 1
        stage_rows[dataset] += metrics["configuration_count"]

        specs.append(
            RunSpec(
                key=payload["key"],

                name=(
                    f"{dataset}_{scenario}_mod{modulus}_"
                    f"{architecture}_{group.group_id[:8]}"
                ),

                stage=dataset,
                status="validated",

                params=stringify_params({
                    **payload["params"],
                    "measurement_status": "validated",
                    "import_schema_version": SCHEMA_VERSION,
                }),

                metrics=metrics,

                tags={
                    "qarw.resource_provenance":
                        "conditional_parameterized_physical_projection",

                    "qarw.aggregation":
                        "marginal_distributions_not_joint_optima",
                },

                record=payload["record"],
                artifacts=(),
            )
        )

    root = safe_path(
        Path(repo_root).resolve(),
        Path(root),
    )

    report = snapshot.manifests["comparison_reports"]

    summary = read_json(
        root / "comparison_reports/summary_metrics.json"
    )

    require(
        totals["configuration_count"]
        == summary["source_configuration_count"],
        "Summary run configuration count mismatch",
    )

    require(
        dict(stage_rows)
        == summary["source_dataset_counts"],
        "Summary run dataset coverage mismatch",
    )

    require(
        {
            status: totals[f"{status.lower()}_count"]
            for status in STATUSES
        }
        == summary["recovery_status_counts"],
        "Summary run status count mismatch",
    )

    summary_metrics = {
        **dict(totals),

        "certified_fraction":
            totals["certified_count"]
            / totals["configuration_count"],

        "grouped_run_count": len(groups),

        "group_metric_value_count": sum(
            len(spec.metrics)
            for spec in specs
        ),

        "snapshot_artifact_count": len(artifacts),

        "manifest_count": len(STAGES),

        "verified_hash_declaration_count":
            sum(snapshot.verified_counts.values()),

        "unique_files_hashed":
            snapshot.unique_files_hashed,

        "analytical_record_count":
            report["analytical_record_count"],

        "analytical_exported_dataset_count":
            len(report["dataset_counts"]),

        "figure_count":
            len(report.get("visualizations", [])),

        **{
            f"{stage}_grouped_run_count": count
            for stage, count in stage_counts.items()
        },

        **{
            f"{stage}_configuration_count": count
            for stage, count in stage_rows.items()
        },
    }

    specs.append(
        RunSpec(
            key="summary:study",

            name=(
                "parameterized_ecdlp_physical_summary_"
                f"{snapshot.snapshot_id[:12]}"
            ),

            stage="summary",
            status="validated",

            params=stringify_params({
                "operation": "ecdlp_parameterized",
                "benchmark_stage": "summary",
                "measurement_status": "validated",
                "model": MODEL,
                "hardware_execution": False,
                "record_granularity":
                    "scenario_modulus_architecture",
                "import_schema_version":
                    SCHEMA_VERSION,
            }),

            metrics=summary_metrics,

            tags={
                "qarw.resource_provenance":
                    "validated_conditional_study_summary",
            },

            record={
                "snapshot_sha256": snapshot.snapshot_id,
                "summary": summary,
                "grouped_runs": dict(stage_counts),
                "verified_hash_declarations":
                    snapshot.verified_counts,

                "artifacts": [
                    {
                        "artifact_path":
                            f"{directory}/{path.name}",
                        "sha256": digest,
                    }
                    for path, directory, digest in artifacts
                ],
            },

            artifacts=artifacts,
        )
    )

    require(
        len({spec.key for spec in specs}) == len(specs),
        "Duplicate MLflow import key",
    )

    canonical_sha256(specs[-1].record)

    return specs


def plan_summary(
    specs,
    snapshot,
    experiment,
    tracking_uri,
):
    summary = next(
        spec
        for spec in specs
        if spec.stage == "summary"
    )

    return {
        "experiment": experiment,
        "tracking_uri": tracking_uri,
        "snapshot_sha256": snapshot.snapshot_id,
        "planned_runs": len(specs),

        "stage_counts": dict(
            Counter(spec.stage for spec in specs)
        ),

        "configuration_count":
            summary.metrics["configuration_count"],

        "certified_count":
            summary.metrics["certified_count"],

        "physically_infeasible_count":
            summary.metrics["physically_infeasible_count"],

        "no_logical_certificate_count":
            summary.metrics["no_logical_certificate_count"],

        "group_metric_value_count":
            summary.metrics["group_metric_value_count"],

        "snapshot_artifacts": len(summary.artifacts),
    }



def write_receipt(path, plan, result):
    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with path.open("x") as handle:
        json.dump(
            {**plan, **result},
            handle,
            indent=2,
            allow_nan=False,
        )

        handle.write("\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path("."),
    )

    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
    )

    parser.add_argument(
        "--experiment",
        default=EXPERIMENT,
    )

    parser.add_argument(
        "--tracking-uri",
        default=os.environ.get(
            "MLFLOW_TRACKING_URI",
            DEFAULT_TRACKING_URI,
        ),
    )

    parser.add_argument(
        "--receipt",
        type=Path,
    )

    mode = parser.add_mutually_exclusive_group(
        required=True
    )

    mode.add_argument("--validate-only", action="store_true")
    mode.add_argument("--plan-only", action="store_true")
    mode.add_argument("--publish", action="store_true")

    args = parser.parse_args(argv)

    try:
        require(
            args.receipt is None or args.publish,
            "Receipt requires --publish",
        )

        if args.receipt is not None and args.receipt.exists():
            raise FileExistsError(
                f"Receipt already exists: {args.receipt}"
            )

        snapshot = load_snapshot(
            args.repo_root,
            args.root,
        )

        groups = make_groups(snapshot)

        if args.validate_only:
            print(f"Experiment: {args.experiment}")
            print(f"Snapshot: {snapshot.snapshot_id}")
            print(f"Verified hash declarations: {snapshot.verified_counts}")
            print(f"Unique files hashed: {snapshot.unique_files_hashed}")

            print(
                "Recovery configurations:",
                sum(len(group.rows) for group in groups),
            )

            print(
                "Groups by dataset:",
                dict(Counter(group.key[0] for group in groups)),
            )

            print(
                "Recovery status counts:",
                dict(Counter(
                    row["recovery_status"]
                    for group in groups
                    for row in group.rows
                )),
            )

            print(f"Planned grouped runs: {len(groups)}")
            print(f"Planned total runs: {len(groups) + 1}")
            print("PASS: verified and grouped; no MLflow writes.")

            return 0

        specs = make_specs(
            snapshot,
            groups,
            args.repo_root,
            args.root,
        )

        plan = plan_summary(
            specs,
            snapshot,
            args.experiment,
            args.tracking_uri,
        )

        if args.plan_only:
            print(
                json.dumps(
                    plan,
                    indent=2,
                    allow_nan=False,
                )
            )

            return 0

        from mlflow.tracking import MlflowClient
        from mlflow.entities import Metric, Param, RunTag
        from import_ecc_ecdlp_mlflow import publish_verified

        print(
            f"Publishing {len(specs)} runs to "
            f"{args.experiment}...",
            flush=True,
        )

        result = publish_verified(
            MlflowClient(
                tracking_uri=args.tracking_uri
            ),

            (Metric, Param, RunTag),

            specs,

            snapshot.snapshot_id,

            args.experiment,
        )

        if args.receipt is not None:
            write_receipt(args.receipt, plan, result)

        print(
            f"Experiment: {args.experiment} "
            f"(ID {result['experiment_id']})"
        )

        print("Snapshot:", snapshot.snapshot_id)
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
