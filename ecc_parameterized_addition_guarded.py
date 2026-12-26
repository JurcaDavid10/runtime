"""Guarded and resumable source measurement for ECC addition."""

import argparse
import hashlib
import json
import math
import platform
import sys
import time

from dataclasses import asdict
from pathlib import Path

import qiskit

from benchmark_memory_guard import (
    GIB,
    GuardLimits,
    run_guarded,
)

import benchmark_ecc_parameterized_complete_addition as benchmark


ROOT = Path(__file__).resolve().parent


class IncompleteStudy(RuntimeError):
    """The benchmark stopped before all measurements completed."""


def write_atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            value,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )

    temporary.replace(path)


def read_json(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8")
    )


def row_digest(row):
    encoded = json.dumps(
        row,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


def job_id(curve, architecture, schedule):
    return (
        f"p{curve.p}_a{curve.a}_b{curve.b}_"
        f"{architecture}_{schedule}"
    )


def study_provenance(curves, schedules):
    prior = benchmark.load_verified_prior_resources()

    return {
        "schema_version": 1,
        "python_version": platform.python_version(),
        "qiskit_version": qiskit.__version__,
        "source_sha256": {
            name: benchmark.sha256_file(ROOT / name)
            for name in benchmark.SOURCE_FILES
        },
        "input_sha256": prior["input_sha256"],
        "jobs": [
            job_id(curve, architecture, schedule)
            for curve in curves
            for architecture in benchmark.ARCHITECTURES
            for schedule in schedules
        ],
    }


def validate_general_row(
    row,
    curve,
    architecture,
    schedule,
):
    layout = benchmark.PointAdditionLayout(
        benchmark.PointEncoding(curve),
        architecture,
        schedule,
    )

    expected = {
        "modulus": curve.p,
        "curve_a": curve.a,
        "curve_b": curve.b,
        "field_bits": curve.field_bits,
        "group_order": curve.group_order,
        "architecture": architecture,
        "inversion_schedule": schedule,
        "operation": "general_addition",
        "composition": "coordinate_kernel",
        "resource_scope": "direct_hierarchical_measurement",
        "num_qubits": layout.num_qubits,
        "data_qubits": layout.workspace_offset,
        "workspace_qubits": (
            layout.num_qubits - layout.workspace_offset
        ),
        "candidate_qubits": 0,
        "depth_bound_method": "weighted_hierarchical_schedule",
    }

    for name, value in expected.items():
        if row.get(name) != value:
            raise ValueError(
                f"Invalid worker resource field: {name}"
            )

    for name in (
        "hierarchical_size",
        "hierarchical_depth",
        "hierarchical_depth_upper_bound",
        "expanded_source_operations",
        "expanded_source_depth_upper_bound",
    ):
        value = row.get(name)

        if type(value) is not int or value <= 0:
            raise ValueError(
                f"Invalid resource metric: {name}"
            )

    if (
        row["hierarchical_depth"]
        != row["hierarchical_depth_upper_bound"]
    ):
        raise ValueError(
            "General addition hierarchy depth mismatch"
        )

    counts = row["operation_counts"]

    if not isinstance(counts, dict) or not counts:
        raise ValueError("Invalid source operation histogram")

    if set(counts) - set(benchmark.SOURCE_LEAF_GATES):
        raise ValueError("Unexpected source operation")

    if any(
        type(count) is not int or count <= 0
        for count in counts.values()
    ):
        raise ValueError("Invalid operation count")

    if sum(counts.values()) != row["expanded_source_operations"]:
        raise ValueError(
            "Expanded operation count does not match histogram"
        )


def run_guarded_source_resources(
    curves,
    schedules,
    output_dir,
    *,
    memory_limit_gib=6.0,
    reserve_gib=2.0,
    job_timeout_seconds=1800.0,
    session_budget_seconds=14400.0,
):
    curves = tuple(curves)
    schedules = tuple(schedules)

    settings = (
        memory_limit_gib,
        reserve_gib,
        job_timeout_seconds,
        session_budget_seconds,
    )

    if not all(math.isfinite(value) for value in settings):
        raise ValueError("Guard settings must be finite")

    if session_budget_seconds <= 0:
        raise ValueError("Session budget must be positive")

    base_limits = GuardLimits(
        memory_limit_bytes=int(memory_limit_gib * GIB),
        reserve_bytes=int(reserve_gib * GIB),
        timeout_seconds=job_timeout_seconds,
    )

    output_dir = Path(output_dir).resolve()
    checkpoint_dir = output_dir / "guarded_run"
    provenance_path = checkpoint_dir / "study.json"

    provenance = study_provenance(curves, schedules)

    if provenance_path.exists():
        if read_json(provenance_path) != provenance:
            raise ValueError(
                "Checkpoint provenance mismatch. "
                "Use a new output directory."
            )

    else:
        if output_dir.exists() and any(
            output_dir.iterdir()
        ):
            raise ValueError(
                "Nonempty output directory without a valid "
                "guarded study checkpoint. "
                "Use a new output directory."
            )

        write_atomic(provenance_path, provenance)

    started = time.monotonic()
    total_jobs = len(provenance["jobs"])
    completed_jobs = 0

    def guarded_measure(curve, architecture, schedule):
        nonlocal completed_jobs

        identifier = job_id(
            curve, architecture, schedule
        )

        directory = checkpoint_dir / "jobs" / identifier
        directory.mkdir(parents=True, exist_ok=True)

        checkpoint = directory / "checkpoint.json"
        worker_output = directory / "worker_result.json"
        log_path = directory / "worker.log"

        if checkpoint.exists():
            previous = read_json(checkpoint)

            if previous.get("status") == "completed":
                row = previous["row"]

                if (
                    previous.get("row_sha256")
                    != row_digest(row)
                ):
                    raise ValueError(
                        f"Checkpoint integrity failure: "
                        f"{identifier}"
                    )

                validate_general_row(
                    row, curve, architecture, schedule
                )

                completed_jobs += 1

                print(
                    f"[{completed_jobs}/{total_jobs}] "
                    f"REUSE: {identifier}",
                    flush=True,
                )

                return row

        remaining = (
            session_budget_seconds
            - (time.monotonic() - started)
        )

        if remaining <= 0:
            write_atomic(
                checkpoint,
                {
                    "status": "skipped_session_budget",
                    "reason": "Session budget exhausted",
                },
            )

            raise IncompleteStudy(
                "Session budget exhausted. "
                "Rerun the same command to resume."
            )

        limits = GuardLimits(
            memory_limit_bytes=base_limits.memory_limit_bytes,
            reserve_bytes=base_limits.reserve_bytes,
            timeout_seconds=min(
                base_limits.timeout_seconds,
                remaining,
            ),
        )

        worker_output.unlink(missing_ok=True)

        command = [
            sys.executable,
            "-u",
            str(Path(__file__).resolve()),
            "--modulus", str(curve.p),
            "--curve-a", str(curve.a),
            "--curve-b", str(curve.b),
            "--architecture", architecture,
            "--schedule", schedule,
            "--worker-output", str(worker_output),
        ]

        print(
            f"[{completed_jobs + 1}/{total_jobs}] "
            f"RUNNING: {identifier}",
            flush=True,
        )

        receipt = asdict(
            run_guarded(
                command,
                log_path,
                limits=limits,
                cwd=ROOT,
            )
        )

        record = {
            "status": receipt["status"],
            "guard": receipt,
            "reason": receipt["reason"],
        }

        if receipt["status"] == "completed":
            try:
                row = read_json(worker_output)

                validate_general_row(
                    row,
                    curve,
                    architecture,
                    schedule,
                )

                record["row"] = row
                record["row_sha256"] = row_digest(row)

            except (
                OSError,
                ValueError,
                TypeError,
                KeyError,
            ) as exc:
                record["status"] = "invalid_worker_output"
                record["reason"] = str(exc)

        write_atomic(checkpoint, record)

        if record["status"] != "completed":
            raise IncompleteStudy(
                f"{identifier}: {record['status']}. "
                f"{record['reason']}\n"
                f"Worker log: {log_path}\n"
                "Completed jobs are preserved. "
                "Rerun the same command to resume."
            )

        completed_jobs += 1

        peak = receipt["peak_rss_bytes"]

        peak_text = (
            f"{peak / GIB:.3f} GiB"
            if peak is not None
            else "not sampled"
        )

        print(
            f"[{completed_jobs}/{total_jobs}] "
            f"COMPLETED: {identifier} | "
            f"{receipt['elapsed_seconds']:.2f}s | "
            f"peak RSS: {peak_text}",
            flush=True,
        )

        return record["row"]

    rows = benchmark.collect_source_resources(
        curves,
        schedules,
        measure=guarded_measure,
    )

    expected_rows = total_jobs * (
        1 + len(benchmark.COMPOSITIONS)
    )

    if len(rows) != expected_rows:
        raise RuntimeError(
            "Incomplete final resource configuration grid"
        )

    if completed_jobs != total_jobs:
        raise RuntimeError(
            "Incomplete general addition measurements"
        )

    if study_provenance(curves, schedules) != provenance:
        raise ValueError(
            "Source or input artifacts changed during execution"
        )

    return rows


def main():
    parser = argparse.ArgumentParser(
        description="Isolated general ECC addition worker",
    )

    parser.add_argument(
        "--modulus", type=int, required=True
    )

    parser.add_argument(
        "--curve-a", type=int, required=True
    )

    parser.add_argument(
        "--curve-b", type=int, required=True
    )

    parser.add_argument(
        "--architecture",
        choices=benchmark.ARCHITECTURES,
        required=True,
    )

    parser.add_argument(
        "--schedule",
        choices=benchmark.SCHEDULES,
        required=True,
    )

    parser.add_argument(
        "--worker-output",
        type=Path,
        required=True,
    )

    args = parser.parse_args()

    matches = [
        curve
        for curve in benchmark.benchmark_curves()
        if (
            curve.p,
            curve.a,
            curve.b,
        ) == (
            args.modulus,
            args.curve_a,
            args.curve_b,
        )
    ]

    if len(matches) != 1:
        parser.error("Unsupported or ambiguous curve")

    curve = matches[0]

    row = benchmark.measure_general_source(
        curve,
        args.architecture,
        args.schedule,
    )

    validate_general_row(
        row,
        curve,
        args.architecture,
        args.schedule,
    )

    write_atomic(args.worker_output, row)


if __name__ == "__main__":
    main()