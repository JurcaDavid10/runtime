"""Memory-guarded ECC double-scalar multiplication benchmarks."""

import argparse
import json
import math
import sys

from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from benchmark_memory_guard import GIB, GuardLimits

from benchmark_ecc_scalar_multiplication import (
    run_construction_plan,
    write_json,
    write_csv,
)


ARCHITECTURES = ("baseline", "optimized_rccx")

PROFILE_WIDTHS = {
    "smoke": ((1, 1),),
    "full_width": ((5, 5),),
    "construction": (
        (1, 1),
        (2, 2),
        (3, 3),
        (4, 4),
        (5, 5),
    ),
}

OUTPUT_ROOT = Path(
    "benchmark_outputs/ecc_double_scalar_multiplication"
)

ARITHMETIC_WIDTHS = {
    "baseline": 74,
    "optimized_rccx": 77,
}

RESOURCE_FIELDS = (
    "job_id",
    "architecture",
    "k_bits",
    "ell_bits",
    "total_scalar_bits",
    "field_modulus",
    "curve_order",
    "base_g",
    "base_q",
    "point_bits",
    "qiskit_version",
    "source_qubits",
    "source_depth",
    "source_operations",
    "source_gate_counts",
    "construction_seconds",
    "metric_extraction_seconds",
)

STATUS_FIELDS = (
    "job_id",
    "architecture",
    "k_bits",
    "ell_bits",
    "total_scalar_bits",
    "status",
    "guard_status",
    "return_code",
    "elapsed_seconds",
    "peak_rss_bytes",
    "minimum_available_bytes",
    "effective_timeout_seconds",
    "reason",
    "result_file",
    "log_file",
)


def make_job(architecture, k_bits, ell_bits):

    return {
        "job_id": (
            f"{architecture}_k{k_bits}_ell{ell_bits}"
        ),
        "architecture": architecture,
        "k_bits": k_bits,
        "ell_bits": ell_bits,
        "total_scalar_bits": k_bits + ell_bits,
    }


def make_plan(profile, architectures=ARCHITECTURES):

    architectures = tuple(architectures)

    if (
        not architectures
        or len(set(architectures)) != len(architectures)
        or any(
            architecture not in ARCHITECTURES
            for architecture in architectures
        )
    ):

        raise ValueError("Invalid architecture selection.")

    return [
        make_job(architecture, k_bits, ell_bits)
        for k_bits, ell_bits in PROFILE_WIDTHS[profile]
        for architecture in architectures
    ]


def save_progress(directory, manifest, rows):

    write_json(
        directory / "construction_resources.json",
        rows,
    )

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

    write_json(
        directory / "experiment_manifest.json",
        manifest,
    )


def construction_worker(
    architecture,
    k_bits,
    ell_bits,
    result_file,
):
    """Construct and measure one circuit in an isolated process."""

    import qiskit

    from ecc_reference import (
        MODULUS,
        CURVE_ORDER,
        GENERATOR,
        PUBLIC_KEY,
    )

    from ecc_point_encoding import POINT_BITS

    from ecc_double_scalar_multiplication import (
        build_ec_double_scalar_multiplier_17,
        build_optimized_ec_double_scalar_multiplier_17,
    )

    builders = {
        "baseline": build_ec_double_scalar_multiplier_17,
        "optimized_rccx": (
            build_optimized_ec_double_scalar_multiplier_17
        ),
    }

    print(
        f"Building {architecture}, "
        f"k_bits={k_bits}, ell_bits={ell_bits}",
        flush=True,
    )

    start = perf_counter()

    circuit = builders[architecture](
        base_g=GENERATOR,
        base_q=PUBLIC_KEY,
        k_bits=k_bits,
        ell_bits=ell_bits,
    )

    construction_seconds = perf_counter() - start

    start = perf_counter()

    row = {
        **make_job(architecture, k_bits, ell_bits),
        "field_modulus": MODULUS,
        "curve_order": CURVE_ORDER,
        "base_g": list(GENERATOR),
        "base_q": list(PUBLIC_KEY),
        "point_bits": POINT_BITS,
        "qiskit_version": qiskit.__version__,
        "source_qubits": circuit.num_qubits,
        "source_depth": circuit.depth(),
        "source_operations": circuit.size(),
        "source_gate_counts": dict(
            sorted(circuit.count_ops().items())
        ),
        "construction_seconds": construction_seconds,
        "metric_extraction_seconds": 0.0,
    }

    row["metric_extraction_seconds"] = (
        perf_counter() - start
    )

    write_json(result_file, row)

    print(
        f"Q={row['source_qubits']} | "
        f"depth={row['source_depth']} | "
        f"operations={row['source_operations']}",
        flush=True,
    )


def validate_result(result, job):

    if not isinstance(result, dict):

        raise ValueError(
            "Worker result must be a JSON object."
        )

    if set(RESOURCE_FIELDS) - result.keys():

        raise ValueError(
            "Worker result has missing fields."
        )

    for key in (
        "job_id",
        "architecture",
        "k_bits",
        "ell_bits",
        "total_scalar_bits",
    ):

        if result[key] != job[key]:

            raise ValueError(
                f"Worker result mismatch: {key}"
            )

    if result["total_scalar_bits"] != (
        result["k_bits"] + result["ell_bits"]
    ):

        raise ValueError("Invalid total scalar width.")

    for key in (
        "source_qubits",
        "source_depth",
        "source_operations",
    ):

        if type(result[key]) is not int or result[key] <= 0:

            raise ValueError(
                f"Invalid circuit metric: {key}"
            )

    expected_qubits = (
        ARITHMETIC_WIDTHS[result["architecture"]]
        + result["total_scalar_bits"]
    )

    if result["source_qubits"] != expected_qubits:

        raise ValueError(
            "Unexpected circuit qubit count."
        )

    for key in (
        "construction_seconds",
        "metric_extraction_seconds",
    ):

        value = result[key]

        if (
            type(value) not in (int, float)
            or not math.isfinite(value)
            or value < 0
        ):

            raise ValueError(
                f"Invalid timing metric: {key}"
            )

    counts = result["source_gate_counts"]

    if not isinstance(counts, dict) or not counts or any(
        type(count) is not int or count < 0
        for count in counts.values()
    ):

        raise ValueError(
            "Invalid source gate counts."
        )

    if sum(counts.values()) != result["source_operations"]:

        raise ValueError(
            "Source gate counts do not match circuit size."
        )

    if result["source_depth"] > result["source_operations"]:

        raise ValueError(
            "Circuit depth exceeds circuit operation count."
        )

    if (
        result["field_modulus"] != 17
        or result["curve_order"] != 19
        or result["point_bits"] != 11
    ):

        raise ValueError("Unexpected curve or point encoding.")

    if (
        result["base_g"] != [5, 1]
        or result["base_q"] != [0, 6]
    ):

        raise ValueError("Unexpected base points.")

    expected_swaps = (
        result["total_scalar_bits"]
        * result["point_bits"]
    )

    if counts.get("cswap", 0) != expected_swaps:

        raise ValueError(
            "Unexpected controlled-SWAP count."
        )

    if (
        not isinstance(result["qiskit_version"], str)
        or not result["qiskit_version"]
    ):

        raise ValueError("Missing Qiskit version.")


def run_construction(
    profile,
    output_dir,
    limits,
    session_budget_seconds,
    *,
    architectures=ARCHITECTURES,
):

    return run_construction_plan(
        profile,
        output_dir,
        limits,
        session_budget_seconds,
        operation="ec_double_scalar_multiplication",
        jobs=make_plan(profile, architectures),
        worker_script=Path(__file__),
        worker_arguments=lambda job: [
            job["architecture"],
            str(job["k_bits"]),
            str(job["ell_bits"]),
        ],
        publish_progress=save_progress,
        validate_worker_result=validate_result,
    )


def main(argv=None):

    argv = list(sys.argv[1:] if argv is None else argv)

    if argv and argv[0] == "_worker":

        parser = argparse.ArgumentParser()

        parser.add_argument(
            "architecture",
            choices=ARCHITECTURES,
        )

        parser.add_argument(
            "k_bits",
            type=int,
            choices=range(1, 6),
        )

        parser.add_argument(
            "ell_bits",
            type=int,
            choices=range(1, 6),
        )

        parser.add_argument(
            "result_file",
            type=Path,
        )

        args = parser.parse_args(argv[1:])

        construction_worker(
            args.architecture,
            args.k_bits,
            args.ell_bits,
            args.result_file,
        )

        return 0

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--profile",
        choices=PROFILE_WIDTHS,
        default="smoke",
    )

    parser.add_argument("--output-dir", type=Path)

    parser.add_argument(
        "--architectures",
        nargs="+",
        choices=ARCHITECTURES,
        default=ARCHITECTURES,
    )

    parser.add_argument("--plan-only", action="store_true")

    parser.add_argument(
        "--memory-limit-gib",
        type=float,
        default=6,
    )

    parser.add_argument(
        "--reserve-gib",
        type=float,
        default=2,
    )

    parser.add_argument(
        "--job-timeout-seconds",
        type=float,
        default=1800,
    )

    parser.add_argument(
        "--session-budget-seconds",
        type=float,
        default=14400,
    )

    args = parser.parse_args(argv)

    numeric = (
        args.memory_limit_gib,
        args.reserve_gib,
        args.job_timeout_seconds,
        args.session_budget_seconds,
    )

    if not all(math.isfinite(value) for value in numeric):

        parser.error("Guard limits must be finite.")

    if args.memory_limit_gib <= 0 or args.reserve_gib < 0:

        parser.error(
            "Memory limit must be positive and reserve nonnegative."
        )

    if (
        args.job_timeout_seconds <= 0
        or args.session_budget_seconds <= 0
    ):

        parser.error("Time limits must be positive.")

    try:

        limits = GuardLimits(
            memory_limit_bytes=int(
                args.memory_limit_gib * GIB
            ),
            reserve_bytes=int(
                args.reserve_gib * GIB
            ),
            timeout_seconds=args.job_timeout_seconds,
        )

    except (ValueError, OverflowError) as exc:

        parser.error(str(exc))

    if len(args.architectures) != len(set(args.architectures)):

        parser.error("Architectures must be unique.")

    if args.plan_only:

        print(json.dumps({
            "profile": args.profile,
            "guard_limits": asdict(limits),
            "session_budget_seconds": (
                args.session_budget_seconds
            ),
            "jobs": make_plan(args.profile, args.architectures),
        }, indent=2))

        return 0

    run_id = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-"
        + uuid4().hex[:8]
    )

    directory = (
        args.output_dir
        or OUTPUT_ROOT / args.profile / run_id
    )

    try:

        return run_construction(
            args.profile,
            directory,
            limits,
            args.session_budget_seconds,
            architectures=args.architectures,
        )

    except FileExistsError:

        parser.error(
            f"Output directory already exists: {directory}"
        )


if __name__ == "__main__":

    raise SystemExit(main())
