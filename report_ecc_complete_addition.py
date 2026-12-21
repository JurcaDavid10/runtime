"""Consolidated resource reporting for complete reversible ECC addition."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import mean, pstdev

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import mlflow
import numpy as np

from mlflow.tracking import MlflowClient

from benchmark_ecc_complete_addition import OUTPUT_DIR
from benchmark_modular_inversion import write_json

from profile_ecc_complete_compiler import (
    get_seed,
    compare_resources,
)


EXPERIMENT_NAME = "QARW-Elliptic-Curve-Arithmetic"
RUN_NAME = "mod17_ec_complete_addition_comparison"

ARCHITECTURES = {
    "baseline": "Baseline",
    "optimized_rccx": "RCCX-based",
}

POLICIES = {
    "ccx_chain": "CCX chain",
    "rccx_chain": "RCCX chain",
}

LEVELS = [0, 3]

COLORS = [
    "#64748b",
    "#2563eb",
    "#0d9488",
    "#d97706",
    "#9333ea",
]


def unique_index(rows, key_function, expected, label):
    indexed = {}

    for row in rows:
        key = key_function(row)

        if key in indexed:
            raise ValueError(f"Duplicate {label}: {key}")

        indexed[key] = row

    if set(indexed) != expected:
        raise ValueError(
            f"Incomplete or unexpected {label} configurations"
        )

    return indexed


def load_results(directory):
    digest = hashlib.sha256()

    def read(relative_path):
        path = directory / relative_path
        payload = path.read_bytes()

        digest.update(str(relative_path).encode())
        digest.update(payload)

        return json.loads(payload)

    compiler = read("complete_addition_resources.json")
    logical = read("complete_addition_logical_resources.json")
    predictions = read("composition_prediction.json")

    profiles = read(
        "compiler_profiles/compiler_profile_summary.json"
    )

    configuration = compiler["configuration"]

    if compiler["status"] != "complete":
        raise ValueError("Incomplete compiler dataset")

    if configuration["optimization_levels"] != LEVELS:
        raise ValueError("Unexpected optimization levels")

    seeds = configuration["seeds"]

    expected_compiler = {
        (architecture, level, seed)
        for architecture in ARCHITECTURES
        for level in LEVELS
        for seed in seeds
    }

    compiler_index = unique_index(
        compiler["results"],
        lambda row: (
            row["architecture"],
            int(row["optimization_level"]),
            get_seed(row),
        ),
        expected_compiler,
        "compiler",
    )

    expected_logical = {
        (architecture, policy)
        for architecture in ARCHITECTURES
        for policy in POLICIES
    }

    logical_index = unique_index(
        logical,
        lambda row: (
            row["architecture"],
            row["mcx_policy"],
        ),
        expected_logical,
        "logical",
    )

    prediction_index = unique_index(
        predictions,
        lambda row: (
            row["architecture"],
            row["mcx_policy"],
        ),
        expected_logical,
        "prediction",
    )

    for key, prediction in prediction_index.items():
        measured = logical_index[key]["t_count"]

        if (
            not prediction["exact_match"]
            or prediction["measured_t_count"] != measured
            or prediction["predicted_t_count"] != measured
        ):
            raise ValueError(
                f"Invalid composition prediction: {key}"
            )

    expected_profiles = {
        (architecture, level, 42)
        for architecture in ARCHITECTURES
        for level in LEVELS
    }

    profile_index = unique_index(
        profiles,
        lambda row: (
            row["architecture"],
            row["optimization_level"],
            row["seed"],
        ),
        expected_profiles,
        "compiler profile",
    )

    reference_hash = hashlib.sha256(
        (
            directory / "complete_addition_resources.json"
        ).read_bytes()
    ).hexdigest()

    pass_summaries = {}

    for key, profile in profile_index.items():
        architecture, level, seed = key

        if (
            not profile["resource_match"]
            or profile["reference_sha256"] != reference_hash
        ):
            raise ValueError(
                f"Invalid compiler profile: {key}"
            )

        compare_resources(
            profile,
            compiler_index[key],
        )

        path = (
            Path("compiler_profiles")
            / f"{architecture}_L{level}_seed{seed}"
            / "compiler_bottlenecks"
            / "summary.json"
        )

        summary = read(path)

        if summary["pass_count"] != profile["pass_count"]:
            raise ValueError(
                f"Pass-count mismatch for {key}"
            )

        pass_summaries[key] = summary

    return {
        "configuration": configuration,
        "compiler": compiler_index,
        "logical": logical_index,
        "predictions": prediction_index,
        "profiles": profile_index,
        "pass_summaries": pass_summaries,
        "dataset_sha256": digest.hexdigest(),
    }


def save_figure(fig, directory, filename):
    fig.tight_layout()

    fig.savefig(
        directory / filename,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


def grouped_chart(
    directory,
    labels,
    series,
    title,
    ylabel,
    filename,
    decimals=0,
):
    x = np.arange(len(labels))
    width = 0.8 / len(series)

    fig, ax = plt.subplots(figsize=(12, 6))

    maximum = max(
        max(values)
        for values in series.values()
    )

    for index, (name, values) in enumerate(series.items()):
        offset = (
            index - (len(series) - 1) / 2
        ) * width

        bars = ax.bar(
            x + offset,
            values,
            width,
            label=name,
            color=COLORS[index],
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

    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.set_xticks(x, labels)

    ax.set_ylim(
        0,
        maximum * 1.28 if maximum else 1,
    )

    ax.legend()
    ax.grid(axis="y", alpha=0.25)

    save_figure(
        fig,
        directory,
        filename,
    )


def compiler_values(results, architecture, level, field):
    return [
        row[field]
        for (arch, opt, _), row
        in results["compiler"].items()
        if arch == architecture and opt == level
    ]


def create_visualizations(results, directory):
    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Compiler resource comparison.
    compiler_metrics = [
        (
            "compiled_depth",
            "Compiled circuit depth",
            "Circuit depth",
            "compiled_depth.png",
            0,
        ),
        (
            "cx_count",
            "Compiled CX gate count",
            "CX gates",
            "compiled_cx_count.png",
            0,
        ),
        (
            "transpilation_seconds",
            "Mean unprofiled transpilation time",
            "Time (seconds)",
            "compiler_runtime.png",
            2,
        ),
    ]

    for field, title, ylabel, filename, decimals in compiler_metrics:
        series = {
            label: [
                mean(
                    compiler_values(
                        results,
                        architecture,
                        level,
                        field,
                    )
                )
                for level in LEVELS
            ]
            for architecture, label
            in ARCHITECTURES.items()
        }

        grouped_chart(
            directory,
            ["L0", "L3"],
            series,
            title,
            ylabel,
            filename,
            decimals,
        )

    # Fault-tolerant logical resource comparison.
    for field, title, ylabel, filename in [
        (
            "t_count",
            "Logical T-count",
            "T gates",
            "logical_t_count.png",
        ),
        (
            "t_depth",
            "Logical T-depth",
            "T-depth",
            "logical_t_depth.png",
        ),
        (
            "logical_qubits",
            "Logical qubit requirements",
            "Logical qubits",
            "logical_qubits.png",
        ),
    ]:
        series = {
            label: [
                results["logical"][
                    (architecture, policy)
                ][field]
                for policy in POLICIES
            ]
            for architecture, label
            in ARCHITECTURES.items()
        }

        grouped_chart(
            directory,
            list(POLICIES.values()),
            series,
            title,
            ylabel,
            filename,
        )

    logical_keys = [
        (architecture, policy)
        for architecture in ARCHITECTURES
        for policy in POLICIES
    ]

    logical_labels = [
        f"{ARCHITECTURES[architecture]}\n{POLICIES[policy]}"
        for architecture, policy in logical_keys
    ]

    predictions = [
        results["predictions"][key]
        for key in logical_keys
    ]

    # Compositional prediction comparison.
    grouped_chart(
        directory,
        logical_labels,
        {
            "Predicted": [
                row["predicted_t_count"]
                for row in predictions
            ],
            "Measured": [
                row["measured_t_count"]
                for row in predictions
            ],
        },
        "Compositional T-count prediction — 4 exact matches",
        "T gates",
        "composition_prediction.png",
    )

    # Component contributions.
    fig, ax = plt.subplots(figsize=(12, 6))

    components = [
        ("ec_point_addition", "Point addition"),
        ("ec_point_doubling", "Point doubling"),
        ("case_selection", "Case selection"),
        ("controlled_output_copy", "Output copying"),
        ("infinity_output", "Infinity output"),
    ]

    x = np.arange(len(predictions))
    bottom = np.zeros(len(predictions))
    overhead = np.zeros(len(predictions))

    for index, (operation, label) in enumerate(components):
        values = np.array([
            next(
                item["contribution_percent"]
                for item in row["component_contributions"]
                if item["operation"] == operation
            )
            for row in predictions
        ])

        ax.bar(
            x,
            values,
            bottom=bottom,
            label=label,
            color=COLORS[index],
        )

        for position, value in enumerate(values):
            if value >= 10:
                ax.text(
                    position,
                    bottom[position] + value / 2,
                    f"{value:.2f}%",
                    ha="center",
                    va="center",
                    color="white",
                    fontweight="bold",
                )

        if index >= 2:
            overhead += values

        bottom += values

    for position, value in enumerate(overhead):
        ax.text(
            position,
            102,
            f"Overhead: {value:.3f}%",
            ha="center",
            fontsize=9,
        )

    ax.set_ylim(0, 110)
    ax.set_ylabel("Share of logical T-count (%)")
    ax.set_xticks(x, logical_labels)
    ax.set_title("Component resource contributions")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.25),
              ncol=3)

    save_figure(
        fig,
        directory,
        "component_contributions.png",
    )

    profile_keys = [
        (architecture, level, 42)
        for architecture in ARCHITECTURES
        for level in LEVELS
    ]

    profile_labels = [
        f"{ARCHITECTURES[architecture]}\nL{level}"
        for architecture, level, _ in profile_keys
    ]

    profile_rows = [
        results["profiles"][key]
        for key in profile_keys
    ]

    grouped_chart(
        directory,
        ["L0", "L3"],
        {
            label: [
                results["profiles"][
                    (architecture, level, 42)
                ]["pass_count"]
                for level in LEVELS
            ]
            for architecture, label
            in ARCHITECTURES.items()
        },
        "Recorded compiler-pass count",
        "Number of passes",
        "compiler_pass_counts.png",
    )

    grouped_chart(
        directory,
        profile_labels,
        {
            "Unprofiled wall time": [
                row["reference_transpilation_seconds"]
                for row in profile_rows
            ],
            "Recorded pass time": [
                row["recorded_pass_time_s"]
                for row in profile_rows
            ],
            "Profiled wall time": [
                row["profiled_transpilation_seconds"]
                for row in profile_rows
            ],
        },
        "Compiler instrumentation overhead",
        "Time (seconds)",
        "compiler_profiling_overhead.png",
        2,
    )

    # Compiler stage runtime shares.
    stage_names = sorted({
        stage["stage"]
        for summary in results["pass_summaries"].values()
        for stage in summary["stage_summaries"]
    })

    fig, ax = plt.subplots(figsize=(12, 6))

    bottom = np.zeros(len(profile_keys))

    for stage_name in stage_names:
        values = np.array([
            next(
                (
                    stage["time_share_pct"]
                    for stage in results["pass_summaries"][
                        key
                    ]["stage_summaries"]
                    if stage["stage"] == stage_name
                ),
                0.0,
            )
            for key in profile_keys
        ])

        ax.bar(
            np.arange(len(profile_keys)),
            values,
            bottom=bottom,
            label=stage_name,
        )

        bottom += values

    ax.set_ylim(0, 105)
    ax.set_xticks(
        np.arange(len(profile_keys)),
        profile_labels,
    )

    ax.set_ylabel("Recorded pass time share (%)")
    ax.set_title("Runtime distribution across compiler stages")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.25),
              ncol=3)

    save_figure(
        fig,
        directory,
        "compiler_stage_share.png",
    )

    # Slowest individual compiler passes.
    fig, axes = plt.subplots(
        2,
        2,
        figsize=(15, 9),
    )

    for ax, key, label in zip(
        axes.flat,
        profile_keys,
        profile_labels,
    ):
        passes = results["pass_summaries"][
            key
        ]["top_slowest_passes"]

        names = [
            f"{row['pass_name']} #{row['pass_index']}"
            for row in passes
        ]

        durations = [
            row["duration_s"]
            for row in passes
        ]

        bars = ax.barh(
            names,
            durations,
            color="#2563eb",
        )

        ax.bar_label(
            bars,
            fmt="%.2f",
            padding=3,
            fontsize=8,
        )

        ax.set_xlim(
            0,
            max(durations) * 1.25 if durations else 1,
        )

        ax.invert_yaxis()
        ax.set_title(label.replace("\n", " - "))
        ax.set_xlabel("Recorded time (seconds)")
        ax.grid(axis="x", alpha=0.2)

    save_figure(
        fig,
        directory,
        "slowest_compiler_passes.png",
    )


def collect_metrics(results):
    metrics = {
        "compiler_run_count": len(results["compiler"]),
        "logical_configuration_count": len(results["logical"]),
        "compiler_profile_count": len(results["profiles"]),

        "prediction_exact_matches": sum(
            row["exact_match"]
            for row in results["predictions"].values()
        ),

        "prediction_max_absolute_error": max(
            row["absolute_error"]
            for row in results["predictions"].values()
        ),
    }

    for architecture in ARCHITECTURES:
        for level in LEVELS:
            prefix = f"{architecture}.L{level}"

            for field in (
                "compiled_depth",
                "cx_count",
                "compiled_qubits",
                "transpilation_seconds",
            ):
                values = compiler_values(
                    results,
                    architecture,
                    level,
                    field,
                )

                metrics[f"{prefix}.{field}_mean"] = mean(values)

                metrics[f"{prefix}.{field}_std"] = (
                    pstdev(values)
                )

            profile = results["profiles"][
                (architecture, level, 42)
            ]

            for field in (
                "pass_count",
                "recorded_pass_time_s",
                "profiled_transpilation_seconds",
                "slowest_pass_time_s",
                "dominant_stage_share_pct",
            ):
                metrics[f"{prefix}.profile.{field}"] = (
                    profile[field]
                )

        for policy in POLICIES:
            prefix = f"{architecture}.{policy}"

            logical = results["logical"][
                (architecture, policy)
            ]

            prediction = results["predictions"][
                (architecture, policy)
            ]

            for field in (
                "logical_qubits",
                "t_count",
                "t_depth",
            ):
                metrics[f"{prefix}.{field}"] = logical[field]

            metrics[f"{prefix}.predicted_t_count"] = (
                prediction["predicted_t_count"]
            )

    return metrics


def log_to_mlflow(
    tracking_uri,
    directory,
    results,
    metrics,
):
    mlflow.set_tracking_uri(tracking_uri)

    experiment = mlflow.set_experiment(
        EXPERIMENT_NAME
    )

    client = MlflowClient(
        tracking_uri=tracking_uri
    )

    fingerprint = results["dataset_sha256"]

    existing = client.search_runs(
        [experiment.experiment_id],
        filter_string=(
            f"tags.dataset_sha256 = '{fingerprint}' "
            "AND tags.report_type = 'complete_ecc_comparison'"
        ),
    )

    for run in existing:
        if run.info.status == "FINISHED":
            print(
                "Dataset already published:",
                run.info.run_id,
            )
            return

    configuration = results["configuration"]

    with mlflow.start_run(
        run_name=RUN_NAME
    ) as run:
        mlflow.set_tags({
            "milestone": "8.3.3",
            "report_type": "complete_ecc_comparison",
            "dataset_sha256": fingerprint,
        })

        mlflow.log_params({
            "operation": configuration["operation"],
            "modulus": configuration["modulus"],
            "curve_a": configuration["curve_a"],
            "curve_b": configuration["curve_b"],
            "group_order": configuration["group_order"],
            "point_register_width":
                configuration["point_register_width"],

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

            "validated_ordered_point_pairs":
                configuration["validated_ordered_point_pairs"],

            "composition_strategy":
                configuration["composition_strategy"],

            "output_operation":
                configuration["output_operation"],

            "compiler_profile_seed": 42,
        })

        mlflow.log_metrics(metrics)

        mlflow.log_dict(
            {
                str(key): row["mlflow_run_id"]
                for key, row in results["profiles"].items()
            },
            "compiler_profile_run_ids.json",
        )

        mlflow.log_artifacts(
            str(directory),
            artifact_path="ec_complete_addition",
        )

        print(f"Logged {len(metrics)} metrics.")
        print("MLflow run ID:", run.info.run_id)


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input-dir",
        type=Path,
        default=OUTPUT_DIR,
    )

    parser.add_argument(
        "--log-mlflow",
        action="store_true",
    )

    parser.add_argument(
        "--tracking-uri",
        default="http://127.0.0.1:5000",
    )

    args = parser.parse_args()

    results = load_results(args.input_dir)

    report_dir = (
        args.input_dir / "comparison_reports"
    )

    create_visualizations(
        results,
        report_dir,
    )

    metrics = collect_metrics(results)

    write_json(
        report_dir / "summary_metrics.json",
        metrics,
    )

    figures = list(report_dir.glob("*.png"))

    print("Validated compiler runs:", len(results["compiler"]))
    print("Validated logical configurations:", len(results["logical"]))
    print("Validated predictions:", len(results["predictions"]))
    print("Validated compiler profiles:", len(results["profiles"]))
    print("Generated visualizations:", len(figures))
    print("Dataset SHA-256:", results["dataset_sha256"])
    print("Reports:", report_dir)

    if args.log_mlflow:
        log_to_mlflow(
            args.tracking_uri,
            args.input_dir,
            results,
            metrics,
        )


if __name__ == "__main__":
    main()
