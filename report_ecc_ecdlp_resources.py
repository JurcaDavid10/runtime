"""Generate validated comparative reports for the modulo-17 ECDLP study."""

import argparse
import json
import math

from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.colors import ListedColormap

from consolidate_ecc_ecdlp_resources import (
    ARCHITECTURES,
    POLICIES,
    WIDTHS,
    LEVELS,
    EPSILONS,
    load_and_compose,
    read_verified,
    require,
    sha256_file,
)

from ecc_ecdlp_reference import (
    oracle_labels,
    fourier_distribution,
    recovery_statistics,
)


ROOT = Path("benchmark_outputs")

END_TO_END = Path("ecc_ecdlp/end_to_end_resources")

SAMPLING = Path("ecc_ecdlp/sampling/sampling_results.json")

OUTPUT_ROOT = ROOT / "ecc_ecdlp/comparison_reports"

REPORT_EPSILON = 1e-3

SHOT_COUNTS = (100, 1000, 10000)
SEEDS = (42, 101, 202, 303, 404)

ARCH_LABELS = {
    "baseline": "Baseline",
    "optimized_rccx": "Optimized RCCX",
}

POLICY_LABELS = {
    "ccx_chain": "CCX chain",
    "rccx_chain": "RCCX chain",
}

COLORS = {
    "baseline": "#2468a2",
    "optimized_rccx": "#c05227",
}

POLICY_STYLES = {
    "ccx_chain": "-",
    "rccx_chain": "--",
}

PRECISION_COLORS = {
    1e-2: "#2468a2",
    1e-3: "#277c66",
    1e-4: "#c05227",
}

FIGURES = (
    "source_scaling.png",
    "compiler_coverage.png",
    "compiler_scaling.png",
    "logical_scaling.png",
    "logical_tradeoffs.png",
    "fourier_precision.png",
    "sampling_validation.png",
)

OUTCOMES = ("verified", "rejected", "uninformative")


def validate_sampling(report):
    require(
        report["method"]
        == "conditional_scalar_statevector_multinomial",
        "Unexpected sampling method",
    )

    require(
        report["domain_size"] == 32
        and report["public_key"] == [0, 6],
        "Unexpected sampling configuration",
    )

    error = report["max_reference_probability_error"]

    require(
        math.isfinite(error) and 0 <= error < 1e-10,
        "Excessive sampling reference error",
    )

    theoretical = report["theoretical"]

    require(
        theoretical["domain_size"] == 32,
        "Unexpected theoretical domain",
    )

    probabilities = {
        "verified": theoretical[
            "verified_candidate_probability"
        ],
        "rejected": theoretical[
            "rejected_candidate_probability"
        ],
        "uninformative": theoretical[
            "uninformative_probability"
        ],
    }

    require(
        all(
            math.isfinite(value) and 0 <= value <= 1
            for value in probabilities.values()
        )
        and math.isclose(
            sum(probabilities.values()),
            1.0,
            abs_tol=1e-10,
            rel_tol=0,
        ),
        "Invalid theoretical sampling probabilities",
    )

    # Independently re-evaluate the analytical reference.
    reference = recovery_statistics(
        fourier_distribution(oracle_labels(32))
    )

    for field in (
        "verified_candidate_probability",
        "rejected_candidate_probability",
        "uninformative_probability",
    ):
        require(
            math.isclose(
                theoretical[field],
                reference[field],
                rel_tol=0,
                abs_tol=1e-10,
            ),
            f"Sampling reference mismatch: {field}",
        )

    runs = report["runs"]
    identities = set()

    for run in runs:
        shots = run["shots"]
        identity = shots, run["seed"]

        require(
            identity not in identities,
            "Duplicate sampling configuration",
        )

        identities.add(identity)

        counts = {
            label: run[f"{label}_count"]
            for label in OUTCOMES
        }

        require(
            all(
                type(count) is int and count >= 0
                for count in counts.values()
            )
            and sum(counts.values()) == shots,
            "Invalid sampling outcome counts",
        )

        for label in OUTCOMES:
            probability_field = (
                f"{label}_candidate_probability"
                if label != "uninformative"
                else "uninformative_probability"
            )

            require(
                math.isclose(
                    run[probability_field],
                    counts[label] / shots,
                    abs_tol=1e-12,
                    rel_tol=0,
                ),
                "Sampling frequency mismatch",
            )

        recovered = counts["verified"] > 0

        require(
            type(run["recovered"]) is bool
            and run["recovered"] == recovered,
            "Inconsistent recovery status",
        )

        require(
            run["recovered_scalar"] == (
                7 if recovered else None
            ),
            "Unexpected recovered toy-curve scalar",
        )

        require(
            run["verified_candidates"] == (
                {"7": counts["verified"]}
                if recovered else {}
            ),
            "Inconsistent verified candidates",
        )

    require(
        identities == {
            (shots, seed)
            for shots in SHOT_COUNTS
            for seed in SEEDS
        },
        "Incomplete sampling configuration matrix",
    )

    return probabilities


def load_snapshot(root):
    root = Path(root)

    source, compiler, logical, hashes = load_and_compose(root)

    def read(relative, expected=None):
        raw, digest = read_verified(root / relative, expected)
        hashes[str(relative)] = digest
        return json.loads(raw)

    manifest = read(END_TO_END / "experiment_manifest.json")

    upstream = {
        name: digest
        for name, digest in hashes.items()
        if name != str(END_TO_END / "experiment_manifest.json")
    }

    require(
        manifest["input_sha256"] == upstream,
        "End-to-end input provenance mismatch",
    )

    require(
        manifest["full_arithmetic_circuit_constructed"] is False
        and manifest["joint_compilation_performed"] is False,
        "Unexpected resource composition scope",
    )

    datasets = {
        "source_resources": source,
        "compiler_resources": compiler,
        "logical_resources": logical,
    }

    expected_outputs = {
        f"{name}.{extension}"
        for name in datasets
        for extension in ("csv", "json")
    }

    require(
        set(manifest["output_sha256"]) == expected_outputs,
        "Incomplete end-to-end output manifest",
    )

    for name, digest in manifest["output_sha256"].items():
        relative = END_TO_END / name

        _, actual = read_verified(root / relative, digest)

        hashes[str(relative)] = actual

    for name, expected in datasets.items():

        actual = read(
            END_TO_END / f"{name}.json",
            manifest["output_sha256"][f"{name}.json"],
        )

        require(
            actual == expected,
            f"Saved resource composition mismatch: {name}",
        )

    require(
        manifest["source_configurations"] == len(source)
        and manifest["compiler_configurations"] == len(compiler)
        and manifest["logical_configurations"] == len(logical),
        "Manifest coverage mismatch",
    )

    require(
        manifest["compiler_status_counts"]
        == dict(Counter(row["status"] for row in compiler)),
        "Compiler status count mismatch",
    )

    require(
        manifest["logical_status_counts"]
        == dict(Counter(row["status"] for row in logical)),
        "Logical status count mismatch",
    )

    sampling = read(SAMPLING)

    theoretical = validate_sampling(sampling)

    return {
        "source": source,
        "compiler": compiler,
        "logical": logical,
        "sampling": sampling,
        "theoretical": theoretical,
        "input_sha256": hashes,
    }


def select_logical(logical, architecture, policy, epsilon):
    return sorted(
        (
            row for row in logical
            if row["architecture"] == architecture
            and row["mcx_policy"] == policy
            and row["epsilon_per_rotation"] == epsilon
            and row["status"] == "validated"
        ),
        key=lambda row: row["k_bits"],
    )


def full_width_logical(logical, epsilon):
    rows = [
        row for row in logical
        if row["k_bits"] == 5
        and row["epsilon_per_rotation"] == epsilon
        and row["status"] == "validated"
    ]

    return sorted(
        rows,
        key=lambda row: (
            row["architecture"],
            row["mcx_policy"],
        ),
    )


def percent_reduction(baseline, optimized):
    require(baseline > 0, "Invalid comparison denominator")

    return 100 * (baseline - optimized) / baseline


def make_summary(study):
    logical = study["logical"]
    sampling = study["sampling"]

    comparisons = []

    for epsilon in (1e-2, 1e-3):
        rows = full_width_logical(logical, epsilon)

        indexed = {
            (row["architecture"], row["mcx_policy"]): row
            for row in rows
        }

        baseline = indexed[("baseline", "ccx_chain")]

        optimized = indexed[
            ("optimized_rccx", "rccx_chain")
        ]

        metrics = (
            "logical_qubits",
            "t_count",
            "t_depth_lower_bound",
            "t_depth_upper_bound",
            "clifford_count",
            "magic_states",
        )

        comparisons.append({
            "epsilon_per_rotation": epsilon,
            "baseline_policy": "ccx_chain",
            "optimized_policy": "rccx_chain",
            "baseline": {
                field: baseline[field]
                for field in metrics
            },
            "optimized_rccx": {
                field: optimized[field]
                for field in metrics
            },
            "reduction_percent": {
                field: percent_reduction(
                    baseline[field],
                    optimized[field],
                )
                for field in metrics
            },
            "baseline_fourier_overhead_percent": baseline[
                "fourier_t_overhead_percent"
            ],
            "optimized_fourier_overhead_percent": optimized[
                "fourier_t_overhead_percent"
            ],
            "fourier_operator_error_bound": baseline[
                "two_register_operator_error_bound"
            ],
        })

    sampling_summary = []

    for shots in SHOT_COUNTS:

        runs = [
            run for run in sampling["runs"]
            if run["shots"] == shots
        ]

        total = sum(run["shots"] for run in runs)

        frequencies = [
            run["verified_count"] / run["shots"]
            for run in runs
        ]

        sampling_summary.append({
            "shots_per_run": shots,
            "runs": len(runs),
            "total_shots": total,
            "verified_recoveries": sum(
                run["recovered"] for run in runs
            ),
            "verified_frequency_min": min(frequencies),
            "verified_frequency_max": max(frequencies),
            **{
                f"{label}_probability": (
                    sum(run[f"{label}_count"] for run in runs)
                    / total
                )
                for label in OUTCOMES
            },
        })

    return {
        "operation": "ecdlp_mod17",
        "field_modulus": 17,
        "curve_order": 19,
        "report_precision": REPORT_EPSILON,
        "source_configurations": len(study["source"]),
        "compiler_status_counts": dict(Counter(
            row["status"] for row in study["compiler"]
        )),
        "logical_status_counts": dict(Counter(
            row["status"] for row in logical
        )),
        "full_width_principal_comparisons": comparisons,
        "sampling_method": sampling["method"],
        "sampling_runs": len(sampling["runs"]),
        "sampling_total_shots": sum(
            run["shots"] for run in sampling["runs"]
        ),
        "sampling_verified_recoveries": sum(
            run["recovered"] for run in sampling["runs"]
        ),
        "sampling_reference_error": sampling[
            "max_reference_probability_error"
        ],
        "sampling_theoretical_probabilities": study[
            "theoretical"
        ],
        "sampling_summary": sampling_summary,
        "limitations": [
            "Toy curve over the field of order 17.",
            "Compiler resources describe separately compiled stages.",
            "Missing L0 oracle metrics are extrapolated.",
            "Missing L2 metrics are not estimated.",
            "Logical T-depth is represented by bounds.",
            "Fourier synthesis precision is validated numerically.",
            "Sampling uses conditional scalar statevectors.",
            "No full arithmetic statevector or hardware execution.",
        ],
    }


def configure_axes(ax, xlabel, ylabel, title):
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.grid(alpha=0.2)


def save_figure(fig, directory, name):
    try:
        fig.savefig(
            directory / name,
            dpi=180,
            bbox_inches="tight",
            facecolor="white",
        )
    finally:
        plt.close(fig)


def plot_source_scaling(study, directory):
    fig, axes = plt.subplots(
        1, 2,
        figsize=(11, 4.4),
        constrained_layout=True,
    )

    for architecture in ARCHITECTURES:
        rows = sorted(
            (
                row for row in study["source"]
                if row["architecture"] == architecture
            ),
            key=lambda row: row["k_bits"],
        )

        widths = [row["k_bits"] for row in rows]

        for ax, field in (
            (axes[0], "unitary_source_operations"),
            (axes[1], "unitary_overhead_percent"),
        ):
            ax.plot(
                widths,
                [row[field] for row in rows],
                marker="o",
                color=COLORS[architecture],
                label=ARCH_LABELS[architecture],
            )

    configure_axes(
        axes[0],
        "Bits per scalar register",
        "Source operations",
        "Complete unitary circuit size",
    )

    configure_axes(
        axes[1],
        "Bits per scalar register",
        "Additional operations (%)",
        "Preparation and inverse QFT overhead",
    )

    axes[0].set_yscale("log")

    for ax in axes:
        ax.set_xticks(WIDTHS)
        ax.legend(fontsize=9)

    fig.suptitle("ECDLP source resource composition")

    save_figure(fig, directory, "source_scaling.png")


def plot_compiler_coverage(study, directory):
    configurations = [
        (architecture, level)
        for architecture in ARCHITECTURES
        for level in LEVELS
    ]

    categories = {
        "composed_measured_components": 0,
        "composed_l0_extrapolation": 1,
        "aborted_memory_guard": 2,
        "not_attempted_policy": 3,
    }

    labels = (
        "Measured\ncomponents",
        "L0\nextrapolation",
        "Memory\nabort",
        "Deferred",
    )

    cmap = ListedColormap([
        "#b9e2cb",
        "#f5d89d",
        "#efb4b1",
        "#d9dce2",
    ])

    indexed = {
        (
            row["architecture"],
            row["optimization_level"],
            row["k_bits"],
        ): row
        for row in study["compiler"]
    }

    matrix = np.zeros((len(configurations), len(WIDTHS)))

    for i, (architecture, level) in enumerate(configurations):

        for j, width in enumerate(WIDTHS):

            row = indexed[(architecture, level, width)]

            status = row["status"]

            if status == "unmeasured_no_prediction":
                status = row["oracle_status"]

            matrix[i, j] = categories[status]

    fig, ax = plt.subplots(
        figsize=(11, 4.6),
        constrained_layout=True,
    )

    ax.imshow(
        matrix,
        cmap=cmap,
        vmin=-0.5,
        vmax=3.5,
        aspect="auto",
    )

    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            ax.text(
                j, i,
                labels[int(matrix[i, j])],
                ha="center",
                va="center",
                fontsize=9,
            )

    ax.set_xticks(
        range(len(WIDTHS)),
        labels=WIDTHS,
    )

    ax.set_yticks(
        range(len(configurations)),
        labels=[
            f"{ARCH_LABELS[a]} / L{level}"
            for a, level in configurations
        ],
    )

    ax.set_xlabel("Bits per scalar register")

    ax.set_title(
        "Compiler composition coverage\n"
        "No full-program joint compilation",
        fontweight="bold",
    )

    save_figure(fig, directory, "compiler_coverage.png")


def plot_compiler_scaling(study, directory):
    fig, axes = plt.subplots(
        1, 2,
        figsize=(12, 4.7),
        constrained_layout=True,
    )

    fields = ("cx_count", "compiled_depth_upper_bound")

    for ax, field in zip(axes, fields):

        for architecture in ARCHITECTURES:

            color = COLORS[architecture]
            label = ARCH_LABELS[architecture]

            selected = [
                row for row in study["compiler"]
                if row["architecture"] == architecture
            ]

            l0_measured = sorted(
                (
                    row for row in selected
                    if row["optimization_level"] == 0
                    and row["oracle_metric_kind"] == "measured"
                ),
                key=lambda row: row["k_bits"],
            )

            l0_estimated = sorted(
                (
                    row for row in selected
                    if row["status"]
                    == "composed_l0_extrapolation"
                ),
                key=lambda row: row["k_bits"],
            )

            l2_measured = sorted(
                (
                    row for row in selected
                    if row["optimization_level"] == 2
                    and row["oracle_metric_kind"] == "measured"
                ),
                key=lambda row: row["k_bits"],
            )

            ax.plot(
                [r["k_bits"] for r in l0_measured],
                [r[field] for r in l0_measured],
                marker="o",
                color=color,
                label=f"{label} L0 measured components",
            )

            ax.plot(
                [r["k_bits"] for r in l0_estimated],
                [r[field] for r in l0_estimated],
                linestyle="--",
                marker="o",
                markerfacecolor="white",
                color=color,
                label=f"{label} L0 extrapolation",
            )

            ax.scatter(
                [r["k_bits"] for r in l2_measured],
                [r[field] for r in l2_measured],
                marker="^",
                color=color,
                label=f"{label} L2 measured components",
            )

        ax.set_yscale("log")
        ax.set_xticks(WIDTHS)

    configure_axes(
        axes[0],
        "Bits per scalar register",
        "CX count",
        "Compiled two-qubit gate count",
    )

    configure_axes(
        axes[1],
        "Bits per scalar register",
        "Depth upper bound",
        "Separate-stage depth composition",
    )

    axes[1].legend(fontsize=7)

    fig.suptitle(
        "ECDLP compiler scaling: measured and extrapolated components"
    )

    save_figure(fig, directory, "compiler_scaling.png")


def plot_logical_scaling(study, directory):
    fig, axes = plt.subplots(
        1, 3,
        figsize=(14, 4.5),
        constrained_layout=True,
    )

    for architecture in ARCHITECTURES:
        for policy in POLICIES:

            rows = select_logical(
                study["logical"],
                architecture,
                policy,
                REPORT_EPSILON,
            )

            widths = [row["k_bits"] for row in rows]

            label = (
                f"{ARCH_LABELS[architecture]} / "
                f"{POLICY_LABELS[policy]}"
            )

            color = COLORS[architecture]
            style = POLICY_STYLES[policy]

            for ax, field in (
                (axes[0], "t_count"),
                (axes[1], "t_depth_upper_bound"),
                (axes[2], "logical_qubits"),
            ):
                ax.plot(
                    widths,
                    [row[field] for row in rows],
                    color=color,
                    linestyle=style,
                    marker="o",
                    label=label,
                )

            axes[1].fill_between(
                widths,
                [row["t_depth_lower_bound"] for row in rows],
                [row["t_depth_upper_bound"] for row in rows],
                color=color,
                alpha=0.15,
            )

    for ax, ylabel, title in (
        (axes[0], "T gates", "Total T-count"),
        (axes[1], "T-depth", "T-depth bounds"),
        (axes[2], "Logical qubits", "Logical width"),
    ):
        configure_axes(
            ax,
            "Bits per scalar register",
            ylabel,
            title,
        )

        ax.set_xticks(WIDTHS)

    axes[0].set_yscale("log")
    axes[1].set_yscale("log")
    axes[0].legend(fontsize=7)

    fig.suptitle(
        "Logical ECDLP scaling at per-rotation precision 10^-3"
    )

    save_figure(fig, directory, "logical_scaling.png")


def plot_logical_tradeoffs(study, directory):
    rows = full_width_logical(
        study["logical"],
        REPORT_EPSILON,
    )

    labels = [
        f"{ARCH_LABELS[row['architecture']]}\n"
        f"{POLICY_LABELS[row['mcx_policy']]}"
        for row in rows
    ]

    colors = [
        COLORS[row["architecture"]]
        for row in rows
    ]

    fig, axes = plt.subplots(
        2, 2,
        figsize=(11, 8),
        constrained_layout=True,
    )

    metrics = (
        ("logical_qubits", "Logical qubits", 1),
        ("t_count", "T-count (millions)", 1e6),
        (
            "t_depth_upper_bound",
            "T-depth upper bound (millions)",
            1e6,
        ),
        ("clifford_count", "Clifford count (millions)", 1e6),
    )

    for ax, (field, title, scale) in zip(
        axes.flat, metrics
    ):
        values = [row[field] / scale for row in rows]

        bars = ax.bar(
            range(len(rows)),
            values,
            color=colors,
        )

        ax.bar_label(
            bars,
            labels=[
                f"{value:.2f}" if scale != 1
                else f"{value:.0f}"
                for value in values
            ],
            fontsize=9,
            padding=3,
        )

        ax.set_ylim(0, max(values) * 1.18)

        ax.set_xticks(
            range(len(rows)),
            labels=labels,
            fontsize=8,
        )

        ax.set_title(title, fontweight="bold")
        ax.grid(axis="y", alpha=0.2)

    fig.suptitle(
        "Full-width ECDLP resource trade-offs\n"
        "5 + 5 scalar qubits, per-rotation precision 10^-3"
    )

    save_figure(fig, directory, "logical_tradeoffs.png")


def plot_fourier_precision(study, directory):
    # The Fourier stage is identical across architectures
    # and controlled-X decomposition policies.
    indexed = {}

    for row in study["logical"]:

        key = row["k_bits"], row["epsilon_per_rotation"]

        metrics = (
            row["status"],
            row["qft_t_count"],
            row["qft_t_depth"],
            row["two_register_operator_error_bound"],
        )

        if key in indexed:

            require(
                indexed[key] == metrics,
                "Inconsistent Fourier resource composition",
            )

        indexed[key] = metrics

    fig, axes = plt.subplots(
        1, 3,
        figsize=(13, 4.5),
        constrained_layout=True,
    )

    for epsilon in EPSILONS:

        values = [
            (
                width,
                indexed[(width, epsilon)][1],
            )
            for width in WIDTHS
            if indexed[(width, epsilon)][0] == "validated"
        ]

        axes[0].plot(
            [x[0] for x in values],
            [x[1] for x in values],
            marker="o",
            label=f"epsilon = {epsilon:g}",
            color=PRECISION_COLORS[epsilon],
        )

    axes[0].set_yscale("symlog", linthresh=10)
    axes[0].set_xticks(WIDTHS)
    axes[0].legend(fontsize=8)

    configure_axes(
        axes[0],
        "Bits per scalar register",
        "Fourier T-count",
        "Precision-dependent synthesis cost",
    )

    validated = [
        epsilon for epsilon in EPSILONS
        if indexed[(5, epsilon)][0] == "validated"
    ]

    values = [
        indexed[(5, epsilon)][3]
        for epsilon in validated
    ]

    bars = axes[1].bar(
        [f"{epsilon:g}" for epsilon in validated],
        values,
        color=[
            PRECISION_COLORS[epsilon]
            for epsilon in validated
        ],
    )

    axes[1].bar_label(
        bars,
        labels=[f"{value:.4f}" for value in values],
        padding=3,
    )

    axes[1].set_ylim(0, max(values) * 1.2)

    configure_axes(
        axes[1],
        "Per-rotation precision",
        "Operator error bound",
        "Full-width two-register bound",
    )

    coverage = np.array([
        [
            int(indexed[(width, epsilon)][0] == "validated")
            for width in WIDTHS
        ]
        for epsilon in EPSILONS
    ])

    axes[2].imshow(
        coverage,
        cmap=ListedColormap(["#efb4b1", "#b9e2cb"]),
        vmin=0,
        vmax=1,
        aspect="auto",
    )

    for i in range(len(EPSILONS)):
        for j in range(len(WIDTHS)):

            axes[2].text(
                j, i,
                "Valid" if coverage[i, j] else "Unmet",
                ha="center",
                va="center",
                fontsize=8,
            )

    axes[2].set_xticks(
        range(len(WIDTHS)),
        labels=WIDTHS,
    )

    axes[2].set_yticks(
        range(len(EPSILONS)),
        labels=[f"{epsilon:g}" for epsilon in EPSILONS],
    )

    axes[2].set_xlabel("Bits per scalar register")
    axes[2].set_ylabel("Per-rotation precision")

    axes[2].set_title(
        "Verified synthesis coverage",
        fontsize=11,
        fontweight="bold",
    )

    fig.suptitle("Fourier synthesis cost and numerical accuracy")

    save_figure(fig, directory, "fourier_precision.png")


def plot_sampling_validation(study, directory):
    fig, axes = plt.subplots(
        1, 2,
        figsize=(11, 4.7),
        constrained_layout=True,
    )

    summary = make_summary(study)["sampling_summary"]

    for i, shots in enumerate(SHOT_COUNTS):

        frequencies = [
            run["verified_count"] / run["shots"]
            for run in study["sampling"]["runs"]
            if run["shots"] == shots
        ]

        offsets = np.linspace(-0.15, 0.15, len(frequencies))

        axes[0].scatter(
            i + offsets,
            frequencies,
            color="#2468a2",
            alpha=0.8,
            label="Individual seeds" if i == 0 else None,
        )

        axes[0].scatter(
            i,
            np.mean(frequencies),
            marker="D",
            color="#c05227",
            label="Seed mean" if i == 0 else None,
        )

    axes[0].axhline(
        study["theoretical"]["verified"],
        color="#277c66",
        linestyle="--",
        label="Analytical probability",
    )

    axes[0].set_xticks(
        range(len(SHOT_COUNTS)),
        labels=SHOT_COUNTS,
    )

    configure_axes(
        axes[0],
        "Shots per run",
        "Verified candidate frequency",
        "Sampling agreement across seeds",
    )

    axes[0].legend(fontsize=8)

    labels = [
        str(shots) for shots in SHOT_COUNTS
    ] + ["Theory"]

    bottom = np.zeros(len(labels))

    colors = {
        "verified": "#277c66",
        "rejected": "#c05227",
        "uninformative": "#a8adb6",
    }

    for outcome in OUTCOMES:

        values = [
            row[f"{outcome}_probability"]
            for row in summary
        ] + [study["theoretical"][outcome]]

        axes[1].bar(
            labels,
            values,
            bottom=bottom,
            color=colors[outcome],
            label=outcome.capitalize(),
        )

        bottom += np.array(values)

    axes[1].set_ylim(0, 1)

    configure_axes(
        axes[1],
        "Shots per run / analytical reference",
        "Outcome probability",
        "Pooled sampling outcome distribution",
    )

    axes[1].legend(fontsize=8)

    fig.suptitle(
        "Toy-curve ECDLP conditional-statevector sampling validation"
    )

    save_figure(fig, directory, "sampling_validation.png")


def run_report(root=ROOT, output_dir=OUTPUT_ROOT):
    output_dir = Path(output_dir)

    if output_dir.exists():
        raise FileExistsError(output_dir)

    study = load_snapshot(root)

    summary = make_summary(study)

    output_dir.mkdir(parents=True, exist_ok=False)

    plt.rcParams.update({
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
    })

    for plotter in (
        plot_source_scaling,
        plot_compiler_coverage,
        plot_compiler_scaling,
        plot_logical_scaling,
        plot_logical_tradeoffs,
        plot_fourier_precision,
        plot_sampling_validation,
    ):
        plotter(study, output_dir)

    summary_path = output_dir / "summary_metrics.json"

    summary_path.write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n"
    )

    manifest = {
        "schema_version": 1,
        "operation": "ecdlp_mod17",
        "stage": "comparative_reporting",
        "report_precision": REPORT_EPSILON,
        "full_arithmetic_circuit_constructed": False,
        "joint_compilation_performed": False,
        "input_sha256": study["input_sha256"],
        "output_sha256": {
            name: sha256_file(output_dir / name)
            for name in (*FIGURES, summary_path.name)
        },
    }

    (output_dir / "report_manifest.json").write_text(
        json.dumps(manifest, indent=2, allow_nan=False) + "\n"
    )

    print("Source configurations:", summary["source_configurations"])
    print("Compiler coverage:", summary["compiler_status_counts"])
    print("Logical coverage:", summary["logical_status_counts"])
    print("Sampling runs:", summary["sampling_runs"])
    print("Total simulated shots:", summary["sampling_total_shots"])
    print("Verified recoveries:", summary["sampling_verified_recoveries"])

    print()
    print("Figures generated:", len(FIGURES))
    print("Input artifacts verified:", len(manifest["input_sha256"]))
    print("Output:", output_dir)

    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("--root", type=Path, default=ROOT)

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_ROOT,
    )

    args = parser.parse_args()

    run_report(args.root, args.output_dir)


if __name__ == "__main__":
    main()
