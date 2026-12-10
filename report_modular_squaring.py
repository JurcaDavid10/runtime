
"""Comparative reporting for quantum modular squaring."""

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import mlflow
import numpy as np

from report_modular_multiplication import (
    load_results as load_previous_results,
    read_csv,
    read_json,
)


ARITHMETIC_DIR = Path(
    "benchmark_outputs/cryptographic_arithmetic"
)

MULTIPLICATION_DIR = Path(
    "benchmark_outputs/cryptographic_multiplication"
)

SQUARING_DIR = Path(
    "benchmark_outputs/cryptographic_squaring"
)

REPORT_DIR = SQUARING_DIR / "comparison_reports"

EXPERIMENT_NAME = "QARW-Cryptographic-Arithmetic"


# Label, operation, baseline architecture, RCCX architecture
WORKLOADS = [
    (
        "Addition",
        "addition",
        "baseline",
        "optimized_rccx",
    ),
    (
        "Subtraction",
        "subtraction",
        "baseline",
        "optimized_rccx",
    ),
    (
        "Multiplication",
        "multiplication",
        "baseline",
        "optimized_rccx",
    ),
    (
        "Multiplier-based\nsquaring",
        "squaring",
        "multiplier_baseline",
        "multiplier_rccx",
    ),
    (
        "Dedicated\nsquaring",
        "squaring",
        "dedicated_baseline",
        "dedicated_rccx",
    ),
]

POLICIES = ["ccx_chain", "rccx_chain"]


# ============================================================
# LOAD BENCHMARK RESULTS
# ============================================================

def load_results():

    compiler_rows, logical_rows = (
        load_previous_results()
    )

    compiler_rows += read_csv(
        SQUARING_DIR / "squaring_summary.csv"
    )

    logical_rows += read_json(
        SQUARING_DIR / "squaring_logical_resources.json"
    )

    specialization = read_json(
        SQUARING_DIR / "specialization_summary.json"
    )

    configuration = read_json(
        SQUARING_DIR / "squaring_resources.json"
    )["configuration"]

    return (
        compiler_rows,
        logical_rows,
        specialization,
        configuration,
    )


# ============================================================
# REUSABLE CHART GENERATOR
# ============================================================

def grouped_chart(
    labels,
    series,
    title,
    ylabel,
    filename,
    percentage=False,
):

    x = np.arange(len(labels))
    width = 0.8 / len(series)

    colors = [
        "#64748b",
        "#2563eb",
        "#0d9488",
        "#16a34a",
    ]

    fig, ax = plt.subplots(figsize=(13, 6))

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

        labels_text = [
            f"{value:.2f}%"
            if percentage
            else f"{value:,.0f}"
            for value in values
        ]

        ax.bar_label(
            bars,
            labels=labels_text,
            padding=3,
            fontsize=8,
        )

        maximum = max(maximum, max(values))

    ax.set_title(title, fontsize=14)
    ax.set_ylabel(ylabel)

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=10)

    ax.set_ylim(
        min(0, min(min(v) for v in series.values()) * 1.15),
        maximum * 1.25 if maximum > 0 else 1,
    )

    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.25)

    fig.tight_layout()

    fig.savefig(
        REPORT_DIR / filename,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


# ============================================================
# COMPILER COMPARISON CHARTS
# ============================================================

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

    labels = [workload[0] for workload in WORKLOADS]

    for metric, title, ylabel, filename in metrics:

        series = {}

        for index, variant in [
            (2, "Baseline"),
            (3, "Optimized RCCX"),
        ]:

            values = []

            for workload in WORKLOADS:

                operation = workload[1]
                architecture = workload[index]

                row = next(
                    row for row in rows
                    if row["operation"] == operation
                    and row["architecture"] == architecture
                )

                values.append(float(row[metric]))

            series[variant] = values

        grouped_chart(
            labels,
            series,
            title,
            ylabel,
            filename,
        )


# ============================================================
# FAULT-TOLERANT COMPARISON CHARTS
# ============================================================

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

    labels = [workload[0] for workload in WORKLOADS]

    for metric, title, ylabel, filename in metrics:

        series = {}

        for index, variant in [
            (2, "Baseline"),
            (3, "Optimized RCCX"),
        ]:

            for policy in POLICIES:

                values = []

                for workload in WORKLOADS:

                    operation = workload[1]
                    architecture = workload[index]

                    row = next(
                        row for row in rows
                        if row["operation"] == operation
                        and row["architecture"] == architecture
                        and row["mcx_policy"] == policy
                    )

                    values.append(float(row[metric]))

                series[
                    f"{variant} / {policy}"
                ] = values

        grouped_chart(
            labels,
            series,
            title,
            ylabel,
            filename,
        )


# ============================================================
# ALGORITHM SPECIALIZATION CHARTS
# ============================================================

def create_specialization_charts(specialization):

    compiler_rows = [
        row
        for row in specialization[
            "compiler_specialization"
        ]
        if int(row["optimization_level"]) == 3
    ]

    grouped_chart(
        [
            row["variant"].upper()
            for row in compiler_rows
        ],
        {
            "Depth reduction": [
                row["depth_reduction_percent"]
                for row in compiler_rows
            ],
            "CX reduction": [
                row["cx_reduction_percent"]
                for row in compiler_rows
            ],
            "Qubit reduction": [
                row["qubit_reduction_percent"]
                for row in compiler_rows
            ],
        },
        "Dedicated Squaring - Compiler Savings (L3)",
        "Resource reduction (%)",
        "compiler_specialization.png",
        percentage=True,
    )

    logical_rows = specialization[
        "logical_specialization"
    ]

    grouped_chart(
        [
            f"{row['variant'].upper()}\n"
            f"{row['mcx_policy']}"
            for row in logical_rows
        ],
        {
            "T-count reduction": [
                row["t_count_reduction_percent"]
                for row in logical_rows
            ],
            "T-depth reduction": [
                row["t_depth_reduction_percent"]
                for row in logical_rows
            ],
            "Logical qubit reduction": [
                row["logical_qubit_reduction_percent"]
                for row in logical_rows
            ],
        },
        "Dedicated Squaring - Fault-Tolerant Savings",
        "Resource reduction (%)",
        "logical_specialization.png",
        percentage=True,
    )


# ============================================================
# MLFLOW INTEGRATION
# ============================================================

def log_to_mlflow(
    tracking_uri,
    compiler_rows,
    logical_rows,
    specialization,
    configuration,
):

    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    with mlflow.start_run(
        run_name="mod17_add_sub_mul_square_comparison"
    ):

        mlflow.log_params({
            "modulus": configuration["modulus"],
            "register_width": configuration["register_width"],
            "qiskit_version": configuration["qiskit_version"],
            "operations":
                "addition,subtraction,multiplication,squaring",
            "squaring_approaches":
                "multiplier_based,dedicated_lookup",
            "compiler_basis":
                ",".join(configuration["basis_gates"]),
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
        })

        metrics = {}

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

                metrics[f"{prefix}.{metric}"] = (
                    float(row[metric])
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

                metrics[f"{prefix}.{metric}"] = (
                    float(row[metric])
                )

        for row in specialization[
            "compiler_specialization"
        ]:

            prefix = (
                f"specialization.compiler."
                f"{row['variant']}."
                f"L{row['optimization_level']}"
            )

            for key, value in row.items():

                if key.endswith("_percent"):

                    metrics[f"{prefix}.{key}"] = (
                        float(value)
                    )

        for row in specialization[
            "logical_specialization"
        ]:

            prefix = (
                f"specialization.logical."
                f"{row['variant']}."
                f"{row['mcx_policy']}"
            )

            for key, value in row.items():

                if key.endswith("_percent"):

                    metrics[f"{prefix}.{key}"] = (
                        float(value)
                    )

        mlflow.log_metrics(metrics)

        mlflow.log_artifacts(
            str(ARITHMETIC_DIR),
            artifact_path="addition_subtraction",
        )

        mlflow.log_artifacts(
            str(MULTIPLICATION_DIR),
            artifact_path="multiplication",
        )

        mlflow.log_artifacts(
            str(SQUARING_DIR),
            artifact_path="squaring",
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
        compiler_rows,
        logical_rows,
        specialization,
        configuration,
    ) = load_results()

    create_compiler_charts(compiler_rows)
    create_logical_charts(logical_rows)
    create_specialization_charts(specialization)

    print("Generated 7 comparative visualizations.")
    print(f"Output directory: {REPORT_DIR}")

    if args.log_mlflow:

        log_to_mlflow(
            args.tracking_uri,
            compiler_rows,
            logical_rows,
            specialization,
            configuration,
        )


if __name__ == "__main__":
    main()
