"""Memory-guarded logical Clifford+T estimates for ECC double-scalar multiplication."""

import argparse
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

from benchmark_ecc_scalar_logical import (
    POLICIES,
    PROFILES,
    DECOMPOSITION_METHOD,
    measure_logical_circuit,
    validate_logical_metrics,
)

from benchmark_ecc_double_scalar_multiplication import (
    ARCHITECTURES,
    OUTPUT_ROOT,
    make_job as make_construction_job,
)

from benchmark_ecc_double_scalar_compiler import (
    OPERATION,
    DEFAULT_REFERENCE,
    reference_key,
    load_construction_reference,
)


RESOURCE_FIELDS = (
    "job_id",
    "operation",
    "architecture",
    "k_bits",
    "ell_bits",
    "total_scalar_bits",
    "mcx_policy",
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
    "lowered_qubits",
    "lowered_depth",
    "lowered_operations",
    "added_clean_ancillas",
    "logical_qubits",
    "t_count",
    "t_depth",
    "clifford_count",
    "magic_states",
    "gate_counts",
    "decomposition_method",
    "construction_seconds",
    "source_metric_seconds",
    "lowering_seconds",
    "lowered_metric_seconds",
    "estimation_seconds",
)

STATUS_FIELDS = (
    "job_id",
    "architecture",
    "k_bits",
    "ell_bits",
    "total_scalar_bits",
    "mcx_policy",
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
    policy,
):

    return {
        **make_construction_job(
            architecture,
            k_bits,
            ell_bits,
        ),
        "job_id": (
            f"{architecture}_k{k_bits}_ell{ell_bits}_{policy}"
        ),
        "mcx_policy": policy,
    }


def make_plan(
    profile,
    widths=None,
    policies=POLICIES,
    architectures=ARCHITECTURES,
):

    widths = (
        PROFILES[profile]
        if widths is None
        else widths
    )

    return [
        make_job(
            architecture,
            bits,
            bits,
            policy,
        )
        for bits in dict.fromkeys(widths)
        for architecture in dict.fromkeys(architectures)
        for policy in dict.fromkeys(policies)
    ]


def logical_worker(
    architecture,
    k_bits,
    ell_bits,
    policy,
    result_file,
):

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

    def builder():

        return builders[architecture](
            base_g=GENERATOR,
            base_q=PUBLIC_KEY,
            k_bits=k_bits,
            ell_bits=ell_bits,
        )

    metadata = {
        **make_job(
            architecture,
            k_bits,
            ell_bits,
            policy,
        ),
        "operation": OPERATION,
        "field_modulus": MODULUS,
        "curve_order": CURVE_ORDER,
        "base_g": list(GENERATOR),
        "base_q": list(PUBLIC_KEY),
        "point_bits": POINT_BITS,
    }

    measure_logical_circuit(
        builder,
        policy,
        metadata,
        result_file,
    )


def validate_logical_result(row, job, reference):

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
        "mcx_policy",
    ):

        if row[key] != job[key]:

            raise ValueError(
                f"Worker result mismatch: {key}"
            )

    if row["operation"] != OPERATION:

        raise ValueError(
            "Unexpected benchmark operation."
        )

    if row["decomposition_method"] != DECOMPOSITION_METHOD:

        raise ValueError(
            "Unexpected logical decomposition method."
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
        "source_gate_counts",
    ):

        if row[key] != reference[key]:

            raise ValueError(
                f"Construction reference mismatch: {key}"
            )

    validate_logical_metrics(row)


def save_progress(directory, manifest, rows):

    write_json(
        directory / "logical_resources.json",
        rows,
    )

    write_csv(
        directory / "logical_resources.csv",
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


def run_logical(
    plan,
    profile,
    output_dir,
    reference_path,
    limits,
    session_budget_seconds,
):

    if not plan:

        raise ValueError(
            "Logical plan must contain at least one job."
        )

    references, reference_hash = (
        load_construction_reference(reference_path)
    )

    for job in plan:

        key = reference_key(job)

        if key not in references:

            raise ValueError(
                f"Missing measured construction reference: {key}"
            )

    def validate_worker(row, job):

        validate_logical_result(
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
            job["mcx_policy"],
        ],
        publish_progress=save_progress,
        validate_worker_result=validate_worker,
        manifest_metadata={
            "stage": "logical",
            "decomposition_method": DECOMPOSITION_METHOD,
            "source_is_untranspiled": True,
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
            "policy",
            choices=POLICIES,
        )

        parser.add_argument(
            "result_file",
            type=Path,
        )

        args = parser.parse_args(argv[1:])

        logical_worker(
            args.architecture,
            args.k_bits,
            args.ell_bits,
            args.policy,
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
        "--policies",
        nargs="+",
        choices=POLICIES,
        default=list(POLICIES),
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
        args.policies,
        args.architectures,
    )

    if args.plan_only:

        print(json.dumps({
            "profile": args.profile,
            "decomposition_method": DECOMPOSITION_METHOD,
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
        or OUTPUT_ROOT / f"logical_{args.profile}" / run_id
    )

    try:

        return run_logical(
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
