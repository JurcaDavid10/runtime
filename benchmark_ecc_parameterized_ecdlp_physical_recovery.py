"""Integrated logical and physical ECDLP recovery resource estimates."""

import argparse
import hashlib
import json
import math

from collections import Counter
from pathlib import Path

import qiskit

from benchmark_ecc_parameterized_addition_logical import (
    verify_manifest,
)

from benchmark_ecc_parameterized_ecdlp_logical import (
    write_dataset,
)


ROOT = Path(__file__).resolve().parent

PHYSICAL_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_physical"
)

REFERENCE_DIRECTORY = (
    PHYSICAL_DIRECTORY / "reference_scenarios"
)

SENSITIVITY_DIRECTORY = (
    PHYSICAL_DIRECTORY / "sensitivity"
)

DEFAULT_OUTPUT_DIRECTORY = (
    PHYSICAL_DIRECTORY / "integrated_recovery"
)

CONFIDENCE = 0.99

SOURCE_DATASETS = {
    "reference_recovery": (
        REFERENCE_DIRECTORY,
        "physical_scenarios",
        20640,
    ),
    "factory_recovery": (
        SENSITIVITY_DIRECTORY,
        "factory_tradeoffs",
        2592,
    ),
    "hardware_recovery": (
        SENSITIVITY_DIRECTORY,
        "hardware_sensitivity",
        11664,
    ),
}

IDENTITY_FIELDS = (
    "case_id",
    "modulus",
    "field_bits",
    "architecture",
    "inversion_schedule",
    "composition",
    "stage_policy",
    "mcx_policy",
    "epsilon_per_rotation",
    "k_bits",
    "ell_bits",
    "full_scalar_width",
)

RESOURCE_FIELDS = (
    "logical_qubits",
    "t_count",
    "clifford_count",
    "t_depth_lower_bound",
    "t_depth_upper_bound",
)

PHYSICAL_FIELDS = (
    "physical_error_rate",
    "cycle_time_us",
    "factories",
    "residual_magic_error",
    "failure_budget",
    "code_distance",
    "total_physical_qubits",
    "serial_runtime_s",
)


def require(condition, message):

    if not condition:
        raise ValueError(message)


def sha256_file(path):

    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def row_sha256(row):

    payload = json.dumps(
        row,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


def read_json(path):

    return json.loads(
        Path(path).read_text()
    )


def required_shots(probability, confidence=CONFIDENCE):

    require(
        math.isfinite(probability)
        and 0 <= probability <= 1,
        "Invalid recovery probability.",
    )

    require(
        math.isfinite(confidence)
        and 0 < confidence < 1,
        "Invalid recovery confidence.",
    )

    if probability == 0:
        return None

    if probability == 1:
        return 1

    return max(
        1,
        math.ceil(
            math.log1p(-confidence)
            / math.log1p(-probability)
        ),
    )


def physical_probability_bounds(lower, upper, failure):

    require(
        all(
            math.isfinite(value)
            for value in (lower, upper, failure)
        ),
        "Non-finite probability input.",
    )

    require(
        0 <= lower <= upper <= 1,
        "Invalid logical recovery interval.",
    )

    require(
        0 <= failure <= 1,
        "Invalid physical failure bound.",
    )

    return (
        max(0.0, lower - failure),
        min(1.0, upper + failure),
    )


def load_verified_inputs():

    provenance = {
        "source_sha256": {},
        "input_sha256": {},
    }

    for directory in (
        REFERENCE_DIRECTORY,
        SENSITIVITY_DIRECTORY,
    ):

        verify_manifest(
            directory,
            provenance,
        )

    filename = Path(__file__).name

    provenance["source_sha256"][filename] = (
        sha256_file(ROOT / filename)
    )

    logical = read_json(
        REFERENCE_DIRECTORY / "logical_inputs.json"
    )

    indexed = {
        row["job_id"]: row
        for row in logical
    }

    require(
        len(indexed) == len(logical) == 4128,
        "Invalid logical configuration coverage.",
    )

    physical = {}

    for name, (
        directory,
        source_name,
        expected_count,
    ) in SOURCE_DATASETS.items():

        rows = read_json(
            directory / f"{source_name}.json"
        )

        require(
            len(rows) == expected_count,
            f"Unexpected dataset size: {source_name}",
        )

        require(
            len({
                row["job_id"]
                for row in rows
            }) == expected_count,
            f"Duplicate physical IDs: {source_name}",
        )

        physical[name] = rows

    return indexed, physical, provenance


def derive_recovery(logical, physical, dataset_name):

    require(
        physical["logical_job_id"] == logical["job_id"],
        "Logical configuration ID mismatch.",
    )

    require(
        physical["logical_source_row_sha256"]
        == logical["logical_source_row_sha256"],
        "Logical source hash mismatch.",
    )

    for field in RESOURCE_FIELDS + IDENTITY_FIELDS:

        require(
            physical[field] == logical[field],
            f"Logical resource mismatch: {field}",
        )

    lower = logical[
        "recovery_probability_lower_bound"
    ]

    upper = logical[
        "recovery_probability_upper_bound"
    ]

    require(
        0 <= lower <= upper <= 1,
        "Invalid logical recovery bounds.",
    )

    logical_shots = required_shots(lower)

    require(
        logical_shots == logical[
            "minimum_shots_99_percent_upper_bound"
        ],
        "Stored logical shot bound mismatch.",
    )

    result = {
        "job_id": (
            f'{dataset_name}:{physical["job_id"]}'
        ),
        "source_dataset": dataset_name,
        "source_physical_job_id": physical["job_id"],
        "logical_job_id": logical["job_id"],
        "scenario_id": physical["scenario_id"],
        "logical_source_row_sha256": logical[
            "logical_source_row_sha256"
        ],
        "physical_source_row_sha256": row_sha256(
            physical
        ),
        **{
            field: logical[field]
            for field in IDENTITY_FIELDS + RESOURCE_FIELDS
        },
        **{
            field: physical[field]
            for field in PHYSICAL_FIELDS
        },
        "physical_status": physical["status"],
        "physical_reason_code": physical["reason_code"],
        "ideal_recovery_probability": logical[
            "ideal_recovery_probability"
        ],
        "logical_recovery_probability_lower_bound": lower,
        "logical_recovery_probability_upper_bound": upper,
        "logical_shots_99_percent_upper_bound": logical_shots,
        "modeled_failure_union_bound": physical[
            "modeled_failure_union_bound"
        ],
        "confidence": CONFIDENCE,
        "recovery_status": None,
        "physical_recovery_probability_lower_bound": None,
        "physical_recovery_probability_upper_bound": None,
        "physical_expected_shots_upper_bound": None,
        "physical_shots_99_percent_upper_bound": None,
        "physical_expected_t_count_upper_bound": None,
        "physical_t_count_99_percent_upper_bound": None,
        "physical_expected_runtime_s_upper_bound": None,
        "physical_runtime_s_99_percent_upper_bound": None,
        "physical_qubit_seconds_99_percent_upper_bound": None,
        "additional_shots_99_percent": None,
        "shot_bound_increased": None,
    }

    if physical["status"] == "INFEASIBLE":

        result["recovery_status"] = (
            "PHYSICALLY_INFEASIBLE"
        )

        return result

    require(
        physical["status"] == "OK",
        "Unexpected physical status.",
    )

    failure = physical[
        "modeled_failure_union_bound"
    ]

    require(
        0 <= failure <= physical["failure_budget"],
        "Physical failure budget violation.",
    )

    physical_lower, physical_upper = (
        physical_probability_bounds(
            lower,
            upper,
            failure,
        )
    )

    result.update({
        "physical_recovery_probability_lower_bound": (
            physical_lower
        ),
        "physical_recovery_probability_upper_bound": (
            physical_upper
        ),
    })

    shots = required_shots(
        physical_lower
    )

    if shots is None:

        result["recovery_status"] = (
            "NO_LOGICAL_CERTIFICATE"
            if lower == 0
            else "CERTIFICATE_LOST"
        )

        return result

    require(
        logical_shots is not None
        and shots >= logical_shots,
        "Inconsistent conservative shot bounds.",
    )

    expected_shots = 1 / physical_lower
    t_count = physical["t_count"]
    runtime = physical["serial_runtime_s"]
    qubits = physical["total_physical_qubits"]

    require(
        math.isfinite(runtime)
        and runtime > 0
        and qubits > 0,
        "Invalid physical execution resources.",
    )

    result.update({
        "recovery_status": "CERTIFIED",
        "physical_expected_shots_upper_bound": (
            expected_shots
        ),
        "physical_shots_99_percent_upper_bound": (
            shots
        ),
        "physical_expected_t_count_upper_bound": (
            expected_shots * t_count
        ),
        "physical_t_count_99_percent_upper_bound": (
            shots * t_count
        ),
        "physical_expected_runtime_s_upper_bound": (
            expected_shots * runtime
        ),
        "physical_runtime_s_99_percent_upper_bound": (
            shots * runtime
        ),
        "physical_qubit_seconds_99_percent_upper_bound": (
            qubits * shots * runtime
        ),
        "additional_shots_99_percent": (
            shots - logical_shots
        ),
        "shot_bound_increased": (
            shots > logical_shots
        ),
    })

    return result


def collect_resources(logical, physical):

    datasets = {}

    for name, rows in sorted(physical.items()):

        results = [
            derive_recovery(
                logical[row["logical_job_id"]],
                row,
                name,
            )
            for row in rows
        ]

        require(
            len(results) == len(rows),
            "Incomplete integrated resource coverage.",
        )

        require(
            len({
                row["job_id"]
                for row in results
            }) == len(results),
            "Duplicate integrated recovery IDs.",
        )

        datasets[name] = results

    return datasets


def summarize(rows):

    certified = [
        row
        for row in rows
        if row["recovery_status"] == "CERTIFIED"
    ]

    ranges = {}

    for field in (
        "physical_recovery_probability_lower_bound",
        "physical_shots_99_percent_upper_bound",
        "physical_t_count_99_percent_upper_bound",
        "physical_runtime_s_99_percent_upper_bound",
        "physical_qubit_seconds_99_percent_upper_bound",
    ):

        values = [
            row[field]
            for row in certified
        ]

        ranges[field] = {
            "minimum": min(values) if values else None,
            "maximum": max(values) if values else None,
        }

    return {
        "configuration_count": len(rows),
        "status_counts": dict(
            Counter(
                row["recovery_status"]
                for row in rows
            )
        ),
        "increased_shot_bound_count": sum(
            row["shot_bound_increased"] is True
            for row in rows
        ),
        "certified_resource_ranges": ranges,
    }


def summarize_scenarios(rows):

    return {
        scenario_id: summarize([
            row
            for row in rows
            if row["scenario_id"] == scenario_id
        ])
        for scenario_id in sorted({
            row["scenario_id"]
            for row in rows
        })
    }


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

            output_hashes[filename] = sha256_file(
                directory / filename
            )

    combined = [
        row
        for rows in datasets.values()
        for row in rows
    ]

    manifest = {
        "experiment": (
            "ecc_parameterized_ecdlp_integrated_physical_recovery"
        ),
        "model": "surface_code_serial_scenario_v1",
        "qiskit_version": qiskit.__version__,
        "confidence": CONFIDENCE,
        "dataset_counts": {
            name: len(rows)
            for name, rows in sorted(datasets.items())
        },
        "overall_summary": summarize(combined),
        "dataset_summary": {
            name: summarize(rows)
            for name, rows in sorted(datasets.items())
        },
        "scenario_summary": {
            name: summarize_scenarios(rows)
            for name, rows in sorted(datasets.items())
        },
        "probability_bound_method": (
            "additive_physical_failure_union_bound"
        ),
        "repetition_model": (
            "independent_sequential_identical_executions"
        ),
        "limitations": [
            "Conditional surface-code resource projections.",
            "Physical failure bound must apply to the synthesized circuit.",
            "No independence required between synthesis and physical errors.",
            "Repetition costs assume independent identical executions.",
            "Zero lower bound does not imply impossible recovery.",
            "Execution time excludes unmodeled orchestration and overhead.",
            "T-count represents modeled magic-state consumption.",
            "Physical qubit-seconds assume constant reserved resources.",
            "Overlapping reference and sensitivity scenarios are retained.",
            "No production-scale elliptic curve extrapolation.",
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
            allow_nan=False,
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

    print("Verifying logical and physical inputs.")

    logical, physical, provenance = (
        load_verified_inputs()
    )

    print("Collecting integrated recovery resources.")

    datasets = collect_resources(
        logical,
        physical,
    )

    combined = [
        row
        for rows in datasets.values()
        for row in rows
    ]

    require(
        len(combined) == 34896,
        "Unexpected integrated dataset size.",
    )

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        args.output_dir,
    )

    print("\n=== INTEGRATED RECOVERY SUMMARY ===")

    for name, count in manifest[
        "dataset_counts"
    ].items():

        print(f"{name}: {count:,}")

    summary = manifest["overall_summary"]

    print(
        "\nRecovery statuses:",
        summary["status_counts"],
    )

    print(
        "Increased shot bounds:",
        summary["increased_shot_bound_count"],
    )

    print(
        "Verified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print("Outputs:", args.output_dir)

    print(
        "PASS: Integrated physical recovery "
        "resources collected."
    )


if __name__ == "__main__":
    main()
