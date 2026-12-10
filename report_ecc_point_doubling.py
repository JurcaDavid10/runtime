
"""Consolidated resource reporting for EC addition and doubling."""

import argparse
import json
from pathlib import Path
from statistics import mean

import matplotlib.pyplot as plt
import mlflow
import numpy as np

from report_ecc_point_addition import (
    load_results as load_addition_results,
    read_json,
)


ADDITION_DIR = Path(
    "benchmark_outputs/ecc_point_addition"
)

DOUBLING_DIR = Path(
    "benchmark_outputs/ecc_point_doubling"
)

REPORT_DIR = DOUBLING_DIR / "comparison_reports"

EXPERIMENT_NAME = "QARW-Elliptic-Curve-Arithmetic"

ARCHITECTURES = {
    "baseline": "Baseline",
    "optimized_rccx": "Optimized RCCX",
}

POLICIES = ["ccx_chain", "rccx_chain"]

COMPONENT_COLORS = {
    "addition": "#64748b",
    "subtraction": "#0d9488",
    "multiplication": "#2563eb",
    "squaring": "#a78bfa",
    "inversion": "#d97706",
}


# ============================================================
# LOAD AND VALIDATE BENCHMARK DATA
# ============================================================

def load_results():

    addition = load_addition_results()

    doubling = (
        read_json(
            DOUBLING_DIR
            / "point_doubling_resources.json"
        ),
        read_json(
            DOUBLING_DIR
            / "point_doubling_logical_resources.json"
        ),
        read_json(
            DOUBLING_DIR
            / "composition_prediction.json"
        ),
        read_json(
            DOUBLING_DIR
            / "optimization_summary.json"
        ),
    )

    # Confirm that both workloads were evaluated
    # under matching experimental conditions.

    add_config = addition[0]["configuration"]
    double_config = doubling[0]["configuration"]

    for key in [
        "modulus",
        "curve_a",
        "curve_b",
        "group_order",
        "register_width",
        "qiskit_version",
        "basis_gates",
        "connectivity",
        "seeds",
        "optimization_levels",
        "mcx_policies",
    ]:

        if add_config[key] != double_config[key]:

            raise ValueError(
                f"Incompatible benchmark configuration: {key}"
            )

    return {
        "addition": addition,
        "doubling": doubling,
    }


# ============================================================
# REUSABLE CHART GENERATOR
# ============================================================

def grouped_chart(
    labels,
    series,
    title,
    ylabel,
    filename,
    decimals=0,
):

    x = np.arange(len(labels))
    width = 0.8 / len(series)

    colors = [
        "#64748b",
        "#2563eb",
        "#0d9488",
        "#d97706",
    ]

    fig, ax = plt.subplots(figsize=(15, 7))

    maximum = max(
        max(values)
        for values in series.values()
    )

    for index, (name, values) in enumerate(
        series.items()
    ):

        offset = (
            index - (len(series) - 1) / 2
        ) * width

        bars = ax.bar(
            x + offset,
            values,
            width,
            label=name,
            color=colors[index],
        )

        ax.bar_label(
            bars,
            labels=[
                f"{value:,.{decimals}f}"
                for value in values
            ],
            padding=4,
            fontsize=9,
        )

    ax.set_title(title, fontsize=15)
    ax.set_ylabel(ylabel)

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9)

    ax.set_ylim(
        0,
        maximum * 1.25 if maximum > 0 else 1,
    )

    ax.legend()
    ax.grid(axis="y", alpha=0.25)

    fig.tight_layout()

    fig.savefig(
        REPORT_DIR / filename,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


# ============================================================
# COMPILER COMPARISON
# ============================================================

def create_compiler_charts(results):

    levels = sorted(
        results["addition"][0]["configuration"][
            "optimization_levels"
        ]
    )

    configurations = [
        (operation, level)
        for operation in results
        for level in levels
    ]

    labels = [
        f"Point {operation}\nL{level}"
        for operation, level in configurations
    ]

    for metric, title, ylabel, filename in [
        (
            "depth_mean",
            "EC Addition vs Doubling - Compiled Depth",
            "Circuit depth",
            "compiled_depth_comparison.png",
        ),
        (
            "cx_mean",
            "EC Addition vs Doubling - CX Count",
            "CX gates",
            "compiled_cx_comparison.png",
        ),
    ]:

        series = {}

        for architecture, label in ARCHITECTURES.items():

            series[label] = [
                float(next(
                    row[metric]
                    for row in results[operation][0]["summary"]
                    if row["architecture"] == architecture
                    and int(row["optimization_level"]) == level
                ))
                for operation, level in configurations
            ]

        grouped_chart(
            labels,
            series,
            title,
            ylabel,
            filename,
        )


# ============================================================
# LOGICAL RESOURCE COMPARISON
# ============================================================

def create_logical_charts(results):

    configurations = [
        (operation, policy)
        for operation in results
        for policy in POLICIES
    ]

    labels = [
        f"Point {operation}\n{policy}"
        for operation, policy in configurations
    ]

    for metric, title, ylabel, filename in [
        (
            "t_count",
            "EC Addition vs Doubling - T-count",
            "T / Tdg gates",
            "logical_t_count_comparison.png",
        ),
        (
            "t_depth",
            "EC Addition vs Doubling - T-depth",
            "T-depth layers",
            "logical_t_depth_comparison.png",
        ),
        (
            "logical_qubits",
            "EC Addition vs Doubling - Logical Qubits",
            "Logical qubits",
            "logical_qubits_comparison.png",
        ),
    ]:

        series = {}

        for architecture, label in ARCHITECTURES.items():

            series[label] = [
                float(next(
                    row[metric]
                    for row in results[operation][1]
                    if row["architecture"] == architecture
                    and row["mcx_policy"] == policy
                ))
                for operation, policy in configurations
            ]

        grouped_chart(
            labels,
            series,
            title,
            ylabel,
            filename,
        )


# ============================================================
# COMPOSITIONAL PREDICTIONS
# ============================================================

def collect_predictions(results):

    return [
        {
            **row,
            "workload": operation,
        }
        for operation, data in results.items()
        for row in data[2]
    ]


def prediction_label(row):

    architecture = (
        "Base"
        if row["architecture"] == "baseline"
        else "Opt. RCCX"
    )

    return (
        f"{row['workload'].capitalize()}\n"
        f"{architecture}\n"
        f"{row['mcx_policy']}"
    )


def create_prediction_chart(predictions):

    grouped_chart(
        [
            prediction_label(row)
            for row in predictions
        ],
        {
            "Predicted T-count": [
                row["predicted_t_count"]
                for row in predictions
            ],
            "Measured T-count": [
                row["measured_t_count"]
                for row in predictions
            ],
        },
        "EC Arithmetic - Predicted vs Measured T-count",
        "T / Tdg gates",
        "composition_prediction.png",
    )

    matches = sum(
        row["exact_match"]
        for row in predictions
    )

    print(
        f"Exact ECC composition prediction matches: "
        f"{matches}/{len(predictions)}"
    )


# ============================================================
# ARITHMETIC CONTRIBUTION COMPARISON
# ============================================================

def create_contribution_chart(predictions):

    x = np.arange(len(predictions))
    bottoms = np.zeros(len(predictions))

    fig, ax = plt.subplots(figsize=(15, 8))

    for operation, color in COMPONENT_COLORS.items():

        values = np.array([
            next(
                component["total_t_count"]
                for component in row[
                    "component_contributions"
                ]
                if component["operation"] == operation
            )
            for row in predictions
        ])

        bars = ax.bar(
            x,
            values,
            bottom=bottoms,
            color=color,
            label=operation.capitalize(),
        )

        ax.bar_label(
            bars,
            labels=[
                f"{value:,}"
                for value in values
            ],
            label_type="center",
            fontsize=8,
            color="white",
        )

        bottoms += values

    for index, total in enumerate(bottoms):

        ax.text(
            index,
            total,
            f"{total:,.0f}",
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
        )

    ax.set_title(
        "EC Addition vs Doubling - T-count Attribution",
        fontsize=15,
    )

    ax.set_ylabel("T / Tdg gates")

    ax.set_xticks(x)
    ax.set_xticklabels([
        prediction_label(row)
        for row in predictions
    ])

    ax.set_ylim(0, max(bottoms) * 1.2)

    ax.legend()
    ax.grid(axis="y", alpha=0.2)

    fig.tight_layout()

    fig.savefig(
        REPORT_DIR / "arithmetic_contributions.png",
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


# ============================================================
# TRANSPILATION RUNTIME
# ============================================================

def runtime_mean(compiler, architecture, level):

    return mean(
        float(row["transpilation_seconds"])
        for row in compiler["results"]
        if row["architecture"] == architecture
        and int(row["optimization_level"]) == level
    )


def create_runtime_chart(results):

    series = {}

    for architecture, label in ARCHITECTURES.items():

        series[label] = [
            runtime_mean(
                data[0],
                architecture,
                3,
            )
            for data in results.values()
        ]

    grouped_chart(
        [
            f"Point {operation}"
            for operation in results
        ],
        series,
        "EC Arithmetic - Mean Transpilation Runtime (L3)",
        "Transpilation time (seconds)",
        "transpilation_runtime_comparison.png",
        decimals=2,
    )

    for operation, data in results.items():

        for architecture in ARCHITECTURES:

            duration = runtime_mean(
                data[0],
                architecture,
                3,
            )

            print(
                f"{operation:<10} | "
                f"{architecture:<18} | "
                f"mean L3 runtime={duration:.2f}s"
            )


# ============================================================
# MLFLOW METRICS
# ============================================================

def collect_metrics(results):

    metrics = {}

    for operation, data in results.items():

        compiler, logical, predictions, optimization = data

        # Compiler resource and runtime metrics.

        for row in compiler["summary"]:

            prefix = (
                f"{operation}.compiler."
                f"{row['architecture']}."
                f"L{row['optimization_level']}"
            )

            for metric in [
                "depth_mean",
                "cx_mean",
                "operations_mean",
                "two_qubit_depth_mean",
            ]:

                metrics[f"{prefix}.{metric}"] = (
                    float(row[metric])
                )

            metrics[
                f"{prefix}.transpilation_seconds_mean"
            ] = runtime_mean(
                compiler,
                row["architecture"],
                int(row["optimization_level"]),
            )

        # Fault-tolerant logical metrics.

        for row in logical:

            prefix = (
                f"{operation}.logical."
                f"{row['architecture']}."
                f"{row['mcx_policy']}"
            )

            for metric in [
                "logical_qubits",
                "t_count",
                "t_depth",
            ]:

                metrics[f"{prefix}.{metric}"] = (
                    float(row[metric])
                )

        # Composition and arithmetic contributions.

        for row in predictions:

            prefix = (
                f"{operation}.prediction."
                f"{row['architecture']}."
                f"{row['mcx_policy']}"
            )

            for metric in [
                "predicted_t_count",
                "measured_t_count",
                "error_percent",
            ]:

                metrics[f"{prefix}.{metric}"] = (
                    float(row[metric])
                )

            for component in row[
                "component_contributions"
            ]:

                component_name = component["operation"]

                for metric in [
                    "total_t_count",
                    "contribution_percent",
                ]:

                    metrics[
                        f"{prefix}.{component_name}.{metric}"
                    ] = float(component[metric])

        # Architecture optimization comparisons.

        for row in optimization["compiler_comparison"]:

            prefix = (
                f"{operation}.optimization.compiler."
                f"L{row['optimization_level']}"
            )

            for key, value in row.items():

                if key.endswith("_percent"):

                    metrics[f"{prefix}.{key}"] = (
                        float(value)
                    )

        for row in optimization["logical_comparison"]:

            prefix = (
                f"{operation}.optimization.logical."
                f"{row['mcx_policy']}"
            )

            for key, value in row.items():

                if key.endswith("_percent"):

                    metrics[f"{prefix}.{key}"] = (
                        float(value)
                    )

    return metrics


# ============================================================
# MLFLOW INTEGRATION
# ============================================================

def log_to_mlflow(tracking_uri, results):

    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    configuration = results[
        "doubling"
    ][0]["configuration"]

    with mlflow.start_run(
        run_name="mod17_ec_addition_doubling_comparison"
    ):

        params = {
            "modulus": configuration["modulus"],
            "curve_a": configuration["curve_a"],
            "curve_b": configuration["curve_b"],
            "group_order": configuration["group_order"],
            "register_width": configuration["register_width"],
            "qiskit_version": configuration["qiskit_version"],
            "operations": "ec_point_addition,ec_point_doubling",
            "compiler_basis": ",".join(
                configuration["basis_gates"]
            ),
            "connectivity": configuration["connectivity"],
            "seeds": ",".join(
                map(str, configuration["seeds"])
            ),
            "optimization_levels": ",".join(
                map(str, configuration["optimization_levels"])
            ),
            "mcx_policies": ",".join(
                configuration["mcx_policies"]
            ),
            "output_operation": "bitwise_xor",
        }

        for operation, data in results.items():

            config = data[0]["configuration"]

            params[f"{operation}.supported_domain"] = (
                config["supported_domain"]
            )

            params[f"{operation}.component_counts"] = (
                json.dumps(config["component_counts"])
            )

        mlflow.log_params(params)

        metrics = collect_metrics(results)

        mlflow.log_metrics(metrics)

        mlflow.log_artifacts(
            str(ADDITION_DIR),
            artifact_path="point_addition",
        )

        mlflow.log_artifacts(
            str(DOUBLING_DIR),
            artifact_path="point_doubling",
        )

        print(f"Logged {len(metrics)} metrics.")
        print("MLflow logging completed.")


# ============================================================
# MAIN
# ============================================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--log-mlflow",
        action="store_true",
    )

    parser.add_argument(
        "--tracking-uri",
        default="http://127.0.0.1:5000",
    )

    args = parser.parse_args()

    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    results = load_results()

    print("Benchmark configurations are compatible.")

    predictions = collect_predictions(results)

    create_compiler_charts(results)
    create_logical_charts(results)
    create_prediction_chart(predictions)
    create_contribution_chart(predictions)
    create_runtime_chart(results)

    print("\nGenerated 8 comparative visualizations.")
    print(f"Output directory: {REPORT_DIR}")

    if args.log_mlflow:

        log_to_mlflow(
            args.tracking_uri,
            results,
        )


if __name__ == "__main__":
    main()
