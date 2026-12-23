"""Memory-guarded compiler benchmarks for ECC double-scalar multiplication."""

import argparse
import hashlib
import json
import math
import sys

from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from benchmark_memory_guard import GIB, GuardLimits

from benchmark_ecc_scalar_multiplication import (
    run_construction_plan,
    write_json,
    write_csv,
)

from benchmark_ecc_scalar_compiler import (
    EXPECTED_BASIS,
    nonnegative_seed,
    validate_compiler_metrics,
)

from benchmark_ecc_double_scalar_multiplication import (
    ARCHITECTURES,
    OUTPUT_ROOT,
    make_job as make_construction_job,
    validate_result as validate_construction_result,
)


OPERATION = "ec_double_scalar_multiplication"

DEFAULT_REFERENCE = (
    OUTPUT_ROOT
    / "consolidated_construction"
    / "construction_resources.json"
)

PROFILES = {
    "smoke": {
        "widths": (1,),
        "levels": (0,),
    },
    "scaling": {
        "widths": (1, 2, 3, 4, 5),
        "levels": (0, 2),
    },
}

RESOURCE_FIELDS = (
    "job_id",
    "operation",
    "architecture",
    "k_bits",
    "ell_bits",
    "total_scalar_bits",
    "field_modulus",
    "curve_order",
    "base_g",
    "base_q",
    "point_bits",
    "basis_gates",
    "qiskit_version",
    "optimization_level",
    "seed",
    "source_qubits",
    "source_depth",
    "source_operations",
    "compiled_qubits",
    "compiled_depth",
    "compiled_operations",
    "cx_count",
    "u_count",
    "two_qubit_depth",
    "transpilation_seconds",
)

STATUS_FIELDS = (
    "job_id",
    "architecture",
    "k_bits",
    "ell_bits",
    "total_scalar_bits",
    "optimization_level",
    "seed",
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


def make_job(
    architecture,
    k_bits,
    ell_bits,
    level,
    seed,
):

    return {
        **make_construction_job(
            architecture,
            k_bits,
            ell_bits,
        ),
        "job_id": (
            f"{architecture}_k{k_bits}_ell{ell_bits}"
            f"_L{level}_seed{seed}"
        ),
        "optimization_level": level,
        "seed": seed,
    }


def make_plan(
    profile,
    widths=None,
    levels=None,
    seeds=(42,),
    architectures=ARCHITECTURES,
):

    widths = (
        PROFILES[profile]["widths"]
        if widths is None
        else widths
    )

    levels = (
        PROFILES[profile]["levels"]
        if levels is None
        else levels
    )

    # Symmetric scalar-width comparisons.
    return [
        make_job(
            architecture,
            bits,
            bits,
            level,
            seed,
        )
        for bits in dict.fromkeys(widths)
        for level in dict.fromkeys(levels)
        for seed in dict.fromkeys(seeds)
        for architecture in dict.fromkeys(architectures)
    ]


def reference_key(job):

    return (
        job["architecture"],
        job["k_bits"],
        job["ell_bits"],
    )


def load_construction_reference(path):

    raw = Path(path).read_bytes()

    rows = json.loads(raw.decode("utf-8"))

    if not isinstance(rows, list) or not rows:

        raise ValueError(
            "Expected a nonempty construction resource list."
        )

    indexed = {}

    for row in rows:

        if not isinstance(row, dict):

            raise ValueError(
                "Invalid construction reference row."
            )

        architecture = row.get("architecture")
        k_bits = row.get("k_bits")
        ell_bits = row.get("ell_bits")

        if (
            architecture not in ARCHITECTURES
            or type(k_bits) is not int
            or type(ell_bits) is not int
            or not 1 <= k_bits <= 5
            or not 1 <= ell_bits <= 5
        ):

            raise ValueError(
                "Invalid construction reference configuration."
            )

        validate_construction_result(
            row,
            make_construction_job(
                architecture,
                k_bits,
                ell_bits,
            ),
        )

        key = reference_key(row)

        if key in indexed:

            raise ValueError(
                f"Duplicate construction reference: {key}"
            )

        indexed[key] = row

    return indexed, hashlib.sha256(raw).hexdigest()


def compiler_worker(
    architecture,
    k_bits,
    ell_bits,
    level,
    seed,
    result_file,
):
    """Compile one circuit inside an isolated worker process."""

    import qiskit

    from benchmark_cryptographic_arithmetic import (
        BASIS_GATES,
        benchmark_circuit,
    )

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

    if tuple(BASIS_GATES) != EXPECTED_BASIS:

        raise ValueError(
            f"Unexpected compiler basis: {BASIS_GATES!r}"
        )

    builders = {
        "baseline": build_ec_double_scalar_multiplier_17,
        "optimized_rccx": (
            build_optimized_ec_double_scalar_multiplier_17
        ),
    }

    def builder():

        return builders[architecture](
            base_g=GENERATOR,
            base_q=PUBLIC_KEY,
            k_bits=k_bits,
            ell_bits=ell_bits,
        )

    job = make_job(
        architecture,
        k_bits,
        ell_bits,
        level,
        seed,
    )

    print(
        f"Compiling {job['job_id']} in basis {BASIS_GATES}",
        flush=True,
    )

    result = benchmark_circuit(
        OPERATION,
        architecture,
        builder,
        level,
        seed,
    )

    for field in (
        "architecture",
        "optimization_level",
        "seed",
    ):

        if result.get(field) != job[field]:

            raise ValueError(
                f"Compiler helper metadata mismatch: {field}"
            )

    if result.get("operation") != OPERATION:

        raise ValueError(
            "Compiler helper operation mismatch."
        )

    row = {
        **result,
        **job,
        "field_modulus": MODULUS,
        "curve_order": CURVE_ORDER,
        "base_g": list(GENERATOR),
        "base_q": list(PUBLIC_KEY),
        "point_bits": POINT_BITS,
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

    if (
        not isinstance(row, dict)
        or set(RESOURCE_FIELDS) - row.keys()
    ):

        raise ValueError(
            "Worker result is invalid or missing fields."
        )

    for key in (
        "job_id",
        "architecture",
        "k_bits",
        "ell_bits",
        "total_scalar_bits",
        "optimization_level",
        "seed",
    ):

        if row[key] != job[key]:

            raise ValueError(
                f"Worker result mismatch: {key}"
            )

    if row["operation"] != OPERATION:

        raise ValueError(
            "Unexpected benchmark operation."
        )

    if row["basis_gates"] != list(EXPECTED_BASIS):

        raise ValueError(
            "Unexpected compiler basis."
        )

    for key in (
        "field_modulus",
        "curve_order",
        "base_g",
        "base_q",
        "point_bits",
        "qiskit_version",
        "source_qubits",
        "source_depth",
        "source_operations",
    ):

        if row[key] != reference[key]:

            raise ValueError(
                f"Construction reference mismatch: {key}"
            )

    validate_compiler_metrics(row)


def save_progress(directory, manifest, rows):

    write_json(
        directory / "compiler_resources.json",
        rows,
    )

    write_csv(
        directory / "compiler_resources.csv",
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


def run_compiler(
    plan,
    profile,
    output_dir,
    reference_path,
    limits,
    session_budget_seconds,
):

    if not plan:

        raise ValueError(
            "Compiler plan must contain at least one job."
        )

    references, reference_hash = load_construction_reference(
        reference_path
    )

    for job in plan:

        key = reference_key(job)

        if key not in references:

            raise ValueError(
                f"Missing measured construction reference: {key}"
            )

    def validate_worker(row, job):

        validate_compiler_result(
            row,
            job,
            references[reference_key(job)],
        )

    return run_construction_plan(
        profile,
        output_dir,
        limits,
        session_budget_seconds,
        operation=OPERATION,
        jobs=plan,
        worker_script=Path(__file__),
        worker_arguments=lambda job: [
            job["architecture"],
            str(job["k_bits"]),
            str(job["ell_bits"]),
            str(job["optimization_level"]),
            str(job["seed"]),
        ],
        publish_progress=save_progress,
        validate_worker_result=validate_worker,
        manifest_metadata={
            "stage": "compiler",
            "basis_gates": list(EXPECTED_BASIS),
            "construction_reference": str(reference_path),
            "construction_reference_sha256": reference_hash,
        },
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
            "level",
            type=int,
            choices=range(4),
        )

        parser.add_argument(
            "seed",
            type=nonnegative_seed,
        )

        parser.add_argument(
            "result_file",
            type=Path,
        )

        args = parser.parse_args(argv[1:])

        compiler_worker(
            args.architecture,
            args.k_bits,
            args.ell_bits,
            args.level,
            args.seed,
            args.result_file,
        )

        return 0

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--profile",
        default="smoke",
        choices=PROFILES,
    )

    parser.add_argument(
        "--widths",
        nargs="+",
        type=int,
        choices=range(1, 6),
    )

    parser.add_argument(
        "--levels",
        nargs="+",
        type=int,
        choices=range(4),
    )

    parser.add_argument(
        "--seeds",
        nargs="+",
        type=nonnegative_seed,
        default=[42],
    )

    parser.add_argument(
        "--architectures",
        nargs="+",
        choices=ARCHITECTURES,
        default=list(ARCHITECTURES),
    )

    parser.add_argument(
        "--reference",
        type=Path,
        default=DEFAULT_REFERENCE,
    )

    parser.add_argument("--output-dir", type=Path)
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

    plan = make_plan(
        args.profile,
        args.widths,
        args.levels,
        args.seeds,
        args.architectures,
    )

    if args.plan_only:

        print(json.dumps({
            "profile": args.profile,
            "basis_gates": list(EXPECTED_BASIS),
            "construction_reference": str(args.reference),
            "guard_limits": asdict(limits),
            "session_budget_seconds": (
                args.session_budget_seconds
            ),
            "jobs": plan,
        }, indent=2))

        return 0

    run_id = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-"
        + uuid4().hex[:8]
    )

    directory = (
        args.output_dir
        or OUTPUT_ROOT / f"compiler_{args.profile}" / run_id
    )

    try:

        return run_compiler(
            plan,
            args.profile,
            directory,
            args.reference,
            limits,
            args.session_budget_seconds,
        )

    except (OSError, ValueError) as exc:

        parser.error(str(exc))


if __name__ == "__main__":

    raise SystemExit(main())
