"""Reproducible scientific plots for logical ECDLP analysis."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt


MATPLOTLIB_VERSION = matplotlib.__version__

PLOT_FILES = {
    "matched_optimization_reductions.png":
        "Matched optimization reductions",

    "full_width_logical_scaling.png":
        "Full-width logical resource scaling",

    "full_width_depth_bounds.png":
        "Full-width T-depth bounds",

    "fourier_t_share.png":
        "Fourier T-count contribution",

    "same_width_modulus_ratios.png":
        "Same-width field resource comparisons",

    "precision_recovery_tradeoff.png":
        "Synthesis precision and recovery cost",

    "precision_selection_99.png":
        "Precision minimizing certified recovery cost",

    "pareto_coverage.png":
        "Pareto analysis coverage",

    "pareto_full_width_p257.png":
        "Representative Pareto objective projections",
}


COLORS = (
    "#2563eb",
    "#0d9488",
    "#d97706",
    "#7c3aed",
)

STYLE = {
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.alpha": 0.2,
    "figure.facecolor": "white",
}


def save_figure(fig, directory, filename):
    fig.savefig(
        directory / filename,
        dpi=160,
        facecolor="white",
        metadata={"Software": "QARW logical resource analysis"},
    )

    plt.close(fig)


def set_labels(ax, labels):
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels)


def optimization_plot(summary, directory):
    rows = [
        row for row in summary["comparison_summary"]
        if row["scope"] == "all_configurations"
    ]

    metrics = (
        ("logical_qubits", "Logical qubits"),
        ("t_count", "T-count"),
        ("clifford_count", "Clifford count"),
        ("t_depth_upper_bound", "T-depth upper bound"),
    )

    fig, ax = plt.subplots(
        figsize=(10, 5),
        constrained_layout=True,
    )

    width = 0.18

    for i, (metric, label) in enumerate(metrics):
        x = [
            j + (i - 1.5) * width
            for j in range(len(rows))
        ]

        values = [
            row["metrics"][metric]["median_reduction_percent"]
            for row in rows
        ]

        ax.bar(
            x, values,
            width=width,
            label=label,
            color=COLORS[i],
        )

    set_labels(
        ax,
        [
            row["alternative_value"].replace("_", " ")
            for row in rows
        ],
    )

    ax.axhline(0, color="black", linewidth=0.8)

    ax.set_ylabel("Median resource reduction (%)")

    ax.set_title(
        "Matched optimization effects across 2,064 pairs per policy"
    )

    ax.legend(ncol=2)

    save_figure(
        fig, directory,
        "matched_optimization_reductions.png",
    )


def scaling_plots(summary, directory):
    rows = summary["representative_full_width_scaling"]

    x = list(range(len(rows)))

    labels = [
        str(row["modulus"])
        for row in rows
    ]

    fig, axes = plt.subplots(
        1, 2,
        figsize=(12, 4.8),
        constrained_layout=True,
    )

    axes[0].plot(
        x,
        [row["logical_qubits"] for row in rows],
        marker="o",
        color=COLORS[0],
    )

    axes[0].set_ylabel("Logical qubits")

    axes[0].set_title("Logical qubit scaling")

    axes[1].plot(
        x,
        [row["t_count"] for row in rows],
        marker="o",
        color=COLORS[1],
    )

    axes[1].set_yscale("log")

    axes[1].set_ylabel("T-count per execution (log scale)")

    axes[1].set_title("Logical T-count scaling")

    for ax in axes:
        set_labels(ax, labels)
        ax.set_xlabel("Evaluated modulus (ordered)")

    fig.suptitle(
        "Full-width scaling under fixed optimization policies"
    )

    save_figure(
        fig, directory,
        "full_width_logical_scaling.png",
    )

    fig, ax = plt.subplots(
        figsize=(9, 5),
        constrained_layout=True,
    )

    lower = [row["t_depth_lower_bound"] for row in rows]

    upper = [row["t_depth_upper_bound"] for row in rows]

    ax.plot(
        x, lower,
        marker="o",
        label="Lower bound",
        color=COLORS[0],
    )

    ax.plot(
        x, upper,
        marker="o",
        label="Upper bound",
        color=COLORS[2],
    )

    ax.fill_between(
        x, lower, upper,
        color=COLORS[0],
        alpha=0.12,
    )

    ax.set_yscale("log")
    set_labels(ax, labels)

    ax.set_xlabel("Evaluated modulus (ordered)")
    ax.set_ylabel("T-depth bound (log scale)")
    ax.set_title("Full-width logical T-depth bounds")
    ax.legend()

    save_figure(
        fig, directory,
        "full_width_depth_bounds.png",
    )

    fig, ax = plt.subplots(
        figsize=(9, 4.8),
        constrained_layout=True,
    )

    ax.bar(
        x,
        [row["fourier_t_share_percent"] for row in rows],
        color=COLORS[1],
    )

    set_labels(ax, labels)

    ax.set_xlabel("Evaluated modulus (ordered)")

    ax.set_ylabel("Fourier share of total T-count (%)")

    ax.set_title(
        "Fourier resource contribution at fine synthesis precision"
    )

    save_figure(
        fig, directory,
        "fourier_t_share.png",
    )


def same_width_plot(summary, directory):
    rows = summary["same_width_summary"]

    metrics = (
        ("logical_qubits", "Logical qubits"),
        ("t_count", "T-count"),
        ("clifford_count", "Clifford count"),
        ("t_depth_upper_bound", "T-depth upper bound"),
    )

    fig, ax = plt.subplots(
        figsize=(9, 5),
        constrained_layout=True,
    )

    width = 0.18

    for i, (metric, label) in enumerate(metrics):
        x = [
            j + (i - 1.5) * width
            for j in range(len(rows))
        ]

        values = [
            100 * (row["median_ratios"][metric] - 1)
            for row in rows
        ]

        ax.bar(
            x, values,
            width=width,
            label=label,
            color=COLORS[i],
        )

    set_labels(
        ax,
        [
            f'p={row["baseline_modulus"]} to '
            f'p={row["alternative_modulus"]}'
            for row in rows
        ],
    )

    ax.set_ylabel("Median resource increase (%)")
    ax.set_title("Matched same-bit-width cross-field comparisons")
    ax.axhline(0, color="black", linewidth=0.8)
    ax.legend(ncol=2)

    save_figure(
        fig, directory,
        "same_width_modulus_ratios.png",
    )


def precision_plots(summary, directory):
    rows = summary["representative_precision_example"]

    x = list(range(len(rows)))

    labels = [
        f'{row["epsilon_per_rotation"]:.0e}'
        for row in rows
    ]

    fig, axes = plt.subplots(
        1, 2,
        figsize=(12, 5),
        constrained_layout=True,
    )

    probabilities = [
        100 * row["recovery_probability_lower_bound"]
        for row in rows
    ]

    axes[0].bar(
        x, probabilities,
        color=COLORS[1],
    )

    for i, row in enumerate(rows):
        shots = row["minimum_shots_99_percent_upper_bound"]

        axes[0].annotate(
            f"{shots} shots",
            (i, probabilities[i]),
            xytext=(0, 5),
            textcoords="offset points",
            ha="center",
        )

    axes[0].set_ylim(0, 105)

    axes[0].set_ylabel("Recovery probability lower bound (%)")

    axes[0].set_title("Certified probability and shot requirements")

    axes[1].plot(
        x,
        [row["t_count"] for row in rows],
        marker="o",
        label="Single execution",
        color=COLORS[0],
    )

    axes[1].plot(
        x,
        [row["t_count_99_percent_upper_bound"] for row in rows],
        marker="o",
        label="99% certified recovery budget",
        color=COLORS[2],
    )

    axes[1].set_yscale("log")

    axes[1].set_ylabel("Logical T-count (log scale)")

    axes[1].set_title("Per-execution versus recovery T-cost")

    axes[1].legend()

    for ax in axes:
        set_labels(ax, labels)
        ax.set_xlabel("Synthesis tolerance per rotation")

    fig.suptitle(
        f'Full-width precision trade-off at p={rows[0]["modulus"]}'
    )

    save_figure(
        fig, directory,
        "precision_recovery_tradeoff.png",
    )

    rows = summary["precision_choices"][
        "best_99_percent_t_cost"
    ]

    labels = []

    for row in rows:
        precisions = row["precisions"]

        if not precisions:
            label = "No finite bound"

        elif len(precisions) == 3:
            label = "All three tied"

        else:
            label = ", ".join(
                f"{value:.0e}"
                for value in precisions
            )

        labels.append(label)

    fig, ax = plt.subplots(
        figsize=(9, 5),
        constrained_layout=True,
    )

    values = [
        row["count"] for row in rows
    ]

    positions = list(range(len(rows)))

    ax.barh(
        positions, values,
        color=COLORS[0],
    )

    ax.set_yticks(positions)
    ax.set_yticklabels(labels)

    ax.set_xlabel("Matched precision groups")

    ax.set_title(
        "Precision minimizing the certified 99% recovery T-budget"
    )

    for i, value in enumerate(values):
        ax.text(
            value + 8, i, str(value),
            va="center",
        )

    ax.set_xlim(0, max(values) * 1.15)

    save_figure(
        fig, directory,
        "precision_selection_99.png",
    )


def pareto_plots(logical, datasets, summary, directory):
    scopes = (
        "single_execution",
        "certified_recovery_99",
    )

    rows = [
        summary["pareto_summary"][scope]
        for scope in scopes
    ]

    nondominated = [
        row["frontier_configuration_count"]
        for row in rows
    ]

    dominated = [
        row["dominated_configuration_count"]
        for row in rows
    ]

    excluded = [
        row["excluded_count"]
        for row in rows
    ]

    fig, ax = plt.subplots(
        figsize=(8, 5),
        constrained_layout=True,
    )

    ax.bar(
        [0, 1], nondominated,
        label="Nondominated",
        color=COLORS[1],
    )

    ax.bar(
        [0, 1], dominated,
        bottom=nondominated,
        label="Dominated",
        color="#94a3b8",
    )

    ax.bar(
        [0, 1], excluded,
        bottom=[
            a + b for a, b
            in zip(nondominated, dominated)
        ],
        label="No finite recovery bound",
        color=COLORS[2],
    )

    set_labels(
        ax,
        ["Single execution", "Certified 99% recovery"],
    )

    ax.set_ylabel("Configuration count")
    ax.set_title("Multi-objective Pareto coverage")
    ax.legend()

    save_figure(
        fig, directory,
        "pareto_coverage.png",
    )

    modulus = max(
        row["modulus"] for row in logical
    )

    selected = [
        row for row in logical
        if row["modulus"] == modulus
        and row["k_bits"] == row["ell_bits"]
        == row["full_scalar_width"]
    ]

    index = {
        row["job_id"]: row
        for row in selected
    }

    fig, axes = plt.subplots(
        1, 2,
        figsize=(12, 5),
        constrained_layout=True,
    )

    for ax, scope in zip(axes, scopes):
        if scope == "single_execution":
            candidates = selected

            def coordinates(row):
                return (
                    row["t_count"] / 1e6,
                    100 * row["recovery_probability_lower_bound"],
                )

            ax.set_xlabel("T-count per execution (millions)")
            ax.set_ylabel("Recovery probability lower bound (%)")

        else:
            candidates = [
                row for row in selected
                if row["finite_conservative_shot_bound"]
            ]

            def coordinates(row):
                return (
                    row["logical_qubits"],
                    row["t_count_99_percent_upper_bound"] / 1e9,
                )

            ax.set_xlabel("Logical qubits")
            ax.set_ylabel("99% recovery T-budget (billions)")
            ax.set_yscale("log")

        xy = [
            coordinates(row)
            for row in candidates
        ]

        ax.scatter(
            [point[0] for point in xy],
            [point[1] for point in xy],
            color="#94a3b8",
            alpha=0.55,
            label="Tested configurations",
        )

        frontier = [
            index[row["representative_job_id"]]
            for row in datasets["pareto_frontiers"]
            if row["scope"] == scope
            and row["representative_job_id"] in index
        ]

        xy = [
            coordinates(row)
            for row in frontier
        ]

        ax.scatter(
            [point[0] for point in xy],
            [point[1] for point in xy],
            color=COLORS[1],
            edgecolors="black",
            marker="D",
            label="Nondominated vectors",
            zorder=5,
        )

        ax.set_title(scope.replace("_", " "))
        ax.legend()

    fig.suptitle(
        f"Full-width Pareto fronts at p={modulus}: "
        "two-dimensional projections"
    )

    save_figure(
        fig, directory,
        "pareto_full_width_p257.png",
    )


def write_visualizations(
    logical,
    datasets,
    summary,
    directory,
):
    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    with plt.rc_context(STYLE):
        optimization_plot(summary, directory)

        scaling_plots(summary, directory)

        same_width_plot(summary, directory)

        precision_plots(summary, directory)

        pareto_plots(
            logical,
            datasets,
            summary,
            directory,
        )

    return list(PLOT_FILES)
