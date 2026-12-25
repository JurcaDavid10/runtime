"""Publish an integrity-verified conditional ECDLP physical-resource snapshot."""

import argparse
import json
import os

from collections import Counter
from dataclasses import asdict
from pathlib import Path

from import_ecc_scalar_mlflow import (
    RunSpec,
    canonical_hash,
)

from import_ecc_ecdlp_mlflow import (
    publish_verified,
    stringify_params,
)

from consolidate_ecc_ecdlp_resources import read_verified

import benchmark_ecc_ecdlp_physical_resources as inputs
import report_ecc_ecdlp_physical_resources as report

from q8s.runtime.qprov.surface_code_resources import (
    SurfaceCodeAssumptions,
)


EXPERIMENT = "QARW-ECC-ECDLP-Physical-Resources"

DEFAULT_TRACKING_URI = "http://127.0.0.1:5002"

SCHEMA_VERSION = 1

STAGES = (
    "reference_scenarios",
    "factory_tradeoffs",
    "hardware_sensitivity",
)

STATUSES = (
    "OK",
    "INFEASIBLE",
    "NOT_EVALUATED",
)

ASSUMPTIONS = tuple(
    asdict(SurfaceCodeAssumptions())
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_snapshot(root, logical_source_dir, report_dir):

    root, logical_source_dir, report_dir = map(
        Path,
        (root, logical_source_dir, report_dir),
    )

    datasets, hashes = report.load_datasets(
        root,
        logical_source_dir,
    )

    summary = report.build_summary(datasets)

    manifest_path = report_dir / "report_manifest.json"

    raw, manifest_digest = read_verified(
        manifest_path
    )

    manifest = json.loads(raw)

    require(
        manifest.get("schema_version") == 1
        and manifest.get("stage")
        == "ecdlp_physical_comparison_reports"
        and manifest.get("model")
        == "surface_code_serial_scenario_v1"
        and manifest.get("total_scenario_records")
        == summary["total_scenario_records"],
        "Incompatible physical report manifest",
    )

    require(
        manifest.get("input_sha256") == hashes,
        "Report input provenance mismatch",
    )

    outputs = manifest["output_sha256"]

    require(
        set(outputs) == {
            *report.PLOTS,
            "summary_metrics.json",
            "physical_resource_report.md",
        },
        "Unexpected physical report artifact set",
    )

    artifacts = []

    def add(directory, target, recorded):

        for name, digest in sorted(recorded.items()):

            require(
                Path(name).name == name,
                f"Invalid artifact name: {name}",
            )

            path = directory / name

            read_verified(path, digest)

            artifacts.append((
                path,
                target,
                digest,
            ))

    provenance = hashes["logical_inputs"]

    add(
        logical_source_dir,
        "datasets/logical_source",
        provenance["logical_source"],
    )

    add(
        root / "logical_inputs",
        "datasets/logical_inputs",
        provenance["physical_inputs"],
    )

    for stage in STAGES:

        add(
            root / stage,
            f"datasets/{stage}",
            hashes["physical_datasets"][stage],
        )

    add(
        report_dir,
        "reports",
        outputs,
    )

    artifacts.append((
        manifest_path,
        "reports",
        manifest_digest,
    ))

    require(
        json.loads(
            (report_dir / "summary_metrics.json").read_text()
        ) == summary,
        "Report summary differs from validated physical datasets",
    )

    snapshot = canonical_hash({
        "schema_version": SCHEMA_VERSION,
        "operation": "ecdlp_mod17",
        "model": manifest["model"],
        "inputs": hashes,
        "outputs": outputs,
        "report_manifest_sha256": manifest_digest,
    })

    return (
        datasets,
        summary,
        snapshot,
        tuple(artifacts),
    )


def count_metrics(rows):

    counts = Counter(
        r["physical_status"] for r in rows
    )

    evaluated = (
        counts["OK"] + counts["INFEASIBLE"]
    )

    metrics = {
        "scenario_records": len(rows),
        "evaluated_records": evaluated,
        "feasible_records": counts["OK"],
        "infeasible_records": counts["INFEASIBLE"],
        "not_evaluated_records": counts["NOT_EVALUATED"],
    }

    if evaluated:

        metrics["feasible_fraction_evaluated"] = (
            counts["OK"] / evaluated
        )

    return metrics


def scenario_spec(stage, sid, rows):

    require(
        bool(rows),
        "Empty scenario group",
    )

    first = rows[0]

    assumptions = {
        key: first[key]
        for key in ASSUMPTIONS
    }

    require(
        all(
            all(r[k] == v for k, v in assumptions.items())
            for r in rows
        ),
        f"Inconsistent hardware assumptions: {sid}",
    )

    feasible = [
        r for r in rows
        if r["physical_status"] == "OK"
    ]

    metrics = count_metrics(rows)

    for field in (
        "code_distance",
        "total_physical_qubits",
        "serial_runtime_s",
        "modeled_failure_union_bound",
        "logical_qubits",
        "t_count",
    ):
        values = [
            r[field] for r in feasible
        ]

        if values:

            metrics[f"{field}_min"] = min(values)
            metrics[f"{field}_max"] = max(values)

    for arch in (
        "baseline",
        "optimized_rccx",
    ):
        selected = [
            r for r in feasible
            if r["architecture"] == arch
            and r["k_bits"] == r["ell_bits"] == 5
            and r["mcx_policy"] == "ccx_chain"
            and r["epsilon_per_rotation"] == 0.001
        ]

        require(
            len(selected) <= 1,
            f"Duplicate full-width comparison: {sid} / {arch}",
        )

        if selected:

            row = selected[0]

            for field in (
                "code_distance",
                "total_physical_qubits",
                "serial_runtime_s",
            ):
                metrics[
                    f"{arch}_full_width_{field}"
                ] = row[field]

    return RunSpec(
        key=f"{stage}:{sid}",

        name=f"{stage}__{sid}",

        stage=stage,

        status="conditional_scenario",

        params=stringify_params({
            **assumptions,

            "operation": "ecdlp_mod17",

            "benchmark_stage": stage,

            "measurement_status": "conditional_scenario",

            "scenario_id": sid,

            "model": first["model"],

            "hardware_execution": False,

            "full_arithmetic_circuit_constructed": False,

            "full_width_comparison_policy": "ccx_chain",

            "full_width_comparison_epsilon": 0.001,
        }),

        metrics=metrics,

        tags={
            "qarw.resource_provenance":
            "conditional_surface_code_scenario",
        },

        record={
            "dataset_stage": stage,

            "scenario_id": sid,

            "scenario_assumptions": assumptions,

            "rows": sorted(
                rows,
                key=lambda r: r["job_id"],
            ),
        },

        artifacts=(),
    )


def make_specs(
    datasets,
    summary,
    snapshot,
    artifacts,
):
    specs = []
    all_rows = []

    for stage in STAGES:

        groups = {}

        for row in datasets[stage]:

            groups.setdefault(
                row["scenario_id"], []
            ).append(row)

            all_rows.append(row)

        specs.extend(
            scenario_spec(stage, sid, rows)
            for sid, rows in sorted(groups.items())
        )

    require(
        len(all_rows) == summary["total_scenario_records"],
        "Summary scenario record count mismatch",
    )

    metrics = count_metrics(all_rows)

    metrics.update({
        "hardware_scenario_runs": len(specs),

        "unique_logical_configurations": len({
            r["job_id"] for r in all_rows
        }),

        "figure_count": len(report.PLOTS),

        "snapshot_artifact_count": len(artifacts),
    })

    for stage in STAGES:

        for key, value in count_metrics(
            datasets[stage]
        ).items():

            metrics[f"{stage}_{key}"] = value

    for arch, row in (
        summary["minimum_tested_space_time"].items()
    ):
        metrics[
            f"{arch}_minimum_space_time_factories"
        ] = row["factories"]

        metrics[
            f"{arch}_minimum_space_time_qubit_seconds"
        ] = row["modeled_physical_qubit_seconds"]

    specs.append(
        RunSpec(
            key="summary:study",

            name=f"ecdlp_physical_summary_{snapshot[:12]}",

            stage="summary",

            status="validated",

            params=stringify_params({
                "operation": "ecdlp_mod17",

                "benchmark_stage": "summary",

                "measurement_status": "validated",

                "model": "surface_code_serial_scenario_v1",

                "hardware_execution": False,

                "full_arithmetic_circuit_constructed": False,

                "record_granularity": "hardware_scenario",
            }),

            metrics=metrics,

            tags={
                "qarw.resource_provenance":
                "validated_conditional_study_summary",
            },

            record={
                "summary": summary,
                "snapshot_sha256": snapshot,
            },

            artifacts=artifacts,
        )
    )

    require(
        len({s.key for s in specs}) == len(specs),
        "Duplicate MLflow import key",
    )

    return specs


def plan_summary(
    specs,
    snapshot,
    experiment,
    tracking_uri,
):
    summary = next(
        s for s in specs
        if s.stage == "summary"
    )

    return {
        "experiment": experiment,

        "tracking_uri": tracking_uri,

        "snapshot_sha256": snapshot,

        "planned_runs": len(specs),

        "stage_counts": dict(
            Counter(s.stage for s in specs)
        ),

        "scenario_records": (
            summary.metrics["scenario_records"]
        ),

        "feasible_records": (
            summary.metrics["feasible_records"]
        ),

        "infeasible_records": (
            summary.metrics["infeasible_records"]
        ),

        "not_evaluated_records": (
            summary.metrics["not_evaluated_records"]
        ),

        "snapshot_artifacts": len(summary.artifacts),
    }


def main(argv=None):

    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--root",
        type=Path,
        default=report.ROOT,
    )

    parser.add_argument(
        "--logical-source-dir",
        type=Path,
        default=inputs.DEFAULT_INPUT,
    )

    parser.add_argument(
        "--report-dir",
        type=Path,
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
        "--plan-only",
        action="store_true",
    )

    parser.add_argument(
        "--receipt",
        type=Path,
    )

    args = parser.parse_args(argv)

    try:

        if (
            args.receipt is not None
            and args.receipt.exists()
        ):
            raise FileExistsError(
                f"Receipt already exists: {args.receipt}"
            )

        datasets, summary, snapshot, artifacts = load_snapshot(
            args.root,
            args.logical_source_dir,
            args.report_dir
            or args.root / "comparison_reports",
        )

        specs = make_specs(
            datasets,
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

        result = publish_verified(
            MlflowClient(
                tracking_uri=args.tracking_uri
            ),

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
