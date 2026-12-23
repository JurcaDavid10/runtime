"""Memory-guarded compiler benchmarks for fixed-base ECC scalar multiplication."""

import argparse
import hashlib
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
from benchmark_ecc_scalar_multiplication import (
    ARCHITECTURES,
    validate_result as validate_construction_result,
    write_csv,
    write_json,
)


OPERATION = "ec_scalar_multiplication"
EXPECTED_BASIS = ("u", "cx")
OUTPUT_ROOT = Path("benchmark_outputs/ecc_scalar_multiplication")
DEFAULT_REFERENCE = (
    OUTPUT_ROOT / "construction_first" / "construction_resources.json"
)
PROFILES = {
    "smoke": {"widths": (1,), "levels": (0,)},
    "scaling": {"widths": (1, 2, 3, 4, 5), "levels": (0, 2)},
}

RESOURCE_FIELDS = (
    "job_id", "operation", "architecture", "scalar_bits",
    "field_modulus", "curve_order", "base_point", "basis_gates",
    "qiskit_version", "optimization_level", "seed",
    "source_qubits", "source_depth", "source_operations",
    "compiled_qubits", "compiled_depth", "compiled_operations",
    "cx_count", "u_count", "two_qubit_depth", "transpilation_seconds",
)

STATUS_FIELDS = (
    "job_id", "architecture", "scalar_bits", "optimization_level", "seed",
    "status", "guard_status", "return_code", "elapsed_seconds",
    "peak_rss_bytes", "minimum_available_bytes", "effective_timeout_seconds",
    "reason", "result_file", "log_file",
)


def make_job(architecture, bits, level, seed):
    return {
        "job_id": f"{architecture}_bits{bits}_L{level}_seed{seed}",
        "architecture": architecture,
        "scalar_bits": bits,
        "optimization_level": level,
        "seed": seed,
    }


def make_plan(profile, widths=None, levels=None, seeds=(42,),
              architectures=ARCHITECTURES):
    widths = PROFILES[profile]["widths"] if widths is None else widths
    levels = PROFILES[profile]["levels"] if levels is None else levels

    # Deduplicate explicit selections while retaining their order.
    return [
        make_job(architecture, bits, level, seed)
        for bits in dict.fromkeys(widths)
        for level in dict.fromkeys(levels)
        for seed in dict.fromkeys(seeds)
        for architecture in dict.fromkeys(architectures)
    ]


def load_construction_reference(path):
    raw = Path(path).read_bytes()
    rows = json.loads(raw.decode("utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty construction resource list.")

    indexed = {}

    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid construction reference row.")

        architecture = row.get("architecture")
        bits = row.get("scalar_bits")

        if architecture not in ARCHITECTURES or type(bits) is not int:
            raise ValueError("Invalid construction reference configuration.")

        validate_construction_result(
            row,
            {
                "job_id": f"{architecture}_bits{bits}",
                "architecture": architecture,
                "scalar_bits": bits,
            },
        )

        key = (architecture, bits)
        if key in indexed:
            raise ValueError(f"Duplicate construction reference: {key}")
        indexed[key] = row

    return indexed, hashlib.sha256(raw).hexdigest()


def compiler_worker(architecture, bits, level, seed, result_file):
    # Quantum libraries and the transpiler are confined to the worker.
    import qiskit

    from benchmark_cryptographic_arithmetic import (
        BASIS_GATES,
        benchmark_circuit,
    )
    from ecc_reference import CURVE_ORDER, GENERATOR
    from ecc_scalar_multiplication import (
        build_ec_scalar_multiplier_17,
        build_optimized_ec_scalar_multiplier_17,
    )

    if tuple(BASIS_GATES) != EXPECTED_BASIS:
        raise ValueError(
            f"Unexpected compiler basis: {BASIS_GATES!r}. "
            f"Expected {EXPECTED_BASIS!r}."
        )

    builders = {
        "baseline": build_ec_scalar_multiplier_17,
        "optimized_rccx": build_optimized_ec_scalar_multiplier_17,
    }

    def builder():
        return builders[architecture](
            base_point=GENERATOR,
            scalar_bits=bits,
        )

    job = make_job(architecture, bits, level, seed)
    print(f"Compiling {job['job_id']} in basis {BASIS_GATES}", flush=True)

    result = benchmark_circuit(
        OPERATION,
        architecture,
        builder,
        level,
        seed,
    )

    # Do not silently overwrite metadata returned by the existing helper.
    for field in ("architecture", "optimization_level", "seed"):
        if result.get(field) != job[field]:
            raise ValueError(f"Compiler helper metadata mismatch: {field}")

    row = {
        **result,
        "job_id": job["job_id"],
        "scalar_bits": bits,
        "field_modulus": 17,
        "curve_order": CURVE_ORDER,
        "base_point": list(GENERATOR),
        "basis_gates": list(BASIS_GATES),
        "qiskit_version": qiskit.__version__,
    }
    write_json(result_file, row)

    print(
        f"Q={row['compiled_qubits']} | "
        f"depth={row['compiled_depth']} | "
        f"ops={row['compiled_operations']} | "
        f"CX={row['cx_count']} | "
        f"time={row['transpilation_seconds']:.4f}s",
        flush=True,
    )


def validate_compiler_result(row, job, reference):
    if not isinstance(row, dict) or set(RESOURCE_FIELDS) - row.keys():
        raise ValueError("Worker result is invalid or missing fields.")

    for key in ("job_id", "architecture", "scalar_bits",
                "optimization_level", "seed"):
        if row[key] != job[key]:
            raise ValueError(f"Worker result mismatch: {key}")

    if row["operation"] != OPERATION:
        raise ValueError("Unexpected benchmark operation.")
    if row["basis_gates"] != list(EXPECTED_BASIS):
        raise ValueError("Unexpected compiler basis.")

    for key in ("field_modulus", "curve_order", "base_point", "qiskit_version",
                "source_qubits", "source_depth", "source_operations"):
        if row[key] != reference[key]:
            raise ValueError(f"Construction reference mismatch: {key}")

    validate_compiler_metrics(row)


def validate_compiler_metrics(row):
    """Validate compiler metrics in the u/CX basis."""

    for key in ("compiled_qubits", "compiled_depth", "compiled_operations"):
        if type(row[key]) is not int or row[key] <= 0:
            raise ValueError(f"Invalid compiler metric: {key}")

    for key in ("cx_count", "u_count", "two_qubit_depth"):
        if type(row[key]) is not int or row[key] < 0:
            raise ValueError(f"Invalid compiler metric: {key}")

    if row["compiled_operations"] != row["cx_count"] + row["u_count"]:
        raise ValueError("Compiled operations do not match the u/CX gate counts.")

    if row["two_qubit_depth"] > row["compiled_depth"]:
        raise ValueError("Two-qubit depth exceeds total circuit depth.")

    duration = row["transpilation_seconds"]
    if (
        type(duration) not in (int, float)
        or not math.isfinite(duration)
        or duration < 0
    ):
        raise ValueError("Invalid transpilation duration.")


def save_progress(directory, manifest, rows):
    write_json(directory / "compiler_resources.json", rows)
    write_csv(directory / "compiler_resources.csv", rows, RESOURCE_FIELDS)
    write_csv(
        directory / "configuration_status.csv", manifest["jobs"], STATUS_FIELDS,
    )
    write_json(directory / "experiment_manifest.json", manifest)


def run_compiler(plan, profile, output_dir, reference_path, limits,
                 session_budget_seconds):
    if not plan:
        raise ValueError("Compiler plan must contain at least one job.")
    references, reference_hash = load_construction_reference(reference_path)

    for job in plan:
        key = (job["architecture"], job["scalar_bits"])
        if key not in references:
            raise ValueError(f"Missing measured construction reference: {key}")

    output_dir = Path(output_dir).resolve()
    # Protect previous experiments.
    output_dir.mkdir(parents=True, exist_ok=False)

    manifest = {
        "schema_version": 1,
        "operation": OPERATION,
        "stage": "compiler",
        "profile": profile,
        "basis_gates": list(EXPECTED_BASIS),
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "construction_reference": str(reference_path),
        "construction_reference_sha256": reference_hash,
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
            for job in plan
        ],
    }

    rows = []
    save_progress(output_dir, manifest, rows)
    started = perf_counter()
    script = Path(__file__).resolve()

    for job in manifest["jobs"]:
        remaining = session_budget_seconds - (perf_counter() - started)
        if remaining <= 0:
            job.update(
                status="skipped_policy",
                reason="Session time budget exhausted.",
            )
            save_progress(output_dir, manifest, rows)
            continue

        job_limits = replace(
            limits, timeout_seconds=min(limits.timeout_seconds, remaining),
        )
        job["effective_timeout_seconds"] = job_limits.timeout_seconds

        result_file = output_dir / job["result_file"]
        result_file.parent.mkdir(parents=True, exist_ok=True)

        job["status"] = "running"
        save_progress(output_dir, manifest, rows)
        print(f"Running {job['job_id']}...", flush=True)

        try:
            guard = run_guarded(
                command=[
                    sys.executable, "-u", str(script), "_worker",
                    job["architecture"], str(job["scalar_bits"]),
                    str(job["optimization_level"]), str(job["seed"]),
                    str(result_file),
                ],
                log_path=output_dir / job["log_file"],
                limits=job_limits,
                cwd=script.parent,
            )
        except KeyboardInterrupt:
            job.update(status="interrupted", reason="Controller interrupted.")
            manifest["status"] = "interrupted"
            save_progress(output_dir, manifest, rows)
            return 130

        job.update(asdict(guard))
        job["guard_status"] = guard.status

        if guard.status == "completed":
            try:
                result = json.loads(result_file.read_text(encoding="utf-8"))
                reference = references[(job["architecture"], job["scalar_bits"])]
                validate_compiler_result(result, job, reference)
            except (OSError, ValueError, TypeError) as exc:
                job.update(status="failed_result", reason=str(exc))
            else:
                job["status"] = "measured"
                rows.append(result)

        save_progress(output_dir, manifest, rows)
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
    save_progress(output_dir, manifest, rows)

    print(f"Measured: {len(rows)}/{len(manifest['jobs'])}")
    print(f"Output directory: {output_dir}")

    return 0 if manifest["status"] == "measurements_complete" else 1


def nonnegative_seed(value):
    seed = int(value)
    if seed < 0:
        raise argparse.ArgumentTypeError("Seed must be nonnegative.")
    return seed


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)

    if argv and argv[0] == "_worker":
        parser = argparse.ArgumentParser()
        parser.add_argument("architecture", choices=ARCHITECTURES)
        parser.add_argument("bits", type=int, choices=range(1, 6))
        parser.add_argument("level", type=int, choices=range(4))
        parser.add_argument("seed", type=nonnegative_seed)
        parser.add_argument("result_file", type=Path)
        args = parser.parse_args(argv[1:])
        compiler_worker(
            args.architecture, args.bits, args.level, args.seed, args.result_file,
        )
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="smoke", choices=PROFILES)
    parser.add_argument("--widths", nargs="+", type=int, choices=range(1, 6))
    parser.add_argument("--levels", nargs="+", type=int, choices=range(4))
    parser.add_argument("--seeds", nargs="+", type=nonnegative_seed, default=[42])
    parser.add_argument(
        "--architectures", nargs="+", choices=ARCHITECTURES,
        default=list(ARCHITECTURES),
    )
    parser.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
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

    plan = make_plan(
        args.profile, args.widths, args.levels, args.seeds, args.architectures,
    )

    if args.plan_only:
        print(json.dumps({
            "profile": args.profile,
            "basis_gates": list(EXPECTED_BASIS),
            "construction_reference": str(args.reference),
            "guard_limits": asdict(limits),
            "session_budget_seconds": args.session_budget_seconds,
            "jobs": plan,
        }, indent=2))
        return 0

    run_id = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-" + uuid4().hex[:8]
    )
    directory = (
        args.output_dir or OUTPUT_ROOT / f"compiler_{args.profile}" / run_id
    )

    if directory.exists():
        parser.error(f"Output directory already exists: {directory}")

    try:
        return run_compiler(
            plan, args.profile, directory, args.reference, limits,
            args.session_budget_seconds,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
