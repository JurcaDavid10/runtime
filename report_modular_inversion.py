
"""Consolidated resource reporting for finite-field arithmetic."""

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import mlflow
import numpy as np

from report_modular_squaring import (
    load_results as load_previous_results,
    WORKLOADS as PREVIOUS_WORKLOADS,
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

INVERSION_DIR = Path(
    "benchmark_outputs/cryptographic_inversion"
)

REPORT_DIR = INVERSION_DIR / "comparison_reports"

EXPERIMENT_NAME = "QARW-Cryptographic-Arithmetic"

POLICIES = ["ccx_chain", "rccx_chain"]

WORKLOADS = list(PREVIOUS_WORKLOADS) + [
    (
        "Arithmetic-based\ninversion",
        "inversion",
        "arithmetic_baseline",
        "arithmetic_rccx",
    ),
    (
        "Dedicated\ninversion",
        "inversion",
        "dedicated_baseline",
        "dedicated_rccx",
    ),
]


# ============================================================
# LOAD ALL BENCHMARK RESULTS
# ============================================================

def load_results():

    (
        compiler_rows,
        logical_rows,
        square_specialization,
        _,
    ) = load_previous_results()

    compiler_rows += read_csv(
        INVERSION_DIR / "inversion_summary.csv"
    )

    logical_rows += read_json(
        INVERSION_DIR
        / "inversion_logical_resources.json"
    )

    inversion_specialization = read_json(
        INVERSION_DIR / "specialization_summary.json"
    )

    configuration = read_json(
        INVERSION_DIR / "inversion_resources.json"
    )["configuration"]

    return (
        compiler_rows,
        logical_rows,
        square_specialization,
        inversion_specialization,
        configuration,
    )


# ============================================================
# CHART GENERATOR
# ============================================================

def grouped_chart(
    labels,
    series,
    title,
    ylabel,
    filename,
    percentage=False,
    logarithmic=False,
):

    x = np.arange(len(labels))
    width = 0.8 / len(series)

    colors = [
        "#64748b",
        "#2563eb",
        "#0d9488",
        "#16a34a",
    ]

    fig, ax = plt.subplots(figsize=(16, 7))

    all_values = [
        value
        for values in series.values()
        for value in values
    ]

    if logarithmic:
        if min(all_values) <= 0:
            raise ValueError(
                "Logarithmic charts require positive values."
            )

        ax.set_yscale("log")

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
                f"{value:.2f}%"
                if percentage
                else f"{value:,.0f}"
                for value in values
            ],
            padding=4,
            fontsize=8,
        )

    if logarithmic:

        ax.set_ylim(
            min(all_values) * 0.5,
            max(all_values) * 2.5,
        )

        ylabel += " (log scale)"

    else:

        ax.set_ylim(
            min(0, min(all_values) * 1.15),
            max(all_values) * 1.25
            if max(all_values) > 0 else 1,
        )

    ax.set_title(title, fontsize=15)
    ax.set_ylabel(ylabel)

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=10)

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
# CONSOLIDATED COMPILER CHARTS
# ============================================================

def create_compiler_charts(rows):

    rows = [
        row for row in rows
        if int(row["optimization_level"]) == 3
    ]

    metrics = [
        (
            "depth_mean",
            "Compiled Circuit Depth (L3)",
            "Circuit depth",
            "compiled_depth_comparison.png",
        ),
        (
            "cx_mean",
            "Compiled CX Count (L3)",
            "CX gates",
            "compiled_cx_comparison.png",
        ),
    ]

    for metric, title, ylabel, filename in metrics:

        series = {}

        for index, variant in [
            (2, "Baseline"),
            (3, "Optimized RCCX"),
        ]:

            series[variant] = [
                float(next(
                    row[metric]
                    for row in rows
                    if row["operation"] == workload[1]
                    and row["architecture"]
                    == workload[index]
                ))
                for workload in WORKLOADS
            ]

        grouped_chart(
            [workload[0] for workload in WORKLOADS],
            series,
            title,
            ylabel,
            filename,
            logarithmic=True,
        )


# ============================================================
# CONSOLIDATED LOGICAL RESOURCE CHARTS
# ============================================================

def create_logical_charts(rows):

    metrics = [
        (
            "t_count",
            "Fault-Tolerant T-count",
            "T / Tdg gates",
            "logical_t_count_comparison.png",
        ),
        (
            "t_depth",
            "Fault-Tolerant T-depth",
            "T-depth layers",
            "logical_t_depth_comparison.png",
        ),
        (
            "logical_qubits",
            "Logical Qubit Requirements",
            "Logical qubits",
            "logical_qubits_comparison.png",
        ),
    ]

    for metric, title, ylabel, filename in metrics:

        series = {}

        for index, variant in [
            (2, "Baseline"),
            (3, "Optimized RCCX"),
        ]:

            for policy in POLICIES:

                series[f"{variant} / {policy}"] = [
                    float(next(
                        row[metric]
                        for row in rows
                        if row["operation"] == workload[1]
                        and row["architecture"]
                        == workload[index]
                        and row["mcx_policy"] == policy
                    ))
                    for workload in WORKLOADS
                ]

        grouped_chart(
            [workload[0] for workload in WORKLOADS],
            series,
            title,
            ylabel,
            filename,
            logarithmic=(metric != "logical_qubits"),
        )


# ============================================================
# ALGORITHM SPECIALIZATION CHARTS
# ============================================================

def create_specialization_charts(specialization):

    compiler = [
        row for row in
        specialization["compiler_specialization"]
        if int(row["optimization_level"]) == 3
    ]

    grouped_chart(
        [
            row["variant"].upper()
            for row in compiler
        ],
        {
            "Depth reduction": [
                row["depth_reduction_percent"]
                for row in compiler
            ],
            "CX reduction": [
                row["cx_reduction_percent"]
                for row in compiler
            ],
            "Qubit reduction": [
                row["qubit_reduction_percent"]
                for row in compiler
            ],
        },
        "Dedicated Inversion - Compiler Savings (L3)",
        "Resource reduction (%)",
        "compiler_specialization.png",
        percentage=True,
    )

    logical = specialization[
        "logical_specialization"
    ]

    grouped_chart(
        [
            f"{row['variant'].upper()}\n"
            f"{row['mcx_policy']}"
            for row in logical
        ],
        {
            "T-count reduction": [
                row["t_count_reduction_percent"]
                for row in logical
            ],
            "T-depth reduction": [
                row["t_depth_reduction_percent"]
                for row in logical
            ],
            "Logical qubit reduction": [
                row["logical_qubit_reduction_percent"]
                for row in logical
            ],
        },
        "Dedicated Inversion - Logical Resource Savings",
        "Resource reduction (%)",
        "logical_specialization.png",
        percentage=True,
    )


# ============================================================
# COMPOSITION PREDICTION VALIDATION
# ============================================================

def validate_t_count_predictions(logical_rows):

    def get_t_count(operation, architecture, policy):

        return int(next(
            row["t_count"]
            for row in logical_rows
            if row["operation"] == operation
            and row["architecture"] == architecture
            and row["mcx_policy"] == policy
        ))

    predictions = []

    for variant, square_arch, mul_arch, inv_arch in [
        (
            "baseline",
            "dedicated_baseline",
            "baseline",
            "arithmetic_baseline",
        ),
        (
            "rccx",
            "dedicated_rccx",
            "optimized_rccx",
            "arithmetic_rccx",
        ),
    ]:

        for policy in POLICIES:

            square_cost = 6 * get_t_count(
                "squaring", square_arch, policy
            )

            multiply_cost = 3 * get_t_count(
                "multiplication", mul_arch, policy
            )

            predicted = square_cost + multiply_cost

            measured = get_t_count(
                "inversion", inv_arch, policy
            )

            error = measured - predicted

            error_percent = (
                100 * error / predicted
            )

            row = {
                "variant": variant,
                "mcx_policy": policy,
                "squaring_t_count": square_cost,
                "multiplication_t_count": multiply_cost,
                "predicted_t_count": predicted,
                "measured_t_count": measured,
                "absolute_error": abs(error),
                "error_percent": error_percent,
                "exact_match": error == 0,
            }

            predictions.append(row)

            print(
                f"{variant:<10} | "
                f"{policy:<12} | "
                f"predicted={predicted:<7} | "
                f"measured={measured:<7} | "
                f"error={error_percent:.2f}%"
            )

    with (
        REPORT_DIR / "composition_prediction.json"
    ).open("w", encoding="utf-8") as file:

        json.dump(predictions, file, indent=2)

    grouped_chart(
        [
            f"{row['variant'].upper()}\n"
            f"{row['mcx_policy']}"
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
        "Arithmetic Inversion - Predicted vs Measured",
        "T / Tdg gates",
        "composition_prediction.png",
    )

    return predictions


# ============================================================
# MLFLOW INTEGRATION
# ============================================================

def log_to_mlflow(
    tracking_uri,
    compiler_rows,
    logical_rows,
    square_specialization,
    inversion_specialization,
    predictions,
    configuration,
):

    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    with mlflow.start_run(
        run_name="mod17_complete_finite_field_comparison"
    ):

        mlflow.log_params({
            "modulus": configuration["modulus"],
            "register_width": configuration["register_width"],
            "qiskit_version": configuration["qiskit_version"],
            "operations":
                "addition,subtraction,multiplication,"
                "squaring,inversion",
            "workload_designs": len(WORKLOADS),
            "circuit_variants": 2 * len(WORKLOADS),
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

        for operation, specialization in [
            ("squaring", square_specialization),
            ("inversion", inversion_specialization),
        ]:

            for row in specialization[
                "compiler_specialization"
            ]:

                prefix = (
                    f"specialization.{operation}."
                    f"compiler.{row['variant']}."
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
                    f"specialization.{operation}."
                    f"logical.{row['variant']}."
                    f"{row['mcx_policy']}"
                )

                for key, value in row.items():

                    if key.endswith("_percent"):

                        metrics[f"{prefix}.{key}"] = (
                            float(value)
                        )

        for row in predictions:

            prefix = (
                f"prediction.inversion."
                f"{row['variant']}."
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

        mlflow.log_metrics(metrics)

        for directory, artifact_path in [
            (
                ARITHMETIC_DIR,
                "addition_subtraction",
            ),
            (
                MULTIPLICATION_DIR,
                "multiplication",
            ),
            (
                SQUARING_DIR,
                "squaring",
            ),
            (
                INVERSION_DIR,
                "inversion",
            ),
        ]:

            mlflow.log_artifacts(
                str(directory),
                artifact_path=artifact_path,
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
        square_specialization,
        inversion_specialization,
        configuration,
    ) = load_results()

    create_compiler_charts(compiler_rows)
    create_logical_charts(logical_rows)

    create_specialization_charts(
        inversion_specialization
    )

    print("\n" + "=" * 72)
    print("COMPOSITION T-COUNT PREDICTION")
    print("=" * 72)

    predictions = validate_t_count_predictions(
        logical_rows
    )

    matches = sum(
        row["exact_match"]
        for row in predictions
    )

    print(
        f"\nExact prediction matches: "
        f"{matches}/{len(predictions)}"
    )

    print("Generated 8 comparative visualizations.")
    print(f"Output directory: {REPORT_DIR}")

    if args.log_mlflow:

        log_to_mlflow(
            args.tracking_uri,
            compiler_rows,
            logical_rows,
            square_specialization,
            inversion_specialization,
            predictions,
            configuration,
        )


if __name__ == "__main__":
    main()
