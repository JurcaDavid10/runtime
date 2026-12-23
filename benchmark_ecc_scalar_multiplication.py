"""Memory-guarded fixed-base ECC scalar multiplication benchmarks."""

import argparse
import csv
import json
import math
import platform
import sys
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from benchmark_memory_guard import GIB, GuardLimits, run_guarded


ARCHITECTURES = ("baseline", "optimized_rccx")
PROFILE_WIDTHS = {
    "smoke": (1,),
    "construction": (1, 2, 3, 4, 5),
}
OUTPUT_ROOT = Path("benchmark_outputs/ecc_scalar_multiplication")

RESOURCE_FIELDS = (
    "job_id", "architecture", "scalar_bits",
    "field_modulus", "curve_order", "base_point",
    "qiskit_version", "source_qubits", "source_depth",
    "source_operations", "source_gate_counts",
    "construction_seconds", "metric_extraction_seconds",
)

STATUS_FIELDS = (
    "job_id", "architecture", "scalar_bits", "status",
    "guard_status", "return_code", "elapsed_seconds",
    "peak_rss_bytes", "minimum_available_bytes",
    "effective_timeout_seconds", "reason",
    "result_file", "log_file",
)


def make_plan(profile):
    return [
        {
            "job_id": f"{architecture}_bits{bits}",
            "architecture": architecture,
            "scalar_bits": bits,
        }
        for bits in PROFILE_WIDTHS[profile]
        for architecture in ARCHITECTURES
    ]


def write_json(path, payload):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")

    with temporary.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=2, allow_nan=False)
        file.write("\n")

    temporary.replace(path)


def write_csv(path, rows, fields):
    temporary = path.with_suffix(path.suffix + ".tmp")

    with temporary.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
        file,
        fieldnames=fields,
        lineterminator="\n",
    )
        writer.writeheader()

        for row in rows:
            writer.writerow({
                field: (
                    json.dumps(row[field], sort_keys=True)
                    if isinstance(row.get(field), (dict, list))
                    else row.get(field)
                )
                for field in fields
            })

    temporary.replace(path)


def save_progress(directory, manifest, rows):
    write_json(directory / "construction_resources.json", rows)
    write_csv(
        directory / "construction_resources.csv",
        rows,
        RESOURCE_FIELDS,
    )
    write_csv(
        directory / "configuration_status.csv",
        manifest["jobs"],
        STATUS_FIELDS,
    )
    # Publish the manifest after the resource and status exports.
    write_json(directory / "experiment_manifest.json", manifest)


def construction_worker(architecture, scalar_bits, result_file):
    # Import quantum libraries only inside the isolated worker.
    import qiskit

    from ecc_reference import CURVE_ORDER, GENERATOR
    from ecc_scalar_multiplication import (
        build_ec_scalar_multiplier_17,
        build_optimized_ec_scalar_multiplier_17,
    )

    builders = {
        "baseline": build_ec_scalar_multiplier_17,
        "optimized_rccx": build_optimized_ec_scalar_multiplier_17,
    }

    print(
        f"Building {architecture}, scalar_bits={scalar_bits}",
        flush=True,
    )

    start = perf_counter()
    circuit = builders[architecture](
        base_point=GENERATOR,
        scalar_bits=scalar_bits,
    )
    construction_seconds = perf_counter() - start

    start = perf_counter()
    row = {
        "job_id": f"{architecture}_bits{scalar_bits}",
        "architecture": architecture,
        "scalar_bits": scalar_bits,
        "field_modulus": 17,
        "curve_order": CURVE_ORDER,
        "base_point": list(GENERATOR),
        "qiskit_version": qiskit.__version__,
        "source_qubits": circuit.num_qubits,
        "source_depth": circuit.depth(),
        "source_operations": circuit.size(),
        "source_gate_counts": dict(sorted(circuit.count_ops().items())),
        "construction_seconds": construction_seconds,
        "metric_extraction_seconds": 0.0,
    }

    row["metric_extraction_seconds"] = perf_counter() - start
    write_json(result_file, row)

    print(
        f"Q={row['source_qubits']} | "
        f"depth={row['source_depth']} | "
        f"operations={row['source_operations']}",
        flush=True,
    )


def validate_result(result, job):
    if not isinstance(result, dict):
        raise ValueError("Worker result must be a JSON object.")

    if set(RESOURCE_FIELDS) - result.keys():
        raise ValueError("Worker result has missing fields.")

    for key in ("job_id", "architecture", "scalar_bits"):
        if result[key] != job[key]:
            raise ValueError(f"Worker result mismatch: {key}")

    for key in ("source_qubits", "source_depth", "source_operations"):
        if type(result[key]) is not int or result[key] <= 0:
            raise ValueError(f"Invalid circuit metric: {key}")

    for key in ("construction_seconds", "metric_extraction_seconds"):
        value = result[key]
        if (
            type(value) not in (int, float)
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(f"Invalid timing metric: {key}")

    counts = result["source_gate_counts"]
    if not isinstance(counts, dict) or not counts or any(
        type(count) is not int or count < 0 for count in counts.values()
    ):
        raise ValueError("Invalid source gate counts.")

    if result["field_modulus"] != 17 or result["curve_order"] != 19:
        raise ValueError("Unexpected curve.")
    if result["base_point"] != [5, 1]:
        raise ValueError("Unexpected base point.")


def run_construction(profile, output_dir, limits, session_budget_seconds):
    """Run the original single-scalar construction benchmark."""

    return run_construction_plan(
        profile,
        output_dir,
        limits,
        session_budget_seconds,
        operation="ec_scalar_multiplication",
        jobs=make_plan(profile),
        worker_script=Path(__file__),
        worker_arguments=lambda job: [
            job["architecture"],
            str(job["scalar_bits"]),
        ],
        publish_progress=save_progress,
        validate_worker_result=validate_result,
    )


def run_construction_plan(
    profile,
    output_dir,
    limits,
    session_budget_seconds,
    *,
    operation,
    jobs,
    worker_script,
    worker_arguments,
    publish_progress,
    validate_worker_result,
    manifest_metadata=None,
):
    """Execute a benchmark using isolated guarded workers."""

    output_dir = Path(output_dir).resolve()
    # Do not silently overwrite an earlier experimental dataset.
    output_dir.mkdir(parents=True, exist_ok=False)

    manifest = {
        **(manifest_metadata or {}),
        "schema_version": 1,
        "operation": operation,
        "profile": profile,
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "guard_limits": asdict(limits),
        "session_budget_seconds": session_budget_seconds,
        "status": "in_progress",
        "jobs": [
            {
                **job,
                "status": "pending",
                "result_file": f"jobs/{job['job_id']}/result.json",
                "log_file": f"jobs/{job['job_id']}/worker.log",
            }
            for job in jobs
        ],
    }

    rows = []
    publish_progress(output_dir, manifest, rows)
    started = perf_counter()
    script = Path(worker_script).resolve()

    for job in manifest["jobs"]:
        remaining = session_budget_seconds - (perf_counter() - started)

        if remaining <= 0:
            job.update(
                status="skipped_policy",
                reason="Session time budget exhausted.",
            )
            publish_progress(output_dir, manifest, rows)
            continue

        job_limits = replace(
            limits,
            timeout_seconds=min(limits.timeout_seconds, remaining),
        )
        job["effective_timeout_seconds"] = job_limits.timeout_seconds

        result_file = output_dir / job["result_file"]
        result_file.parent.mkdir(parents=True, exist_ok=True)

        job["status"] = "running"
        publish_progress(output_dir, manifest, rows)
        print(f"Running {job['job_id']}...", flush=True)

        try:
            guard = run_guarded(
                command=[
                    sys.executable, "-u", str(script), "_worker",
                    *worker_arguments(job),
                    str(result_file),
                ],
                log_path=output_dir / job["log_file"],
                limits=job_limits,
                cwd=script.parent,
            )
        except KeyboardInterrupt:
            job.update(status="interrupted", reason="Controller interrupted.")
            manifest["status"] = "interrupted"
            publish_progress(output_dir, manifest, rows)
            return 130

        job.update(asdict(guard))
        job["guard_status"] = guard.status

        if guard.status == "completed":
            try:
                result = json.loads(result_file.read_text(encoding="utf-8"))
                validate_worker_result(result, job)
            except (OSError, ValueError, TypeError) as exc:
                job.update(status="failed_result", reason=str(exc))
            else:
                job["status"] = "measured"
                rows.append(result)

        publish_progress(output_dir, manifest, rows)

        print(
            f"{job['job_id']}: {job['status']}"
            + (f" | {job['reason']}" if job.get("reason") else ""),
            flush=True,
        )

    manifest["status"] = (
        "measurements_complete"
        if len(rows) == len(manifest["jobs"])
        else "finished_with_unmeasured_configurations"
    )
    manifest["finished_utc"] = datetime.now(timezone.utc).isoformat()
    publish_progress(output_dir, manifest, rows)

    print(f"Measured: {len(rows)}/{len(manifest['jobs'])}")
    print(f"Output directory: {output_dir}")

    return 0 if manifest["status"] == "measurements_complete" else 1


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)

    if argv and argv[0] == "_worker":
        parser = argparse.ArgumentParser()
        parser.add_argument("architecture", choices=ARCHITECTURES)
        parser.add_argument("scalar_bits", type=int, choices=range(1, 6))
        parser.add_argument("result_file", type=Path)
        args = parser.parse_args(argv[1:])
        construction_worker(
            args.architecture, args.scalar_bits, args.result_file,
        )
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILE_WIDTHS, default="smoke")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--memory-limit-gib", type=float, default=6)
    parser.add_argument("--reserve-gib", type=float, default=2)
    parser.add_argument("--job-timeout-seconds", type=float, default=1800)
    parser.add_argument("--session-budget-seconds", type=float, default=14400)
    args = parser.parse_args(argv)

    numeric = (
        args.memory_limit_gib, args.reserve_gib,
        args.job_timeout_seconds, args.session_budget_seconds,
    )
    if not all(math.isfinite(value) for value in numeric):
        parser.error("Guard limits must be finite.")
    if args.memory_limit_gib <= 0 or args.reserve_gib < 0:
        parser.error("Memory limit must be positive and reserve nonnegative.")
    if args.session_budget_seconds <= 0:
        parser.error("Session time budget must be positive.")

    try:
        limits = GuardLimits(
            memory_limit_bytes=int(args.memory_limit_gib * GIB),
            reserve_bytes=int(args.reserve_gib * GIB),
            timeout_seconds=args.job_timeout_seconds,
        )
    except (ValueError, OverflowError) as exc:
        parser.error(str(exc))

    if args.plan_only:
        print(json.dumps({
            "profile": args.profile,
            "guard_limits": asdict(limits),
            "session_budget_seconds": args.session_budget_seconds,
            "jobs": make_plan(args.profile),
        }, indent=2))
        return 0

    run_id = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-" + uuid4().hex[:8]
    )
    directory = args.output_dir or OUTPUT_ROOT / args.profile / run_id

    try:
        return run_construction(
            args.profile, directory, limits, args.session_budget_seconds,
        )
    except FileExistsError:
        parser.error(f"Output directory already exists: {directory}")


if __name__ == "__main__":
    raise SystemExit(main())
