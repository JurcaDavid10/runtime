"""Consolidate and validate the ten guarded scalar compiler experiment batches."""

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from benchmark_ecc_scalar_compiler import (
    ARCHITECTURES,
    EXPECTED_BASIS,
    OPERATION,
    OUTPUT_ROOT,
    RESOURCE_FIELDS,
    STATUS_FIELDS,
    load_construction_reference,
    make_plan,
    validate_compiler_result,
)
from benchmark_ecc_scalar_multiplication import write_csv, write_json


TERMINAL_STATUSES = {
    "measured", "aborted_memory_guard", "aborted_timeout",
}
METRICS = (
    "compiled_qubits",
    "compiled_operations",
    "compiled_depth",
    "cx_count",
    "u_count",
    "two_qubit_depth",
    "transpilation_seconds",
    "elapsed_seconds",
    "peak_rss_bytes",
)
PROVENANCE_FIELDS = (
    "source_batch", "source_manifest_sha256",
)
COMPARISON_FIELDS = (
    "scalar_bits", "optimization_level", "seed", "comparison_status",
    "baseline_status", "rccx_status",
) + tuple(
    f"{prefix}_{metric}"
    for metric in METRICS
    for prefix in ("baseline", "rccx", "rccx_change_pct")
)


def batch_name(bits, level):
    if (bits, level) == (1, 0):
        return "compiler_smoke_first"
    return f"compiler_bits{bits}_L{level}"


def read_hashed_json(path):
    raw = Path(path).read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def make_comparisons(plan, status_by_id, resource_by_id):
    """Compare only matched measurements; never substitute a zero for an abort."""
    comparisons = []
    grouped = {}

    for job in plan:
        key = (job["scalar_bits"], job["optimization_level"], job["seed"])
        grouped.setdefault(key, {})[job["architecture"]] = job["job_id"]

    for (bits, level, seed), jobs in grouped.items():
        baseline_id = jobs["baseline"]
        rccx_id = jobs["optimized_rccx"]
        baseline_status = status_by_id[baseline_id]
        rccx_status = status_by_id[rccx_id]
        baseline = resource_by_id.get(baseline_id)
        rccx = resource_by_id.get(rccx_id)

        comparison = {
            "scalar_bits": bits,
            "optimization_level": level,
            "seed": seed,
            "comparison_status": (
                "matched" if baseline is not None and rccx is not None
                else "unmatched" if baseline is not None or rccx is not None
                else "unmeasured"
            ),
            "baseline_status": baseline_status["status"],
            "rccx_status": rccx_status["status"],
        }

        for metric in METRICS:
            # Classical guard metrics are comparable as completed workload
            # measurements only when their corresponding jobs were measured.
            b = (None if baseline is None else baseline.get(
                metric, baseline_status.get(metric),
            ))
            r = (None if rccx is None else rccx.get(
                metric, rccx_status.get(metric),
            ))
            comparison[f"baseline_{metric}"] = b
            comparison[f"rccx_{metric}"] = r
            comparison[f"rccx_change_pct_{metric}"] = (
                100 * (r - b) / b
                if b is not None and r is not None and b != 0
                else None
            )

        comparisons.append(comparison)

    return comparisons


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
        name = batch_name(job["scalar_bits"], job["optimization_level"])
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
            directory / "compiler_resources.json"
        )

        require(
            manifest["stage"] == "compiler"
            and manifest["operation"] == OPERATION
            and manifest["basis_gates"] == list(EXPECTED_BASIS),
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
                validate_compiler_result(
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
    comparisons = make_comparisons(plan, status_by_id, resource_by_id)

    counts = dict(Counter(job["status"] for job in statuses))
    comparison_counts = dict(Counter(
        row["comparison_status"] for row in comparisons
    ))
    summary = {
        "schema_version": 1,
        "operation": OPERATION,
        "stage": "compiler_consolidation",
        "basis_gates": list(EXPECTED_BASIS),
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
        "comparison_counts": comparison_counts,
        "status": (
            "measurements_complete" if len(resources) == len(plan)
            else "complete_with_unmeasured_configurations"
        ),
        "inputs": inputs,
        "jobs": statuses,
    }

    output_dir.mkdir(parents=True, exist_ok=False)
    write_json(output_dir / "compiler_resources.json", resources)
    write_csv(
        output_dir / "compiler_resources.csv",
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
        COMPARISON_FIELDS,
    )
    write_json(output_dir / "experiment_manifest.json", summary)

    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=OUTPUT_ROOT)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    output_dir = args.output_dir or args.input_root / "compiler_consolidated"
    try:
        summary = consolidate(args.input_root, output_dir, args.reference)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))

    print(f"Attempted: {summary['attempted_count']}/{summary['expected_count']}")
    print(f"Measured: {summary['measured_count']}/{summary['expected_count']}")
    print(f"Status counts: {summary['status_counts']}")
    print(f"Comparison counts: {summary['comparison_counts']}")
    print(f"Output: {output_dir}")


if __name__ == "__main__":
    main()
