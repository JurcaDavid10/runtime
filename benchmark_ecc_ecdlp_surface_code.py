"""Evaluate conditional surface-code scenarios for validated toy-curve ECDLP inputs."""

from __future__ import annotations

import argparse
import csv
import json

from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

import benchmark_ecc_ecdlp_physical_resources as inputs

from q8s.runtime.qprov.surface_code_resources import (
    SurfaceCodeAssumptions,
    evaluate_surface_code_scenario,
)


MODEL = "surface_code_serial_scenario_v1"

STAGE = "ecdlp_physical_reference_scenarios"

DEFAULT_OUTPUT = Path(
    "benchmark_outputs/ecc_ecdlp/physical_resources/reference_scenarios"
)

DEFAULT_SCENARIOS = {
    "legacy_magic_error": SurfaceCodeAssumptions(),

    "low_magic_error": replace(
        SurfaceCodeAssumptions(),
        residual_magic_error=1e-10,
    ),
}


def load_physical_inputs(input_dir, logical_source_dir):
    input_dir = Path(input_dir)

    manifest_bytes = (
        input_dir / "experiment_manifest.json"
    ).read_bytes()

    manifest = json.loads(manifest_bytes)

    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != 1
        or manifest.get("stage") != inputs.STAGE
    ):
        raise ValueError(
            "Unsupported physical input manifest"
        )

    digests = {
        "experiment_manifest.json": inputs.sha256(
            manifest_bytes
        )
    }

    verified = {}

    for name in (
        "physical_inputs.json",
        "physical_inputs.csv",
    ):
        content = (input_dir / name).read_bytes()
        digest = inputs.sha256(content)

        if (
            digest
            != manifest.get("output_sha256", {}).get(name)
        ):
            raise ValueError(f"SHA-256 mismatch: {name}")

        digests[name] = digest
        verified[name] = content

    rows = json.loads(
        verified["physical_inputs.json"]
    )

    expected, upstream = inputs.load_logical_dataset(
        logical_source_dir
    )

    if manifest.get("source_sha256") != upstream:
        raise ValueError(
            "Logical source provenance mismatch"
        )

    if rows != expected:
        raise ValueError(
            "Physical inputs differ from validated logical dataset"
        )

    if manifest.get("logical_configurations") != len(rows):
        raise ValueError(
            "Physical input configuration count mismatch"
        )

    for field in (
        "logical_status",
        "physical_input_status",
    ):
        counts = dict(
            Counter(r[field] for r in rows)
        )

        if counts != manifest.get(f"{field}_counts"):
            raise ValueError(
                f"Physical input {field} counts mismatch"
            )

    return rows, {
        "physical_inputs": digests,
        "logical_source": upstream,
    }


def run_scenarios(rows, scenarios=DEFAULT_SCENARIOS):
    results = []

    for scenario_id, assumptions in scenarios.items():

        for logical in rows:

            row = {
                **logical,
                **asdict(assumptions),
                "model": MODEL,
                "scenario_id": scenario_id,
                "scenario_job_id": (
                    f"{logical['job_id']}__{scenario_id}"
                ),
            }

            readiness = logical["physical_input_status"]

            if readiness == "UNAVAILABLE":
                row.update(
                    physical_status="NOT_EVALUATED",
                    physical_reason_code=(
                        "unmet_rotation_precision"
                    ),
                    physical_reason=(
                        "Logical synthesis precision not met"
                    ),
                )

            elif readiness == "READY":

                estimate = evaluate_surface_code_scenario(
                    logical["logical_qubits"],
                    logical["t_count"],
                    logical["t_depth_lower_bound"],
                    logical["t_depth_upper_bound"],
                    logical["clifford_count"],
                    assumptions,
                )

                row.update(
                    physical_status=estimate.pop("status"),
                    physical_reason_code=estimate.pop(
                        "reason_code"
                    ),
                    physical_reason=estimate.pop("reason"),
                )

                row.update(estimate)

            else:
                raise ValueError(
                    f"Unknown physical input status: {readiness}"
                )

            results.append(row)

    ids = [
        row["scenario_job_id"]
        for row in results
    ]

    if len(set(ids)) != len(ids):
        raise ValueError(
            "Duplicate physical scenario job_id"
        )

    return results


def summarize(rows, scenarios):
    summary = {}

    metrics = (
        "code_distance",
        "total_physical_qubits",
        "serial_runtime_s",
    )

    for scenario_id in scenarios:

        group = [
            r for r in rows
            if r["scenario_id"] == scenario_id
        ]

        feasible = [
            r for r in group
            if r["physical_status"] == "OK"
        ]

        summary[scenario_id] = {
            "configurations": len(group),

            "status_counts": dict(
                Counter(
                    r["physical_status"] for r in group
                )
            ),

            "reason_counts": dict(
                Counter(
                    r["physical_reason_code"]
                    for r in group
                    if r["physical_reason_code"]
                )
            ),

            "feasible_metric_ranges": {
                key: {
                    "min": min(r[key] for r in feasible),
                    "max": max(r[key] for r in feasible),
                }
                for key in metrics
            } if feasible else {},
        }

    return summary


def write_results(rows, scenarios, source_hashes, output_dir, *,
                  stage=STAGE, analysis_summary=None):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    jp = output_dir / "physical_resources.json"
    cp = output_dir / "physical_resources.csv"

    inputs.write_json(jp, rows)

    fields = list(
        dict.fromkeys(
            k for row in rows for k in row
        )
    )

    with cp.open(
        "w", newline="", encoding="utf-8"
    ) as handle:

        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
            lineterminator="\n",
        )

        writer.writeheader()

        for row in rows:
            writer.writerow({
                k: json.dumps(
                    v,
                    sort_keys=True,
                    allow_nan=False,
                )
                if isinstance(v, (list, dict))
                else v
                for k, v in row.items()
            })

    manifest = {
        "schema_version": 1,
        "stage": stage,
        "model": MODEL,
        "source_sha256": source_hashes,

        "scenario_assumptions": {
            name: asdict(a)
            for name, a in scenarios.items()
        },

        "configurations": len(rows),

        "status_counts": dict(
            Counter(
                r["physical_status"] for r in rows
            )
        ),

        "scenario_summary": summarize(
            rows, scenarios
        ),

        "output_sha256": {
            p.name: inputs.sha256(p.read_bytes())
            for p in (jp, cp)
        },

        "limitations": [
            "Conditional surface-code projections for the toy curve over F_17.",
            "Residual magic-state error is exogenous and factory realizability is not established.",
            "Serial non-overlapping gate/factory model; routing, measurement and injection overhead are not fully represented.",
            "Rotation synthesis approximation is separate from the modeled patch and magic-state failure budget.",
            "T-depth bounds are preserved, not treated as an actual physical schedule.",
        ],
    }

    if analysis_summary is not None:
        manifest["analysis_summary"] = analysis_summary
    inputs.write_json(output_dir / "experiment_manifest.json", manifest)

    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--input-dir",
        type=Path,
        default=inputs.DEFAULT_OUTPUT,
    )

    parser.add_argument(
        "--logical-source-dir",
        type=Path,
        default=inputs.DEFAULT_INPUT,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    args = parser.parse_args(argv)

    if args.output_dir.resolve() in {
        args.input_dir.resolve(),
        args.logical_source_dir.resolve(),
    }:
        parser.error(
            "Output must differ from input directories"
        )

    try:
        logical, hashes = load_physical_inputs(
            args.input_dir,
            args.logical_source_dir,
        )

        rows = run_scenarios(logical)

        manifest = write_results(
            rows,
            DEFAULT_SCENARIOS,
            hashes,
            args.output_dir,
        )

    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")

    print("QARW CONDITIONAL ECDLP SURFACE-CODE SCENARIOS")

    print(f"Logical configurations: {len(logical)}")

    print(f"Physical scenario rows: {len(rows)}")

    for name, summary in (
        manifest["scenario_summary"].items()
    ):
        print(f"{name}: {summary['status_counts']}")

        print(
            f"  ranges: {summary['feasible_metric_ranges']}"
        )

    print(f"Saved: {args.output_dir.resolve()}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
