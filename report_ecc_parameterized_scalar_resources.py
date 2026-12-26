"""Reproducible comparative reports for parameterized ECC scalar resources."""

import argparse
import json

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from benchmark_ecc_parameterized_scalar_multiplication import (
    DEFAULT_OUTPUT_DIRECTORY,
    PRIMARY_DATASETS,
    COMPARISON_DATASETS,
    require,
    sha256_file,
    write_csv,
    write_json,
)


ROOT = Path(__file__).resolve().parent

SOURCE_DIRECTORY = DEFAULT_OUTPUT_DIRECTORY

REPORT_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_scalar_multiplication"
    / "comparison_reports"
)

ARCHITECTURES = (
    "exact_mcx",
    "clean_rccx",
)

COMPOSITIONS = (
    "candidate_copy",
    "controlled_copy",
)

FIGURES = (
    "full_width_qubit_scaling.png",
    "full_width_source_operation_scaling.png",
    "fixed_width_source_operation_scaling.png",
    "scalar_width_scaling.png",
    "composition_savings.png",
    "identity_stage_optimization.png",
)

COLORS = {
    "exact_mcx": "#2563eb",
    "clean_rccx": "#d97706",
}

LINESTYLES = {
    "candidate_copy": "--",
    "controlled_copy": "-",
}


def curve_key(row):
    return (
        row["modulus"],
        row["curve_a"],
        row["curve_b"],
    )


def verify_hash(path, expected):
    require(
        Path(path).is_file(),
        f"Missing required file: {path}",
    )

    require(
        sha256_file(path) == expected,
        f"SHA-256 mismatch: {path}",
    )


def path_key(path):
    path = Path(path).resolve()

    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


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
        "Unsupported source manifest schema",
    )

    require(
        manifest["experiment"]
        == "ecc_parameterized_scalar_multiplication",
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

    datasets = {}

    for name in (
        PRIMARY_DATASETS + COMPARISON_DATASETS
    ):
        rows = json.loads(
            (directory / f"{name}.json").read_text()
        )

        counts = (
            manifest["configuration_counts"]
            if name in PRIMARY_DATASETS
            else manifest["comparison_counts"]
        )

        require(
            len(rows) == counts[name],
            f"Dataset row count mismatch: {name}",
        )

        datasets[name] = rows

    require(
        sum(
            len(datasets[name])
            for name in PRIMARY_DATASETS
        ) == manifest["configuration_count"],
        "Total resource configuration count mismatch",
    )

    require(
        sum(
            len(datasets[name])
            for name in COMPARISON_DATASETS
        ) == manifest["comparison_count"],
        "Total comparison count mismatch",
    )

    for name in PRIMARY_DATASETS:
        for row in datasets[name]:
            require(
                sum(row["operation_counts"].values())
                == row["expanded_source_operations"],
                f"Source operation count mismatch: {name}",
            )

    input_hashes = dict(
        manifest["input_sha256"]
    )

    input_hashes[path_key(manifest_path)] = sha256_file(
        manifest_path
    )

    for filename, digest in manifest["output_sha256"].items():
        input_hashes[
            path_key(directory / filename)
        ] = digest

    return datasets, manifest, input_hashes


def full_width_resources(rows):
    selected = [
        row
        for row in rows
        if (
            row["base_case"] == "max_order"
            and row["stage_policy"] == "skip_identity"
            and row["scalar_bits"] == row["full_scalar_width"]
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
            row["base_case"] == "max_order"
            and row["stage_policy"] == "dense"
            and row["scalar_bits"] == width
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
    scalar = datasets["scalar_resources"]

    policies = datasets["stage_policy_comparisons"]

    compositions = datasets[
        "scalar_composition_comparisons"
    ]

    full = full_width_resources(scalar)
    fixed = fixed_width_resources(scalar)

    largest_modulus = max(
        row["modulus"]
        for row in scalar
    )

    best_policy = max(
        policies,
        key=lambda row: (
            row["source_operation_reduction_percent"]
        ),
    )

    best_composition = max(
        compositions,
        key=lambda row: (
            row["source_operation_reduction_percent"]
        ),
    )

    return {
        "resource_configuration_counts": {
            name: len(datasets[name])
            for name in PRIMARY_DATASETS
        },
        "resource_configuration_count": sum(
            len(datasets[name])
            for name in PRIMARY_DATASETS
        ),
        "comparison_count": sum(
            len(datasets[name])
            for name in COMPARISON_DATASETS
        ),
        "curve_count": len({
            curve_key(row)
            for row in scalar
        }),
        "field_moduli": sorted({
            row["modulus"]
            for row in scalar
        }),
        "scalar_widths": sorted({
            row["scalar_bits"]
            for row in scalar
        }),
        "full_width_configuration_count": len(full),
        "fixed_width_configuration_count": len(fixed),
        "minimum_qubits": min(
            row["num_qubits"]
            for row in scalar
        ),
        "maximum_qubits": max(
            row["num_qubits"]
            for row in scalar
        ),
        "maximum_source_operations": max(
            row["expanded_source_operations"]
            for row in scalar
        ),
        "minimum_composition_qubits_saved": min(
            row["qubits_saved"]
            for row in compositions
        ),
        "maximum_composition_qubits_saved": max(
            row["qubits_saved"]
            for row in compositions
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
        "best_identity_stage_comparison": best_policy,
        "best_composition_comparison": best_composition,
        "largest_field_modulus": largest_modulus,
        "largest_field_full_width_resources": [
            row
            for row in full
            if row["modulus"] == largest_modulus
        ],
    }


def save_figure(fig, path):
    fig.tight_layout()

    fig.savefig(
        path,
        dpi=180,
        metadata={"Software": "QARW"},
    )

    plt.close(fig)


def curve_label(key):
    p, a, b = key

    return f"{p}\n({a},{b})"


def plot_curve_metric(
    rows,
    metric,
    ylabel,
    title,
    path,
    *,
    log_scale=False,
    show_scalar_width=False,
):
    keys = sorted({
        curve_key(row)
        for row in rows
    })

    x = list(range(len(keys)))

    fig, ax = plt.subplots(
        figsize=(11, 5.5)
    )

    for architecture in ARCHITECTURES:
        for composition in COMPOSITIONS:
            indexed = {
                curve_key(row): row[metric]
                for row in rows
                if (
                    row["architecture"] == architecture
                    and row["composition"] == composition
                )
            }

            require(
                set(indexed) == set(keys),
                "Incomplete plotting configuration grid",
            )

            ax.plot(
                x,
                [indexed[key] for key in keys],
                marker="o",
                color=COLORS[architecture],
                linestyle=LINESTYLES[composition],
                linewidth=2,
                label=f"{architecture} / {composition}",
            )

    labels = []

    for key in keys:
        label = curve_label(key)

        if show_scalar_width:
            width = next(
                row["scalar_bits"]
                for row in rows
                if curve_key(row) == key
            )

            label += f"\nk={width}"

        labels.append(label)

    ax.set_xticks(x, labels)

    ax.set_xlabel(
        "Field modulus p and curve coefficients (a,b)"
    )

    ax.set_ylabel(ylabel)
    ax.set_title(title)

    if log_scale:
        ax.set_yscale("log")

    ax.grid(
        axis="y",
        alpha=0.25,
        which="both",
    )

    ax.legend(fontsize=8)

    save_figure(fig, path)


def plot_scalar_width_scaling(rows, path):
    largest_modulus = max(
        row["modulus"]
        for row in rows
    )

    selected = [
        row
        for row in rows
        if (
            row["modulus"] == largest_modulus
            and row["base_case"] == "max_order"
            and row["stage_policy"] == "skip_identity"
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
                key=lambda row: row["scalar_bits"],
            )

            ax.plot(
                [row["scalar_bits"] for row in series],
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

    ax.set_xlabel("Scalar register width (bits)")
    ax.set_ylabel("Expanded source operations")

    ax.set_title(
        f"Scalar-width scaling at p={largest_modulus}"
    )

    ax.grid(axis="y", alpha=0.25)
    ax.legend(fontsize=8)

    ax.ticklabel_format(
        axis="y",
        style="sci",
        scilimits=(0, 0),
    )

    save_figure(fig, path)


def plot_composition_savings(
    comparisons,
    full_width,
    path,
):
    widths = {
        curve_key(row): row["scalar_bits"]
        for row in full_width
    }

    keys = sorted(widths)

    selected = [
        row
        for row in comparisons
        if (
            row["base_case"] == "max_order"
            and row["stage_policy"] == "skip_identity"
            and row["scalar_bits"]
            == widths[curve_key(row)]
        )
    ]

    x = list(range(len(keys)))

    fig, axes = plt.subplots(
        2,
        1,
        figsize=(11, 8),
        sharex=True,
    )

    metrics = (
        (
            "qubits_saved",
            "Qubits saved",
        ),
        (
            "source_operation_reduction_percent",
            "Source operations saved (%)",
        ),
    )

    for ax, (metric, ylabel) in zip(axes, metrics):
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
                marker=(
                    "o"
                    if architecture == "exact_mcx"
                    else "s"
                ),
                color=COLORS[architecture],
                label=architecture,
            )

        ax.set_ylabel(ylabel)
        ax.grid(axis="y", alpha=0.25)
        ax.legend()

    axes[0].set_title(
        "Controlled-copy savings at full subgroup width"
    )

    axes[1].set_ylim(0, 55)

    axes[1].set_xticks(
        x,
        [curve_label(key) for key in keys],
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
                row["base_case"] == "order_two"
                and row["architecture"] == "exact_mcx"
                and row["composition"] == "controlled_copy"
            )
        ),
        key=lambda row: row["scalar_bits"],
    )

    require(
        bool(selected),
        "Missing order-two comparisons",
    )

    widths = [
        row["scalar_bits"]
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
        label="Dense",
        linewidth=2,
    )

    axes[0].plot(
        widths,
        [
            row["skip_identity_source_operations"]
            for row in selected
        ],
        marker="s",
        color="#16a34a",
        label="Skip identity",
        linewidth=2,
    )

    axes[0].set_title(
        "Identity-stage elimination for an order-two base point"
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
        "Scalar register width (bits)"
    )

    axes[1].set_ylim(0, 100)
    axes[1].set_xticks(widths)

    for ax in axes:
        ax.grid(axis="y", alpha=0.25)

    save_figure(fig, path)


def write_markdown_report(path, summary):
    lines = [
        "# Parameterized ECC scalar multiplication",
        "",
        "## Experimental scope",
        "",
        f"- Curve configurations: {summary['curve_count']}",
        "- Architectures: exact_mcx, clean_rccx.",
        "- Compositions: candidate_copy, controlled_copy.",
        "- Stage policies: dense, skip_identity.",
        "- Inversion schedule: factorized.",
        (
            "- Resource configurations: "
            f"{summary['resource_configuration_count']}."
        ),
        (
            "- Optimization comparisons: "
            f"{summary['comparison_count']}."
        ),
        "",
        "## Resource ranges",
        "",
        (
            "- Qubits: "
            f"{summary['minimum_qubits']}–"
            f"{summary['maximum_qubits']}."
        ),
        (
            "- Maximum expanded source operations: "
            f"{summary['maximum_source_operations']:,}."
        ),
        "",
        "## Composition optimization",
        "",
        (
            "- Qubits saved: "
            f"{summary['minimum_composition_qubits_saved']}–"
            f"{summary['maximum_composition_qubits_saved']}."
        ),
        (
            "- Maximum source-operation reduction: "
            f"{summary['maximum_composition_reduction_percent']:.6f}%."
        ),
        "",
        "## Identity-stage optimization",
        "",
        (
            "- Maximum source-operation reduction: "
            f"{summary['maximum_identity_stage_reduction_percent']:.6f}%."
        ),
        (
            "- This maximum is a deliberately selected "
            "low-order-point scenario."
        ),
        (
            "- Identity skipping is based on precomputed "
            "classical addends, not quantum scalar values."
        ),
        "",
        "## Largest-field full-width results",
        "",
        (
            "| Architecture | Composition | Scalar bits | "
            "Qubits | Source operations | Depth upper bound |"
        ),
        "|---|---|---:|---:|---:|---:|",
    ]

    for row in summary[
        "largest_field_full_width_resources"
    ]:
        lines.append(
            f"| {row['architecture']} "
            f"| {row['composition']} "
            f"| {row['scalar_bits']} "
            f"| {row['num_qubits']} "
            f"| {row['expanded_source_operations']:,} "
            f"| {row['expanded_source_depth_upper_bound']:,} |"
        )

    lines.extend([
        "",
        "## Methodology and limitations",
        "",
        "- Point negation was directly measured.",
        (
            "- Translation and scalar multiplication counts "
            "were derived using verified hierarchical composition."
        ),
        (
            "- Independent explicit circuit comparisons "
            "were performed on selected small fields."
        ),
        (
            "- Expanded source counts are exact within the "
            "defined source leaf-gate accounting policy."
        ),
        (
            "- Derived depth values are conservative upper "
            "bounds, not exact circuit or hardware depths."
        ),
        (
            "- Source gate counts across different architectures "
            "are not normalized logical gate costs."
        ),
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

    scalar = datasets["scalar_resources"]

    full = full_width_resources(scalar)
    fixed = fixed_width_resources(scalar, width=4)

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
        "Full subgroup-width scalar multiplication: qubits",
        output_directory / FIGURES[0],
        show_scalar_width=True,
    )

    plot_curve_metric(
        full,
        "expanded_source_operations",
        "Expanded source operations (log scale)",
        "Full subgroup-width source operation scaling",
        output_directory / FIGURES[1],
        log_scale=True,
        show_scalar_width=True,
    )

    plot_curve_metric(
        fixed,
        "expanded_source_operations",
        "Expanded source operations (log scale)",
        "Field scaling with four-bit dense scalar multiplication",
        output_directory / FIGURES[2],
        log_scale=True,
    )

    plot_scalar_width_scaling(
        scalar,
        output_directory / FIGURES[3],
    )

    plot_composition_savings(
        datasets["scalar_composition_comparisons"],
        full,
        output_directory / FIGURES[4],
    )

    plot_identity_optimization(
        datasets["stage_policy_comparisons"],
        output_directory / FIGURES[5],
    )

    report_filename = (
        "parameterized_scalar_resource_report.md"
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

    report_source = (
        "report_ecc_parameterized_scalar_resources.py"
    )

    source_hashes[report_source] = sha256_file(
        ROOT / report_source
    )

    manifest = {
        "schema_version": 1,
        "experiment": (
            "ecc_parameterized_scalar_resource_report"
        ),
        "resource_scope": "source_level_comparative_report",
        "matplotlib_version": matplotlib.__version__,
        "configuration_count": (
            summary["resource_configuration_count"]
        ),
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

    print("=== PARAMETERIZED SCALAR RESOURCE REPORT ===")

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
        "PASS: Comparative scalar resource report generated."
    )


if __name__ == "__main__":
    main()