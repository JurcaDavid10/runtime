"""Memory-guarded logical Clifford+T resource estimates for ECC scalar multiplication."""

import argparse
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
from benchmark_ecc_scalar_compiler import (
    DEFAULT_REFERENCE,
    OPERATION,
    load_construction_reference,
)
from benchmark_ecc_scalar_multiplication import (
    ARCHITECTURES,
    OUTPUT_ROOT,
    write_csv,
    write_json,
)


POLICIES = ("ccx_chain", "rccx_chain")
PROFILES = {"smoke": (1,), "scaling": (1, 2, 3, 4, 5)}
DECOMPOSITION_METHOD = "exact_recursive_gate_definitions"

RESOURCE_FIELDS = (
    "job_id", "operation", "architecture", "scalar_bits", "mcx_policy",
    "field_modulus", "curve_order", "base_point", "qiskit_version",
    "source_qubits", "source_depth", "source_operations", "source_gate_counts",
    "lowered_qubits", "lowered_depth", "lowered_operations",
    "added_clean_ancillas", "logical_qubits",
    "t_count", "t_depth", "clifford_count", "magic_states",
    "gate_counts", "decomposition_method",
    "construction_seconds", "source_metric_seconds", "lowering_seconds",
    "lowered_metric_seconds", "estimation_seconds",
)
STATUS_FIELDS = (
    "job_id", "architecture", "scalar_bits", "mcx_policy", "status",
    "guard_status", "return_code", "elapsed_seconds", "peak_rss_bytes",
    "minimum_available_bytes", "effective_timeout_seconds", "reason",
    "result_file", "log_file",
)


def make_job(architecture, bits, policy):
    return {
        "job_id": f"{architecture}_bits{bits}_{policy}",
        "architecture": architecture,
        "scalar_bits": bits,
        "mcx_policy": policy,
    }


def make_plan(profile, widths=None, policies=POLICIES,
              architectures=ARCHITECTURES):
    widths = PROFILES[profile] if widths is None else widths
    return [
        make_job(architecture, bits, policy)
        for bits in dict.fromkeys(widths)
        for architecture in dict.fromkeys(architectures)
        for policy in dict.fromkeys(policies)
    ]


def logical_worker(architecture, bits, policy, result_file):
    """Estimate logical resources for fixed-base scalar multiplication."""

    from ecc_reference import CURVE_ORDER, GENERATOR
    from ecc_scalar_multiplication import (
        build_ec_scalar_multiplier_17,
        build_optimized_ec_scalar_multiplier_17,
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

    metadata = {
        **make_job(architecture, bits, policy),
        "operation": OPERATION,
        "field_modulus": 17,
        "curve_order": CURVE_ORDER,
        "base_point": list(GENERATOR),
    }

    measure_logical_circuit(
        builder,
        policy,
        metadata,
        result_file,
    )


def measure_logical_circuit(
    builder,
    policy,
    metadata,
    result_file,
):
    """Measure logical resources for an untranspiled circuit."""

    import qiskit

    from benchmark_fault_tolerant import (
        POLICIES as EXISTING_POLICIES,
        lower_controlled_x,
        estimate_fault_tolerant_resources,
    )

    if tuple(EXISTING_POLICIES) != POLICIES:
        raise ValueError(
            f"Unexpected MCX lowering policies: {EXISTING_POLICIES}"
        )

    print(f"Building {metadata['job_id']}...", flush=True)

    start = perf_counter()

    source = builder()

    construction_seconds = perf_counter() - start

    start = perf_counter()

    source_metrics = {
        "source_qubits": source.num_qubits,
        "source_depth": source.depth(),
        "source_operations": source.size(),
        "source_gate_counts": dict(
            sorted(source.count_ops().items())
        ),
    }

    source_metric_seconds = perf_counter() - start

    print(
        f"Lowering controlled-X gates with {policy}...",
        flush=True,
    )

    start = perf_counter()

    lowered = lower_controlled_x(source, policy)

    lowering_seconds = perf_counter() - start

    del source

    start = perf_counter()

    lowered_metrics = {
        "lowered_qubits": lowered.num_qubits,
        "lowered_depth": lowered.depth(),
        "lowered_operations": lowered.size(),
        "added_clean_ancillas": (
            lowered.num_qubits - source_metrics["source_qubits"]
        ),
    }

    lowered_metric_seconds = perf_counter() - start

    print(
        "Estimating exact logical Clifford+T resources...",
        flush=True,
    )

    start = perf_counter()

    resources = estimate_fault_tolerant_resources(lowered)

    estimation_seconds = perf_counter() - start

    row = {
        **metadata,
        "qiskit_version": qiskit.__version__,
        **source_metrics,
        **lowered_metrics,
        **asdict(resources),
        "construction_seconds": construction_seconds,
        "source_metric_seconds": source_metric_seconds,
        "lowering_seconds": lowering_seconds,
        "lowered_metric_seconds": lowered_metric_seconds,
        "estimation_seconds": estimation_seconds,
    }

    write_json(result_file, row)

    print(
        f"Logical Q={row['logical_qubits']} | "
        f"T={row['t_count']} | "
        f"T-depth={row['t_depth']} | "
        f"Clifford={row['clifford_count']}",
        flush=True,
    )


def validate_logical_result(row, job, reference):
    if not isinstance(row, dict) or set(RESOURCE_FIELDS) - row.keys():
        raise ValueError("Worker result is invalid or missing fields.")

    for key in ("job_id", "architecture", "scalar_bits", "mcx_policy"):
        if row[key] != job[key]:
            raise ValueError(f"Worker result mismatch: {key}")

    if row["operation"] != OPERATION:
        raise ValueError("Unexpected benchmark operation.")
    if row["decomposition_method"] != DECOMPOSITION_METHOD:
        raise ValueError("Unexpected logical decomposition method.")

    for key in (
        "field_modulus", "curve_order", "base_point", "qiskit_version",
        "source_qubits", "source_depth", "source_operations", "source_gate_counts",
    ):
        if row[key] != reference[key]:
            raise ValueError(f"Construction reference mismatch: {key}")

    validate_logical_metrics(row)


def validate_logical_metrics(row):
    """Validate logical Clifford+T resource metrics."""

    for key in (
        "lowered_qubits", "lowered_depth", "lowered_operations",
        "logical_qubits",
    ):
        if type(row[key]) is not int or row[key] <= 0:
            raise ValueError(f"Invalid circuit metric: {key}")

    for key in (
        "added_clean_ancillas", "t_count", "t_depth",
        "clifford_count", "magic_states",
    ):
        if type(row[key]) is not int or row[key] < 0:
            raise ValueError(f"Invalid logical resource metric: {key}")

    if row["logical_qubits"] != row["lowered_qubits"]:
        raise ValueError("Logical and lowered qubit counts disagree.")
    if row["added_clean_ancillas"] != (
        row["lowered_qubits"] - row["source_qubits"]
    ):
        raise ValueError("Added clean ancilla count is inconsistent.")
    if row["t_depth"] > row["t_count"]:
        raise ValueError("T-depth exceeds total T-count.")
    if row["magic_states"] != row["t_count"]:
        raise ValueError("Magic-state demand must equal T-count.")

    counts = row["gate_counts"]
    if not isinstance(counts, dict) or not counts or any(
        type(count) is not int or count < 0 for count in counts.values()
    ):
        raise ValueError("Invalid logical gate counts.")
    if row["t_count"] != counts.get("t", 0) + counts.get("tdg", 0):
        raise ValueError("T-count disagrees with logical gate counts.")
    if row["t_count"] + row["clifford_count"] != sum(counts.values()):
        raise ValueError("Clifford+T gate counts are inconsistent.")

    for key in (
        "construction_seconds", "source_metric_seconds",
        "lowering_seconds", "lowered_metric_seconds", "estimation_seconds",
    ):
        value = row[key]
        if (
            type(value) not in (int, float)
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(f"Invalid timing metric: {key}")


def save_progress(directory, manifest, rows):
    write_json(directory / "logical_resources.json", rows)
    write_csv(directory / "logical_resources.csv", rows, RESOURCE_FIELDS)
    write_csv(
        directory / "configuration_status.csv", manifest["jobs"], STATUS_FIELDS,
    )
    write_json(directory / "experiment_manifest.json", manifest)


def run_logical(plan, profile, output_dir, reference_path, limits,
                session_budget_seconds):
    if not plan:
        raise ValueError("Logical plan must contain at least one job.")
    references, reference_hash = load_construction_reference(reference_path)

    for job in plan:
        key = (job["architecture"], job["scalar_bits"])
        if key not in references:
            raise ValueError(f"Missing measured construction reference: {key}")

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=False)

    manifest = {
        "schema_version": 1,
        "operation": OPERATION,
        "stage": "logical",
        "profile": profile,
        "decomposition_method": DECOMPOSITION_METHOD,
        "source_is_untranspiled": True,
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
                    job["mcx_policy"], str(result_file),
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
                validate_logical_result(result, job, reference)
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


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)

    if argv and argv[0] == "_worker":
        parser = argparse.ArgumentParser()
        parser.add_argument("architecture", choices=ARCHITECTURES)
        parser.add_argument("bits", type=int, choices=range(1, 6))
        parser.add_argument("policy", choices=POLICIES)
        parser.add_argument("result_file", type=Path)
        args = parser.parse_args(argv[1:])
        logical_worker(args.architecture, args.bits, args.policy, args.result_file)
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="smoke", choices=PROFILES)
    parser.add_argument("--widths", nargs="+", type=int, choices=range(1, 6))
    parser.add_argument(
        "--policies", nargs="+", choices=POLICIES, default=list(POLICIES),
    )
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

    plan = make_plan(args.profile, args.widths, args.policies, args.architectures)

    if args.plan_only:
        print(json.dumps({
            "profile": args.profile,
            "decomposition_method": DECOMPOSITION_METHOD,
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
        args.output_dir or OUTPUT_ROOT / f"logical_{args.profile}" / run_id
    )
    if directory.exists():
        parser.error(f"Output directory already exists: {directory}")

    try:
        return run_logical(
            plan, args.profile, directory, args.reference, limits,
            args.session_budget_seconds,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
