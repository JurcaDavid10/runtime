"""Integrity-verified fixed-field ECDLP scalar scaling analysis."""

import argparse
import csv
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

from benchmark_ecc_ecdlp_physical_resources import (
    load_logical_dataset,
)


ROOT = Path(__file__).resolve().parent

INPUT_DIR = (
    ROOT / "benchmark_outputs/ecc_ecdlp/end_to_end_resources"
)

OUTPUT_DIR = (
    ROOT / "benchmark_outputs/ecc_ecdlp/scaling/fixed_field"
)

ARCHITECTURES = ("baseline", "optimized_rccx")
POLICIES = ("ccx_chain", "rccx_chain")
EPSILONS = (0.0001, 0.001, 0.01)
WIDTHS = (1, 2, 3, 4, 5)

METRICS = (
    "logical_qubits",
    "oracle_t_count",
    "oracle_t_depth",
    "qft_t_count",
    "qft_t_depth",
    "t_count",
    "t_depth_lower_bound",
    "t_depth_upper_bound",
    "clifford_count",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonnegative_integer(value, name):
    require(
        type(value) is int and value >= 0,
        f"Invalid nonnegative integer for {name}: {value!r}",
    )
    return value


def relative_percent(before, after):
    if before is None or after is None or before == 0:
        return None

    return round(
        100.0 * (after - before) / before,
        10,
    )


def expected_keys():
    return set(
        itertools.product(
            ARCHITECTURES,
            POLICIES,
            EPSILONS,
            WIDTHS,
        )
    )


def normalize_observations(rows):
    indexed = {}
    job_ids = set()

    for raw in rows:
        require(
            raw["field_modulus"] == 17
            and raw["curve_order"] == 19,
            "Unexpected reference curve",
        )

        width = raw["k_bits"]

        require(
            type(width) is int
            and width in WIDTHS
            and raw["ell_bits"] == width,
            "Expected matched scalar-register widths",
        )

        require(
            raw["total_scalar_bits"] == 2 * width,
            "Inconsistent total scalar-register width",
        )

        architecture = raw["architecture"]
        policy = raw["mcx_policy"]
        epsilon = float(raw["epsilon_per_rotation"])

        key = (architecture, policy, epsilon, width)

        require(
            key in expected_keys(),
            f"Unexpected configuration: {key}",
        )

        require(
            key not in indexed,
            f"Duplicate configuration: {key}",
        )

        job_id = raw["job_id"]

        require(
            isinstance(job_id, str)
            and bool(job_id)
            and job_id not in job_ids,
            f"Invalid or duplicate job ID: {job_id}",
        )

        job_ids.add(job_id)

        logical_status = raw.get(
            "logical_status",
            raw.get("status"),
        )

        require(
            logical_status
            in ("validated", "unmet_precision"),
            f"Unexpected logical status: {logical_status}",
        )

        ready = logical_status == "validated"

        status = "READY" if ready else "UNAVAILABLE"

        if "physical_input_status" in raw:
            require(
                raw["physical_input_status"] == status,
                "Inconsistent physical input status",
            )

        require(
            raw["full_circuit_constructed"] is False,
            "Unexpected full-circuit provenance",
        )

        require(
            raw["count_method"]
            == "validated_component_composition",
            "Unexpected count method",
        )

        require(
            raw["depth_method"]
            == "maximum_and_sum_bounds",
            "Unexpected depth method",
        )

        observation = {
            "field_modulus": 17,
            "curve_order": 19,
            "architecture": architecture,
            "mcx_policy": policy,
            "epsilon_per_rotation": epsilon,
            "k_bits": width,
            "ell_bits": width,
            "total_scalar_bits": 2 * width,
            "job_id": job_id,
            "oracle_job_id": raw["oracle_job_id"],
            "fourier_job_id": raw["fourier_job_id"],
            "logical_status": logical_status,
            "status": status,
            "reason": (
                None if ready else logical_status
            ),
            "full_circuit_constructed": False,
            "count_method": raw["count_method"],
            "depth_method": raw["depth_method"],
        }

        for metric in METRICS:
            observation[metric] = (
                nonnegative_integer(
                    raw[metric],
                    metric,
                )
                if ready
                else None
            )

        if ready:
            require(
                observation["logical_qubits"] > 0,
                "Logical qubit count must be positive",
            )

            require(
                observation["t_count"]
                == observation["oracle_t_count"]
                + observation["qft_t_count"],
                "Inconsistent total T-count",
            )

            require(
                0 <= observation["t_depth_lower_bound"]
                <= observation["t_depth_upper_bound"]
                <= observation["t_count"],
                "Invalid T-depth bounds",
            )

        observation["qft_t_share_percent"] = (
            round(
                100.0
                * observation["qft_t_count"]
                / observation["t_count"],
                10,
            )
            if ready and observation["t_count"] > 0
            else None
        )

        indexed[key] = observation

    require(
        set(indexed) == expected_keys(),
        "Incomplete fixed-field configuration coverage",
    )

    return indexed


def metric_changes(before, after, available):
    result = {}

    for metric in METRICS:
        first = before[metric]
        second = after[metric]

        result[f"{metric}_before"] = first
        result[f"{metric}_after"] = second

        result[f"{metric}_delta"] = (
            second - first
            if available
            else None
        )

        result[f"{metric}_change_percent"] = (
            relative_percent(first, second)
            if available
            else None
        )

    return result


def build_transitions(indexed):
    transitions = []

    for architecture, policy, epsilon in itertools.product(
        ARCHITECTURES,
        POLICIES,
        EPSILONS,
    ):
        for start, end in zip(WIDTHS, WIDTHS[1:]):
            before = indexed[
                (architecture, policy, epsilon, start)
            ]

            after = indexed[
                (architecture, policy, epsilon, end)
            ]

            available = (
                before["status"] == "READY"
                and after["status"] == "READY"
            )

            row = {
                "field_modulus": 17,
                "architecture": architecture,
                "mcx_policy": policy,
                "epsilon_per_rotation": epsilon,
                "width_before": start,
                "width_after": end,
                "job_id_before": before["job_id"],
                "job_id_after": after["job_id"],
                "status_before": before["status"],
                "status_after": after["status"],
                "status": (
                    "OK" if available
                    else "NOT_EVALUATED"
                ),
                "reason": (
                    None if available
                    else "unavailable_endpoint"
                ),
            }

            row.update(
                metric_changes(
                    before,
                    after,
                    available,
                )
            )

            transitions.append(row)

    return transitions


def build_architecture_comparisons(indexed):
    comparisons = []

    for policy, epsilon, width in itertools.product(
        POLICIES,
        EPSILONS,
        WIDTHS,
    ):
        baseline = indexed[
            ("baseline", policy, epsilon, width)
        ]

        optimized = indexed[
            ("optimized_rccx", policy, epsilon, width)
        ]

        available = (
            baseline["status"] == "READY"
            and optimized["status"] == "READY"
        )

        row = {
            "field_modulus": 17,
            "mcx_policy": policy,
            "epsilon_per_rotation": epsilon,
            "width": width,
            "baseline_job_id": baseline["job_id"],
            "optimized_job_id": optimized["job_id"],
            "baseline_status": baseline["status"],
            "optimized_status": optimized["status"],
            "comparison_direction": (
                "optimized_rccx_minus_baseline"
            ),
            "status": (
                "OK" if available
                else "NOT_EVALUATED"
            ),
            "reason": (
                None if available
                else "unavailable_architecture"
            ),
        }

        row.update(
            metric_changes(
                baseline,
                optimized,
                available,
            )
        )

        comparisons.append(row)

    return comparisons


def observed_group_properties(indexed):
    summaries = []

    for architecture, policy, epsilon in itertools.product(
        ARCHITECTURES,
        POLICIES,
        EPSILONS,
    ):
        observations = [
            indexed[(architecture, policy, epsilon, width)]
            for width in WIDTHS
        ]

        ready = [
            row for row in observations
            if row["status"] == "READY"
        ]

        first = ready[0] if ready else None

        proportional = (
            len(ready) >= 2
            and all(
                row["oracle_t_count"] * first["k_bits"]
                == first["oracle_t_count"] * row["k_bits"]
                for row in ready
            )
        )

        t_per_width = None

        if (
            proportional
            and first["oracle_t_count"] % first["k_bits"] == 0
        ):
            t_per_width = (
                first["oracle_t_count"] // first["k_bits"]
            )

        increments = [
            after["logical_qubits"] - before["logical_qubits"]
            for before, after in zip(ready, ready[1:])
            if after["k_bits"] == before["k_bits"] + 1
        ]

        uniform_increment = (
            increments[0]
            if increments and len(set(increments)) == 1
            else None
        )

        summaries.append({
            "architecture": architecture,
            "mcx_policy": policy,
            "epsilon_per_rotation": epsilon,
            "validated_widths": [
                row["k_bits"] for row in ready
            ],
            "validated_points": len(ready),
            "oracle_t_count_proportional_on_observed_widths": (
                proportional
            ),
            "observed_oracle_t_per_width": t_per_width,
            "observed_uniform_qubit_increment": (
                uniform_increment
            ),
            "evaluated_consecutive_increments": len(increments),
        })

    return summaries


def analyze(rows):
    indexed = normalize_observations(rows)

    observations = [
        indexed[key]
        for key in sorted(indexed)
    ]

    return {
        "scaling_observations": observations,
        "scaling_transitions": build_transitions(indexed),
        "architecture_comparisons": (
            build_architecture_comparisons(indexed)
        ),
    }, observed_group_properties(indexed)


def write_json(path, value):
    path.write_text(
        json.dumps(
            value,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
    )


def write_csv(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(rows[0]),
            lineterminator="\n",
        )

        writer.writeheader()
        writer.writerows(rows)


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_study(input_dir=INPUT_DIR, output_dir=OUTPUT_DIR):
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)

    rows, source_hashes = load_logical_dataset(input_dir)

    datasets, group_properties = analyze(rows)

    output_dir.mkdir(parents=True, exist_ok=True)

    output_hashes = {}
    dataset_summary = {}

    for name, dataset in datasets.items():
        csv_path = output_dir / f"{name}.csv"
        json_path = output_dir / f"{name}.json"

        write_csv(csv_path, dataset)
        write_json(json_path, dataset)

        for path in (csv_path, json_path):
            output_hashes[path.name] = sha256_file(path)

        dataset_summary[name] = {
            "records": len(dataset),
            "status_counts": dict(
                Counter(row["status"] for row in dataset)
            ),
        }

    manifest = {
        "schema_version": 1,
        "stage": "ecdlp_fixed_field_scalar_scaling",
        "model": "observed_scalar_scaling_v1",
        "field_modulus": 17,
        "curve_order": 19,
        "widths": list(WIDTHS),
        "architectures": list(ARCHITECTURES),
        "mcx_policies": list(POLICIES),
        "epsilons": list(EPSILONS),
        "source_sha256": source_hashes,
        "output_sha256": output_hashes,
        "datasets": dataset_summary,
        "observed_group_properties": group_properties,
        "extrapolation_performed": False,
        "limitations": [
            "Fixed toy elliptic curve over F_17.",
            "Only matched scalar widths 1 through 5.",
            "Validated component compositions, not full circuits.",
            "Unavailable configurations are not treated as zero.",
            "Observed scaling does not establish field-size scaling.",
            "T-depth bounds are not execution schedules.",
        ],
    }

    write_json(
        output_dir / "experiment_manifest.json",
        manifest,
    )

    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--input-dir",
        type=Path,
        default=INPUT_DIR,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
    )

    args = parser.parse_args(argv)

    manifest = run_study(
        args.input_dir,
        args.output_dir,
    )

    print("QARW FIXED-FIELD ECDLP SCALAR SCALING")

    for name, summary in manifest["datasets"].items():
        print(
            f"{name}: {summary['records']} records, "
            f"{summary['status_counts']}"
        )

    print("\nObserved resource scaling:")

    for group in manifest["observed_group_properties"]:
        print(
            group["architecture"],
            group["mcx_policy"],
            f"epsilon={group['epsilon_per_rotation']}",
            f"widths={group['validated_widths']}",
            f"oracle_T/width={group['observed_oracle_t_per_width']}",
            f"qubit_increment={group['observed_uniform_qubit_increment']}",
        )

    print(f"\nSaved: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
