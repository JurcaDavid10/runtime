"""Parameterized ECDLP conditional surface-code reference scenarios."""

import argparse
import json

from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

import qiskit

from benchmark_ecc_parameterized_addition_logical import (
    verify_manifest,
)

from benchmark_ecc_parameterized_ecdlp_logical import (
    sha256_file,
    row_sha256,
    write_dataset,
)

from q8s.runtime.qprov.surface_code_resources import (
    SurfaceCodeAssumptions,
    evaluate_surface_code_scenario,
)


ROOT = Path(__file__).resolve().parent

INPUT_DIRECTORY = (
    ROOT / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_logical"
    / "end_to_end_resources"
)

DEFAULT_OUTPUT_DIRECTORY = (
    ROOT / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_physical"
    / "reference_scenarios"
)

MODEL = "surface_code_serial_scenario_v1"

REFERENCE = SurfaceCodeAssumptions(
    physical_error_rate=1e-3,
    failure_budget=0.01,
    cycle_time_us=1.0,
    factories=4,
    factory_patches=11,
    factory_steps=11,
    extra_data_patches_per_qubit=1,
    threshold=0.01,
    prefactor=0.1,
    max_distance=99,
)

RESIDUAL_ERRORS = (
    1e-7,
    1e-9,
    1e-10,
    1e-11,
    1e-12,
)

REFERENCE_SCENARIOS = {
    f"magic_{error:.0e}": replace(
        REFERENCE,
        residual_magic_error=error,
    )
    for error in RESIDUAL_ERRORS
}

SOURCE_FILES = (
    "benchmark_ecc_parameterized_ecdlp_surface_code.py",
    "benchmark_ecc_parameterized_ecdlp_logical.py",
    "src/q8s/runtime/qprov/surface_code_resources.py",
)

LOGICAL_FIELDS = (
    "job_id",
    "case_id",
    "modulus",
    "curve_a",
    "curve_b",
    "field_bits",
    "group_order",
    "subgroup_order",
    "cofactor",
    "generator",
    "public_key",
    "reference_scalar",
    "architecture",
    "composition",
    "inversion_schedule",
    "stage_policy",
    "mcx_policy",
    "epsilon_per_rotation",
    "k_bits",
    "ell_bits",
    "full_scalar_width",
    "source_qubits",
    "logical_qubits",
    "t_count",
    "clifford_count",
    "magic_states",
    "t_depth_lower_bound",
    "t_depth_upper_bound",
    "measurement_count",
    "rotation_error_bound",
    "ideal_recovery_probability",
    "recovery_probability_lower_bound",
    "recovery_probability_upper_bound",
    "finite_conservative_shot_bound",
    "minimum_shots_99_percent_upper_bound",
    "t_count_99_percent_upper_bound",
)

PHYSICAL_OPTIONAL_FIELDS = (
    "code_distance",
    "active_factories",
    "factory_batches",
    "data_patches",
    "factory_reserved_patches",
    "buffer_patches",
    "total_patches",
    "physical_qubits_per_patch",
    "data_physical_qubits",
    "factory_physical_qubits",
    "buffer_physical_qubits",
    "total_physical_qubits",
    "logical_error_per_patch_cycle",
    "patch_failure_union_term",
    "modeled_failure_union_bound",
    "gate_cycles",
    "factory_cycles",
    "total_cycles",
    "serial_runtime_s",
    "idealized_t_layer_time_lower_bound_s",
    "idealized_t_layer_time_upper_bound_s",
)

METRIC_RANGES = (
    "code_distance",
    "total_physical_qubits",
    "serial_runtime_s",
    "modeled_failure_union_bound",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_logical_input(row):
    require(
        row["status"] == "estimated",
        "Logical resources unavailable.",
    )

    require(
        row["logical_qubits"] >= row["source_qubits"] > 0,
        "Invalid logical qubit accounting.",
    )

    require(
        row["magic_states"] == row["t_count"],
        "Magic-state demand mismatch.",
    )

    require(
        0 <= row["t_depth_lower_bound"]
        <= row["t_depth_upper_bound"]
        <= row["t_count"],
        "Invalid logical T-depth bounds.",
    )

    require(
        0 <= row["recovery_probability_lower_bound"]
        <= row["ideal_recovery_probability"]
        <= row["recovery_probability_upper_bound"]
        <= 1,
        "Invalid logical recovery bounds.",
    )

    return {
        **{
            field: row[field]
            for field in LOGICAL_FIELDS
        },

        "logical_source_row_sha256": row_sha256(row),

        "physical_input_status": "READY",
    }


def load_verified_inputs():
    provenance = {
        "source_sha256": {},
        "input_sha256": {},
    }

    manifest = verify_manifest(
        INPUT_DIRECTORY,
        provenance,
    )

    rows = json.loads(
        (
            INPUT_DIRECTORY / "logical_resources.json"
        ).read_text()
    )

    require(
        len(rows)
        == manifest["dataset_counts"]["logical_resources"]
        == 4128,
        "Unexpected logical resource dataset size.",
    )

    require(
        len({row["job_id"] for row in rows}) == len(rows),
        "Duplicate logical job IDs.",
    )

    for filename in SOURCE_FILES:
        digest = sha256_file(ROOT / filename)

        require(
            provenance["source_sha256"].get(
                filename, digest
            ) == digest,
            f"Conflicting source hash: {filename}",
        )

        provenance["source_sha256"][filename] = digest

    return [
        validate_logical_input(row)
        for row in sorted(
            rows,
            key=lambda row: row["job_id"],
        )
    ], provenance


def evaluate_physical_row(
    logical,
    scenario_id,
    assumptions,
):
    require(
        logical["physical_input_status"] == "READY",
        "Logical input is not ready.",
    )

    result = evaluate_surface_code_scenario(
        logical_qubits=logical["logical_qubits"],
        t_count=logical["t_count"],
        t_depth_lower_bound=logical["t_depth_lower_bound"],
        t_depth_upper_bound=logical["t_depth_upper_bound"],
        clifford_count=logical["clifford_count"],
        assumptions=assumptions,
    )

    require(
        result["status"] in ("OK", "INFEASIBLE"),
        "Unexpected physical scenario status.",
    )

    if result["status"] == "OK":
        require(
            all(
                result.get(field) is not None
                for field in PHYSICAL_OPTIONAL_FIELDS
            ),
            "Missing feasible scenario estimate.",
        )

    else:
        require(
            all(
                result.get(field) is None
                for field in PHYSICAL_OPTIONAL_FIELDS
            ),
            "Infeasible scenario contains physical estimates.",
        )

    identity_fields = (
        "case_id",
        "modulus",
        "field_bits",
        "architecture",
        "composition",
        "stage_policy",
        "inversion_schedule",
        "mcx_policy",
        "epsilon_per_rotation",
        "k_bits",
        "ell_bits",
        "full_scalar_width",
        "logical_source_row_sha256",
    )

    return {
        "job_id": (
            f'{logical["job_id"]}_{scenario_id}'
        ),

        "logical_job_id": logical["job_id"],

        "scenario_id": scenario_id,

        "model": MODEL,

        **{
            field: logical[field]
            for field in identity_fields
        },

        **{
            field: None
            for field in PHYSICAL_OPTIONAL_FIELDS
        },

        **result,
    }


def collect_resources(
    logical,
    scenarios=REFERENCE_SCENARIOS,
):
    physical = []

    for scenario_id, assumptions in scenarios.items():
        for row in logical:
            physical.append(
                evaluate_physical_row(
                    row,
                    scenario_id,
                    assumptions,
                )
            )

    require(
        len(physical) == len(logical) * len(scenarios),
        "Unexpected physical scenario count.",
    )

    require(
        len({row["job_id"] for row in physical})
        == len(physical),
        "Duplicate physical scenario job IDs.",
    )

    return {
        "logical_inputs": logical,
        "physical_scenarios": physical,
    }


def summarize_scenarios(physical):
    summary = {}

    for scenario_id in sorted({
        row["scenario_id"]
        for row in physical
    }):
        rows = [
            row for row in physical
            if row["scenario_id"] == scenario_id
        ]

        feasible = [
            row for row in rows
            if row["status"] == "OK"
        ]

        summary[scenario_id] = {
            "configuration_count": len(rows),

            "status_counts": dict(sorted(Counter(
                row["status"]
                for row in rows
            ).items())),

            "reason_counts": dict(sorted(Counter(
                row["reason_code"]
                for row in rows
                if row["status"] != "OK"
            ).items())),

            "feasible_metric_ranges": {
                field: {
                    "minimum": min(
                        row[field] for row in feasible
                    ),
                    "maximum": max(
                        row[field] for row in feasible
                    ),
                }
                for field in METRIC_RANGES
            } if feasible else {},
        }

    return summary


def write_resource_artifacts(
    datasets,
    provenance,
    directory,
    scenarios=REFERENCE_SCENARIOS,
):
    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    hashes = {}

    for name, rows in datasets.items():
        hashes.update(
            write_dataset(directory, name, rows)
        )

    physical = datasets["physical_scenarios"]

    manifest = {
        "experiment": (
            "ecc_parameterized_ecdlp_physical_reference_scenarios"
        ),

        "model": MODEL,

        "qiskit_version": qiskit.__version__,

        "dataset_counts": {
            name: len(rows)
            for name, rows in datasets.items()
        },

        "scenario_assumptions": {
            name: asdict(assumptions)
            for name, assumptions in scenarios.items()
        },

        "status_counts": dict(sorted(Counter(
            row["status"]
            for row in physical
        ).items())),

        "scenario_summary": summarize_scenarios(physical),

        "limitations": [
            "Conditional surface-code projections.",
            "Residual magic-state error is exogenous.",
            "Factory realizability and fidelity are not established.",
            "Gate and factory cycles are modeled serially.",
            "Routing, measurement and injection overhead are incomplete.",
            "T-depth bounds are not complete physical schedules.",
            "Failure budget applies to one modeled execution.",
            "Synthesis-adjusted recovery bounds remain separate.",
            "No production cryptographic curve extrapolation.",
        ],

        "source_sha256": provenance["source_sha256"],

        "input_sha256": provenance["input_sha256"],

        "output_sha256": hashes,
    }

    (
        directory / "experiment_manifest.json"
    ).write_text(
        json.dumps(
            manifest,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
    )

    return manifest


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )

    args = parser.parse_args()

    print("Verifying logical input provenance.")

    logical, provenance = load_verified_inputs()

    print("Evaluating surface-code reference scenarios.")

    datasets = collect_resources(logical)

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        args.output_dir,
    )

    print("\n=== PHYSICAL RESOURCE SUMMARY ===")

    for name, count in manifest["dataset_counts"].items():
        print(f"{name}: {count:,}")

    print("\n=== SCENARIO STATUS ===")

    for name, row in manifest["scenario_summary"].items():
        print(name, row["status_counts"])

    print("\nOverall statuses:", manifest["status_counts"])

    print(
        "Verified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print("Outputs:", args.output_dir)

    print("PASS: Parameterized physical reference scenarios collected.")


if __name__ == "__main__":
    main()
