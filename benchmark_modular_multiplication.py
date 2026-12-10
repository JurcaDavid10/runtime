
"""Compiler and fault-tolerant benchmarks for modular multiplication."""

import argparse
import csv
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

from benchmark_fault_tolerant import (
    POLICIES,
    lower_controlled_x,
    estimate_fault_tolerant_resources,
)

from modular_multiplication import (
    build_modular_multiplier_17,
    build_optimized_modular_multiplier_17,
)


MODULUS = 17
NUM_BITS = 5

OUTPUT_DIR = Path(
    "benchmark_outputs/cryptographic_multiplication"
)

BUILDERS = {
    "baseline":
        build_modular_multiplier_17,

    "optimized_rccx":
        build_optimized_modular_multiplier_17,
}


# ============================================================
# COMPILER BENCHMARKING
# ============================================================

def benchmark_compiler(seeds, levels):

    rows = []

    print("\n" + "=" * 72)
    print("COMPILER RESOURCE BENCHMARK")
    print("=" * 72)

    for architecture, builder in BUILDERS.items():

        for level in levels:
            for seed in seeds:

                result = benchmark_circuit(
                    "multiplication",
                    architecture,
                    builder,
                    level,
                    seed,
                )

                rows.append(result)

                print(
                    f"{architecture:<15} | "
                    f"L{level} | "
                    f"seed={seed:<3} | "
                    f"Q={result['compiled_qubits']:<3} | "
                    f"depth={result['compiled_depth']:<7} | "
                    f"CX={result['cx_count']:<7} | "
                    f"time={result['transpilation_seconds']:.4f}s"
                )

    return rows


# ============================================================
# FAULT-TOLERANT BENCHMARKING
# ============================================================

def benchmark_logical_resources():

    rows = []

    print("\n" + "=" * 72)
    print("FAULT-TOLERANT LOGICAL RESOURCE BENCHMARK")
    print("=" * 72)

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
                "operation": "multiplication",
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
                f"{architecture:<15} | "
                f"{policy:<14} | "
                f"Q={resources.logical_qubits:<3} | "
                f"T={resources.t_count:<7} | "
                f"T-depth={resources.t_depth}"
            )

    return rows


# ============================================================
# RESULT EXPORT
# ============================================================

def save_logical_csv(path, rows):

    with path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0]),
        )

        writer.writeheader()

        for row in rows:

            serialized = {
                key: (
                    json.dumps(value, sort_keys=True)
                    if isinstance(value, (dict, list))
                    else value
                )
                for key, value in row.items()
            }

            writer.writerow(serialized)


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
        output_dir / "multiplication_resources.csv",
        compiler_rows,
    )

    save_csv(
        output_dir / "multiplication_summary.csv",
        compiler_summary,
    )

    save_logical_csv(
        output_dir
        / "multiplication_logical_resources.csv",
        logical_rows,
    )

    with (
        output_dir / "multiplication_resources.json"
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
                },
                "results": compiler_rows,
                "summary": compiler_summary,
            },
            file,
            indent=2,
        )

    with (
        output_dir
        / "multiplication_logical_resources.json"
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

    print("\n" + "=" * 72)
    print("COMPILER SUMMARY")
    print("=" * 72)

    for row in compiler_summary:

        print(
            f"{row['architecture']:<15} | "
            f"L{row['optimization_level']} | "
            f"mean depth={row['depth_mean']:.1f} | "
            f"mean CX={row['cx_mean']:.1f}"
        )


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

    print("=" * 72)
    print("QARW - MODULAR MULTIPLICATION BENCHMARK")
    print("=" * 72)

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
