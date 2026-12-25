"""Conditional ECDLP magic-state factory and serial runtime trade-offs."""

from __future__ import annotations

import argparse
import json

from dataclasses import asdict, replace
from pathlib import Path

import benchmark_ecc_ecdlp_physical_resources as inputs
import benchmark_ecc_ecdlp_surface_code as surface


STAGE = "ecdlp_factory_tradeoffs"

DEFAULT_OUTPUT = Path(
    "benchmark_outputs/ecc_ecdlp/physical_resources/factory_tradeoffs"
)

FACTORY_COUNTS = (1, 2, 4, 8, 16, 32)

CONTROL = "factories_4"


def make_scenarios():
    base = surface.DEFAULT_SCENARIOS["low_magic_error"]

    return {
        f"factories_{count}": replace(
            base, factories=count
        )
        for count in FACTORY_COUNTS
    }


def verify_reference_control(
    rows,
    reference_dir,
    source_hashes,
):
    reference_dir = Path(reference_dir)

    mb = (
        reference_dir / "experiment_manifest.json"
    ).read_bytes()

    manifest = json.loads(mb)

    if (
        manifest.get("stage") != surface.STAGE
        or manifest.get("model") != surface.MODEL
        or manifest.get("schema_version") != 1
        or manifest.get("source_sha256") != source_hashes
    ):
        raise ValueError(
            "Reference scenario provenance mismatch"
        )

    expected = asdict(
        make_scenarios()[CONTROL]
    )

    if (
        manifest.get("scenario_assumptions", {})
        .get("low_magic_error") != expected
    ):
        raise ValueError(
            "Four-factory reference assumptions mismatch"
        )

    hashes = {
        "experiment_manifest.json": inputs.sha256(mb)
    }

    reference_rows = None

    for name in (
        "physical_resources.json",
        "physical_resources.csv",
    ):
        content = (reference_dir / name).read_bytes()

        digest = inputs.sha256(content)

        if digest != manifest.get(
            "output_sha256", {}
        ).get(name):
            raise ValueError(
                f"Reference SHA-256 mismatch: {name}"
            )

        hashes[name] = digest

        if name.endswith(".json"):
            reference_rows = json.loads(content)

    target = [
        r for r in reference_rows
        if r["scenario_id"] == "low_magic_error"
    ]

    controls = {
        r["job_id"]: r for r in rows
        if r["scenario_id"] == CONTROL
    }

    if (
        len(target) != len(controls)
        or {r["job_id"] for r in target} != set(controls)
    ):
        raise ValueError(
            "Four-factory reference coverage mismatch"
        )

    for old in target:
        new = controls[old["job_id"]]

        for key, value in old.items():
            if key not in {
                "scenario_id",
                "scenario_job_id",
            }:
                if key not in new or new[key] != value:
                    raise ValueError(
                        f"Four-factory reference mismatch: "
                        f"{old['job_id']} / {key}"
                    )

    return hashes


def mark_pareto_frontier(rows):
    groups = {}

    for row in rows:
        if row["physical_status"] == "OK":
            groups.setdefault(
                row["job_id"], []
            ).append(row)

    for group in groups.values():
        for row in group:

            q = row["total_physical_qubits"]
            t = row["serial_runtime_s"]

            row["pareto_efficient"] = not any(
                other["total_physical_qubits"] <= q
                and other["serial_runtime_s"] <= t
                and (
                    other["total_physical_qubits"] < q
                    or other["serial_runtime_s"] < t
                )
                for other in group
            )


def enrich_factory_metrics(rows):
    controls = {
        r["job_id"]: r for r in rows
        if r["scenario_id"] == CONTROL
        and r["physical_status"] == "OK"
    }

    for row in rows:

        if row["physical_status"] != "OK":
            continue

        cycle_s = row["cycle_time_us"] * 1e-6

        factory_time = row["factory_cycles"] * cycle_s
        gate_time = row["gate_cycles"] * cycle_s

        serial = row["serial_runtime_s"]
        q = row["total_physical_qubits"]

        factory_qubits = (
            row["factory_physical_qubits"]
            + row["buffer_physical_qubits"]
        )

        row.update(
            factory_runtime_s=factory_time,

            gate_runtime_s=gate_time,

            factory_fraction_of_serial_time=(
                factory_time / serial
                if serial else 0.0
            ),

            factory_and_buffer_qubit_fraction=(
                factory_qubits / q
            ),

            modeled_physical_qubit_seconds=(
                q * serial
            ),

            idealized_factory_capacity_states_per_s=(
                row["active_factories"]
                / (
                    row["factory_steps"]
                    * row["code_distance"]
                    * cycle_s
                )
                if row["active_factories"] else None
            ),

            average_batch_output_states_per_s=(
                row["t_count"] / factory_time
                if factory_time else None
            ),
        )

        control = controls.get(row["job_id"])

        row["serial_speedup_vs_4_factories"] = (
            control["serial_runtime_s"] / serial
            if control is not None and serial > 0
            else None
        )

        row["physical_qubit_ratio_vs_4_factories"] = (
            q / control["total_physical_qubits"]
            if control is not None
            else None
        )

    mark_pareto_frontier(rows)

    return rows


def factory_summary(rows, scenarios):
    fields = (
        "factory_runtime_s",
        "gate_runtime_s",
        "factory_fraction_of_serial_time",
        "modeled_physical_qubit_seconds",
        "serial_speedup_vs_4_factories",
        "physical_qubit_ratio_vs_4_factories",
    )

    summary = {}

    for name in scenarios:

        feasible = [
            r for r in rows
            if r["scenario_id"] == name
            and r["physical_status"] == "OK"
        ]

        ranges = {}

        for field in fields:
            values = [
                r[field] for r in feasible
                if r[field] is not None
            ]

            if values:
                ranges[field] = {
                    "min": min(values),
                    "max": max(values),
                }

        summary[name] = {
            "pareto_efficient_configurations": sum(
                r["pareto_efficient"]
                for r in feasible
            ),

            "conditional_metric_ranges": ranges,
        }

    return summary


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
        "--reference-dir",
        type=Path,
        default=surface.DEFAULT_OUTPUT,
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
        args.reference_dir.resolve(),
    }:
        parser.error(
            "Output must differ from input directories"
        )

    try:
        logical, hashes = surface.load_physical_inputs(
            args.input_dir,
            args.logical_source_dir,
        )

        scenarios = make_scenarios()

        rows = surface.run_scenarios(
            logical, scenarios
        )

        reference_hashes = verify_reference_control(
            rows,
            args.reference_dir,
            hashes,
        )

        rows = enrich_factory_metrics(rows)

        manifest = surface.write_results(
            rows,
            scenarios,
            {
                **hashes,
                "reference_scenarios": reference_hashes,
            },
            args.output_dir,
            stage=STAGE,
            analysis_summary=factory_summary(
                rows, scenarios
            ),
        )

    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")

    print("QARW CONDITIONAL ECDLP FACTORY TRADE-OFFS")
    print("Four-factory reference control: PASS")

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
