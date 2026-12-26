"""Reproducible comparative analysis of pre-Fourier ECDLP resources."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parent

DEFAULT_SOURCE_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp"
    / "source"
)

DEFAULT_OUTPUT_DIRECTORY = (
    DEFAULT_SOURCE_DIRECTORY.parent
    / "comparison_reports"
)

MODULI = (5, 7, 11, 17, 31, 61, 127, 251, 257)

ARCHITECTURES = ("exact_mcx", "clean_rccx")

COMPOSITIONS = ("candidate_copy", "controlled_copy")

COLORS = {
    "exact_mcx": "#2563eb",
    "clean_rccx": "#dc2626",
}

LINESTYLES = {
    "candidate_copy": "--",
    "controlled_copy": "-",
}

COMPARISON_COUNTS = {
    "composition_comparisons": 344,
    "stage_policy_comparisons": 344,
    "extended_width_comparisons": 72,
}

FIGURES = (
    "full_width_qubit_scaling.png",
    "full_width_source_operation_scaling.png",
    "fixed_width_source_operation_scaling.png",
    "preparation_overhead.png",
    "composition_savings.png",
    "extended_width_cost.png",
    "binary_domain_coverage.png",
)


def sha256_file(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def relative_path(path):
    path = Path(path).resolve()

    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_hash(path, expected):
    path = Path(path)

    require(path.is_file(), f"Missing file: {path}")

    require(
        sha256_file(path) == expected,
        f"SHA-256 mismatch: {path}",
    )


def read_json(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8")
    )


def write_json(path, data):
    Path(path).write_text(
        json.dumps(
            data,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )


def write_csv(path, rows):
    fields = sorted({
        key
        for row in rows
        for key in row
    })

    with Path(path).open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
            lineterminator="\n",
        )

        writer.writeheader()

        for row in rows:
            writer.writerow({
                key: (
                    json.dumps(
                        value,
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                    if isinstance(value, (dict, list, tuple))
                    else value
                )
                for key, value in row.items()
            })


def row_key(row):
    return (
        row["case_id"],
        row["architecture"],
        row["inversion_schedule"],
        row["composition"],
        row["stage_policy"],
        row["k_bits"],
        row["ell_bits"],
    )


def load_verified_resources(
    directory=DEFAULT_SOURCE_DIRECTORY,
):
    directory = Path(directory)

    manifest_path = directory / "experiment_manifest.json"

    manifest = read_json(manifest_path)

    require(
        manifest["experiment"]
        == "ecc_parameterized_ecdlp_pre_fourier",
        "Unexpected source experiment",
    )

    for section in (
        "source_sha256",
        "input_sha256",
    ):
        for filename, expected in manifest[section].items():
            verify_hash(
                ROOT / filename,
                expected,
            )

    for filename, expected in manifest[
        "output_sha256"
    ].items():
        verify_hash(
            directory / filename,
            expected,
        )

    rows = read_json(
        directory / "pre_fourier_resources.json"
    )

    require(
        len(rows) == 688,
        "Unexpected configuration count",
    )

    require(
        len({row_key(row) for row in rows}) == len(rows),
        "Duplicate resource configuration",
    )

    require(
        tuple(sorted({
            row["modulus"]
            for row in rows
        })) == MODULI,
        "Unexpected prime-field coverage",
    )

    comparisons = {}

    for name, expected in COMPARISON_COUNTS.items():
        comparisons[name] = read_json(
            directory / f"{name}.json"
        )

        require(
            len(comparisons[name]) == expected,
            f"Unexpected comparison count: {name}",
        )

    for row in rows:
        k = row["k_bits"]
        ell = row["ell_bits"]

        require(
            row["fourier_processing_attached"] is False,
            "Unexpected Fourier processing",
        )

        require(
            row["preparation_operation_counts"]
            == {"x": 1, "h": k + ell},
            "Invalid preparation operation counts",
        )

        require(
            row["expanded_source_operations"]
            == (
                row["preparation_source_operations"]
                + row["oracle_source_operations"]
            ),
            "Invalid source operation accounting",
        )

        require(
            row["expanded_source_depth_upper_bound"]
            == (
                row["preparation_depth"]
                + row["oracle_expanded_source_depth_upper_bound"]
            ),
            "Invalid expanded depth accounting",
        )

        require(
            sum(row["operation_counts"].values())
            == row["expanded_source_operations"],
            "Invalid operation histogram",
        )

        require(
            row["binary_domain_size"] == 2 ** (k + ell),
            "Invalid binary domain size",
        )

        require(
            row["subgroup_domain_size"]
            == row["subgroup_order"] ** 2,
            "Invalid subgroup domain size",
        )

    source_hashes = dict(
        manifest["source_sha256"]
    )

    source_hashes[relative_path(__file__)] = (
        sha256_file(__file__)
    )

    input_hashes = dict(
        manifest["input_sha256"]
    )

    input_hashes[relative_path(manifest_path)] = (
        sha256_file(manifest_path)
    )

    for filename, expected in manifest[
        "output_sha256"
    ].items():
        input_hashes[
            relative_path(directory / filename)
        ] = expected

    provenance = {
        "source_sha256": source_hashes,
        "input_sha256": input_hashes,
        "source_experiment": manifest["experiment"],
    }

    return rows, comparisons, provenance


def select_full_width(rows):
    return [
        row for row in rows
        if row["stage_policy"] == "skip_identity"
        and row["k_bits"] == row["full_scalar_width"]
        and row["ell_bits"] == row["full_scalar_width"]
    ]


def select_fixed_width(rows):
    return [
        row for row in rows
        if row["stage_policy"] == "dense"
        and row["k_bits"] == 4
        and row["ell_bits"] == 4
    ]


def validate_selection(rows):
    expected = {
        (p, architecture, composition)
        for p in MODULI
        for architecture in ARCHITECTURES
        for composition in COMPOSITIONS
    }

    actual = {
        (
            row["modulus"],
            row["architecture"],
            row["composition"],
        )
        for row in rows
    }

    require(
        len(rows) == len(expected)
        and actual == expected,
        "Incomplete comparative resource selection",
    )


def reduction_percent(original, optimized):
    require(original > 0, "Invalid reduction baseline")

    return 100.0 * (
        original - optimized
    ) / original


def preparation_percent(row):
    return (
        100.0
        * row["preparation_source_operations"]
        / row["expanded_source_operations"]
    )


def domain_ratio(row):
    return (
        row["binary_domain_size"]
        / row["subgroup_domain_size"]
    )


def composition_savings(rows):
    indexed = {
        row_key(row): row
        for row in rows
    }

    result = []

    for row in rows:
        if row["composition"] != "candidate_copy":
            continue

        key = list(row_key(row))
        key[3] = "controlled_copy"

        optimized = indexed[tuple(key)]

        original_ops = row[
            "expanded_source_operations"
        ]

        optimized_ops = optimized[
            "expanded_source_operations"
        ]

        result.append({
            "case_id": row["case_id"],
            "modulus": row["modulus"],
            "architecture": row["architecture"],
            "stage_policy": row["stage_policy"],
            "k_bits": row["k_bits"],
            "ell_bits": row["ell_bits"],
            "full_scalar_width": row["full_scalar_width"],
            "candidate_qubits": row["num_qubits"],
            "controlled_qubits": optimized["num_qubits"],
            "qubits_saved": (
                row["num_qubits"]
                - optimized["num_qubits"]
            ),
            "candidate_source_operations": original_ops,
            "controlled_source_operations": optimized_ops,
            "source_operations_saved": (
                original_ops - optimized_ops
            ),
            "source_operation_reduction_percent": (
                reduction_percent(
                    original_ops,
                    optimized_ops,
                )
            ),
        })

    require(
        len(result) * 2 == len(rows),
        "Incomplete composition pairing",
    )

    return result


def verify_stage_policy_equivalence(rows):
    indexed = {
        row_key(row): row
        for row in rows
    }

    pairs = 0

    metrics = (
        "num_qubits",
        "operation_counts",
        "expanded_source_operations",
        "expanded_source_depth_upper_bound",
    )

    for row in rows:
        if row["stage_policy"] != "dense":
            continue

        key = list(row_key(row))
        key[4] = "skip_identity"

        optimized = indexed[tuple(key)]

        for metric in metrics:
            require(
                row[metric] == optimized[metric],
                f"Unexpected stage-policy difference: {metric}",
            )

        require(
            optimized["skipped_identity_stages"] == 0,
            "Unexpected skipped identity stage",
        )

        pairs += 1

    require(
        pairs * 2 == len(rows),
        "Incomplete stage-policy pairing",
    )

    return {
        "verified_pairs": pairs,
        "all_resource_metrics_equal": True,
        "maximum_source_operation_reduction_percent": 0.0,
    }


def extended_width_costs(rows, full_width):
    indexed = {
        row_key(row): row
        for row in rows
    }

    result = []

    for row in full_width:
        key = list(row_key(row))
        key[5] += 1
        key[6] += 1

        extended = indexed[tuple(key)]

        original_ops = row[
            "expanded_source_operations"
        ]

        extended_ops = extended[
            "expanded_source_operations"
        ]

        qubits_added = (
            extended["num_qubits"]
            - row["num_qubits"]
        )

        domain_multiplier = (
            extended["binary_domain_size"]
            / row["binary_domain_size"]
        )

        require(
            qubits_added == 2,
            "Unexpected extended register width cost",
        )

        require(
            domain_multiplier == 4.0,
            "Unexpected extended binary domain multiplier",
        )

        result.append({
            "case_id": row["case_id"],
            "modulus": row["modulus"],
            "architecture": row["architecture"],
            "composition": row["composition"],
            "full_k_bits": row["k_bits"],
            "full_ell_bits": row["ell_bits"],
            "extended_k_bits": extended["k_bits"],
            "extended_ell_bits": extended["ell_bits"],
            "full_qubits": row["num_qubits"],
            "extended_qubits": extended["num_qubits"],
            "qubits_added": qubits_added,
            "full_source_operations": original_ops,
            "extended_source_operations": extended_ops,
            "source_operations_added": (
                extended_ops - original_ops
            ),
            "source_operation_increase_percent": (
                100.0
                * (extended_ops - original_ops)
                / original_ops
            ),
            "binary_domain_multiplier": domain_multiplier,
        })

    return result


def resource_summary(row):
    fields = (
        "case_id",
        "modulus",
        "curve_a",
        "curve_b",
        "field_bits",
        "subgroup_order",
        "architecture",
        "composition",
        "stage_policy",
        "k_bits",
        "ell_bits",
        "num_qubits",
        "expanded_source_operations",
        "expanded_source_depth_upper_bound",
        "preparation_source_operations",
        "oracle_source_operations",
        "binary_domain_size",
        "subgroup_domain_size",
    )

    result = {
        key: row[key]
        for key in fields
    }

    result["preparation_operation_percent"] = (
        preparation_percent(row)
    )

    result["binary_to_subgroup_domain_ratio"] = (
        domain_ratio(row)
    )

    return result


def build_analysis(rows, comparisons):
    full_width = select_full_width(rows)
    fixed_width = select_fixed_width(rows)

    validate_selection(full_width)
    validate_selection(fixed_width)

    all_savings = composition_savings(rows)

    full_savings = [
        row for row in all_savings
        if row["stage_policy"] == "skip_identity"
        and row["k_bits"] == row["full_scalar_width"]
        and row["ell_bits"] == row["full_scalar_width"]
    ]

    extension = extended_width_costs(
        rows,
        full_width,
    )

    stage_policy = verify_stage_policy_equivalence(
        rows
    )

    summary = {
        "configuration_count": len(rows),
        "comparison_count": sum(
            len(dataset)
            for dataset in comparisons.values()
        ),
        "comparison_counts": {
            name: len(dataset)
            for name, dataset in comparisons.items()
        },
        "moduli": list(MODULI),
        "full_width_configuration_count": len(full_width),
        "fixed_width_configuration_count": len(fixed_width),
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
        "maximum_source_depth_upper_bound": max(
            row["expanded_source_depth_upper_bound"]
            for row in rows
        ),
        "maximum_composition_reduction_percent": max(
            row["source_operation_reduction_percent"]
            for row in all_savings
        ),
        "maximum_composition_qubits_saved": max(
            row["qubits_saved"]
            for row in all_savings
        ),
        "minimum_preparation_percent": min(
            preparation_percent(row)
            for row in rows
        ),
        "maximum_preparation_percent": max(
            preparation_percent(row)
            for row in rows
        ),
        "stage_policy_equivalence": stage_policy,
        "full_width_resources": [
            resource_summary(row)
            for row in full_width
        ],
        "fixed_width_resources": [
            resource_summary(row)
            for row in fixed_width
        ],
        "full_width_composition_savings": full_savings,
        "extended_width_costs": extension,
    }

    return {
        "full_width": full_width,
        "fixed_width": fixed_width,
        "full_savings": full_savings,
        "extension": extension,
        "summary": summary,
    }


def decorate_axis(ax, ylabel, *, log_scale=False):
    ax.set_xticks(
        range(len(MODULI)),
        [str(p) for p in MODULI],
    )

    ax.set_xlabel("Prime-field modulus p")
    ax.set_ylabel(ylabel)

    if log_scale:
        ax.set_yscale("log")

    ax.grid(
        True,
        alpha=0.25,
        linewidth=0.7,
    )


def plot_series(
    ax,
    rows,
    metric,
    ylabel,
    *,
    log_scale=False,
):
    for architecture in ARCHITECTURES:
        for composition in COMPOSITIONS:
            selected = {
                row["modulus"]: row
                for row in rows
                if row["architecture"] == architecture
                and row["composition"] == composition
            }

            require(
                set(selected) == set(MODULI),
                "Incomplete plotting series",
            )

            values = [
                metric(selected[p])
                if callable(metric)
                else selected[p][metric]
                for p in MODULI
            ]

            ax.plot(
                range(len(MODULI)),
                values,
                color=COLORS[architecture],
                linestyle=LINESTYLES[composition],
                marker="o",
                markersize=4,
                linewidth=1.8,
                label=f"{architecture} / {composition}",
            )

    decorate_axis(
        ax,
        ylabel,
        log_scale=log_scale,
    )

    ax.legend(fontsize=8)


def save_figure(fig, path):
    fig.tight_layout()

    fig.savefig(
        path,
        dpi=180,
        metadata={"Software": "QARW"},
    )

    plt.close(fig)


def plot_metric(
    rows,
    metric,
    ylabel,
    title,
    path,
    *,
    log_scale=False,
):
    fig, ax = plt.subplots(figsize=(10, 5.5))

    plot_series(
        ax,
        rows,
        metric,
        ylabel,
        log_scale=log_scale,
    )

    ax.set_title(title)

    save_figure(fig, path)


def plot_composition_savings(rows, path):
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(13, 5),
    )

    metrics = (
        (
            "qubits_saved",
            "Qubits saved",
        ),
        (
            "source_operation_reduction_percent",
            "Source-operation reduction (%)",
        ),
    )

    for ax, (metric, ylabel) in zip(
        axes,
        metrics,
    ):
        for architecture in ARCHITECTURES:
            selected = {
                row["modulus"]: row
                for row in rows
                if row["architecture"] == architecture
            }

            values = [
                selected[p][metric]
                for p in MODULI
            ]

            ax.plot(
                range(len(MODULI)),
                values,
                color=COLORS[architecture],
                marker="o",
                linewidth=1.8,
                label=architecture,
            )

        decorate_axis(ax, ylabel)
        ax.legend()

    fig.suptitle(
        "Full-width ECDLP: controlled-copy composition savings"
    )

    save_figure(fig, path)


def plot_extension_costs(rows, path):
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(14, 5.5),
    )

    plot_series(
        axes[0],
        rows,
        "source_operations_added",
        "Additional source operations",
        log_scale=True,
    )

    plot_series(
        axes[1],
        rows,
        "source_operation_increase_percent",
        "Source-operation increase (%)",
    )

    fig.suptitle(
        "Extending both scalar registers by one qubit"
    )

    save_figure(fig, path)


def plot_binary_domain_coverage(rows, path):
    selected = {
        row["modulus"]: row
        for row in rows
        if row["architecture"] == "exact_mcx"
        and row["composition"] == "controlled_copy"
    }

    fig, ax = plt.subplots(figsize=(10, 5.5))

    ratios = [
        domain_ratio(selected[p])
        for p in MODULI
    ]

    ax.plot(
        range(len(MODULI)),
        ratios,
        marker="o",
        color="#2563eb",
        linewidth=2,
        label="Full-width binary domain / subgroup domain",
    )

    ax.plot(
        range(len(MODULI)),
        [4 * ratio for ratio in ratios],
        marker="s",
        color="#7c3aed",
        linestyle="--",
        linewidth=2,
        label="Extended-width binary domain / subgroup domain",
    )

    ax.axhline(
        1.0,
        color="#64748b",
        linestyle=":",
        label="Equal domain sizes",
    )

    decorate_axis(
        ax,
        "Binary-domain / subgroup-domain size ratio",
    )

    ax.set_title(
        "Binary scalar-register domains across prime fields"
    )

    ax.legend(fontsize=8)

    save_figure(fig, path)


def write_markdown_report(path, analysis):
    summary = analysis["summary"]

    lines = [
        "# Parameterized pre-Fourier ECDLP resources",
        "",
        "## Benchmark coverage",
        "",
        f"- Configurations: {summary['configuration_count']}",
        f"- Comparisons: {summary['comparison_count']}",
        "- Prime-field moduli: "
        + ", ".join(map(str, MODULI)),
        "- Two arithmetic architectures.",
        "- Two complete-addition composition strategies.",
        "- Dense and identity-skipping stage policies.",
        "",
        "## Global resource results",
        "",
        f"- Minimum qubits: {summary['minimum_qubits']:,}",
        f"- Maximum qubits: {summary['maximum_qubits']:,}",
        "- Maximum expanded source operations: "
        f"{summary['maximum_source_operations']:,}",
        "- Maximum expanded source depth upper bound: "
        f"{summary['maximum_source_depth_upper_bound']:,}",
        "- Maximum composition operation reduction: "
        f"{summary['maximum_composition_reduction_percent']:.6f}%",
        "- Maximum composition qubits saved: "
        f"{summary['maximum_composition_qubits_saved']}",
        "",
        "## Full-width resource comparison",
        "",
        "| p | Architecture | Composition | Scalar widths | "
        "Qubits | Source operations | Depth upper bound |",
        "|---:|---|---|---|---:|---:|---:|",
    ]

    for row in analysis["full_width"]:
        lines.append(
            f"| {row['modulus']} | "
            f"{row['architecture']} | "
            f"{row['composition']} | "
            f"{row['k_bits']}+{row['ell_bits']} | "
            f"{row['num_qubits']:,} | "
            f"{row['expanded_source_operations']:,} | "
            f"{row['expanded_source_depth_upper_bound']:,} |"
        )

    lines.extend([
        "",
        "## State preparation",
        "",
        "Preparation initializes the accumulator at the "
        "canonical point at infinity and applies independent "
        "Hadamard gates to both scalar registers.",
        "",
        "Its source operation count is exactly "
        "`1 + k_bits + ell_bits`, with preparation depth one.",
        "",
        "## Identity-stage optimization",
        "",
        "All 344 dense/skip-identity resource pairs agree. "
        "The selected nonzero reference generators and public "
        "keys belong to odd prime-order subgroups. Consequently, "
        "power-of-two multiples do not become the identity.",
        "",
        "## Extended scalar widths",
        "",
        "Extending each scalar register by one bit adds exactly "
        "two qubits and quadruples the binary input-domain size. "
        "The additional arithmetic workload depends on the "
        "selected curve and construction.",
        "",
        "The binary-register domain is not an exact uniform "
        "subgroup-domain preparation. Increasing register width "
        "does not in itself establish discrete logarithm recovery "
        "probabilities.",
        "",
        "## Visualizations",
        "",
    ])

    for filename in FIGURES:
        lines.extend([
            f"![{filename}]({filename})",
            "",
        ])

    lines.extend([
        "## Limitations",
        "",
        "- Toy prime-field curves only.",
        "- Pre-Fourier oracle resources only.",
        "- No quantum Fourier transform or sampling.",
        "- No discrete logarithm recovery probability estimates.",
        "- No hardware transpilation or routing.",
        "- No Clifford-T synthesis.",
        "- No physical fault-tolerant resource estimates.",
        "- Expanded source depth is a conservative upper bound.",
        "- Large oracle resource counts are derived from "
        "integrity-verified component measurements.",
        "- Functional equivalence has been tested on selected "
        "small explicitly constructed circuits.",
    ])

    Path(path).write_text(
        "\n".join(lines).rstrip() + "\n",
        encoding="utf-8",
    )


def write_report(
    source_directory=DEFAULT_SOURCE_DIRECTORY,
    output_directory=DEFAULT_OUTPUT_DIRECTORY,
):
    rows, comparisons, provenance = (
        load_verified_resources(source_directory)
    )

    analysis = build_analysis(rows, comparisons)

    output = Path(output_directory)

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    full = analysis["full_width"]
    fixed = analysis["fixed_width"]

    write_json(
        output / "full_width_resources.json",
        full,
    )

    write_csv(
        output / "full_width_resources.csv",
        full,
    )

    write_json(
        output / "fixed_width_resources.json",
        fixed,
    )

    write_csv(
        output / "fixed_width_resources.csv",
        fixed,
    )

    write_json(
        output / "summary_metrics.json",
        analysis["summary"],
    )

    plot_metric(
        full,
        "num_qubits",
        "Circuit qubits",
        "Full-width pre-Fourier ECDLP qubit scaling",
        output / FIGURES[0],
    )

    plot_metric(
        full,
        "expanded_source_operations",
        "Expanded source operations",
        "Full-width pre-Fourier ECDLP resource scaling",
        output / FIGURES[1],
        log_scale=True,
    )

    plot_metric(
        fixed,
        "expanded_source_operations",
        "Expanded source operations",
        "Fixed-width ECDLP scaling: 4+4 scalar qubits",
        output / FIGURES[2],
        log_scale=True,
    )

    plot_metric(
        full,
        preparation_percent,
        "Preparation share of source operations (%)",
        "State preparation overhead relative to the oracle",
        output / FIGURES[3],
        log_scale=True,
    )

    plot_composition_savings(
        analysis["full_savings"],
        output / FIGURES[4],
    )

    plot_extension_costs(
        analysis["extension"],
        output / FIGURES[5],
    )

    plot_binary_domain_coverage(
        full,
        output / FIGURES[6],
    )

    report_filename = (
        "parameterized_ecdlp_resource_report.md"
    )

    write_markdown_report(
        output / report_filename,
        analysis,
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

    manifest = {
        "schema_version": 1,
        "experiment": (
            "ecc_parameterized_ecdlp_comparative_report"
        ),
        "source_experiment": provenance[
            "source_experiment"
        ],
        "configuration_count": len(rows),
        "comparison_count": analysis["summary"][
            "comparison_count"
        ],
        "figure_count": len(FIGURES),
        "full_width_configuration_count": len(full),
        "fixed_width_configuration_count": len(fixed),
        "source_sha256": provenance["source_sha256"],
        "input_sha256": provenance["input_sha256"],
        "output_sha256": {
            filename: sha256_file(output / filename)
            for filename in filenames
        },
    }

    write_json(
        output / "report_manifest.json",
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
        default=DEFAULT_SOURCE_DIRECTORY,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )

    args = parser.parse_args()

    manifest = write_report(
        args.source_dir,
        args.output_dir,
    )

    print("=== PRE-FOURIER ECDLP COMPARATIVE REPORT ===")

    for key in (
        "configuration_count",
        "comparison_count",
        "full_width_configuration_count",
        "fixed_width_configuration_count",
        "figure_count",
    ):
        print(f"{key}: {manifest[key]}")

    print(
        "Verified report artifacts:",
        len(manifest["output_sha256"]),
    )

    print("\nOutputs:", args.output_dir)

    print(
        "PASS: Parameterized ECDLP comparative report generated."
    )


if __name__ == "__main__":
    main()