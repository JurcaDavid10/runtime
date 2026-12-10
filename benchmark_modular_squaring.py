
"""Compiler and fault-tolerant benchmarks for modular squaring."""

import argparse
import json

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

from benchmark_modular_multiplication import (
    save_logical_csv,
)

from benchmark_fault_tolerant import (
    POLICIES,
    lower_controlled_x,
    estimate_fault_tolerant_resources,
)

from modular_squaring import (
    build_multiplier_based_squarer_17,
    build_optimized_multiplier_based_squarer_17,
    build_dedicated_squarer_17,
    build_optimized_dedicated_squarer_17,
)


MODULUS = 17
NUM_BITS = 5

OUTPUT_DIR = Path(
    "benchmark_outputs/cryptographic_squaring"
)

BUILDERS = {
    "multiplier_baseline":
        build_multiplier_based_squarer_17,

    "multiplier_rccx":
        build_optimized_multiplier_based_squarer_17,

    "dedicated_baseline":
        build_dedicated_squarer_17,

    "dedicated_rccx":
        build_optimized_dedicated_squarer_17,
}


# ============================================================
# COMPILER BENCHMARKING
# ============================================================

def benchmark_compiler(seeds, levels):

    rows = []

    print("\n" + "=" * 80)
    print("COMPILER RESOURCE BENCHMARK")
    print("=" * 80)

    for architecture, builder in BUILDERS.items():

        for level in levels:
            for seed in seeds:

                result = benchmark_circuit(
                    "squaring",
                    architecture,
                    builder,
                    level,
                    seed,
                )

                rows.append(result)

                print(
                    f"{architecture:<22} | "
                    f"L{level} | "
                    f"seed={seed:<3} | "
                    f"Q={result['compiled_qubits']:<3} | "
                    f"depth={result['compiled_depth']:<7} | "
                    f"CX={result['cx_count']:<7} | "
                    f"time={result['transpilation_seconds']:.4f}s"
                )

    return rows


# ============================================================
# FAULT-TOLERANT LOGICAL RESOURCE BENCHMARKING
# ============================================================

def benchmark_logical_resources():

    rows = []

    print("\n" + "=" * 80)
    print("FAULT-TOLERANT LOGICAL RESOURCE BENCHMARK")
    print("=" * 80)

    for architecture, builder in BUILDERS.items():

        source = builder()

        for policy in POLICIES:

            start = perf_counter()

            lowered = lower_controlled_x(
                source,
                policy,
            )

            lowering_seconds = (
                perf_counter() - start
            )

            start = perf_counter()

            resources = (
                estimate_fault_tolerant_resources(
                    lowered
                )
            )

            estimation_seconds = (
                perf_counter() - start
            )

            row = {
                "operation": "squaring",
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

                "lowering_seconds": (
                    lowering_seconds
                ),

                "estimation_seconds": (
                    estimation_seconds
                ),

                **asdict(resources),
            }

            rows.append(row)

            print(
                f"{architecture:<22} | "
                f"{policy:<14} | "
                f"Q={resources.logical_qubits:<3} | "
                f"T={resources.t_count:<7} | "
                f"T-depth={resources.t_depth}"
            )

    return rows


# ============================================================
# RESULT EXPORT
# ============================================================

def save_results(
    output_dir,
    compiler_rows,
    compiler_summary,
    logical_rows,
    seeds,
    levels,
):

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    save_csv(
        output_dir / "squaring_resources.csv",
        compiler_rows,
    )

    save_csv(
        output_dir / "squaring_summary.csv",
        compiler_summary,
    )

    save_logical_csv(
        output_dir / "squaring_logical_resources.csv",
        logical_rows,
    )

    with (
        output_dir / "squaring_resources.json"
    ).open("w", encoding="utf-8") as file:

        json.dump(
            {
                "configuration": {
                    "modulus": MODULUS,
                    "register_width": NUM_BITS,
                    "qiskit_version": qiskit.__version__,
                    "basis_gates": BASIS_GATES,
                    "connectivity": "unrestricted",
                    "seeds": seeds,
                    "optimization_levels": levels,
                    "mcx_policies": list(POLICIES),
                    "architectures": list(BUILDERS),
                },
                "results": compiler_rows,
                "summary": compiler_summary,
            },
            file,
            indent=2,
        )

    with (
        output_dir / "squaring_logical_resources.json"
    ).open("w", encoding="utf-8") as file:

        json.dump(
            logical_rows,
            file,
            indent=2,
        )


# ============================================================
# BENCHMARK SUMMARY
# ============================================================

def print_summary(compiler_summary):

    print("\n" + "=" * 80)
    print("COMPILER SUMMARY")
    print("=" * 80)

    for row in compiler_summary:

        print(
            f"{row['architecture']:<22} | "
            f"L{row['optimization_level']} | "
            f"mean depth={row['depth_mean']:.1f} | "
            f"mean CX={row['cx_mean']:.1f}"
        )


# ============================================================
# SPECIALIZATION ANALYSIS
# ============================================================

def reduction_percent(reference, optimized):

    return 100 * (
        1 - optimized / reference
    )


def compare_specialization(
    compiler_summary,
    logical_rows,
):

    print("\n" + "=" * 80)
    print("ALGORITHM SPECIALIZATION - COMPILER RESOURCES")
    print("=" * 80)

    comparisons = []

    architecture_pairs = [
        (
            "baseline",
            "multiplier_baseline",
            "dedicated_baseline",
        ),
        (
            "rccx",
            "multiplier_rccx",
            "dedicated_rccx",
        ),
    ]

    levels = sorted({
        row["optimization_level"]
        for row in compiler_summary
    })

    for variant, reference_name, dedicated_name in (
        architecture_pairs
    ):

        for level in levels:

            reference = next(
                row for row in compiler_summary
                if row["architecture"] == reference_name
                and row["optimization_level"] == level
            )

            dedicated = next(
                row for row in compiler_summary
                if row["architecture"] == dedicated_name
                and row["optimization_level"] == level
            )

            row = {
                "variant": variant,
                "optimization_level": level,

                "depth_reduction_percent":
                    reduction_percent(
                        reference["depth_mean"],
                        dedicated["depth_mean"],
                    ),

                "cx_reduction_percent":
                    reduction_percent(
                        reference["cx_mean"],
                        dedicated["cx_mean"],
                    ),

                "qubit_reduction_percent":
                    reduction_percent(
                        reference["qubits"],
                        dedicated["qubits"],
                    ),
            }

            comparisons.append(row)

            print(
                f"{variant:<10} | "
                f"L{level} | "
                f"depth reduction="
                f"{row['depth_reduction_percent']:.2f}% | "
                f"CX reduction="
                f"{row['cx_reduction_percent']:.2f}% | "
                f"qubit reduction="
                f"{row['qubit_reduction_percent']:.2f}%"
            )

    print("\n" + "=" * 80)
    print("ALGORITHM SPECIALIZATION - LOGICAL RESOURCES")
    print("=" * 80)

    logical_comparisons = []

    for variant, reference_name, dedicated_name in (
        architecture_pairs
    ):

        for policy in POLICIES:

            reference = next(
                row for row in logical_rows
                if row["architecture"] == reference_name
                and row["mcx_policy"] == policy
            )

            dedicated = next(
                row for row in logical_rows
                if row["architecture"] == dedicated_name
                and row["mcx_policy"] == policy
            )

            row = {
                "variant": variant,
                "mcx_policy": policy,

                "t_count_reduction_percent":
                    reduction_percent(
                        reference["t_count"],
                        dedicated["t_count"],
                    ),

                "t_depth_reduction_percent":
                    reduction_percent(
                        reference["t_depth"],
                        dedicated["t_depth"],
                    ),

                "logical_qubit_reduction_percent":
                    reduction_percent(
                        reference["logical_qubits"],
                        dedicated["logical_qubits"],
                    ),
            }

            logical_comparisons.append(row)

            print(
                f"{variant:<10} | "
                f"{policy:<12} | "
                f"T-count reduction="
                f"{row['t_count_reduction_percent']:.2f}% | "
                f"T-depth reduction="
                f"{row['t_depth_reduction_percent']:.2f}% | "
                f"Q reduction="
                f"{row['logical_qubit_reduction_percent']:.2f}%"
            )

    return {
        "compiler_specialization": comparisons,
        "logical_specialization": logical_comparisons,
    }


# ============================================================
# MAIN
# ============================================================

def main():

    parser = argparse.ArgumentParser()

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
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
    )

    args = parser.parse_args()

    print("=" * 80)
    print("QARW - MODULAR SQUARING BENCHMARK")
    print("=" * 80)

    compiler_rows = benchmark_compiler(
        args.seeds,
        args.levels,
    )

    compiler_summary = summarize(
        compiler_rows
    )

    logical_rows = benchmark_logical_resources()

    save_results(
        args.output_dir,
        compiler_rows,
        compiler_summary,
        logical_rows,
        args.seeds,
        args.levels,
    )

    print_summary(compiler_summary)

    specialization = compare_specialization(
        compiler_summary,
        logical_rows,
    )

    with (
        args.output_dir / "specialization_summary.json"
    ).open("w", encoding="utf-8") as file:

        json.dump(
            specialization,
            file,
            indent=2,
        )

    print(
        f"\nCompiler benchmark runs: "
        f"{len(compiler_rows)}"
    )

    print(
        f"Logical resource configurations: "
        f"{len(logical_rows)}"
    )

    print(
        f"Results saved to: {args.output_dir}"
    )


if __name__ == "__main__":
    main()
