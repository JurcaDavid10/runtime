"""Controlled, conditional ECDLP hardware-assumption sensitivity analysis."""

from __future__ import annotations

import argparse
import math

from collections import Counter
from dataclasses import replace
from itertools import product
from pathlib import Path

import benchmark_ecc_ecdlp_physical_resources as inputs
import benchmark_ecc_ecdlp_surface_code as surface
import benchmark_ecc_ecdlp_factory_tradeoffs as factories


STAGE = "ecdlp_hardware_sensitivity"

DEFAULT_OUTPUT = Path(
    "benchmark_outputs/ecc_ecdlp/physical_resources/hardware_sensitivity"
)

PHYSICAL_ERROR_RATES = (
    1e-4, 1e-3, 3e-3,
)

MAGIC_ERROR_RATES = (
    1e-7, 1e-9, 1e-10,
)

CYCLE_TIMES_US = (
    0.1, 1.0, 10.0,
)


def scenario_id(p, magic, cycle):
    return f"p{p:g}_magic{magic:g}_cycle{cycle:g}us"


CONTROL = scenario_id(
    1e-3, 1e-10, 1.0
)


def make_scenarios():
    base = surface.DEFAULT_SCENARIOS[
        "low_magic_error"
    ]

    return {
        scenario_id(p, magic, cycle): replace(
            base,
            physical_error_rate=p,
            residual_magic_error=magic,
            cycle_time_us=cycle,
        )
        for p, magic, cycle in product(
            PHYSICAL_ERROR_RATES,
            MAGIC_ERROR_RATES,
            CYCLE_TIMES_US,
        )
    }


def verify_reference_control(
    rows,
    reference_dir,
    source_hashes,
):
    # Reuse the existing integrity and exact-value control check.
    aliases = [
        {
            **r,
            "scenario_id": factories.CONTROL,
        }
        for r in rows
        if r["scenario_id"] == CONTROL
    ]

    return factories.verify_reference_control(
        aliases,
        reference_dir,
        source_hashes,
    )


def validate_cycle_time_invariance(rows):
    groups = {}

    for row in rows:
        key = (
            row["job_id"],
            row["physical_error_rate"],
            row["residual_magic_error"],
        )

        groups.setdefault(key, []).append(row)

    for key, group in groups.items():

        if (
            len(group) != len(CYCLE_TIMES_US)
            or {
                r["cycle_time_us"] for r in group
            } != set(CYCLE_TIMES_US)
        ):
            raise ValueError(
                f"Incomplete cycle-time group: {key}"
            )

        reference = next(
            r for r in group
            if r["cycle_time_us"] == 1.0
        )

        for row in group:

            for field in (
                "physical_status",
                "physical_reason_code",
            ):
                if row[field] != reference[field]:
                    raise ValueError(
                        f"Cycle-time status mismatch: "
                        f"{key} / {field}"
                    )

            if row["physical_status"] != "OK":
                continue

            for field in (
                "code_distance",
                "total_physical_qubits",
                "total_cycles",
                "gate_cycles",
                "factory_cycles",
                "modeled_failure_union_bound",
            ):
                if row[field] != reference[field]:
                    raise ValueError(
                        f"Cycle-time invariant mismatch: "
                        f"{key} / {field}"
                    )

            expected = (
                reference["serial_runtime_s"]
                * row["cycle_time_us"]
            )

            if not math.isclose(
                row["serial_runtime_s"],
                expected,
                rel_tol=1e-12,
                abs_tol=0.0,
            ):
                raise ValueError(
                    f"Cycle-time runtime scaling mismatch: {key}"
                )

    return len(groups)


def enrich_sensitivity_metrics(rows):
    controls = {
        r["job_id"]: r for r in rows
        if r["scenario_id"] == CONTROL
        and r["physical_status"] == "OK"
    }

    for row in rows:

        if row["physical_status"] == "NOT_EVALUATED":
            continue

        row["magic_failure_fraction_of_budget"] = (
            row["magic_failure_union_term"]
            / row["failure_budget"]
        )

        if row["physical_status"] != "OK":
            continue

        row["remaining_modeled_failure_budget"] = (
            row["failure_budget"]
            - row["modeled_failure_union_bound"]
        )

        row["modeled_physical_qubit_seconds"] = (
            row["total_physical_qubits"]
            * row["serial_runtime_s"]
        )

        control = controls.get(row["job_id"])

        row["code_distance_delta_vs_reference"] = (
            row["code_distance"]
            - control["code_distance"]
            if control else None
        )

        row["physical_qubit_ratio_vs_reference"] = (
            row["total_physical_qubits"]
            / control["total_physical_qubits"]
            if control else None
        )

        row["runtime_ratio_vs_reference"] = (
            row["serial_runtime_s"]
            / control["serial_runtime_s"]
            if control
            and control["serial_runtime_s"] > 0
            else None
        )

    return rows


def sensitivity_summary(rows, cycle_groups):
    status_by_parameter = {}

    for field in (
        "physical_error_rate",
        "residual_magic_error",
        "cycle_time_us",
    ):
        counts = {}

        for row in rows:
            key = f"{row[field]:g}"

            counts.setdefault(
                key, Counter()
            )[row["physical_status"]] += 1

        status_by_parameter[field] = {
            key: dict(value)
            for key, value in counts.items()
        }

    return {
        "reference_scenario_id": CONTROL,

        "fixed_factories": 4,

        "cycle_time_invariance_groups_checked": (
            cycle_groups
        ),

        "status_counts_by_parameter": (
            status_by_parameter
        ),

        "interpretation": [
            "Counts refer to logical configuration/scenario pairs, not unique logical circuits.",
            "Only the specified parameters vary; factory fidelity is not independently established.",
            "Cycle time changes durations, not the per-cycle error probability or code distance in this model.",
        ],
    }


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

        groups = validate_cycle_time_invariance(rows)

        rows = enrich_sensitivity_metrics(rows)

        manifest = surface.write_results(
            rows,
            scenarios,
            {
                **hashes,
                "reference_scenarios": reference_hashes,
            },
            args.output_dir,
            stage=STAGE,
            analysis_summary=sensitivity_summary(
                rows, groups
            ),
        )

    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")

    print("QARW CONDITIONAL ECDLP HARDWARE SENSITIVITY")

    print("Reference control: PASS")

    print(f"Cycle-time invariant groups: {groups}")
    print(f"Hardware scenarios: {len(scenarios)}")
    print(f"Physical scenario rows: {len(rows)}")
    print(f"Status counts: {manifest['status_counts']}")

    for field, counts in (
        manifest["analysis_summary"]
        ["status_counts_by_parameter"].items()
    ):
        print(f"{field}: {counts}")

    print(f"Saved: {args.output_dir.resolve()}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
