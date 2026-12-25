"""Integrity-verified comparative parameterized arithmetic reporting."""

import argparse
import csv
import hashlib
import itertools
import json

from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import qiskit

from ecc_parameterized_curve_selection import PRIMARY_MODULI

from benchmark_parameterized_modular_arithmetic import (
    ROOT,
    SUPPORTED_MODULI,
    ARCHITECTURES,
    BUILDERS,
    csv_value,
    write_csv,
    write_json,
)

from benchmark_parameterized_arithmetic_logical import (
    SOURCE_DIR,
    OUTPUT_DIR as LOGICAL_DIR,
    IMPLEMENTATION_FILES,
    POLICIES,
    INVERSE_OPERATIONS,
    base_row,
    compose_inversion,
    group_id,
    load_source_dataset,
    make_groups,
)

from consolidate_ecc_ecdlp_resources import (
    validate_logical_metrics,
)


OUTPUT_DIR = (
    ROOT
    / "benchmark_outputs/ecc_parameterized_arithmetic"
    / "comparison_reports"
)

OPERATIONS = tuple(BUILDERS)

GROUPS = tuple(
    itertools.product(
        ARCHITECTURES,
        POLICIES,
    )
)

METRICS = (
    "logical_qubits",
    "t_count",
    "clifford_count",
    "t_depth_lower_bound",
    "t_depth_upper_bound",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_dataset(directory, name):
    rows = json.loads(
        (directory / f"{name}.json").read_text()
    )

    with (directory / f"{name}.csv").open(
        newline=""
    ) as handle:
        csv_rows = list(csv.DictReader(handle))

    require(
        len(rows) == len(csv_rows),
        f"CSV/JSON coverage mismatch: {name}",
    )

    for row, csv_row in zip(rows, csv_rows):
        expected = {}

        for key, value in row.items():
            value = csv_value(value)

            expected[key] = (
                "" if value is None else str(value)
            )

        require(
            expected == csv_row,
            f"CSV/JSON content mismatch: {name}",
        )

    return rows


def validate_row(row, source, policy, inverse=False):
    expected = base_row(
        source,
        policy,
        inverse=inverse,
    )

    for field in (
        "job_id",
        "source_job_id",
        "field_modulus",
        "field_bits",
        "operation",
        "architecture",
        "mcx_policy",
        "source_qubits",
        "source_operations",
    ):
        require(
            row[field] == expected[field],
            f"Resource provenance mismatch: {field}",
        )

    require(
        row["status"] == "OK",
        "Report requires complete successful resource coverage",
    )

    require(
        row["logical_qubits"]
        == row["source_qubits"] + row["lowering_extra_qubits"],
        "Logical qubit accounting mismatch",
    )

    require(
        row["lowering_extra_qubits"] >= 0,
        "Invalid lowering ancillas",
    )

    lower = row["t_depth_lower_bound"]
    upper = row["t_depth_upper_bound"]

    require(
        0 <= lower <= upper <= row["t_count"],
        "Invalid T-depth bounds",
    )

    validate_logical_metrics(
        row["gate_counts"],
        row["t_count"],
        upper,
        row["clifford_count"],
        row["magic_states"],
    )

    if row["operation"] == "inversion":
        require(
            row["t_depth"] is None
            and row["count_method"]
            == "verified_hierarchical_logical_composition",
            "Invalid hierarchical logical provenance",
        )

    else:
        require(
            row["t_depth"] == lower == upper
            and row["count_method"]
            == "exact_lowered_gate_definitions",
            "Invalid direct logical provenance",
        )


def load_verified_study(source_dir, logical_dir):
    source_dir = Path(source_dir)
    logical_dir = Path(logical_dir)

    source_rows, source_hashes = load_source_dataset(
        source_dir
    )

    manifest_path = (
        logical_dir / "experiment_manifest.json"
    )

    manifest = json.loads(
        manifest_path.read_text()
    )

    require(
        manifest["stage"]
        == "parameterized_arithmetic_logical_resources",
        "Unexpected logical resource stage",
    )

    require(
        manifest["qiskit_version"] == qiskit.__version__,
        "Qiskit version mismatch",
    )

    require(
        manifest["source_sha256"] == source_hashes,
        "Logical/source snapshot mismatch",
    )

    require(
        manifest["groups"]
        == [list(group) for group in make_groups()],
        "Incomplete logical group coverage",
    )

    require(
        manifest["configurations"] == 180
        and manifest["inverse_components"] == 72
        and manifest["status_counts"] == {"OK": 180},
        "Incomplete validated logical study",
    )

    require(
        set(manifest["implementation_sha256"])
        == set(IMPLEMENTATION_FILES),
        "Incomplete implementation provenance",
    )

    for name, digest in manifest["implementation_sha256"].items():
        require(
            sha256_file(ROOT / name) == digest,
            f"Implementation changed: {name}",
        )

    required_artifacts = {
        "logical_resources.csv",
        "logical_resources.json",
        "inverse_components.csv",
        "inverse_components.json",
    }

    require(
        set(manifest["output_sha256"]) == required_artifacts,
        "Unexpected logical artifacts",
    )

    for name, digest in manifest["output_sha256"].items():
        require(
            sha256_file(logical_dir / name) == digest,
            f"Logical artifact checksum mismatch: {name}",
        )

    logical = read_dataset(
        logical_dir,
        "logical_resources",
    )

    inverse = read_dataset(
        logical_dir,
        "inverse_components",
    )

    indexed = {}
    inverse_index = {}

    for row in logical:
        key = (
            row["field_modulus"],
            row["operation"],
            row["architecture"],
            row["mcx_policy"],
        )

        require(
            key not in indexed,
            "Duplicate logical configuration",
        )

        source = source_rows[key[:3]]

        validate_row(row, source, key[3])

        indexed[key] = row

    expected = set(
        itertools.product(
            SUPPORTED_MODULI,
            OPERATIONS,
            ARCHITECTURES,
            POLICIES,
        )
    )

    require(
        set(indexed) == expected,
        "Logical configuration coverage mismatch",
    )

    for row in inverse:
        operation = row["operation"]

        require(
            operation.startswith("inverse_"),
            "Invalid inverse component operation",
        )

        operation = operation[len("inverse_"):]

        require(
            operation in INVERSE_OPERATIONS,
            "Unexpected inverse component",
        )

        key = (
            row["field_modulus"],
            operation,
            row["architecture"],
            row["mcx_policy"],
        )

        require(
            key not in inverse_index,
            "Duplicate inverse component",
        )

        validate_row(
            row,
            source_rows[key[:3]],
            key[3],
            inverse=True,
        )

        inverse_index[key] = row

    expected_inverse = set(
        itertools.product(
            SUPPORTED_MODULI,
            INVERSE_OPERATIONS,
            ARCHITECTURES,
            POLICIES,
        )
    )

    require(
        set(inverse_index) == expected_inverse,
        "Inverse component coverage mismatch",
    )

    # Reconstruct every hierarchical inversion record
    # from its recorded forward and inverse components.
    for modulus, architecture, policy in make_groups():
        source = source_rows[
            (modulus, "inversion", architecture)
        ]

        direct_rows = {
            operation: indexed[
                (modulus, operation, architecture, policy)
            ]
            for operation in INVERSE_OPERATIONS
        }

        inverse_rows = {
            operation: inverse_index[
                (modulus, operation, architecture, policy)
            ]
            for operation in INVERSE_OPERATIONS
        }

        reconstructed = compose_inversion(
            source,
            policy,
            direct_rows,
            inverse_rows,
        )

        observed = indexed[
            (modulus, "inversion", architecture, policy)
        ]

        require(
            reconstructed == observed,
            "Hierarchical logical reconstruction mismatch",
        )

    receipt_path = (
        logical_dir / "execution_receipt.json"
    )

    receipts = json.loads(
        receipt_path.read_text()
    )

    expected_ids = {
        group_id(*group)
        for group in make_groups()
    }

    require(
        len(receipts) == len(expected_ids)
        and {
            row["group_id"]
            for row in receipts
        } == expected_ids,
        "Execution receipt coverage mismatch",
    )

    require(
        all(
            row["status"] == "completed"
            and row["completed_configurations"] == 5
            and row["return_code"] == 0
            for row in receipts
        ),
        "Incomplete execution receipts",
    )

    hashes = {
        "source": source_hashes,
        "logical": {
            "experiment_manifest.json":
                sha256_file(manifest_path),
            **manifest["output_sha256"],
            "execution_receipt.json":
                sha256_file(receipt_path),
        },
    }

    return indexed, receipts, hashes


def percent_change(before, after):
    if before == 0:
        return None

    return round(
        100.0 * (after - before) / before,
        10,
    )


def comparison_row(before, after, **metadata):
    result = {
        **metadata,
        "before_job_id": before["job_id"],
        "after_job_id": after["job_id"],
    }

    for metric in METRICS:
        first = before[metric]
        second = after[metric]

        result[f"{metric}_before"] = first
        result[f"{metric}_after"] = second
        result[f"{metric}_delta"] = second - first

        result[f"{metric}_change_percent"] = (
            percent_change(first, second)
        )

    return result


def build_comparisons(indexed):
    datasets = {
        "architecture_comparisons": [],
        "policy_comparisons": [],
        "squaring_comparisons": [],
        "same_width_comparisons": [],
        "inversion_relative_costs": [],
    }

    for modulus, operation, policy in itertools.product(
        SUPPORTED_MODULI,
        OPERATIONS,
        POLICIES,
    ):
        datasets["architecture_comparisons"].append(
            comparison_row(
                indexed[
                    (modulus, operation, "exact_mcx", policy)
                ],
                indexed[
                    (modulus, operation, "clean_rccx", policy)
                ],
                field_modulus=modulus,
                operation=operation,
                mcx_policy=policy,
                direction="clean_rccx_minus_exact_mcx",
            )
        )

    for modulus, operation, architecture in itertools.product(
        SUPPORTED_MODULI,
        OPERATIONS,
        ARCHITECTURES,
    ):
        datasets["policy_comparisons"].append(
            comparison_row(
                indexed[
                    (modulus, operation, architecture, "ccx_chain")
                ],
                indexed[
                    (modulus, operation, architecture, "rccx_chain")
                ],
                field_modulus=modulus,
                operation=operation,
                architecture=architecture,
                direction="rccx_chain_minus_ccx_chain",
            )
        )

    for modulus, architecture, policy in make_groups():
        multiplier = indexed[
            (modulus, "multiplication", architecture, policy)
        ]

        squarer = indexed[
            (modulus, "squaring", architecture, policy)
        ]

        inverter = indexed[
            (modulus, "inversion", architecture, policy)
        ]

        datasets["squaring_comparisons"].append(
            comparison_row(
                multiplier,
                squarer,
                field_modulus=modulus,
                architecture=architecture,
                mcx_policy=policy,
                direction="squaring_minus_multiplication",
            )
        )

        row = {
            "field_modulus": modulus,
            "architecture": architecture,
            "mcx_policy": policy,
            "inversion_job_id": inverter["job_id"],
            "multiplication_job_id": multiplier["job_id"],
            "squaring_job_id": squarer["job_id"],
        }

        for metric in (
            "logical_qubits",
            "t_count",
            "clifford_count",
            "t_depth_upper_bound",
        ):
            row[f"inversion_{metric}"] = inverter[metric]

            for name, reference in (
                ("multiplication", multiplier),
                ("squaring", squarer),
            ):
                denominator = reference[metric]

                row[f"inversion_to_{name}_{metric}_ratio"] = (
                    round(inverter[metric] / denominator, 10)
                    if denominator
                    else None
                )

        datasets["inversion_relative_costs"].append(row)

    for before, after in ((5, 7), (17, 31)):
        require(
            before.bit_length() == after.bit_length(),
            "Invalid same-width comparison",
        )

        for operation, architecture, policy in itertools.product(
            OPERATIONS,
            ARCHITECTURES,
            POLICIES,
        ):
            datasets["same_width_comparisons"].append(
                comparison_row(
                    indexed[
                        (before, operation, architecture, policy)
                    ],
                    indexed[
                        (after, operation, architecture, policy)
                    ],
                    field_modulus_before=before,
                    field_modulus_after=after,
                    field_bits=before.bit_length(),
                    operation=operation,
                    architecture=architecture,
                    mcx_policy=policy,
                    direction="larger_modulus_minus_smaller_modulus",
                )
            )

    return datasets


def summarize(indexed, receipts, datasets):
    ranges = []

    for operation, architecture, policy in itertools.product(
        OPERATIONS,
        ARCHITECTURES,
        POLICIES,
    ):
        rows = [
            indexed[(p, operation, architecture, policy)]
            for p in SUPPORTED_MODULI
        ]

        ranges.append({
            "operation": operation,
            "architecture": architecture,
            "mcx_policy": policy,
            "metric_ranges": {
                metric: {
                    "min": min(row[metric] for row in rows),
                    "max": max(row[metric] for row in rows),
                }
                for metric in METRICS
            },
        })

    clean_policy = [
        row
        for row in datasets["policy_comparisons"]
        if row["architecture"] == "clean_rccx"
    ]

    rccx_architecture = [
        row
        for row in datasets["architecture_comparisons"]
        if row["mcx_policy"] == "rccx_chain"
    ]

    return {
        "source_configurations": 90,
        "logical_configurations": len(indexed),
        "inverse_components": 72,
        "hierarchical_inversions": 36,
        "comparison_counts": {
            name: len(rows)
            for name, rows in datasets.items()
        },
        "worker_status_counts": dict(
            Counter(row["status"] for row in receipts)
        ),
        "total_worker_runtime_seconds": round(
            sum(row["elapsed_seconds"] for row in receipts),
            6,
        ),
        "maximum_observed_worker_rss_bytes": max(
            row["peak_rss_bytes"]
            for row in receipts
            if row["peak_rss_bytes"] is not None
        ),
        "clean_rccx_policy_t_count_equal": sum(
            row["t_count_delta"] == 0
            for row in clean_policy
        ),
        "clean_rccx_policy_comparisons": len(clean_policy),
        "rccx_chain_architecture_t_count_equal": sum(
            row["t_count_delta"] == 0
            for row in rccx_architecture
        ),
        "rccx_chain_architecture_comparisons": len(
            rccx_architecture
        ),
        "metric_ranges": ranges,
        "largest_field_results": [
            {
                "operation": operation,
                "architecture": architecture,
                "mcx_policy": policy,
                **{
                    metric: indexed[
                        (257, operation, architecture, policy)
                    ][metric]
                    for metric in METRICS
                },
            }
            for operation, architecture, policy
            in itertools.product(
                OPERATIONS,
                ARCHITECTURES,
                POLICIES,
            )
        ],
    }


def save_plot(fig, output, name):
    fig.tight_layout()

    fig.savefig(
        output / name,
        dpi=150,
        metadata={"Software": "QARW"},
    )

    plt.close(fig)


def group_label(architecture, policy):
    return f"{architecture} / {policy}"


def plot_scaling(indexed, output, metric, ylabel, name, log=False):
    fig, axes = plt.subplots(
        2, 2,
        figsize=(11, 8),
        sharex=True,
        sharey=True,
    )

    widths = [
        p.bit_length()
        for p in PRIMARY_MODULI
    ]

    for ax, (architecture, policy) in zip(
        axes.flat,
        GROUPS,
    ):
        for operation in OPERATIONS:
            values = [
                indexed[
                    (p, operation, architecture, policy)
                ][metric]
                for p in PRIMARY_MODULI
            ]

            ax.plot(
                widths,
                values,
                marker="o",
                label=operation,
            )

        ax.set_title(group_label(architecture, policy))
        ax.set_xlabel("Field bits (primary curves)")
        ax.set_ylabel(ylabel)
        ax.set_xticks(widths)
        ax.grid(alpha=0.25)

        if log:
            ax.set_yscale("log")

    axes.flat[0].legend(fontsize=8)

    save_plot(fig, output, name)


def plot_inversion_bounds(indexed, output):
    fig, ax = plt.subplots(figsize=(10, 6))

    widths = [
        p.bit_length()
        for p in PRIMARY_MODULI
    ]

    for architecture, policy in GROUPS:
        rows = [
            indexed[(p, "inversion", architecture, policy)]
            for p in PRIMARY_MODULI
        ]

        lower = [
            row["t_depth_lower_bound"]
            for row in rows
        ]

        upper = [
            row["t_depth_upper_bound"]
            for row in rows
        ]

        line, = ax.plot(
            widths,
            upper,
            marker="o",
            label=group_label(architecture, policy),
        )

        ax.fill_between(
            widths,
            lower,
            upper,
            color=line.get_color(),
            alpha=0.12,
        )

    ax.set_yscale("log")
    ax.set_xlabel("Field bits (primary curves)")
    ax.set_ylabel("Bounded inversion T-depth")
    ax.set_title("Hierarchical inversion T-depth bounds")
    ax.set_xticks(widths)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)

    save_plot(
        fig,
        output,
        "inversion_t_depth_bounds.png",
    )


def plot_group_comparison(
    rows,
    output,
    metric,
    ylabel,
    filename,
    negate=False,
):
    fig, ax = plt.subplots(figsize=(10, 6))

    for architecture, policy in GROUPS:
        selected = {
            row["field_modulus"]: row
            for row in rows
            if row["architecture"] == architecture
            and row["mcx_policy"] == policy
        }

        values = [
            selected[p][metric]
            for p in PRIMARY_MODULI
        ]

        if negate:
            values = [-value for value in values]

        ax.plot(
            [p.bit_length() for p in PRIMARY_MODULI],
            values,
            marker="o",
            label=group_label(architecture, policy),
        )

    ax.set_xlabel("Field bits (primary curves)")
    ax.set_ylabel(ylabel)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)

    save_plot(fig, output, filename)


def plot_policy_architecture(datasets, output):
    fig, axes = plt.subplots(
        1, 2,
        figsize=(13, 5),
        sharey=True,
    )

    specifications = (
        (
            "policy_comparisons",
            "architecture",
            ARCHITECTURES,
            "RCCX-chain vs CCX-chain",
        ),
        (
            "architecture_comparisons",
            "mcx_policy",
            POLICIES,
            "Clean RCCX vs exact MCX",
        ),
    )

    for ax, (dataset, key, values, title) in zip(
        axes,
        specifications,
    ):
        for i, value in enumerate(values):
            selected = {
                row["operation"]: row
                for row in datasets[dataset]
                if row["field_modulus"] == 257
                and row[key] == value
            }

            ax.bar(
                [j + (i - 0.5) * 0.35
                 for j in range(len(OPERATIONS))],
                [
                    -selected[op]["t_count_change_percent"]
                    for op in OPERATIONS
                ],
                width=0.35,
                label=value,
            )

        ax.set_xticks(range(len(OPERATIONS)))
        ax.set_xticklabels(
            OPERATIONS,
            rotation=35,
            ha="right",
        )

        ax.set_title(title)
        ax.set_ylabel("T-count reduction (%)")
        ax.axhline(0, color="black", linewidth=0.8)
        ax.legend(fontsize=8)
        ax.grid(axis="y", alpha=0.25)

    fig.suptitle("Architecture and policy effects: modulus 257")

    save_plot(
        fig,
        output,
        "policy_architecture_t_count_effect.png",
    )


def plot_same_width(datasets, output):
    fig, axes = plt.subplots(
        1, 2,
        figsize=(13, 5),
        sharey=True,
    )

    for ax, (before, after) in zip(
        axes,
        ((5, 7), (17, 31)),
    ):
        for architecture, policy in GROUPS:
            selected = {
                row["operation"]: row
                for row in datasets["same_width_comparisons"]
                if row["field_modulus_before"] == before
                and row["field_modulus_after"] == after
                and row["architecture"] == architecture
                and row["mcx_policy"] == policy
            }

            ax.plot(
                OPERATIONS,
                [
                    selected[op]["t_count_change_percent"]
                    for op in OPERATIONS
                ],
                marker="o",
                label=group_label(architecture, policy),
            )

        ax.set_title(f"Modulus {before} → {after}")
        ax.set_ylabel("T-count change (%)")
        ax.tick_params(axis="x", rotation=35)
        ax.axhline(0, color="black", linewidth=0.8)
        ax.grid(alpha=0.25)

    axes[0].legend(fontsize=7)

    save_plot(
        fig,
        output,
        "same_width_modulus_comparison.png",
    )


def plot_guard_performance(receipts, output):
    indexed = {
        row["group_id"]: row
        for row in receipts
    }

    fig, axes = plt.subplots(
        1, 2,
        figsize=(12, 5),
    )

    labels = [
        str(p)
        for p in SUPPORTED_MODULI
    ]

    for architecture, policy in GROUPS:
        rows = [
            indexed[group_id(p, architecture, policy)]
            for p in SUPPORTED_MODULI
        ]

        label = group_label(architecture, policy)

        axes[0].plot(
            labels,
            [row["elapsed_seconds"] for row in rows],
            marker="o",
            label=label,
        )

        axes[1].plot(
            labels,
            [
                row["peak_rss_bytes"] / 1024**2
                for row in rows
            ],
            marker="o",
            label=label,
        )

    axes[0].set_ylabel("Worker runtime (seconds)")
    axes[1].set_ylabel("Observed peak RSS (MiB)")

    for ax in axes:
        ax.set_xlabel("Field modulus")
        ax.grid(alpha=0.25)

    axes[0].legend(fontsize=7)

    save_plot(
        fig,
        output,
        "guard_runtime_memory.png",
    )


def make_plots(indexed, receipts, datasets, output):
    plot_scaling(
        indexed,
        output,
        "logical_qubits",
        "Logical qubits",
        "logical_qubit_scaling.png",
    )

    plot_scaling(
        indexed,
        output,
        "t_count",
        "T-count",
        "t_count_scaling.png",
        log=True,
    )

    plot_inversion_bounds(indexed, output)

    plot_group_comparison(
        datasets["squaring_comparisons"],
        output,
        "t_count_change_percent",
        "Squaring T-count reduction (%)",
        "squaring_t_count_reduction.png",
        negate=True,
    )

    plot_group_comparison(
        datasets["inversion_relative_costs"],
        output,
        "inversion_to_multiplication_t_count_ratio",
        "Inversion / multiplication T-count",
        "inversion_relative_t_cost.png",
    )

    plot_policy_architecture(datasets, output)
    plot_same_width(datasets, output)
    plot_guard_performance(receipts, output)


def write_report(path, summary):
    rss = (
        summary["maximum_observed_worker_rss_bytes"]
        / 1024**2
    )

    lines = [
        "# QARW Parameterized Modular Arithmetic Resource Report",
        "",
        "## Experimental coverage",
        "",
        "- 90 source configurations.",
        "- 180 validated logical resource configurations.",
        "- 72 additional inverse component profiles.",
        "- 36 verified hierarchical inversion configurations.",
        "",
        "## Comparison coverage",
        "",
    ]

    for name, count in summary["comparison_counts"].items():
        lines.append(
            f"- {name.replace('_', ' ')}: {count}."
        )

    lines.extend([
        "",
        "## Architecture and decomposition observations",
        "",
        (
            "- Clean RCCX T-count equality across policies: "
            f"{summary['clean_rccx_policy_t_count_equal']}/"
            f"{summary['clean_rccx_policy_comparisons']}."
        ),
        (
            "- Architecture T-count equality under RCCX-chain: "
            f"{summary['rccx_chain_architecture_t_count_equal']}/"
            f"{summary['rccx_chain_architecture_comparisons']}."
        ),
        "",
        "Equality of T-count does not imply equality of every resource metric.",
        "",
        "## Largest tested field: modulus 257",
        "",
        "| Operation | Architecture | Policy | Qubits | T-count | T-depth LB | T-depth UB |",
        "|---|---|---|---:|---:|---:|---:|",
    ])

    for row in summary["largest_field_results"]:
        lines.append(
            f"| {row['operation']} "
            f"| {row['architecture']} "
            f"| {row['mcx_policy']} "
            f"| {row['logical_qubits']} "
            f"| {row['t_count']} "
            f"| {row['t_depth_lower_bound']} "
            f"| {row['t_depth_upper_bound']} |"
        )

    lines.extend([
        "",
        "## Execution telemetry",
        "",
        f"- Total worker runtime: {summary['total_worker_runtime_seconds']:.3f} seconds.",
        f"- Maximum observed worker RSS: {rss:.2f} MiB.",
        "",
        "Worker measurements describe the original classical benchmarking session.",
        "They are not quantum execution times or physical quantum memory estimates.",
        "",
        "## Methodology and limitations",
        "",
        "- Direct logical counts use exact supported Clifford+T gate definitions.",
        "- Hierarchical inversion counts are reconstructed from verified components.",
        "- Inversion T-depth is reported as lower and upper bounds.",
        "- Comparisons use matched moduli, operations, architectures and policies.",
        "- Primary curves cover field widths from three to nine bits.",
        "- Same-width controls distinguish modulus-dependent construction costs.",
        "- Logical resources are not physical fault-tolerant resource estimates.",
        "- The arithmetic is validated for a bounded toy-field catalog.",
        "- No extrapolation to cryptographic-scale curves is performed.",
        "",
    ])

    path.write_text("\n".join(lines))


PLOT_FILES = (
    "logical_qubit_scaling.png",
    "t_count_scaling.png",
    "inversion_t_depth_bounds.png",
    "squaring_t_count_reduction.png",
    "inversion_relative_t_cost.png",
    "policy_architecture_t_count_effect.png",
    "same_width_modulus_comparison.png",
    "guard_runtime_memory.png",
)


def run_study(
    source_dir=SOURCE_DIR,
    logical_dir=LOGICAL_DIR,
    output_dir=OUTPUT_DIR,
):
    output = Path(output_dir)

    indexed, receipts, hashes = load_verified_study(
        source_dir,
        logical_dir,
    )

    datasets = build_comparisons(indexed)

    summary = summarize(
        indexed,
        receipts,
        datasets,
    )

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    artifacts = []

    for name, rows in datasets.items():
        csv_path = output / f"{name}.csv"
        json_path = output / f"{name}.json"

        write_csv(csv_path, rows)
        write_json(json_path, rows)

        artifacts.extend((csv_path, json_path))

    summary_path = output / "summary_metrics.json"

    write_json(summary_path, summary)
    artifacts.append(summary_path)

    report_path = output / "parameterized_arithmetic_report.md"

    write_report(report_path, summary)
    artifacts.append(report_path)

    make_plots(
        indexed,
        receipts,
        datasets,
        output,
    )

    artifacts.extend(
        output / name
        for name in PLOT_FILES
    )

    manifest = {
        "schema_version": 1,
        "stage": "parameterized_arithmetic_comparison_reports",
        "model": "verified_arithmetic_comparison_v1",
        "source_sha256": hashes,
        "report_implementation_sha256": sha256_file(
            Path(__file__)
        ),
        "matplotlib_version": matplotlib.__version__,
        "comparison_counts": summary["comparison_counts"],
        "hierarchical_reconstruction_checks": 36,
        "extrapolation_performed": False,
        "output_sha256": {
            path.name: sha256_file(path)
            for path in artifacts
        },
    }

    write_json(
        output / "report_manifest.json",
        manifest,
    )

    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument("--source-dir", type=Path, default=SOURCE_DIR)
    parser.add_argument("--logical-dir", type=Path, default=LOGICAL_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)

    args = parser.parse_args(argv)

    manifest = run_study(
        args.source_dir,
        args.logical_dir,
        args.output_dir,
    )

    print("QARW PARAMETERIZED ARITHMETIC COMPARISON")

    for name, count in manifest["comparison_counts"].items():
        print(f"{name}: {count}")

    print("Hierarchical reconstruction checks: 36")
    print("Artifacts:", len(manifest["output_sha256"]))
    print("Saved:", args.output_dir.resolve())


if __name__ == "__main__":
    main()
