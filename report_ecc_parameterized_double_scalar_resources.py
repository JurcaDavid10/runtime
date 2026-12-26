"""Reproducible comparative reports for parameterized ECC double-scalar resources."""

import argparse
import json

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from benchmark_ecc_parameterized_double_scalar_multiplication import (
    DEFAULT_OUTPUT_DIRECTORY,
    COMPARISON_DATASETS,
)

from benchmark_ecc_parameterized_scalar_multiplication import (
    require,
    verify_hash,
    sha256_file,
    relative_path,
    write_json,
    write_csv,
)

from report_ecc_parameterized_scalar_resources import (
    ARCHITECTURES,
    COMPOSITIONS,
    COLORS,
    LINESTYLES,
    curve_key,
    curve_label,
    save_figure,
    plot_curve_metric,
)


ROOT = Path(__file__).resolve().parent

SOURCE_DIRECTORY = DEFAULT_OUTPUT_DIRECTORY

REPORT_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_double_scalar_multiplication"
    / "comparison_reports"
)

FIGURES = (
    "full_width_qubit_scaling.png",
    "full_width_source_operation_scaling.png",
    "fixed_width_source_operation_scaling.png",
    "symmetric_scalar_width_scaling.png",
    "shared_workspace_scaling.png",
    "composition_savings.png",
    "identity_stage_optimization.png",
)


def load_verified_source(
    directory=SOURCE_DIRECTORY,
):
    directory = Path(directory).resolve()

    manifest_path = directory / "experiment_manifest.json"

    manifest = json.loads(
        manifest_path.read_text()
    )

    require(
        manifest["schema_version"] == 1,
        "Unsupported double-scalar source schema",
    )

    require(
        manifest["experiment"]
        == "ecc_parameterized_double_scalar_multiplication",
        "Unexpected source experiment",
    )

    for section in (
        "source_sha256",
        "input_sha256",
        "output_sha256",
    ):
        for filename, expected in manifest[section].items():
            path = (
                directory / filename
                if section == "output_sha256"
                else ROOT / filename
            )

            verify_hash(path, expected)

    rows = json.loads(
        (directory / "double_scalar_resources.json").read_text()
    )

    require(
        len(rows) == manifest["configuration_count"],
        "Double-scalar configuration count mismatch",
    )

    for row in rows:
        require(
            sum(row["operation_counts"].values())
            == row["expanded_source_operations"],
            "Expanded source operation count mismatch",
        )

        require(
            row["k_source_operations"]
            + row["ell_source_operations"]
            == row["expanded_source_operations"],
            "Double-scalar component accounting mismatch",
        )

        require(
            row["separate_workspace_num_qubits"]
            - row["num_qubits"]
            == row["workspace_qubits_saved"],
            "Workspace savings mismatch",
        )

    datasets = {
        "double_scalar_resources": rows,
    }

    comparison_total = 0

    for name in COMPARISON_DATASETS:
        comparisons = json.loads(
            (directory / f"{name}.json").read_text()
        )

        require(
            len(comparisons)
            == manifest["comparison_counts"][name],
            f"Comparison count mismatch: {name}",
        )

        datasets[name] = comparisons

        comparison_total += len(comparisons)

    require(
        comparison_total == manifest["comparison_count"],
        "Total comparison count mismatch",
    )

    input_hashes = dict(
        manifest["input_sha256"]
    )

    input_hashes[
        relative_path(manifest_path)
    ] = sha256_file(manifest_path)

    for filename, digest in manifest["output_sha256"].items():
        input_hashes[
            relative_path(directory / filename)
        ] = digest

    return datasets, manifest, input_hashes


def full_width_resources(rows):
    selected = [
        row
        for row in rows
        if (
            row["base_case"] == "same_subgroup"
            and row["stage_policy"] == "skip_identity"
            and row["k_bits"] == row["full_k_width"]
            and row["ell_bits"] == row["full_ell_width"]
        )
    ]

    return sorted(
        selected,
        key=lambda row: (
            curve_key(row),
            row["architecture"],
            row["composition"],
        ),
    )


def fixed_width_resources(rows, width=4):
    selected = [
        row
        for row in rows
        if (
            row["base_case"] == "same_subgroup"
            and row["stage_policy"] == "dense"
            and row["k_bits"] == width
            and row["ell_bits"] == width
        )
    ]

    return sorted(
        selected,
        key=lambda row: (
            curve_key(row),
            row["architecture"],
            row["composition"],
        ),
    )


def build_summary(datasets):
    rows = datasets["double_scalar_resources"]

    policies = datasets["stage_policy_comparisons"]

    compositions = datasets[
        "double_scalar_composition_comparisons"
    ]

    workspaces = datasets["workspace_comparisons"]

    full = full_width_resources(rows)

    fixed = fixed_width_resources(rows)

    largest_modulus = max(
        row["modulus"]
        for row in rows
    )

    best_policy = max(
        policies,
        key=lambda row: row[
            "source_operation_reduction_percent"
        ],
    )

    best_composition = max(
        compositions,
        key=lambda row: row[
            "source_operation_reduction_percent"
        ],
    )

    best_workspace = max(
        workspaces,
        key=lambda row: row[
            "qubit_reduction_percent"
        ],
    )

    return {
        "configuration_count": len(rows),

        "comparison_count": sum(
            len(datasets[name])
            for name in COMPARISON_DATASETS
        ),

        "comparison_counts": {
            name: len(datasets[name])
            for name in COMPARISON_DATASETS
        },

        "curve_count": len({
            curve_key(row)
            for row in rows
        }),

        "field_moduli": sorted({
            row["modulus"]
            for row in rows
        }),

        "base_cases": sorted({
            row["base_case"]
            for row in rows
        }),

        "scalar_width_pairs": [
            list(pair)
            for pair in sorted({
                (
                    row["k_bits"],
                    row["ell_bits"],
                )
                for row in rows
            })
        ],

        "full_width_configuration_count": len(full),

        "fixed_width_configuration_count": len(fixed),

        "minimum_qubits": min(
            row["num_qubits"]
            for row in rows
        ),

        "maximum_qubits": max(
            row["num_qubits"]
            for row in rows
        ),

        "maximum_source_operations": max(
            row["expanded_source_operations"]
            for row in rows
        ),

        "minimum_workspace_qubits_saved": min(
            row["qubits_saved"]
            for row in workspaces
        ),

        "maximum_workspace_qubits_saved": max(
            row["qubits_saved"]
            for row in workspaces
        ),

        "maximum_workspace_reduction_percent": (
            best_workspace["qubit_reduction_percent"]
        ),

        "maximum_composition_reduction_percent": (
            best_composition[
                "source_operation_reduction_percent"
            ]
        ),

        "maximum_identity_stage_reduction_percent": (
            best_policy[
                "source_operation_reduction_percent"
            ]
        ),

        "best_workspace_comparison": best_workspace,

        "best_composition_comparison": best_composition,

        "best_identity_stage_comparison": best_policy,

        "largest_field_modulus": largest_modulus,

        "largest_field_full_width_resources": [
            row
            for row in full
            if row["modulus"] == largest_modulus
        ],
    }


def plot_symmetric_width_scaling(rows, path):
    largest_modulus = max(
        row["modulus"]
        for row in rows
    )

    selected = [
        row
        for row in rows
        if (
            row["modulus"] == largest_modulus
            and row["base_case"] == "same_subgroup"
            and row["stage_policy"] == "skip_identity"
            and row["k_bits"] == row["ell_bits"]
        )
    ]

    fig, ax = plt.subplots(
        figsize=(10, 5.5)
    )

    for architecture in ARCHITECTURES:
        for composition in COMPOSITIONS:
            series = sorted(
                (
                    row
                    for row in selected
                    if (
                        row["architecture"] == architecture
                        and row["composition"] == composition
                    )
                ),
                key=lambda row: row["k_bits"],
            )

            ax.plot(
                [row["k_bits"] for row in series],
                [
                    row["expanded_source_operations"]
                    for row in series
                ],
                marker="o",
                color=COLORS[architecture],
                linestyle=LINESTYLES[composition],
                linewidth=2,
                label=f"{architecture} / {composition}",
            )

    ax.set_xlabel(
        "Bits per scalar register (equal-width registers)"
    )

    ax.set_ylabel("Expanded source operations")

    ax.set_title(
        f"Double-scalar width scaling at p={largest_modulus}"
    )

    ax.grid(axis="y", alpha=0.25)

    ax.legend(fontsize=8)

    ax.ticklabel_format(
        axis="y",
        style="sci",
        scilimits=(0, 0),
    )

    save_figure(fig, path)


def plot_shared_workspace_scaling(full_width, path):
    selected = [
        row
        for row in full_width
        if row["composition"] == "controlled_copy"
    ]

    keys = sorted({
        curve_key(row)
        for row in selected
    })

    x = list(range(len(keys)))

    fig, axes = plt.subplots(
        2,
        1,
        figsize=(11, 8),
        sharex=True,
    )

    for architecture in ARCHITECTURES:
        indexed = {
            curve_key(row): row
            for row in selected
            if row["architecture"] == architecture
        }

        require(
            set(indexed) == set(keys),
            "Incomplete shared-workspace plotting grid",
        )

        for metric, label, linestyle in (
            (
                "separate_workspace_num_qubits",
                "separate",
                "--",
            ),
            (
                "num_qubits",
                "shared",
                "-",
            ),
        ):
            axes[0].plot(
                x,
                [indexed[key][metric] for key in keys],
                marker="o",
                color=COLORS[architecture],
                linestyle=linestyle,
                linewidth=2,
                label=f"{architecture} / {label}",
            )

        axes[1].plot(
            x,
            [
                indexed[key]["workspace_qubits_saved"]
                for key in keys
            ],
            marker="o",
            color=COLORS[architecture],
            linewidth=2,
            label=architecture,
        )

    axes[0].set_title(
        "Shared versus separate temporary workspace "
        "(controlled-copy, full widths)"
    )

    axes[0].set_ylabel("Circuit qubits")

    axes[1].set_ylabel("Qubits saved")

    axes[1].set_xticks(
        x,
        [
            curve_label(key)
            for key in keys
        ],
    )

    axes[1].set_xlabel(
        "Field modulus p and curve coefficients (a,b)"
    )

    for ax in axes:
        ax.grid(axis="y", alpha=0.25)

        ax.legend(fontsize=8)

    save_figure(fig, path)


def plot_composition_savings(comparisons, path):
    selected = [
        row
        for row in comparisons
        if (
            row["base_case"] == "same_subgroup"
            and row["stage_policy"] == "skip_identity"
            and row["k_bits"] == row["full_k_width"]
            and row["ell_bits"] == row["full_ell_width"]
        )
    ]

    keys = sorted({
        curve_key(row)
        for row in selected
    })

    x = list(range(len(keys)))

    fig, axes = plt.subplots(
        2,
        1,
        figsize=(11, 8),
        sharex=True,
    )

    for ax, metric, ylabel in (
        (
            axes[0],
            "qubits_saved",
            "Qubits saved",
        ),
        (
            axes[1],
            "source_operation_reduction_percent",
            "Source operations saved (%)",
        ),
    ):
        for architecture in ARCHITECTURES:
            indexed = {
                curve_key(row): row[metric]
                for row in selected
                if row["architecture"] == architecture
            }

            require(
                set(indexed) == set(keys),
                "Incomplete composition comparison grid",
            )

            ax.plot(
                x,
                [indexed[key] for key in keys],
                color=COLORS[architecture],
                marker=(
                    "o"
                    if architecture == "exact_mcx"
                    else "s"
                ),
                label=architecture,
            )

        ax.set_ylabel(ylabel)

        ax.grid(axis="y", alpha=0.25)

        ax.legend()

    axes[0].set_title(
        "Controlled-copy savings at full double-scalar widths"
    )

    axes[1].set_ylim(0, 55)

    axes[1].set_xticks(
        x,
        [
            curve_label(key)
            for key in keys
        ],
    )

    axes[1].set_xlabel(
        "Field modulus p and curve coefficients (a,b)"
    )

    save_figure(fig, path)


def plot_identity_optimization(comparisons, path):
    selected = sorted(
        (
            row
            for row in comparisons
            if (
                row["base_case"] == "order_two_infinity"
                and row["architecture"] == "exact_mcx"
                and row["composition"] == "controlled_copy"
                and row["k_bits"] == row["ell_bits"]
            )
        ),
        key=lambda row: row["total_scalar_bits"],
    )

    require(
        bool(selected),
        "Missing identity optimization comparisons",
    )

    widths = [
        row["total_scalar_bits"]
        for row in selected
    ]

    fig, axes = plt.subplots(
        2,
        1,
        figsize=(9, 8),
        sharex=True,
    )

    axes[0].plot(
        widths,
        [
            row["dense_source_operations"]
            for row in selected
        ],
        marker="o",
        color="#dc2626",
        linewidth=2,
        label="Dense",
    )

    axes[0].plot(
        widths,
        [
            row["skip_identity_source_operations"]
            for row in selected
        ],
        marker="s",
        color="#16a34a",
        linewidth=2,
        label="Skip identity",
    )

    axes[0].set_title(
        "Identity-stage elimination: order-two/infinity workload"
    )

    axes[0].set_ylabel(
        "Expanded source operations"
    )

    axes[0].legend()

    axes[1].plot(
        widths,
        [
            row["source_operation_reduction_percent"]
            for row in selected
        ],
        marker="o",
        color="#16a34a",
        linewidth=2,
    )

    axes[1].set_ylabel(
        "Source operation reduction (%)"
    )

    axes[1].set_xlabel(
        "Total scalar bits (equal-width registers)"
    )

    axes[1].set_xticks(widths)

    axes[1].set_ylim(0, 100)

    for ax in axes:
        ax.grid(axis="y", alpha=0.25)

    save_figure(fig, path)


def write_markdown_report(path, summary):
    lines = [
        "# Parameterized ECC double-scalar multiplication",
        "",
        "## Experimental scope",
        "",
        f"- Curve configurations: {summary['curve_count']}.",
        (
            "- Resource configurations: "
            f"{summary['configuration_count']}."
        ),
        (
            "- Optimization comparisons: "
            f"{summary['comparison_count']}."
        ),
        "- Architectures: exact_mcx and clean_rccx.",
        "- Compositions: candidate_copy and controlled_copy.",
        "- Stage policies: dense and skip_identity.",
        "- Inversion schedule: factorized.",
        (
            "- Workloads: synthetic same-subgroup, "
            "mixed-order and order-two/infinity."
        ),
        "",
        "## Resource ranges",
        "",
        (
            f"- Qubits: {summary['minimum_qubits']}–"
            f"{summary['maximum_qubits']}."
        ),
        (
            "- Maximum expanded source operations: "
            f"{summary['maximum_source_operations']:,}."
        ),
        "",
        "## Workspace optimization",
        "",
        (
            "- Workspace qubits saved: "
            f"{summary['minimum_workspace_qubits_saved']}–"
            f"{summary['maximum_workspace_qubits_saved']}."
        ),
        (
            "- Maximum workspace qubit reduction: "
            f"{summary['maximum_workspace_reduction_percent']:.6f}%."
        ),
        (
            "- The comparison baseline uses one common "
            "accumulator but separate temporary workspaces."
        ),
        (
            "- Expanded source operation counts are unchanged "
            "between these workspace allocations."
        ),
        "",
        "## Composition and identity-stage optimization",
        "",
        (
            "- Maximum controlled-copy source reduction: "
            f"{summary['maximum_composition_reduction_percent']:.6f}%."
        ),
        (
            "- Maximum identity-stage source reduction: "
            f"{summary['maximum_identity_stage_reduction_percent']:.6f}%."
        ),
        (
            "- The identity optimization maximum is obtained "
            "using a deliberately selected exceptional workload."
        ),
        "",
        "## Largest-field full-width results",
        "",
        (
            "| Architecture | Composition | k bits | ell bits | "
            "Shared qubits | Separate qubits | Qubits saved | "
            "Source operations | Depth upper bound |"
        ),
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for row in summary[
        "largest_field_full_width_resources"
    ]:
        lines.append(
            f"| {row['architecture']} "
            f"| {row['composition']} "
            f"| {row['k_bits']} "
            f"| {row['ell_bits']} "
            f"| {row['num_qubits']} "
            f"| {row['separate_workspace_num_qubits']} "
            f"| {row['workspace_qubits_saved']} "
            f"| {row['expanded_source_operations']:,} "
            f"| {row['expanded_source_depth_upper_bound']:,} |"
        )

    lines.extend([
        "",
        "## Methodology and limitations",
        "",
        (
            "- All double-scalar source counts are derived "
            "from verified controlled-translation resources."
        ),
        (
            "- Selected small-field constructions have been "
            "independently expanded for accounting validation."
        ),
        (
            "- The separate-workspace baseline was explicitly "
            "constructed for selected small-field configurations."
        ),
        (
            "- Derived source depths are conservative upper "
            "bounds rather than exact transpiled depths."
        ),
        (
            "- Source operation counts across distinct "
            "architectures are not normalized logical costs."
        ),
        (
            "- Same-subgroup base-point pairs are generated "
            "using known classical multipliers."
        ),
        (
            "- Identity skipping uses known classical addends, "
            "not quantum scalar values."
        ),
        "- Toy prime-field curves only.",
        "- No Clifford-T synthesis or hardware routing.",
        "- No physical fault-tolerant resource estimation.",
        "- No extrapolation to production cryptographic curves.",
        "",
        "## Visualizations",
        "",
    ])

    for filename in FIGURES:
        lines.append(
            f"![{filename}]({filename})"
        )

        lines.append("")

    Path(path).write_text(
        "\n".join(lines).rstrip() + "\n"
    )


def generate_report(
    output_directory=REPORT_DIRECTORY,
    source_directory=SOURCE_DIRECTORY,
):
    datasets, source_manifest, input_hashes = (
        load_verified_source(source_directory)
    )

    output_directory = Path(output_directory)

    output_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    rows = datasets["double_scalar_resources"]

    full = full_width_resources(rows)

    fixed = fixed_width_resources(rows, width=4)

    require(
        len(full) == 40,
        "Unexpected full-width configuration count",
    )

    require(
        len(fixed) == 40,
        "Unexpected fixed-width configuration count",
    )

    summary = build_summary(datasets)

    write_json(
        output_directory / "full_width_resources.json",
        full,
    )

    write_csv(
        output_directory / "full_width_resources.csv",
        full,
    )

    write_json(
        output_directory / "fixed_width_resources.json",
        fixed,
    )

    write_csv(
        output_directory / "fixed_width_resources.csv",
        fixed,
    )

    write_json(
        output_directory / "summary_metrics.json",
        summary,
    )

    plot_curve_metric(
        full,
        "num_qubits",
        "Circuit qubits",
        "Full-width ECC double-scalar multiplication",
        output_directory / FIGURES[0],
    )

    plot_curve_metric(
        full,
        "expanded_source_operations",
        "Expanded source operations (log scale)",
        "Full-width double-scalar operation scaling",
        output_directory / FIGURES[1],
        log_scale=True,
    )

    plot_curve_metric(
        fixed,
        "expanded_source_operations",
        "Expanded source operations (log scale)",
        "Field scaling with two four-bit dense scalars",
        output_directory / FIGURES[2],
        log_scale=True,
    )

    plot_symmetric_width_scaling(
        rows,
        output_directory / FIGURES[3],
    )

    plot_shared_workspace_scaling(
        full,
        output_directory / FIGURES[4],
    )

    plot_composition_savings(
        datasets["double_scalar_composition_comparisons"],
        output_directory / FIGURES[5],
    )

    plot_identity_optimization(
        datasets["stage_policy_comparisons"],
        output_directory / FIGURES[6],
    )

    report_filename = (
        "parameterized_double_scalar_resource_report.md"
    )

    write_markdown_report(
        output_directory / report_filename,
        summary,
    )

    filenames = (
        "full_width_resources.json",
        "full_width_resources.csv",
        "fixed_width_resources.json",
        "fixed_width_resources.csv",
        "summary_metrics.json",
        report_filename,
        *FIGURES,
    )

    source_hashes = dict(
        source_manifest["source_sha256"]
    )

    for filename in (
        "report_ecc_parameterized_scalar_resources.py",
        "report_ecc_parameterized_double_scalar_resources.py",
    ):
        source_hashes[filename] = sha256_file(
            ROOT / filename
        )

    manifest = {
        "schema_version": 1,

        "experiment": (
            "ecc_parameterized_double_scalar_resource_report"
        ),

        "resource_scope": (
            "source_level_comparative_report"
        ),

        "matplotlib_version": matplotlib.__version__,

        "configuration_count": summary["configuration_count"],

        "comparison_count": summary["comparison_count"],

        "full_width_configuration_count": len(full),

        "fixed_width_configuration_count": len(fixed),

        "figure_count": len(FIGURES),

        "source_sha256": source_hashes,

        "input_sha256": input_hashes,

        "output_sha256": {
            filename: sha256_file(
                output_directory / filename
            )
            for filename in filenames
        },
    }

    write_json(
        output_directory / "report_manifest.json",
        manifest,
    )

    return manifest


def main():
    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--source-dir",
        type=Path,
        default=SOURCE_DIRECTORY,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPORT_DIRECTORY,
    )

    args = parser.parse_args()

    manifest = generate_report(
        args.output_dir,
        args.source_dir,
    )

    print("=== PARAMETERIZED DOUBLE-SCALAR REPORT ===")

    for key in (
        "configuration_count",
        "comparison_count",
        "full_width_configuration_count",
        "fixed_width_configuration_count",
        "figure_count",
    ):
        print(f"{key}: {manifest[key]}")

    print(
        "Verified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print(f"Output directory: {args.output_dir}")

    print(
        "PASS: Comparative double-scalar resource report generated."
    )


if __name__ == "__main__":
    main()