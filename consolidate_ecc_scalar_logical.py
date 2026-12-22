"""Consolidate and validate the five guarded scalar logical experiment batches."""

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from benchmark_ecc_scalar_logical import (
    ARCHITECTURES,
    DECOMPOSITION_METHOD,
    POLICIES,
    OPERATION,
    OUTPUT_ROOT,
    RESOURCE_FIELDS,
    STATUS_FIELDS,
    load_construction_reference,
    make_plan,
    validate_logical_result,
)
from benchmark_ecc_scalar_multiplication import write_csv, write_json


TERMINAL_STATUSES = {
    "measured", "aborted_memory_guard", "aborted_timeout",
}
METRICS = (
    "logical_qubits", "t_count", "t_depth", "clifford_count",
    "magic_states", "lowered_depth", "lowered_operations",
    "added_clean_ancillas", "lowering_seconds", "estimation_seconds",
    "elapsed_seconds", "peak_rss_bytes",
)
PROVENANCE_FIELDS = ("source_batch", "source_manifest_sha256")
# Coefficients established from the original one- to three-bit study
# before the four- and five-bit runs. Do not refit on the holdout rows.
# Each value is (qubit intercept, T-count slope, T-depth slope).
PREDICTION_COEFFICIENTS = {
    ("baseline", "ccx_chain"): (77, 1841385, 942815),
    ("baseline", "rccx_chain"): (77, 1217193, 753704),
    ("optimized_rccx", "ccx_chain"): (80, 1440489, 788929),
    ("optimized_rccx", "rccx_chain"): (80, 1217193, 728413),
}
PREDICTION_METRICS = ("logical_qubits", "t_count", "t_depth")
PREDICTION_FIELDS = (
    "job_id", "architecture", "scalar_bits", "mcx_policy", "model_subset",
    "measurement_status", "prediction_status",
) + tuple(
    f"{prefix}_{metric}"
    for metric in PREDICTION_METRICS
    for prefix in ("predicted", "measured", "error")
)


def batch_name(bits):
    return "logical_smoke_first" if bits == 1 else f"logical_bits{bits}"


def read_hashed_json(path):
    raw = Path(path).read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def comparison_fields(group_field, labels):
    left, right = labels
    return (
        "scalar_bits", group_field, "comparison_status",
        f"{left}_status", f"{right}_status",
    ) + tuple(
        f"{prefix}_{metric}"
        for metric in METRICS
        for prefix in (left, right, f"{right}_change_pct")
    )


def make_comparisons(plan, status_by_id, resource_by_id, pair_by):
    """Compare matched measurements; never substitute zero for an abort."""
    if pair_by == "architecture":
        group_field = "mcx_policy"
        pair_values = ARCHITECTURES
        labels = ("baseline", "rccx")
    elif pair_by == "mcx_policy":
        group_field = "architecture"
        pair_values = POLICIES
        labels = POLICIES
    else:
        raise ValueError(f"Unknown comparison dimension: {pair_by}")

    grouped = {}
    for job in plan:
        key = (job["scalar_bits"], job[group_field])
        grouped.setdefault(key, {})[job[pair_by]] = job["job_id"]

    comparisons = []
    left, right = labels
    for (bits, group), jobs in grouped.items():
        lhs_id, rhs_id = (jobs[value] for value in pair_values)
        lhs_status = status_by_id[lhs_id]
        rhs_status = status_by_id[rhs_id]
        lhs = resource_by_id.get(lhs_id)
        rhs = resource_by_id.get(rhs_id)
        comparison = {
            "scalar_bits": bits,
            group_field: group,
            "comparison_status": (
                "matched" if lhs is not None and rhs is not None
                else "unmatched" if lhs is not None or rhs is not None
                else "unmeasured"
            ),
            f"{left}_status": lhs_status["status"],
            f"{right}_status": rhs_status["status"],
        }
        for metric in METRICS:
            a = None if lhs is None else lhs.get(metric, lhs_status.get(metric))
            b = None if rhs is None else rhs.get(metric, rhs_status.get(metric))
            comparison[f"{left}_{metric}"] = a
            comparison[f"{right}_{metric}"] = b
            comparison[f"{right}_change_pct_{metric}"] = (
                100 * (b - a) / a
                if a is not None and b is not None and a != 0
                else None
            )
        comparisons.append(comparison)

    return comparisons


def validate_predictions(plan, status_by_id, resource_by_id):
    """Evaluate the predeclared empirical model, including failures."""
    predictions = []
    for job in plan:
        bits = job["scalar_bits"]
        job_id = job["job_id"]
        key = (job["architecture"], job["mcx_policy"])
        intercept, t_slope, depth_slope = PREDICTION_COEFFICIENTS[key]
        measured = resource_by_id.get(job_id)
        prediction = {
            **job,
            "model_subset": (
                "calibration" if bits == 1
                else "development" if bits <= 3
                else "holdout"
            ),
            "measurement_status": status_by_id[job_id]["status"],
        }
        errors = []
        for metric, expected in zip(
            PREDICTION_METRICS, (intercept + bits, t_slope * bits, depth_slope * bits)
        ):
            actual = None if measured is None else measured[metric]
            error = None if actual is None else actual - expected
            prediction[f"predicted_{metric}"] = expected
            prediction[f"measured_{metric}"] = actual
            prediction[f"error_{metric}"] = error
            errors.append(error)
        prediction["prediction_status"] = (
            "unmeasured" if measured is None
            else "exact_match" if all(error == 0 for error in errors)
            else "mismatch"
        )
        predictions.append(prediction)
    return predictions


def consolidate(root, output_dir, reference_path=None):
    root = Path(root)
    output_dir = Path(output_dir)
    reference_path = (
        Path(reference_path) if reference_path is not None
        else root / "construction_first" / "construction_resources.json"
    )

    if output_dir.exists():
        raise FileExistsError(f"Output directory already exists: {output_dir}")

    references, reference_hash = load_construction_reference(reference_path)
    plan = make_plan("scaling")
    groups = {}
    for job in plan:
        key = (job["architecture"], job["scalar_bits"])
        require(key in references, f"Missing construction reference: {key}")
        name = batch_name(job["scalar_bits"])
        groups.setdefault(name, []).append(job)

    status_by_id = {}
    resource_by_id = {}
    inputs = []
    guard_limits = None

    for name, expected in groups.items():
        directory = root / name
        manifest, manifest_hash = read_hashed_json(
            directory / "experiment_manifest.json"
        )
        rows, resources_hash = read_hashed_json(
            directory / "logical_resources.json"
        )

        require(
            manifest["stage"] == "logical"
            and manifest["operation"] == OPERATION
            and manifest["decomposition_method"] == DECOMPOSITION_METHOD
            and manifest["source_is_untranspiled"] is True,
            f"{name}: incompatible experiment metadata",
        )
        require(
            manifest["construction_reference_sha256"] == reference_hash,
            f"{name}: construction reference hash mismatch",
        )
        require(
            manifest["status"] in {
                "measurements_complete",
                "finished_with_unmeasured_configurations",
            },
            f"{name}: experiment is not finalized",
        )

        if guard_limits is None:
            guard_limits = manifest["guard_limits"]
        require(
            manifest["guard_limits"] == guard_limits,
            f"{name}: inconsistent guard limits",
        )

        expected_ids = {job["job_id"] for job in expected}
        job_ids = [job["job_id"] for job in manifest["jobs"]]
        require(
            set(job_ids) == expected_ids and len(job_ids) == len(expected_ids),
            f"{name}: missing, extra or duplicate jobs",
        )
        require(isinstance(rows, list), f"{name}: invalid resource dataset")
        by_id = {row["job_id"]: row for row in rows}
        require(len(by_id) == len(rows), f"{name}: duplicate resource rows")

        measured_ids = set()

        for job in manifest["jobs"]:
            job_id = job["job_id"]
            expected_job = next(
                configured for configured in expected
                if configured["job_id"] == job_id
            )
            for field, value in expected_job.items():
                require(
                    job[field] == value,
                    f"{name}/{job_id}: configuration mismatch: {field}",
                )

            status = job["status"]
            require(
                status in TERMINAL_STATUSES,
                f"{name}/{job_id}: unexpected terminal status: {status}",
            )
            require(job_id not in status_by_id, f"Duplicate job: {job_id}")

            result_file = f"jobs/{job_id}/result.json"
            log_file = f"jobs/{job_id}/worker.log"
            require(
                job["result_file"] == result_file and job["log_file"] == log_file,
                f"{name}/{job_id}: unexpected artifact path",
            )
            require(
                (directory / log_file).is_file(),
                f"{name}/{job_id}: missing worker log",
            )

            provenance = {
                "source_batch": name,
                "source_manifest_sha256": manifest_hash,
            }
            status_by_id[job_id] = {
                **job,
                **provenance,
                "result_file": f"{name}/{result_file}",
                "log_file": f"{name}/{log_file}",
                "result_present": (directory / result_file).is_file(),
            }

            if status == "measured":
                require(
                    job["guard_status"] == "completed" and job["return_code"] == 0,
                    f"{name}/{job_id}: invalid measured job status",
                )
                require(job_id in by_id, f"{name}/{job_id}: missing resource row")
                row = by_id[job_id]
                raw_row, _ = read_hashed_json(directory / result_file)
                require(raw_row == row, f"{name}/{job_id}: worker result mismatch")
                validate_logical_result(
                    row, expected_job,
                    references[(job["architecture"], job["scalar_bits"])],
                )
                measured_ids.add(job_id)
                resource_by_id[job_id] = {**row, **provenance}
            else:
                require(
                    job["guard_status"] == status and bool(job.get("reason")),
                    f"{name}/{job_id}: invalid abort record",
                )

        require(
            measured_ids == set(by_id),
            f"{name}: measurements and status ledger disagree",
        )
        require(
            (manifest["status"] == "measurements_complete")
            == (len(measured_ids) == len(expected_ids)),
            f"{name}: manifest completion status is inconsistent",
        )
        inputs.append({
            "source_batch": name,
            "manifest_sha256": manifest_hash,
            "resources_sha256": resources_hash,
            "expected_count": len(expected_ids),
            "measured_count": len(measured_ids),
        })

    expected_order = [job["job_id"] for job in plan]
    require(set(status_by_id) == set(expected_order), "Incomplete experiment matrix")
    statuses = [status_by_id[job_id] for job_id in expected_order]
    resources = [
        resource_by_id[job_id] for job_id in expected_order
        if job_id in resource_by_id
    ]
    comparisons = make_comparisons(
        plan, status_by_id, resource_by_id, "architecture"
    )
    policy_comparisons = make_comparisons(
        plan, status_by_id, resource_by_id, "mcx_policy"
    )
    predictions = validate_predictions(plan, status_by_id, resource_by_id)
    holdout = [row for row in predictions if row["model_subset"] == "holdout"]

    counts = dict(Counter(job["status"] for job in statuses))
    comparison_counts = dict(Counter(
        row["comparison_status"] for row in comparisons
    ))
    summary = {
        "schema_version": 1,
        "operation": OPERATION,
        "stage": "logical_consolidation",
        "decomposition_method": DECOMPOSITION_METHOD,
        "source_is_untranspiled": True,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_root": str(root),
        "artifact_paths_relative_to": "source_root",
        "construction_reference": str(reference_path),
        "construction_reference_sha256": reference_hash,
        "guard_limits": guard_limits,
        "expected_count": len(plan),
        "attempted_count": len(statuses),
        "measured_count": len(resources),
        "status_counts": counts,
        "architecture_comparison_counts": comparison_counts,
        "policy_comparison_counts": dict(Counter(
            row["comparison_status"] for row in policy_comparisons
        )),
        "prediction_model": {
            "scope": "Fixed base [5, 1], field modulus 17, curve order 19; scalar widths 1-5.",
            "kind": "empirical_linear_scaling",
            "calibration_widths": [1],
            "development_widths": [2, 3],
            "holdout_widths": [4, 5],
            "coefficients": [
                {
                    "architecture": architecture,
                    "mcx_policy": policy,
                    "qubit_intercept": intercept,
                    "qubit_slope": 1,
                    "t_count_slope": t_slope,
                    "t_depth_slope": depth_slope,
                }
                for (architecture, policy), (intercept, t_slope, depth_slope)
                in PREDICTION_COEFFICIENTS.items()
            ],
            "configuration_counts": dict(Counter(
                row["prediction_status"] for row in predictions
            )),
            "holdout_configuration_counts": dict(Counter(
                row["prediction_status"] for row in holdout
            )),
            "holdout_metric_count": len(holdout) * len(PREDICTION_METRICS),
            "holdout_exact_metric_count": sum(
                row[f"error_{metric}"] == 0
                for row in holdout for metric in PREDICTION_METRICS
            ),
        },
        "status": (
            "measurements_complete" if len(resources) == len(plan)
            else "complete_with_unmeasured_configurations"
        ),
        "inputs": inputs,
        "jobs": statuses,
    }

    output_dir.mkdir(parents=True, exist_ok=False)
    write_json(output_dir / "logical_resources.json", resources)
    write_csv(
        output_dir / "logical_resources.csv",
        resources,
        RESOURCE_FIELDS + PROVENANCE_FIELDS,
    )
    write_csv(
        output_dir / "configuration_status.csv",
        statuses,
        STATUS_FIELDS + PROVENANCE_FIELDS + ("result_present",),
    )
    write_json(output_dir / "architecture_comparison.json", comparisons)
    write_csv(
        output_dir / "architecture_comparison.csv",
        comparisons,
        comparison_fields("mcx_policy", ("baseline", "rccx")),
    )
    write_json(output_dir / "policy_comparison.json", policy_comparisons)
    write_csv(
        output_dir / "policy_comparison.csv", policy_comparisons,
        comparison_fields("architecture", POLICIES),
    )
    write_json(output_dir / "scaling_prediction_validation.json", predictions)
    write_csv(
        output_dir / "scaling_prediction_validation.csv", predictions,
        PREDICTION_FIELDS,
    )
    write_json(output_dir / "experiment_manifest.json", summary)

    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=OUTPUT_ROOT)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    output_dir = args.output_dir or args.input_root / "logical_consolidated"
    try:
        summary = consolidate(args.input_root, output_dir, args.reference)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))

    print(f"Attempted: {summary['attempted_count']}/{summary['expected_count']}")
    print(f"Measured: {summary['measured_count']}/{summary['expected_count']}")
    print(f"Status counts: {summary['status_counts']}")
    print(f"Architecture comparisons: {summary['architecture_comparison_counts']}")
    print(f"Policy comparisons: {summary['policy_comparison_counts']}")
    model = summary["prediction_model"]
    print(f"Prediction configurations: {model['configuration_counts']}")
    print(f"Holdout configurations: {model['holdout_configuration_counts']}")
    print(
        f"Holdout exact metric matches: {model['holdout_exact_metric_count']}"
        f"/{model['holdout_metric_count']}"
    )
    print(f"Output: {output_dir}")


if __name__ == "__main__":
    main()
