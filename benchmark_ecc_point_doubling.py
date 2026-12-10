
"""Compiler and logical resource benchmarks for EC point doubling."""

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

from benchmark_modular_multiplication import (
    save_logical_csv,
)

from benchmark_modular_inversion import (
    write_json,
)

from benchmark_fault_tolerant import (
    POLICIES,
    lower_controlled_x,
    estimate_fault_tolerant_resources,
)

from benchmark_ecc_point_addition import (
    compare_architectures,
)

from report_modular_inversion import (
    load_results as load_arithmetic_results,
)

from ecc_point_doubling import (
    build_ec_point_doubler_17,
    build_optimized_ec_point_doubler_17,
)


MODULUS = 17
NUM_BITS = 5

OPERATION = "ec_point_doubling"

OUTPUT_DIR = Path(
    "benchmark_outputs/ecc_point_doubling"
)

BUILDERS = {
    "baseline":
        build_ec_point_doubler_17,

    "optimized_rccx":
        build_optimized_ec_point_doubler_17,
}

# Includes forward and inverse arithmetic applications.

COMPONENT_COUNTS = {
    "addition": 22,
    "subtraction": 8,
    "multiplication": 4,
    "squaring": 10,
    "inversion": 4,
}

STANDALONE_X_COUNT = 4
OUTPUT_CNOT_COUNT = 10


# ============================================================
# COMPILER BENCHMARKING
# ============================================================

def benchmark_compiler(seeds, levels):

    rows = []

    print("\n" + "=" * 80)
    print("EC POINT DOUBLING - COMPILER RESOURCES")
    print("=" * 80)

    for architecture, builder in BUILDERS.items():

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

    return rows


# ============================================================
# FAULT-TOLERANT LOGICAL RESOURCE BENCHMARKING
# ============================================================

def benchmark_logical_resources():

    rows = []

    print("\n" + "=" * 80)
    print("EC POINT DOUBLING - LOGICAL RESOURCES")
    print("=" * 80)

    for architecture, builder in BUILDERS.items():

        source = builder()

        for policy in POLICIES:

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
                f"T={resources.t_count:<8} | "
                f"T-depth={resources.t_depth}",
                flush=True,
            )

    return rows


# ============================================================
# COMPOSITIONAL RESOURCE PREDICTION
# ============================================================

def validate_composition_predictions(logical_rows):

    _, arithmetic_logical_rows, *_ = (
        load_arithmetic_results()
    )

    predictions = []

    print("\n" + "=" * 80)
    print("COMPOSITIONAL T-COUNT PREDICTION")
    print("=" * 80)

    for measured in logical_rows:

        architecture = measured["architecture"]
        policy = measured["mcx_policy"]

        contributions = []

        for operation, count in COMPONENT_COUNTS.items():

            if operation in ("squaring", "inversion"):

                component_architecture = (
                    "dedicated_baseline"
                    if architecture == "baseline"
                    else "dedicated_rccx"
                )

            else:

                component_architecture = architecture

            component = next(
                row for row in arithmetic_logical_rows
                if row["operation"] == operation
                and row["architecture"]
                == component_architecture
                and row["mcx_policy"] == policy
            )

            unit_t_count = int(component["t_count"])

            contributions.append({
                "operation": operation,
                "architecture": component_architecture,
                "applications": count,
                "unit_t_count": unit_t_count,
                "total_t_count": count * unit_t_count,
            })

        # Standalone Clifford gates do not contribute
        # to the logical T-count.

        for operation, count in [
            ("standalone_x", STANDALONE_X_COUNT),
            ("output_cnot", OUTPUT_CNOT_COUNT),
        ]:

            contributions.append({
                "operation": operation,
                "architecture": "clifford",
                "applications": count,
                "unit_t_count": 0,
                "total_t_count": 0,
            })

        predicted_t_count = sum(
            row["total_t_count"]
            for row in contributions
        )

        measured_t_count = int(measured["t_count"])

        error = measured_t_count - predicted_t_count

        error_percent = (
            100 * error / predicted_t_count
        )

        for row in contributions:

            row["contribution_percent"] = (
                100 * row["total_t_count"]
                / predicted_t_count
            )

        predictions.append({
            "architecture": architecture,
            "mcx_policy": policy,
            "predicted_t_count": predicted_t_count,
            "measured_t_count": measured_t_count,
            "absolute_error": abs(error),
            "error_percent": error_percent,
            "exact_match": error == 0,
            "component_contributions": contributions,
        })

        print(
            f"{architecture:<18} | "
            f"{policy:<14} | "
            f"predicted={predicted_t_count:<8} | "
            f"measured={measured_t_count:<8} | "
            f"error={error_percent:.2f}%",
            flush=True,
        )

    matches = sum(
        row["exact_match"]
        for row in predictions
    )

    print(
        f"\nExact prediction matches: "
        f"{matches}/{len(predictions)}"
    )

    return predictions


# ============================================================
# RESULT EXPORT
# ============================================================

def save_results(
    output_dir,
    compiler_rows,
    compiler_summary,
    logical_rows,
    predictions,
    comparison,
    seeds,
    levels,
):

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    save_csv(
        output_dir / "point_doubling_resources.csv",
        compiler_rows,
    )

    save_csv(
        output_dir / "point_doubling_summary.csv",
        compiler_summary,
    )

    save_logical_csv(
        output_dir / "point_doubling_logical_resources.csv",
        logical_rows,
    )

    write_json(
        output_dir / "point_doubling_resources.json",
        {
            "configuration": {
                "operation": OPERATION,
                "modulus": MODULUS,
                "curve_a": 2,
                "curve_b": 2,
                "group_order": 19,
                "register_width": NUM_BITS,

                "qiskit_version": qiskit.__version__,
                "basis_gates": BASIS_GATES,
                "connectivity": "unrestricted",

                "seeds": seeds,
                "optimization_levels": levels,
                "mcx_policies": list(POLICIES),
                "architectures": list(BUILDERS),

                "supported_domain":
                    "finite_on_curve_points",

                "formula_validation_domain":
                    "all_valid_field_coordinate_pairs",

                "output_operation": "bitwise_xor",

                "component_counts": COMPONENT_COUNTS,

                "standalone_x_count":
                    STANDALONE_X_COUNT,

                "output_cnot_count":
                    OUTPUT_CNOT_COUNT,
            },

            "results": compiler_rows,
            "summary": compiler_summary,
        },
    )

    write_json(
        output_dir / "point_doubling_logical_resources.json",
        logical_rows,
    )

    write_json(
        output_dir / "composition_prediction.json",
        predictions,
    )

    write_json(
        output_dir / "optimization_summary.json",
        comparison,
    )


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
    print("QARW - EC POINT DOUBLING BENCHMARK")
    print("=" * 80)

    logical_rows = benchmark_logical_resources()

    predictions = validate_composition_predictions(
        logical_rows
    )

    compiler_rows = benchmark_compiler(
        args.seeds,
        args.levels,
    )

    compiler_summary = summarize(
        compiler_rows
    )

    # Reuse the architecture comparison implemented
    # for EC point addition.

    comparison = compare_architectures(
        compiler_summary,
        logical_rows,
    )

    save_results(
        args.output_dir,
        compiler_rows,
        compiler_summary,
        logical_rows,
        predictions,
        comparison,
        args.seeds,
        args.levels,
    )

    print("\n" + "=" * 80)
    print("COMPILER SUMMARY")
    print("=" * 80)

    for row in compiler_summary:

        print(
            f"{row['architecture']:<18} | "
            f"L{row['optimization_level']} | "
            f"mean depth={row['depth_mean']:.1f} | "
            f"mean CX={row['cx_mean']:.1f}"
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
