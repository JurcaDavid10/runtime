"""Reproducible reporting of parameterized ECDLP Fourier recovery."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from benchmark_ecc_parameterized_ecdlp_fourier import (
    DEFAULT_OUTPUT_DIRECTORY as SOURCE_DIRECTORY,
    DATASETS,
    require,
    read_json,
    write_json,
    write_csv,
    verify_hash,
    sha256_file,
    relative_path,
)


ROOT = Path(__file__).resolve().parent

DEFAULT_SOURCE_DIRECTORY = SOURCE_DIRECTORY

DEFAULT_OUTPUT_DIRECTORY = (
    DEFAULT_SOURCE_DIRECTORY.parent
    / "comparison_reports"
)

MODULI = (
    5, 7, 11, 17, 31, 61, 127, 251, 257,
)

EXPECTED_COUNTS = {
    "fourier_recovery_resources": 95,
    "measured_circuit_resources": 688,
    "extended_width_tradeoffs": 72,
    "sampling_runs": 360,
    "sampling_summary": 72,
    "composite_policy_resources": 6,
}

ARCHITECTURES = (
    "exact_mcx",
    "clean_rccx",
)

COMPOSITIONS = (
    "candidate_copy",
    "controlled_copy",
)

COLORS = {
    "exact_mcx": "#2563eb",
    "clean_rccx": "#dc2626",
}

LINESTYLES = {
    "candidate_copy": "--",
    "controlled_copy": "-",
}

FIGURES = (
    "recovery_probability_scaling.png",
    "symmetric_width_recovery.png",
    "sampling_convergence.png",
    "extended_width_resource_tradeoffs.png",
    "full_width_measured_resource_scaling.png",
    "shot_budget_comparison.png",
    "composite_policy_comparison.png",
    "resource_recovery_tradeoff.png",
)


# ============================================================
# INTEGRITY-VERIFIED SOURCE DATA
# ============================================================

def load_verified_resources(
    directory=DEFAULT_SOURCE_DIRECTORY,
):
    directory = Path(directory)

    manifest_path = (
        directory / "experiment_manifest.json"
    )

    manifest = read_json(
        manifest_path
    )

    require(
        manifest["experiment"]
        == "ecc_parameterized_ecdlp_fourier_recovery",
        "Unexpected Fourier recovery experiment",
    )

    require(
        manifest["dataset_counts"]
        == EXPECTED_COUNTS,
        "Unexpected benchmark configuration counts",
    )

    for section in (
        "source_sha256",
        "input_sha256",
    ):
        for filename, expected in manifest[
            section
        ].items():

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

    datasets = {}

    for name in DATASETS:

        rows = read_json(
            directory / f"{name}.json"
        )

        require(
            len(rows) == EXPECTED_COUNTS[name],
            f"Unexpected dataset count: {name}",
        )

        datasets[name] = rows

    source_hashes = dict(
        manifest["source_sha256"]
    )

    source_hashes[
        relative_path(__file__)
    ] = sha256_file(__file__)

    input_hashes = dict(
        manifest["input_sha256"]
    )

    input_hashes[
        relative_path(manifest_path)
    ] = sha256_file(manifest_path)

    for filename, expected in manifest[
        "output_sha256"
    ].items():

        input_hashes[
            relative_path(directory / filename)
        ] = expected

    provenance = {
        "source_experiment": manifest[
            "experiment"
        ],
        "source_sha256": source_hashes,
        "input_sha256": input_hashes,
    }

    return datasets, provenance


# ============================================================
# IDEAL AND BINARY RECOVERY COMPARISONS
# ============================================================

def unique_row(rows, message):
    require(
        len(rows) == 1,
        message,
    )

    return rows[0]


def curve_recovery_comparisons(rows):
    result = []

    for p in MODULI:

        selected = [
            row for row in rows
            if row["modulus"] == p
        ]

        ideal = unique_row(
            [
                row for row in selected
                if row["domain_kind"] == (
                    "ideal_subgroup_reference"
                )
            ],
            "Missing unique ideal reference",
        )

        width = ideal["full_scalar_width"]

        full = unique_row(
            [
                row for row in selected
                if row["domain_kind"] == "binary"
                and row["k_bits"] == width
                and row["ell_bits"] == width
            ],
            "Missing unique full-width reference",
        )

        extended = unique_row(
            [
                row for row in selected
                if row["domain_kind"] == "binary"
                and row["k_bits"] == width + 1
                and row["ell_bits"] == width + 1
            ],
            "Missing unique extended-width reference",
        )

        ideal_probability = ideal[
            "verified_candidate_probability"
        ]

        full_probability = full[
            "verified_candidate_probability"
        ]

        extended_probability = extended[
            "verified_candidate_probability"
        ]

        result.append({
            "case_id": ideal["case_id"],
            "modulus": p,
            "subgroup_order": ideal["subgroup_order"],
            "reference_scalar": ideal["reference_scalar"],
            "full_scalar_width": width,
            "extended_scalar_width": width + 1,
            "ideal_verified_probability": (
                ideal_probability
            ),
            "full_verified_probability": (
                full_probability
            ),
            "extended_verified_probability": (
                extended_probability
            ),
            "verified_probability_improvement_pp": (
                100.0
                * (
                    extended_probability
                    - full_probability
                )
            ),
            "full_minimum_shots_95_percent": (
                full["minimum_shots_95_percent"]
            ),
            "extended_minimum_shots_95_percent": (
                extended["minimum_shots_95_percent"]
            ),
            "full_minimum_shots_99_percent": (
                full["minimum_shots_99_percent"]
            ),
            "extended_minimum_shots_99_percent": (
                extended["minimum_shots_99_percent"]
            ),
        })

    return result


# ============================================================
# COMPARATIVE RESOURCE SELECTIONS
# ============================================================

def select_full_width_resources(rows):
    result = [
        row for row in rows
        if row["stage_policy"] == "skip_identity"
        and row["k_bits"] == row["full_scalar_width"]
        and row["ell_bits"] == row["full_scalar_width"]
    ]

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
        for row in result
    }

    require(
        len(result) == 36
        and actual == expected,
        "Incomplete full-width resource selection",
    )

    return result


def select_width_tradeoffs(rows):
    result = sorted(
        [
            row for row in rows
            if row["architecture"] == "exact_mcx"
            and row["composition"] == "controlled_copy"
            and row["stage_policy"] == "skip_identity"
        ],
        key=lambda row: row["modulus"],
    )

    require(
        tuple(
            row["modulus"]
            for row in result
        ) == MODULI,
        "Incomplete selected trade-off curve coverage",
    )

    return result


# ============================================================
# AGGREGATED SAMPLING CONVERGENCE
# ============================================================

def aggregate_sampling(rows):
    result = []

    shot_counts = sorted({
        row["shots"]
        for row in rows
    })

    for shots in shot_counts:

        selected = [
            row for row in rows
            if row["shots"] == shots
        ]

        trial_count = sum(
            row["seed_count"]
            for row in selected
        )

        successful_runs = sum(
            row["successful_runs"]
            for row in selected
        )

        total_shots = sum(
            row["total_shots"]
            for row in selected
        )

        total_verified = sum(
            row["total_verified_count"]
            for row in selected
        )

        theoretical_run_probability = (
            sum(
                row["seed_count"]
                * row[
                    "theoretical_multi_shot_probability"
                ]
                for row in selected
            )
            / trial_count
        )

        theoretical_single_probability = (
            sum(
                row["total_shots"]
                * row[
                    "theoretical_single_sample_probability"
                ]
                for row in selected
            )
            / total_shots
        )

        mean_absolute_error = (
            sum(
                row[
                    "absolute_single_sample_probability_error"
                ]
                for row in selected
            )
            / len(selected)
        )

        result.append({
            "shots": shots,
            "trial_count": trial_count,
            "successful_runs": successful_runs,
            "total_shots": total_shots,
            "observed_run_recovery_probability": (
                successful_runs / trial_count
            ),
            "theoretical_run_recovery_probability": (
                theoretical_run_probability
            ),
            "observed_single_sample_probability": (
                total_verified / total_shots
            ),
            "theoretical_single_sample_probability": (
                theoretical_single_probability
            ),
            "mean_absolute_cell_probability_error_pp": (
                100.0 * mean_absolute_error
            ),
        })

    return result


# ============================================================
# SCIENTIFIC SUMMARY
# ============================================================

def build_analysis(datasets):

    recovery = curve_recovery_comparisons(
        datasets["fourier_recovery_resources"]
    )

    resources = select_full_width_resources(
        datasets["measured_circuit_resources"]
    )

    tradeoffs = select_width_tradeoffs(
        datasets["extended_width_tradeoffs"]
    )

    sampling = aggregate_sampling(
        datasets["sampling_summary"]
    )

    measured = datasets[
        "measured_circuit_resources"
    ]

    runs = datasets[
        "sampling_runs"
    ]

    runs_at_least_10 = [
        row for row in runs
        if row["shots"] >= 10
    ]

    lower_expected_cost = [
        row["modulus"]
        for row in tradeoffs
        if row[
            "expected_source_operation_change_percent"
        ] < 0
    ]

    lower_99_cost = [
        row["modulus"]
        for row in tradeoffs
        if row[
            "source_operation_change_99_percent"
        ] < 0
    ]

    summary = {
        "dataset_counts": {
            name: len(rows)
            for name, rows in datasets.items()
        },
        "total_dataset_records": sum(
            len(rows)
            for rows in datasets.values()
        ),
        "minimum_qubits": min(
            row["num_qubits"]
            for row in measured
        ),
        "maximum_qubits": max(
            row["num_qubits"]
            for row in measured
        ),
        "maximum_measured_source_operations": max(
            row["measured_source_operations"]
            for row in measured
        ),
        "maximum_measured_source_depth_upper_bound": max(
            row["measured_source_depth_upper_bound"]
            for row in measured
        ),
        "curves_with_recovery_improvement": sum(
            row[
                "verified_probability_improvement_pp"
            ] > 0
            for row in recovery
        ),
        "curves_with_lower_expected_source_cost": (
            lower_expected_cost
        ),
        "curves_with_lower_99_percent_source_cost": (
            lower_99_cost
        ),
        "maximum_recovery_improvement_pp": max(
            row[
                "verified_probability_improvement_pp"
            ]
            for row in recovery
        ),
        "best_expected_cost_tradeoff": min(
            tradeoffs,
            key=lambda row: row[
                "expected_source_operation_change_percent"
            ],
        ),
        "best_99_percent_cost_tradeoff": min(
            tradeoffs,
            key=lambda row: row[
                "source_operation_change_99_percent"
            ],
        ),
        "total_sampling_runs": len(runs),
        "recovered_sampling_runs": sum(
            row["recovered"]
            for row in runs
        ),
        "sampling_runs_at_least_10": len(
            runs_at_least_10
        ),
        "recovered_sampling_runs_at_least_10": sum(
            row["recovered"]
            for row in runs_at_least_10
        ),
        "curve_recovery_comparisons": recovery,
        "selected_width_tradeoffs": tradeoffs,
        "sampling_convergence": sampling,
        "composite_policy_resources": (
            datasets["composite_policy_resources"]
        ),
        "tradeoff_selection": {
            "architecture": "exact_mcx",
            "composition": "controlled_copy",
            "stage_policy": "skip_identity",
        },
    }

    return {
        "recovery": recovery,
        "full_width": resources,
        "tradeoffs": tradeoffs,
        "sampling": sampling,
        "summary": summary,
    }


# ============================================================
# VISUALIZATION HELPERS
# ============================================================

def save_figure(fig, path):
    fig.tight_layout()

    fig.savefig(
        path,
        dpi=180,
        metadata={"Software": "QARW"},
    )

    plt.close(fig)


def decorate_curve_axis(
    ax,
    ylabel,
):
    ax.set_xticks(
        range(len(MODULI)),
        [str(p) for p in MODULI],
    )

    ax.set_xlabel(
        "Prime-field modulus p"
    )

    ax.set_ylabel(ylabel)

    ax.grid(
        axis="y",
        alpha=0.25,
    )


# ============================================================
# RECOVERY PROBABILITY SCALING
# ============================================================

def plot_recovery_scaling(rows, path):
    fig, ax = plt.subplots(
        figsize=(11, 5.5)
    )

    positions = np.arange(
        len(rows)
    )

    width = 0.24

    series = (
        (
            "ideal_verified_probability",
            "Ideal subgroup reference",
            "#64748b",
        ),
        (
            "full_verified_probability",
            "Full-width binary",
            "#2563eb",
        ),
        (
            "extended_verified_probability",
            "Extended-width binary",
            "#16a34a",
        ),
    )

    for index, (key, label, color) in enumerate(
        series
    ):
        ax.bar(
            positions + (index - 1) * width,
            [
                100 * row[key]
                for row in rows
            ],
            width=width,
            label=label,
            color=color,
        )

    decorate_curve_axis(
        ax,
        "Verified single-sample probability (%)",
    )

    ax.set_ylim(0, 105)

    ax.set_title(
        "Ideal ECDLP recovery across prime-field curves"
    )

    ax.legend()

    save_figure(fig, path)


def plot_symmetric_width_recovery(rows, path):
    fig, ax = plt.subplots(
        figsize=(10, 5.5)
    )

    for p in (
        17,
        61,
        251,
        257,
    ):
        selected = sorted(
            [
                row for row in rows
                if row["modulus"] == p
                and row["domain_kind"] == "binary"
                and row["k_bits"] == row["ell_bits"]
            ],
            key=lambda row: row["k_bits"],
        )

        ax.plot(
            [
                row["k_bits"]
                for row in selected
            ],
            [
                100 * row[
                    "verified_candidate_probability"
                ]
                for row in selected
            ],
            marker="o",
            linewidth=1.8,
            label=f"p={p}",
        )

    ax.set_xlabel(
        "Qubits per scalar register"
    )

    ax.set_ylabel(
        "Verified single-sample probability (%)"
    )

    ax.set_xticks(
        range(1, 11)
    )

    ax.set_ylim(0, 105)

    ax.set_title(
        "Recovery versus symmetric scalar-register width"
    )

    ax.grid(alpha=0.25)

    ax.legend()

    save_figure(fig, path)


# ============================================================
# SAMPLING CONVERGENCE
# ============================================================

def plot_sampling_convergence(rows, path):
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(13, 5.2),
    )

    shots = [
        row["shots"]
        for row in rows
    ]

    axes[0].plot(
        shots,
        [
            row[
                "mean_absolute_cell_probability_error_pp"
            ]
            for row in rows
        ],
        marker="o",
        color="#2563eb",
    )

    axes[0].set_ylabel(
        "Mean absolute single-sample error (pp)"
    )

    axes[0].set_title(
        "Empirical probability convergence"
    )

    axes[1].plot(
        shots,
        [
            100 * row[
                "observed_run_recovery_probability"
            ]
            for row in rows
        ],
        marker="o",
        color="#16a34a",
        label="Observed run recovery",
    )

    axes[1].plot(
        shots,
        [
            100 * row[
                "theoretical_run_recovery_probability"
            ]
            for row in rows
        ],
        marker="s",
        linestyle="--",
        color="#64748b",
        label="Ideal prediction",
    )

    axes[1].set_ylabel(
        "Probability of at least one recovery (%)"
    )

    axes[1].set_ylim(0, 105)

    axes[1].set_title(
        "Independent multi-shot recovery"
    )

    axes[1].legend()

    for ax in axes:
        ax.set_xscale("log")

        ax.set_xticks(
            shots,
            [str(value) for value in shots],
        )

        ax.set_xlabel(
            "Independent samples per run"
        )

        ax.grid(alpha=0.25)

    save_figure(fig, path)


# ============================================================
# EXTENDED WIDTH RESOURCE TRADE-OFFS
# ============================================================

def plot_width_tradeoffs(rows, path):
    fig, ax = plt.subplots(
        figsize=(12, 6)
    )

    positions = np.arange(
        len(rows)
    )

    width = 0.24

    series = (
        (
            "source_operation_increase_percent",
            "Per-run source operations",
            "#94a3b8",
        ),
        (
            "expected_source_operation_change_percent",
            "Expected cumulative source operations",
            "#2563eb",
        ),
        (
            "source_operation_change_99_percent",
            "99% recovery budget",
            "#16a34a",
        ),
    )

    for index, (key, label, color) in enumerate(
        series
    ):
        ax.bar(
            positions + (index - 1) * width,
            [
                row[key]
                for row in rows
            ],
            width=width,
            label=label,
            color=color,
        )

    ax.axhline(
        0,
        color="#334155",
        linewidth=1,
    )

    decorate_curve_axis(
        ax,
        "Source-operation change (%)",
    )

    ax.set_title(
        "Extending both scalar registers: "
        "exact-MCX controlled-copy"
    )

    ax.legend()

    save_figure(fig, path)


# ============================================================
# COMPLETE MEASURED CIRCUIT RESOURCES
# ============================================================

def plot_measured_scaling(rows, path):
    fig, ax = plt.subplots(
        figsize=(10, 5.5)
    )

    for architecture in ARCHITECTURES:
        for composition in COMPOSITIONS:

            selected = {
                row["modulus"]: row
                for row in rows
                if row["architecture"] == architecture
                and row["composition"] == composition
            }

            ax.plot(
                range(len(MODULI)),
                [
                    selected[p][
                        "measured_source_operations"
                    ]
                    for p in MODULI
                ],
                color=COLORS[architecture],
                linestyle=LINESTYLES[composition],
                marker="o",
                linewidth=1.8,
                label=f"{architecture} / {composition}",
            )

    decorate_curve_axis(
        ax,
        "Expanded measured source operations",
    )

    ax.set_yscale("log")

    ax.set_title(
        "Full-width measured ECDLP source-resource scaling"
    )

    ax.legend(fontsize=8)

    save_figure(fig, path)


# ============================================================
# MINIMUM SHOT BUDGETS
# ============================================================

def plot_shot_budgets(rows, path):
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(13, 5.2),
    )

    positions = np.arange(
        len(rows)
    )

    width = 0.34

    for ax, target in zip(
        axes,
        (95, 99),
    ):
        ax.bar(
            positions - width / 2,
            [
                row[
                    f"full_minimum_shots_{target}_percent"
                ]
                for row in rows
            ],
            width=width,
            color="#2563eb",
            label="Full width",
        )

        ax.bar(
            positions + width / 2,
            [
                row[
                    f"extended_minimum_shots_{target}_percent"
                ]
                for row in rows
            ],
            width=width,
            color="#16a34a",
            label="Extended width",
        )

        decorate_curve_axis(
            ax,
            "Minimum independent samples",
        )

        ax.set_title(
            f"{target}% ideal recovery probability"
        )

        ax.legend()

    save_figure(fig, path)


# ============================================================
# COMPOSITE SUBGROUP POLICY TRADE-OFFS
# ============================================================

def plot_composite_policy(rows, path):
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(12, 5),
    )

    kinds = (
        "exact_subgroup_binary",
        "binary_short_first",
        "binary_extended",
    )

    labels = (
        "Exact 3+3",
        "Unequal 2+3",
        "Extended 4+4",
    )

    indexed = {
        (
            row["domain_kind"],
            row["recovery_policy"],
        ): row
        for row in rows
    }

    positions = np.arange(
        len(kinds)
    )

    width = 0.34

    for index, policy in enumerate(
        (
            "unit_only",
            "solve_congruence",
        )
    ):
        offset = (
            index - 0.5
        ) * width

        selected = [
            indexed[(kind, policy)]
            for kind in kinds
        ]

        color = (
            "#2563eb"
            if index == 0
            else "#16a34a"
        )

        axes[0].bar(
            positions + offset,
            [
                100 * row[
                    "verified_candidate_probability"
                ]
                for row in selected
            ],
            width=width,
            color=color,
            label=policy,
        )

        axes[1].bar(
            positions + offset,
            [
                row[
                    "expected_verifications_per_sample"
                ]
                for row in selected
            ],
            width=width,
            color=color,
            label=policy,
        )

    axes[0].set_ylabel(
        "Verified recovery probability (%)"
    )

    axes[0].set_ylim(0, 105)

    axes[1].set_ylabel(
        "Expected candidate verifications per sample"
    )

    for ax in axes:

        ax.set_xticks(
            positions,
            labels,
        )

        ax.grid(
            axis="y",
            alpha=0.25,
        )

        ax.legend()

    fig.suptitle(
        "Composite-order subgroup recovery: order 8"
    )

    save_figure(fig, path)


# ============================================================
# RESOURCE-RECOVERY RELATIONSHIP
# ============================================================

def plot_resource_recovery(rows, path):
    fig, ax = plt.subplots(
        figsize=(10, 5.8)
    )

    colors = {
        17: "#2563eb",
        61: "#16a34a",
        257: "#dc2626",
    }

    for p in (
        17,
        61,
        257,
    ):
        selected = [
            row for row in rows
            if row["modulus"] == p
            and row["architecture"] == "exact_mcx"
            and row["composition"] == "controlled_copy"
            and row["stage_policy"] == "skip_identity"
        ]

        ax.scatter(
            [
                row["measured_source_operations"]
                for row in selected
            ],
            [
                100 * row[
                    "verified_candidate_probability"
                ]
                for row in selected
            ],
            color=colors[p],
            alpha=0.65,
            label=f"p={p}",
        )

        for row in selected:

            width = row["full_scalar_width"]

            pair = (
                row["k_bits"],
                row["ell_bits"],
            )

            if pair == (width, width):
                marker = "s"

            elif pair == (
                width + 1,
                width + 1,
            ):
                marker = "^"

            else:
                continue

            ax.scatter(
                row["measured_source_operations"],
                100 * row[
                    "verified_candidate_probability"
                ],
                marker=marker,
                color=colors[p],
                edgecolor="#172554",
                s=85,
            )

    ax.set_xscale("log")

    ax.set_ylim(0, 105)

    ax.set_xlabel(
        "Measured source operations per execution"
    )

    ax.set_ylabel(
        "Verified single-sample probability (%)"
    )

    ax.set_title(
        "Resource-recovery trade-offs\n"
        "Squares: full width; triangles: extended width"
    )

    ax.grid(alpha=0.25)

    ax.legend()

    save_figure(fig, path)


# ============================================================
# MARKDOWN SCIENTIFIC REPORT
# ============================================================

def write_markdown_report(
    path,
    analysis,
):
    summary = analysis["summary"]

    lines = [
        "# Parameterized ECDLP Fourier recovery resource analysis",
        "",
        "## Benchmark coverage",
        "",
        "- Nine primary prime-field reference curves.",
        "- 95 ideal and binary Fourier reference configurations.",
        "- 688 measured quantum circuit resource configurations.",
        "- 360 seeded sampling runs.",
        "- Supplementary order-eight subgroup policy comparison.",
        "",
        "## Recovery probability",
        "",
        "| p | Ideal (%) | Full (%) | Extended (%) | Gain (pp) |",
        "|---:|---:|---:|---:|---:|",
    ]

    for row in analysis["recovery"]:

        lines.append(
            f"| {row['modulus']} | "
            f"{100 * row['ideal_verified_probability']:.4f} | "
            f"{100 * row['full_verified_probability']:.4f} | "
            f"{100 * row['extended_verified_probability']:.4f} | "
            f"{row['verified_probability_improvement_pp']:.4f} |"
        )

    lines.extend([
        "",
        "## Complete measured circuit resources",
        "",
        f"- Minimum qubits: {summary['minimum_qubits']:,}",
        f"- Maximum qubits: {summary['maximum_qubits']:,}",
        "- Maximum measured source operations: "
        f"{summary['maximum_measured_source_operations']:,}",
        "- Maximum measured source depth upper bound: "
        f"{summary['maximum_measured_source_depth_upper_bound']:,}",
        "",
        "## Extended scalar-register trade-offs",
        "",
        "Selected construction: exact-MCX, controlled-copy, "
        "skip-identity.",
        "",
        "| p | Per-run change (%) | Expected cumulative change (%) "
        "| 99% recovery budget change (%) |",
        "|---:|---:|---:|---:|",
    ])

    for row in analysis["tradeoffs"]:

        lines.append(
            f"| {row['modulus']} | "
            f"{row['source_operation_increase_percent']:+.4f} | "
            f"{row['expected_source_operation_change_percent']:+.4f} | "
            f"{row['source_operation_change_99_percent']:+.4f} |"
        )

    lines.extend([
        "",
        "Negative changes indicate reduced cumulative source "
        "operations relative to the original full-width circuit.",
        "",
        "The expected cumulative source workload equals the "
        "per-execution source-operation count divided by the "
        "ideal single-sample verified recovery probability.",
        "",
        "The fixed-budget workload multiplies the per-execution "
        "source-operation count by the minimum independent "
        "executions needed for the target recovery probability.",
        "",
        "## Seeded sampling",
        "",
        "| Shots per run | Recovered runs | Total runs | "
        "Mean absolute probability error (pp) |",
        "|---:|---:|---:|---:|",
    ])

    for row in analysis["sampling"]:

        lines.append(
            f"| {row['shots']} | "
            f"{row['successful_runs']} | "
            f"{row['trial_count']} | "
            f"{row['mean_absolute_cell_probability_error_pp']:.4f} |"
        )

    lines.extend([
        "",
        "## Composite subgroup recovery",
        "",
        "For the exact order-eight subgroup, generalized "
        "congruence recovery increases the verified probability "
        "from 50% to 87.5%, while increasing the expected "
        "classical candidate verifications from 0.5 to 1.5 "
        "per sample.",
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
        "- Toy elliptic curves and selected reference public keys.",
        "- Ideal noise-free quantum probability distributions.",
        "- Exact subgroup-domain references are mathematical "
        "baselines, not binary-register circuit implementations.",
        "- Nearest-frequency post-processing heuristic.",
        "- Reference multinomial sampling rather than hardware "
        "execution.",
        "- Five seeds per sampling configuration.",
        "- Source gate counts are not uniformly weighted logical "
        "or physical gate costs.",
        "- Expanded arithmetic depth is a conservative upper bound.",
        "- Independent identical execution assumption for "
        "cumulative recovery budgets.",
        "- Classical candidate verification cost is accounted "
        "for separately from quantum source operations.",
        "- No Clifford-T rotation synthesis or physical "
        "fault-tolerant resource estimation.",
        "- No direct extrapolation to production cryptographic "
        "key sizes.",
    ])

    Path(path).write_text(
        "\n".join(lines).rstrip() + "\n",
        encoding="utf-8",
    )


# ============================================================
# REPRODUCIBLE REPORT ARTIFACTS
# ============================================================

def write_report(
    source_directory=DEFAULT_SOURCE_DIRECTORY,
    output_directory=DEFAULT_OUTPUT_DIRECTORY,
):
    datasets, provenance = (
        load_verified_resources(
            source_directory
        )
    )

    analysis = build_analysis(
        datasets
    )

    output = Path(
        output_directory
    )

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    tabular = {
        "curve_recovery_comparisons": (
            analysis["recovery"]
        ),
        "selected_width_tradeoffs": (
            analysis["tradeoffs"]
        ),
        "full_width_measured_resources": (
            analysis["full_width"]
        ),
    }

    filenames = []

    for name, rows in tabular.items():

        json_name = f"{name}.json"

        csv_name = f"{name}.csv"

        write_json(
            output / json_name,
            rows,
        )

        write_csv(
            output / csv_name,
            rows,
        )

        filenames.extend([
            json_name,
            csv_name,
        ])

    write_json(
        output / "summary_metrics.json",
        analysis["summary"],
    )

    filenames.append(
        "summary_metrics.json"
    )

    plot_recovery_scaling(
        analysis["recovery"],
        output / FIGURES[0],
    )

    plot_symmetric_width_recovery(
        datasets["fourier_recovery_resources"],
        output / FIGURES[1],
    )

    plot_sampling_convergence(
        analysis["sampling"],
        output / FIGURES[2],
    )

    plot_width_tradeoffs(
        analysis["tradeoffs"],
        output / FIGURES[3],
    )

    plot_measured_scaling(
        analysis["full_width"],
        output / FIGURES[4],
    )

    plot_shot_budgets(
        analysis["recovery"],
        output / FIGURES[5],
    )

    plot_composite_policy(
        datasets["composite_policy_resources"],
        output / FIGURES[6],
    )

    plot_resource_recovery(
        datasets["measured_circuit_resources"],
        output / FIGURES[7],
    )

    filenames.extend(FIGURES)

    report_name = (
        "parameterized_ecdlp_fourier_recovery_report.md"
    )

    write_markdown_report(
        output / report_name,
        analysis,
    )

    filenames.append(report_name)

    manifest = {
        "schema_version": 1,
        "experiment": (
            "ecc_parameterized_ecdlp_fourier_comparative_report"
        ),
        "source_experiment": provenance[
            "source_experiment"
        ],
        "dataset_counts": EXPECTED_COUNTS,
        "figure_count": len(FIGURES),
        "full_width_configuration_count": len(
            analysis["full_width"]
        ),
        "curve_recovery_comparison_count": len(
            analysis["recovery"]
        ),
        "selected_tradeoff_count": len(
            analysis["tradeoffs"]
        ),
        "source_sha256": provenance["source_sha256"],
        "input_sha256": provenance["input_sha256"],
        "output_sha256": {
            filename: sha256_file(
                output / filename
            )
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

    print(
        "=== ECDLP FOURIER RECOVERY COMPARATIVE REPORT ==="
    )

    for key in (
        "full_width_configuration_count",
        "curve_recovery_comparison_count",
        "selected_tradeoff_count",
        "figure_count",
    ):
        print(
            f"{key}: {manifest[key]}"
        )

    print(
        "Verified report artifacts:",
        len(manifest["output_sha256"]),
    )

    print(
        "Outputs:",
        args.output_dir,
    )

    print(
        "PASS: ECDLP Fourier recovery report generated."
    )


if __name__ == "__main__":
    main()