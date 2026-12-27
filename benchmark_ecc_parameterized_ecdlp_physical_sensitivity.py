"""Parameterized ECDLP physical hardware sensitivity benchmarks."""

import argparse
import hashlib
import json

from collections import Counter
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path

import qiskit

from benchmark_ecc_parameterized_addition_logical import (
    verify_manifest,
)

from benchmark_ecc_parameterized_ecdlp_logical import (
    write_dataset,
)

from benchmark_ecc_parameterized_ecdlp_surface_code import (
    REFERENCE,
    evaluate_physical_row,
)


ROOT = Path(__file__).resolve().parent

REFERENCE_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_physical"
    / "reference_scenarios"
)

DEFAULT_OUTPUT_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_physical"
    / "sensitivity"
)

FACTORY_COUNTS = (1, 2, 4, 8, 16, 32)
PHYSICAL_ERRORS = (1e-4, 1e-3, 3e-3)
CYCLE_TIMES = (0.1, 1.0, 10.0)
RESIDUAL_ERRORS = (1e-10, 1e-11, 1e-12)

FACTORY_SCENARIOS = {
    f"factories_{count}": replace(
        REFERENCE,
        factories=count,
        residual_magic_error=1e-12,
    )
    for count in FACTORY_COUNTS
}

HARDWARE_SCENARIOS = {
    (
        f"physical_{physical_error:.0e}_"
        f"cycle_{cycle_time:g}_"
        f"magic_{magic_error:.0e}"
    ): replace(
        REFERENCE,
        physical_error_rate=physical_error,
        cycle_time_us=cycle_time,
        residual_magic_error=magic_error,
        factories=4,
    )
    for physical_error, cycle_time, magic_error
    in product(
        PHYSICAL_ERRORS,
        CYCLE_TIMES,
        RESIDUAL_ERRORS,
    )
}

FACTORY_ANCHOR = "factories_4"

HARDWARE_ANCHOR = (
    "physical_1e-03_cycle_1_magic_1e-12"
)


def require(condition, message):

    if not condition:
        raise ValueError(message)


def sha256_file(path):

    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def read_json(path):

    return json.loads(
        Path(path).read_text()
    )


def select_full_width(rows):

    selected = sorted(
        (
            row
            for row in rows
            if row["k_bits"] == row["ell_bits"]
            == row["full_scalar_width"]
        ),
        key=lambda row: row["job_id"],
    )

    require(
        len({row["job_id"] for row in selected})
        == len(selected),
        "Duplicate logical configuration IDs.",
    )

    return selected


def load_verified_inputs():

    provenance = {
        "source_sha256": {},
        "input_sha256": {},
    }

    verify_manifest(
        REFERENCE_DIRECTORY,
        provenance,
    )

    filename = Path(__file__).name

    provenance["source_sha256"][filename] = (
        sha256_file(ROOT / filename)
    )

    logical = read_json(
        REFERENCE_DIRECTORY / "logical_inputs.json"
    )

    physical = read_json(
        REFERENCE_DIRECTORY / "physical_scenarios.json"
    )

    require(
        len(logical) == 4128,
        "Unexpected logical dataset size.",
    )

    require(
        len(physical) == 20640,
        "Unexpected reference dataset size.",
    )

    selected = select_full_width(logical)

    coverage = Counter(
        row["modulus"]
        for row in selected
    )

    require(
        len(selected) == 432
        and len(coverage) == 9
        and set(coverage.values()) == {48},
        "Incomplete full-width coverage.",
    )

    selected_ids = {
        row["job_id"] for row in selected
    }

    anchor_rows = [
        row
        for row in physical
        if row["scenario_id"] == "magic_1e-12"
        and row["logical_job_id"] in selected_ids
    ]

    anchors = {
        row["logical_job_id"]: row
        for row in anchor_rows
    }

    require(
        len(anchor_rows) == len(anchors)
        == len(selected),
        "Incomplete reference anchor coverage.",
    )

    require(
        set(anchors) == selected_ids,
        "Reference anchor ID mismatch.",
    )

    return selected, anchors, provenance


def evaluate_scenarios(logical, scenarios):

    results = [
        evaluate_physical_row(
            row,
            scenario_id,
            assumptions,
        )
        for scenario_id, assumptions
        in sorted(scenarios.items())
        for row in logical
    ]

    require(
        len(results) == len(logical) * len(scenarios),
        "Incomplete scenario coverage.",
    )

    require(
        len({row["job_id"] for row in results})
        == len(results),
        "Duplicate physical configuration IDs.",
    )

    return results


def validate_reference_anchor(
    rows,
    anchors,
    scenario_id,
):

    selected = [
        row
        for row in rows
        if row["scenario_id"] == scenario_id
    ]

    require(
        len(selected) == len(anchors),
        "Incorrect anchor scenario coverage.",
    )

    ignored = {
        "job_id",
        "scenario_id",
    }

    for row in selected:

        expected = anchors[row["logical_job_id"]]

        actual_payload = {
            key: value
            for key, value in row.items()
            if key not in ignored
        }

        expected_payload = {
            key: value
            for key, value in expected.items()
            if key not in ignored
        }

        require(
            actual_payload == expected_payload,
            (
                "Reference scenario mismatch: "
                f'{row["logical_job_id"]}'
            ),
        )

    require(
        {
            row["logical_job_id"]
            for row in selected
        } == set(anchors),
        "Incomplete anchor ID coverage.",
    )

    return len(selected)


def collect_resources(logical, anchors):

    factory = evaluate_scenarios(
        logical,
        FACTORY_SCENARIOS,
    )

    hardware = evaluate_scenarios(
        logical,
        HARDWARE_SCENARIOS,
    )

    validate_reference_anchor(
        factory,
        anchors,
        FACTORY_ANCHOR,
    )

    validate_reference_anchor(
        hardware,
        anchors,
        HARDWARE_ANCHOR,
    )

    return {
        "factory_tradeoffs": factory,
        "hardware_sensitivity": hardware,
    }


def summarize_scenarios(rows):

    summary = {}

    for scenario_id in sorted({
        row["scenario_id"]
        for row in rows
    }):

        selected = [
            row
            for row in rows
            if row["scenario_id"] == scenario_id
        ]

        feasible = [
            row
            for row in selected
            if row["status"] == "OK"
        ]

        ranges = {}

        for field in (
            "code_distance",
            "total_physical_qubits",
            "serial_runtime_s",
            "modeled_failure_union_bound",
        ):

            values = [
                row[field]
                for row in feasible
            ]

            ranges[field] = {
                "minimum": min(values) if values else None,
                "maximum": max(values) if values else None,
            }

        summary[scenario_id] = {
            "configuration_count": len(selected),
            "status_counts": dict(
                Counter(
                    row["status"]
                    for row in selected
                )
            ),
            "infeasibility_reasons": dict(
                Counter(
                    row["reason_code"]
                    for row in selected
                    if row["status"] != "OK"
                )
            ),
            "feasible_resource_ranges": ranges,
        }

    return summary


def write_resource_artifacts(
    datasets,
    provenance,
    directory,
):

    directory = Path(directory)
    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_hashes = {}

    for name, rows in sorted(datasets.items()):

        write_dataset(
            directory,
            name,
            rows,
        )

        for extension in ("csv", "json"):

            filename = f"{name}.{extension}"

            output_hashes[filename] = (
                sha256_file(directory / filename)
            )

    manifest = {
        "experiment": (
            "ecc_parameterized_ecdlp_physical_sensitivity"
        ),
        "model": "surface_code_serial_scenario_v1",
        "qiskit_version": qiskit.__version__,
        "configuration_scope": "full_width_only",
        "logical_configuration_count": 432,
        "dataset_counts": {
            name: len(rows)
            for name, rows in sorted(datasets.items())
        },
        "reference_anchor_check_count": 864,
        "reference_anchor_aliases": {
            "factory_tradeoffs": FACTORY_ANCHOR,
            "hardware_sensitivity": HARDWARE_ANCHOR,
            "reference_scenarios": "magic_1e-12",
        },
        "scenario_assumptions": {
            "factory_tradeoffs": {
                name: asdict(assumptions)
                for name, assumptions
                in FACTORY_SCENARIOS.items()
            },
            "hardware_sensitivity": {
                name: asdict(assumptions)
                for name, assumptions
                in HARDWARE_SCENARIOS.items()
            },
        },
        "status_counts": {
            name: dict(
                Counter(
                    row["status"]
                    for row in rows
                )
            )
            for name, rows in sorted(datasets.items())
        },
        "scenario_summary": {
            name: summarize_scenarios(rows)
            for name, rows in sorted(datasets.items())
        },
        "limitations": [
            "Conditional physical resource projections.",
            "Only full-width scalar registers are included.",
            "Serial non-overlapping gate and factory model.",
            "Residual magic-state error is exogenous.",
            "No detailed factory implementation is modeled.",
            "Failure budget applies to one execution.",
            "Reference configuration is repeated across studies.",
            "No extrapolation to production-scale curves.",
        ],
        "source_sha256": provenance["source_sha256"],
        "input_sha256": provenance["input_sha256"],
        "output_sha256": output_hashes,
    }

    (
        directory / "experiment_manifest.json"
    ).write_text(
        json.dumps(
            manifest,
            indent=2,
            sort_keys=True,
        ) + "\n"
    )

    return manifest


def main():

    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )

    args = parser.parse_args()

    print("Verifying physical reference resources.")

    logical, anchors, provenance = (
        load_verified_inputs()
    )

    print("Collecting hardware sensitivity resources.")

    datasets = collect_resources(
        logical,
        anchors,
    )

    require(
        len(datasets["factory_tradeoffs"]) == 2592,
        "Unexpected factory dataset size.",
    )

    require(
        len(datasets["hardware_sensitivity"]) == 11664,
        "Unexpected hardware dataset size.",
    )

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        args.output_dir,
    )

    print("\n=== PHYSICAL SENSITIVITY SUMMARY ===")

    for name, count in manifest[
        "dataset_counts"
    ].items():

        print(f"{name}: {count:,}")
        print(
            "  Statuses:",
            manifest["status_counts"][name],
        )

    print(
        "\nVerified reference anchors:",
        manifest["reference_anchor_check_count"],
    )

    print(
        "Verified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print("Outputs:", args.output_dir)

    print(
        "PASS: Parameterized physical "
        "sensitivity resources collected."
    )


if __name__ == "__main__":
    main()
