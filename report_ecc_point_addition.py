
"""Resource reporting and bottleneck analysis for EC point addition."""

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import mlflow
import numpy as np


OUTPUT_DIR = Path(
    "benchmark_outputs/ecc_point_addition"
)

REPORT_DIR = OUTPUT_DIR / "comparison_reports"

EXPERIMENT_NAME = "QARW-Elliptic-Curve-Arithmetic"

ARCHITECTURES = ["baseline", "optimized_rccx"]
POLICIES = ["ccx_chain", "rccx_chain"]

ARCHITECTURE_LABELS = {
    "baseline": "Baseline",
    "optimized_rccx": "Optimized RCCX",
}

COMPONENT_COLORS = {
    "addition": "#64748b",
    "subtraction": "#0d9488",
    "multiplication": "#2563eb",
    "squaring": "#a78bfa",
    "inversion": "#d97706",
}


# ============================================================
# LOAD BENCHMARK RESULTS
# ============================================================

def read_json(path):

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_results():

    compiler = read_json(
        OUTPUT_DIR / "point_addition_resources.json"
    )

    logical = read_json(
        OUTPUT_DIR
        / "point_addition_logical_resources.json"
    )

    predictions = read_json(
        OUTPUT_DIR / "composition_prediction.json"
    )

    optimization = read_json(
        OUTPUT_DIR / "optimization_summary.json"
    )

    return compiler, logical, predictions, optimization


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
        "#16a34a",
    ]

    fig, ax = plt.subplots(figsize=(12, 6))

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

    ax.set_title(title, fontsize=14)
    ax.set_ylabel(ylabel)

    ax.set_xticks(x)
    ax.set_xticklabels(labels)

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
# COMPILER RESOURCE VISUALIZATIONS
# ============================================================

def create_compiler_charts(compiler):

    summary = compiler["summary"]

    levels = sorted({
        int(row["optimization_level"])
        for row in summary
    })

    metrics = [
        (
            "depth_mean",
            "EC Point Addition - Compiled Depth",
            "Circuit depth",
            "compiled_depth_comparison.png",
        ),
        (
            "cx_mean",
            "EC Point Addition - CX Count",
            "CX gates",
            "compiled_cx_comparison.png",
        ),
    ]

    for metric, title, ylabel, filename in metrics:

        series = {}

        for architecture in ARCHITECTURES:

            values = []

            for level in levels:

                row = next(
                    row for row in summary
                    if row["architecture"] == architecture
                    and int(row["optimization_level"])
                    == level
                )

                values.append(float(row[metric]))

            series[
                ARCHITECTURE_LABELS[architecture]
            ] = values

        grouped_chart(
            [f"L{level}" for level in levels],
            series,
            title,
            ylabel,
            filename,
        )


# ============================================================
# LOGICAL RESOURCE VISUALIZATIONS
# ============================================================

def create_logical_charts(logical):

    metrics = [
        (
            "t_count",
            "EC Point Addition - T-count",
            "T / Tdg gates",
            "logical_t_count_comparison.png",
        ),
        (
            "t_depth",
            "EC Point Addition - T-depth",
            "T-depth layers",
            "logical_t_depth_comparison.png",
        ),
        (
            "logical_qubits",
            "EC Point Addition - Logical Qubits",
            "Logical qubits",
            "logical_qubits_comparison.png",
        ),
    ]

    for metric, title, ylabel, filename in metrics:

        series = {}

        for architecture in ARCHITECTURES:

            values = []

            for policy in POLICIES:

                row = next(
                    row for row in logical
                    if row["architecture"] == architecture
                    and row["mcx_policy"] == policy
                )

                values.append(float(row[metric]))

            series[
                ARCHITECTURE_LABELS[architecture]
            ] = values

        grouped_chart(
            ["CCX chain", "RCCX chain"],
            series,
            title,
            ylabel,
            filename,
        )


# ============================================================
# ARITHMETIC BOTTLENECK ANALYSIS
# ============================================================

def create_contribution_chart(predictions):

    labels = [
        f"{ARCHITECTURE_LABELS[row['architecture']]}\n"
        f"{row['mcx_policy']}"
        for row in predictions
    ]

    x = np.arange(len(predictions))
    bottoms = np.zeros(len(predictions))

    fig, ax = plt.subplots(figsize=(12, 7))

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
            fontsize=9,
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
            fontsize=10,
            fontweight="bold",
        )

    ax.set_title(
        "EC Point Addition - Arithmetic T-count Contributions",
        fontsize=14,
    )

    ax.set_ylabel("T / Tdg gates")

    ax.set_xticks(x)
    ax.set_xticklabels(labels)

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
# COMPOSITION PREDICTION VALIDATION
# ============================================================

def create_prediction_chart(predictions):

    labels = [
        f"{ARCHITECTURE_LABELS[row['architecture']]}\n"
        f"{row['mcx_policy']}"
        for row in predictions
    ]

    grouped_chart(
        labels,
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
        "EC Point Addition - Predicted vs Measured T-count",
        "T / Tdg gates",
        "composition_prediction.png",
    )

    matches = sum(
        row["exact_match"]
        for row in predictions
    )

    print(
        f"Exact composition prediction matches: "
        f"{matches}/{len(predictions)}"
    )


# ============================================================
# COMPILATION RUNTIME ANALYSIS
# ============================================================

def create_runtime_chart(compiler):

    rows = [
        row for row in compiler["results"]
        if int(row["optimization_level"]) == 3
    ]

    seeds = compiler["configuration"]["seeds"]

    series = {}

    for architecture in ARCHITECTURES:

        series[
            ARCHITECTURE_LABELS[architecture]
        ] = [
            float(next(
                row["transpilation_seconds"]
                for row in rows
                if row["architecture"] == architecture
                and int(row["seed"]) == seed
            ))
            for seed in seeds
        ]

    grouped_chart(
        [str(seed) for seed in seeds],
        series,
        "EC Point Addition - Transpilation Runtime (L3)",
        "Transpilation time (seconds)",
        "transpilation_runtime.png",
        decimals=2,
    )


# ============================================================
# MLFLOW INTEGRATION
# ============================================================

def log_to_mlflow(
    tracking_uri,
    compiler,
    logical,
    predictions,
    optimization,
):

    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    configuration = compiler["configuration"]

    with mlflow.start_run(
        run_name="mod17_ec_point_addition_comparison"
    ):

        mlflow.log_params({
            "operation": configuration["operation"],
            "modulus": configuration["modulus"],
            "curve_a": configuration["curve_a"],
            "curve_b": configuration["curve_b"],
            "group_order": configuration["group_order"],
            "register_width": configuration["register_width"],
            "qiskit_version": configuration["qiskit_version"],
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
            "supported_domain":
                configuration["supported_domain"],
            "output_operation":
                configuration["output_operation"],
            "component_counts": json.dumps(
                configuration["component_counts"]
            ),
        })

        metrics = {}

        # Compiler resource metrics.
        for row in compiler["summary"]:

            prefix = (
                f"compiler.{row['architecture']}."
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

        # Logical resource metrics.
        for row in logical:

            prefix = (
                f"logical.{row['architecture']}."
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

        # Composition prediction and component metrics.
        for row in predictions:

            prefix = (
                f"prediction.{row['architecture']}."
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

                operation = component["operation"]

                for metric in [
                    "total_t_count",
                    "contribution_percent",
                ]:

                    metrics[
                        f"{prefix}.{operation}.{metric}"
                    ] = float(component[metric])

        # Architecture optimization metrics.
        for row in optimization["compiler_comparison"]:

            prefix = (
                f"optimization.compiler."
                f"L{row['optimization_level']}"
            )

            for key, value in row.items():

                if key.endswith("_percent"):
                    metrics[f"{prefix}.{key}"] = (
                        float(value)
                    )

        for row in optimization["logical_comparison"]:

            prefix = (
                f"optimization.logical."
                f"{row['mcx_policy']}"
            )

            for key, value in row.items():

                if key.endswith("_percent"):
                    metrics[f"{prefix}.{key}"] = (
                        float(value)
                    )

        mlflow.log_metrics(metrics)

        mlflow.log_artifacts(
            str(OUTPUT_DIR),
            artifact_path="point_addition",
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

    (
        compiler,
        logical,
        predictions,
        optimization,
    ) = load_results()

    create_compiler_charts(compiler)
    create_logical_charts(logical)
    create_contribution_chart(predictions)
    create_prediction_chart(predictions)
    create_runtime_chart(compiler)

    print("Generated 8 comparative visualizations.")
    print(f"Output directory: {REPORT_DIR}")

    if args.log_mlflow:

        log_to_mlflow(
            args.tracking_uri,
            compiler,
            logical,
            predictions,
            optimization,
        )


if __name__ == "__main__":
    main()
