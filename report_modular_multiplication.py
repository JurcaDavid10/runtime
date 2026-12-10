
"""Comparative reporting for cryptographic arithmetic workloads."""

import argparse
import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import mlflow
import numpy as np


ARITHMETIC_DIR = Path(
    "benchmark_outputs/cryptographic_arithmetic"
)

MULTIPLICATION_DIR = Path(
    "benchmark_outputs/cryptographic_multiplication"
)

REPORT_DIR = MULTIPLICATION_DIR / "comparison_reports"

EXPERIMENT_NAME = "QARW-Cryptographic-Arithmetic"

OPERATIONS = [
    "addition",
    "subtraction",
    "multiplication",
]

ARCHITECTURES = [
    "baseline",
    "optimized_rccx",
]

POLICIES = [
    "ccx_chain",
    "rccx_chain",
]


def read_csv(path):
    with path.open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


def read_json(path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def load_results():

    compiler_rows = (
        read_csv(
            ARITHMETIC_DIR / "arithmetic_summary.csv"
        )
        + read_csv(
            MULTIPLICATION_DIR
            / "multiplication_summary.csv"
        )
    )

    logical_rows = (
        read_json(
            ARITHMETIC_DIR
            / "arithmetic_logical_resources.json"
        )
        + read_json(
            MULTIPLICATION_DIR
            / "multiplication_logical_resources.json"
        )
    )

    return compiler_rows, logical_rows


def grouped_chart(
    labels,
    series,
    title,
    ylabel,
    filename,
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

    maximum = 0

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
                f"{value:,.0f}" for value in values
            ],
            padding=3,
            fontsize=8,
        )

        maximum = max(maximum, max(values))

    ax.set_title(title, fontsize=14)
    ax.set_ylabel(ylabel)

    ax.set_xticks(x)
    ax.set_xticklabels(labels)

    ax.set_ylim(0, maximum * 1.25)
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.25)

    fig.tight_layout()

    fig.savefig(
        REPORT_DIR / filename,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


def create_compiler_charts(rows):

    rows = [
        row for row in rows
        if int(row["optimization_level"]) == 3
    ]

    metrics = [
        (
            "depth_mean",
            "Cryptographic Arithmetic - Compiled Depth (L3)",
            "Circuit depth",
            "compiled_depth_comparison.png",
        ),
        (
            "cx_mean",
            "Cryptographic Arithmetic - CX Count (L3)",
            "CX gates",
            "compiled_cx_comparison.png",
        ),
    ]

    for metric, title, ylabel, filename in metrics:

        series = {}

        for architecture in ARCHITECTURES:

            values = [
                float(next(
                    row[metric]
                    for row in rows
                    if row["operation"] == operation
                    and row["architecture"] == architecture
                ))
                for operation in OPERATIONS
            ]

            series[architecture] = values

        grouped_chart(
            [op.capitalize() for op in OPERATIONS],
            series,
            title,
            ylabel,
            filename,
        )


def create_logical_charts(rows):

    metrics = [
        (
            "t_count",
            "Cryptographic Arithmetic - T-count",
            "T / Tdg gates",
            "logical_t_count_comparison.png",
        ),
        (
            "t_depth",
            "Cryptographic Arithmetic - T-depth",
            "T-depth layers",
            "logical_t_depth_comparison.png",
        ),
        (
            "logical_qubits",
            "Cryptographic Arithmetic - Logical Qubits",
            "Logical qubits",
            "logical_qubits_comparison.png",
        ),
    ]

    for metric, title, ylabel, filename in metrics:

        series = {}

        for architecture in ARCHITECTURES:
            for policy in POLICIES:

                values = [
                    float(next(
                        row[metric]
                        for row in rows
                        if row["operation"] == operation
                        and row["architecture"] == architecture
                        and row["mcx_policy"] == policy
                    ))
                    for operation in OPERATIONS
                ]

                label = f"{architecture} / {policy}"

                series[label] = values

        grouped_chart(
            [op.capitalize() for op in OPERATIONS],
            series,
            title,
            ylabel,
            filename,
        )


def create_optimization_chart(rows):

    rows = [
        row for row in rows
        if int(row["optimization_level"]) == 3
    ]

    results = []

    for operation in OPERATIONS:

        baseline = next(
            row for row in rows
            if row["operation"] == operation
            and row["architecture"] == "baseline"
        )

        optimized = next(
            row for row in rows
            if row["operation"] == operation
            and row["architecture"] == "optimized_rccx"
        )

        depth_reduction = 100 * (
            1 - float(optimized["depth_mean"])
            / float(baseline["depth_mean"])
        )

        cx_reduction = 100 * (
            1 - float(optimized["cx_mean"])
            / float(baseline["cx_mean"])
        )

        results.append({
            "operation": operation,
            "depth_reduction_percent": depth_reduction,
            "cx_reduction_percent": cx_reduction,
        })

    grouped_chart(
        [op.capitalize() for op in OPERATIONS],
        {
            "Depth reduction (%)": [
                row["depth_reduction_percent"]
                for row in results
            ],
            "CX reduction (%)": [
                row["cx_reduction_percent"]
                for row in results
            ],
        },
        "RCCX Optimization Effectiveness (L3)",
        "Resource reduction (%)",
        "optimization_effectiveness.png",
    )

    with (
        REPORT_DIR / "optimization_summary.json"
    ).open("w", encoding="utf-8") as file:

        json.dump(results, file, indent=2)

    return results


def log_to_mlflow(
    tracking_uri,
    compiler_rows,
    logical_rows,
    optimization_rows,
):

    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    with mlflow.start_run(
        run_name="mod17_add_sub_mul_comparison"
    ):

        mlflow.log_params({
            "modulus": 17,
            "register_width": 5,
            "operations": ",".join(OPERATIONS),
            "architectures": ",".join(ARCHITECTURES),
            "compiler_basis": "u,cx",
            "connectivity": "unrestricted",
            "seeds": "42,101,202,303,404",
            "optimization_levels": "0,3",
            "mcx_policies": ",".join(POLICIES),
        })

        for row in compiler_rows:

            prefix = (
                f"{row['operation']}."
                f"{row['architecture']}."
                f"L{row['optimization_level']}"
            )

            for metric in [
                "depth_mean",
                "cx_mean",
                "operations_mean",
                "two_qubit_depth_mean",
            ]:

                mlflow.log_metric(
                    f"{prefix}.{metric}",
                    float(row[metric]),
                )

        for row in logical_rows:

            prefix = (
                f"logical.{row['operation']}."
                f"{row['architecture']}."
                f"{row['mcx_policy']}"
            )

            for metric in [
                "logical_qubits",
                "t_count",
                "t_depth",
            ]:

                mlflow.log_metric(
                    f"{prefix}.{metric}",
                    float(row[metric]),
                )

        for row in optimization_rows:

            prefix = row["operation"]

            mlflow.log_metric(
                f"{prefix}.depth_reduction_percent",
                row["depth_reduction_percent"],
            )

            mlflow.log_metric(
                f"{prefix}.cx_reduction_percent",
                row["cx_reduction_percent"],
            )

        mlflow.log_artifacts(
            str(ARITHMETIC_DIR),
            artifact_path="addition_subtraction",
        )

        mlflow.log_artifacts(
            str(MULTIPLICATION_DIR),
            artifact_path="multiplication",
        )

        print("MLflow logging completed.")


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

    compiler_rows, logical_rows = load_results()

    create_compiler_charts(compiler_rows)
    create_logical_charts(logical_rows)

    optimization_rows = create_optimization_chart(
        compiler_rows
    )

    print("Generated 6 comparative visualizations.")
    print(f"Output directory: {REPORT_DIR}")

    if args.log_mlflow:

        log_to_mlflow(
            args.tracking_uri,
            compiler_rows,
            logical_rows,
            optimization_rows,
        )


if __name__ == "__main__":
    main()
