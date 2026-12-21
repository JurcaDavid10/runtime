"""Compiler and logical resource benchmarks for complete ECC addition."""

import argparse
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

import qiskit

from benchmark_cryptographic_arithmetic import (
    BASIS_GATES,
    benchmark_circuit,
    summarize,
    save_csv,
)

from benchmark_modular_multiplication import save_logical_csv
from benchmark_modular_inversion import write_json

from benchmark_fault_tolerant import (
    POLICIES,
    lower_controlled_x,
    estimate_fault_tolerant_resources,
)

from ecc_point_encoding import FIELD_BITS, POINT_BITS

from ecc_complete_addition import (
    build_complete_ec_point_adder_17,
    build_optimized_complete_ec_point_adder_17,
)


OPERATION = "ec_complete_addition"

OUTPUT_DIR = Path(
    "benchmark_outputs/ecc_complete_addition/full"
)

BUILDERS = {
    "baseline":
        build_complete_ec_point_adder_17,

    "optimized_rccx":
        build_optimized_complete_ec_point_adder_17,
}


def save_progress(
    path,
    configuration,
    rows,
    expected_count,
):
    """Checkpoint completed configurations."""
    write_json(
        path,
        {
            "configuration": configuration,
            "completed_count": len(rows),
            "expected_count": expected_count,
            "status": (
                "measurements_complete"
                if len(rows) == expected_count
                else "partial"
            ),
            "results": rows,
        },
    )


def benchmark_compiler(
    seeds,
    levels,
    architectures,
    output_dir,
    configuration,
):
    """Measure compiler resources with the existing benchmark helper."""
    rows = []

    expected_count = (
        len(architectures)
        * len(levels)
        * len(seeds)
    )

    print("\n" + "=" * 80)
    print("COMPLETE ECC ADDITION - COMPILER RESOURCES")
    print("=" * 80)

    for architecture in architectures:
        builder = BUILDERS[architecture]

        for level in levels:
            for seed in seeds:

                print(
                    f"Compiling {architecture}, "
                    f"L{level}, seed={seed}...",
                    flush=True,
                )

                result = benchmark_circuit(
                    OPERATION,
                    architecture,
                    builder,
                    level,
                    seed,
                )

                rows.append(result)

                print(
                    f"{architecture:<18} | "
                    f"L{level} | "
                    f"seed={seed:<3} | "
                    f"Q={result['compiled_qubits']:<3} | "
                    f"depth={result['compiled_depth']:<8} | "
                    f"CX={result['cx_count']:<8} | "
                    f"time={result['transpilation_seconds']:.4f}s",
                    flush=True,
                )

                save_progress(
                    output_dir / "compiler_progress.json",
                    configuration,
                    rows,
                    expected_count,
                )

    return rows


def benchmark_logical_resources(
    architectures,
    policies,
    output_dir,
    configuration,
):
    """Measure logical resources under each MCX lowering policy."""
    rows = []

    expected_count = (
        len(architectures) * len(policies)
    )

    print("\n" + "=" * 80)
    print("COMPLETE ECC ADDITION - LOGICAL RESOURCES")
    print("=" * 80)

    for architecture in architectures:
        source = BUILDERS[architecture]()

        for policy in policies:

            print(
                f"Lowering {architecture} with {policy}...",
                flush=True,
            )

            start = perf_counter()

            lowered = lower_controlled_x(
                source,
                policy,
            )

            lowering_seconds = perf_counter() - start

            start = perf_counter()

            resources = estimate_fault_tolerant_resources(
                lowered
            )

            estimation_seconds = perf_counter() - start

            row = {
                "operation": OPERATION,
                "architecture": architecture,
                "mcx_policy": policy,
                "qiskit_version": qiskit.__version__,

                "source_qubits": source.num_qubits,
                "source_depth": source.depth(),
                "source_operations": source.size(),

                "lowered_qubits": lowered.num_qubits,
                "lowered_depth": lowered.depth(),
                "lowered_operations": lowered.size(),

                "added_clean_ancillas": (
                    lowered.num_qubits
                    - source.num_qubits
                ),

                "source_gate_counts": dict(
                    source.count_ops()
                ),

                "lowering_seconds": lowering_seconds,
                "estimation_seconds": estimation_seconds,

                **asdict(resources),
            }

            rows.append(row)

            print(
                f"{architecture:<18} | "
                f"{policy:<14} | "
                f"Q={resources.logical_qubits:<3} | "
                f"T={resources.t_count:<10} | "
                f"T-depth={resources.t_depth}",
                flush=True,
            )

            save_progress(
                output_dir / "logical_progress.json",
                configuration,
                rows,
                expected_count,
            )

            del lowered

        del source

    return rows


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--stage",
        choices=["compiler", "logical", "all"],
        default="all",
    )

    parser.add_argument(
        "--seeds",
        nargs="+",
        type=int,
        default=[42],
    )

    parser.add_argument(
        "--levels",
        nargs="+",
        type=int,
        choices=[0, 1, 2, 3],
        default=[0, 3],
    )

    parser.add_argument(
        "--architectures",
        nargs="+",
        choices=list(BUILDERS),
        default=list(BUILDERS),
    )

    parser.add_argument(
        "--policies",
        nargs="+",
        choices=list(POLICIES),
        default=list(POLICIES),
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
    )

    args = parser.parse_args()

    for name in (
        "seeds",
        "levels",
        "architectures",
        "policies",
    ):
        values = getattr(args, name)

        if len(values) != len(set(values)):
            parser.error(f"Duplicate values in --{name}")

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    configuration = {
        "operation": OPERATION,
        "modulus": 17,
        "curve_a": 2,
        "curve_b": 2,
        "group_order": 19,

        "register_width": FIELD_BITS,
        "point_register_width": POINT_BITS,

        "qiskit_version": qiskit.__version__,
        "basis_gates": BASIS_GATES,
        "connectivity": "unrestricted",

        "seeds": args.seeds,
        "optimization_levels": args.levels,
        "architectures": args.architectures,
        "mcx_policies": args.policies,

        "supported_domain": "all_valid_group_elements",
        "validated_ordered_point_pairs": 361,
        "output_operation": "bitwise_xor",
        "composition_strategy": "compute_copy_uncompute",
        "shared_arithmetic_workspace": True,
    }

    print("=" * 80)
    print("QARW - COMPLETE ECC ADDITION BENCHMARK")
    print("=" * 80)

    if args.stage in ("compiler", "all"):

        compiler_rows = benchmark_compiler(
            args.seeds,
            args.levels,
            args.architectures,
            args.output_dir,
            configuration,
        )

        compiler_summary = summarize(compiler_rows)

        save_csv(
            args.output_dir / "complete_addition_resources.csv",
            compiler_rows,
        )

        save_csv(
            args.output_dir / "complete_addition_summary.csv",
            compiler_summary,
        )

        write_json(
            args.output_dir / "complete_addition_resources.json",
            {
                "configuration": configuration,
                "status": "complete",
                "results": compiler_rows,
                "summary": compiler_summary,
            },
        )

        print(
            f"\nCompiler benchmark runs: {len(compiler_rows)}"
        )

    if args.stage in ("logical", "all"):

        logical_rows = benchmark_logical_resources(
            args.architectures,
            args.policies,
            args.output_dir,
            configuration,
        )

        save_logical_csv(
            args.output_dir
            / "complete_addition_logical_resources.csv",
            logical_rows,
        )

        write_json(
            args.output_dir
            / "complete_addition_logical_resources.json",
            logical_rows,
        )

        print(
            f"\nLogical resource configurations: {len(logical_rows)}"
        )

    print(f"\nResults saved to: {args.output_dir}")


if __name__ == "__main__":
    main()
