"""Deterministic physical ECDLP resource visualizations."""

from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from ecc_parameterized_ecdlp_physical_comparisons import (
    COMPARISON_SPECS,
)


COLORS = (
    "#315B7D",
    "#278B7A",
    "#D18C41",
    "#9B547C",
    "#72849A",
    "#B34D4D",
)

RUNTIME = "physical_runtime_s_99_percent_upper_bound"
SPACE_TIME = "physical_qubit_seconds_99_percent_upper_bound"
T_BUDGET = "physical_t_count_99_percent_upper_bound"
PHYSICAL_QUBITS = "total_physical_qubits"


def save_figure(fig, directory, filename):

    path = directory / filename

    fig.savefig(
        path,
        dpi=180,
        metadata={
            "Software": "QARW physical resource analysis",
        },
    )

    plt.close(fig)

    return filename


def scaling_figure(
    rows,
    metric,
    divisor,
    ylabel,
    title,
    log_scale=False,
):

    rows = sorted(
        rows,
        key=lambda row: row["modulus"],
    )

    x = np.arange(len(rows))

    labels = [
        f'{row["modulus"]}\n({row["field_bits"]} bits)'
        for row in rows
    ]

    lower = [
        row["resource_ranges"][metric]["minimum"]
        / divisor
        for row in rows
    ]

    middle = [
        row["resource_ranges"][metric]["median"]
        / divisor
        for row in rows
    ]

    upper = [
        row["resource_ranges"][metric]["maximum"]
        / divisor
        for row in rows
    ]

    fig, ax = plt.subplots(
        figsize=(10, 5.2),
        constrained_layout=True,
    )

    ax.fill_between(
        x,
        lower,
        upper,
        color=COLORS[0],
        alpha=0.16,
        label="Minimum–maximum",
    )

    ax.plot(
        x,
        middle,
        color=COLORS[0],
        marker="o",
        linewidth=2,
        label="Median",
    )

    if log_scale:
        ax.set_yscale("log")

    ax.set_xticks(x, labels)
    ax.set_xlabel("Field modulus p and field width")
    ax.set_ylabel(ylabel)
    ax.set_title(title)

    ax.grid(
        axis="y",
        alpha=0.25,
        which="both",
    )

    ax.legend()

    return fig


def comparison_figure(
    summaries,
    dimension,
    metrics,
    labels,
    title,
):

    indexed = {
        (
            row["dimension"],
            row["source_level"],
            row["target_level"],
            row["metric"],
        ): row["median_change_percent"]
        for row in summaries
    }

    levels = COMPARISON_SPECS[
        dimension
    ]["levels"]

    pairs = list(zip(levels, levels[1:]))

    x = np.arange(len(pairs))

    width = 0.75 / len(metrics)

    fig, ax = plt.subplots(
        figsize=(10, 5.3),
        constrained_layout=True,
    )

    for i, (metric, label) in enumerate(
        zip(metrics, labels)
    ):

        values = [
            indexed[
                (dimension, source, target, metric)
            ]
            for source, target in pairs
        ]

        offset = (
            i - (len(metrics) - 1) / 2
        ) * width

        ax.bar(
            x + offset,
            values,
            width=width,
            label=label,
            color=COLORS[i],
        )

    ax.set_xticks(
        x,
        [
            f"{source:g} → {target:g}"
            for source, target in pairs
        ],
    )

    ax.set_ylabel("Median matched change (%)")
    ax.set_xlabel(dimension.replace("_", " "))
    ax.set_title(title)

    ax.axhline(
        0,
        color="#444444",
        linewidth=0.8,
    )

    ax.grid(
        axis="y",
        alpha=0.25,
    )

    ax.legend()

    return fig


def factory_selection_figure(rows):

    objectives = (
        (PHYSICAL_QUBITS, "Minimum physical qubits"),
        (RUNTIME, "Minimum recovery runtime"),
        (SPACE_TIME, "Minimum qubit-seconds"),
    )

    keys = sorted({
        tuple(row["optimal_factory_counts"])
        for row in rows
    })

    indexed = {
        (
            row["objective"],
            tuple(row["optimal_factory_counts"]),
        ): row["configuration_count"]
        for row in rows
    }

    x = np.arange(len(keys))

    fig, ax = plt.subplots(
        figsize=(10, 5),
        constrained_layout=True,
    )

    for i, (metric, label) in enumerate(objectives):

        ax.bar(
            x + (i - 1) * 0.25,
            [
                indexed.get((metric, key), 0)
                for key in keys
            ],
            width=0.25,
            color=COLORS[i],
            label=label,
        )

    ax.set_xticks(
        x,
        [
            ", ".join(map(str, key))
            for key in keys
        ],
    )

    ax.set_xlabel("Optimal factory count (ties retained)")
    ax.set_ylabel("Full-width configurations")
    ax.set_title("Objective-specific factory selection")
    ax.grid(axis="y", alpha=0.25)
    ax.legend()

    return fig


def certification_figure(rows):

    grouped = {}

    for row in rows:

        residual = row["residual_magic_error"]

        grouped.setdefault(
            residual,
            Counter(),
        )[row["recovery_status"]] += 1

    levels = sorted(
        grouped,
        reverse=True,
    )

    statuses = (
        ("CERTIFIED", "Certified recovery budget", COLORS[1]),
        (
            "NO_LOGICAL_CERTIFICATE",
            "No logical certificate",
            COLORS[2],
        ),
        (
            "CERTIFICATE_LOST",
            "Certificate lost",
            COLORS[3],
        ),
        (
            "PHYSICALLY_INFEASIBLE",
            "Physically infeasible",
            COLORS[5],
        ),
    )

    x = np.arange(len(levels))
    baseline = np.zeros(len(levels))

    fig, ax = plt.subplots(
        figsize=(10, 5.2),
        constrained_layout=True,
    )

    for status, label, color in statuses:

        values = [
            grouped[level][status]
            for level in levels
        ]

        if not any(values):
            continue

        ax.bar(
            x,
            values,
            bottom=baseline,
            label=label,
            color=color,
        )

        baseline += values

    ax.set_xticks(
        x,
        [f"{level:.0e}" for level in levels],
    )

    ax.set_xlabel("Residual magic-state error")
    ax.set_ylabel("Reference configurations")
    ax.set_title("Recovery certification by physical scenario")
    ax.legend()
    ax.grid(axis="y", alpha=0.2)

    return fig


def joint_pareto_figure(factory_rows, front_rows):

    joint = [
        row
        for row in front_rows
        if row["scope"] == "joint_circuit_factory"
    ]

    modulus = max(
        row["modulus"]
        for row in joint
    )

    candidates = [
        row
        for row in factory_rows
        if row["modulus"] == modulus
        and row["recovery_status"] == "CERTIFIED"
    ]

    selected = [
        row
        for row in joint
        if row["modulus"] == modulus
    ]

    fig, ax = plt.subplots(
        figsize=(9, 6),
        constrained_layout=True,
    )

    ax.scatter(
        [
            row[PHYSICAL_QUBITS] / 1e6
            for row in candidates
        ],
        [
            row[RUNTIME] / 3600
            for row in candidates
        ],
        color="#BBBBBB",
        alpha=0.35,
        s=22,
        label="Certified candidates",
    )

    for i, factory_count in enumerate(
        sorted({
            row["factories"]
            for row in selected
        })
    ):

        points = [
            row
            for row in selected
            if row["factories"] == factory_count
        ]

        ax.scatter(
            [
                row[PHYSICAL_QUBITS] / 1e6
                for row in points
            ],
            [
                row[RUNTIME] / 3600
                for row in points
            ],
            s=65,
            color=COLORS[i],
            edgecolors="#333333",
            linewidths=0.5,
            label=f"{factory_count} factories",
        )

    ax.set_yscale("log")
    ax.set_xlabel("Physical qubits (millions)")
    ax.set_ylabel("Projected 99% recovery runtime (hours)")

    ax.set_title(
        f"Joint circuit–factory Pareto analysis, p={modulus}\n"
        "Two-dimensional projection of three-objective front"
    )

    ax.grid(
        alpha=0.25,
        which="both",
    )

    ax.legend(
        fontsize=8,
        ncol=2,
    )

    return fig


def write_visualizations(datasets, analysis, directory):

    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    filenames = []

    with plt.rc_context({
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 13,
        "axes.labelsize": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    }):

        def emit(fig, filename):

            filenames.append(
                save_figure(
                    fig,
                    directory,
                    filename,
                )
            )

        fields = analysis["field_scaling_summary"]
        summaries = analysis["comparison_summary"]

        emit(
            scaling_figure(
                fields,
                PHYSICAL_QUBITS,
                1e6,
                "Physical qubits (millions)",
                "Full-width physical qubit scaling",
            ),
            "physical_qubit_scaling.png",
        )

        emit(
            scaling_figure(
                fields,
                RUNTIME,
                3600,
                "Projected recovery runtime (hours)",
                "Full-width recovery runtime at 99% confidence",
                log_scale=True,
            ),
            "physical_recovery_runtime_scaling.png",
        )

        emit(
            comparison_figure(
                summaries,
                "factories",
                (PHYSICAL_QUBITS, RUNTIME, SPACE_TIME),
                ("Physical qubits", "Recovery runtime", "Qubit-seconds"),
                "Matched factory resource trade-offs",
            ),
            "factory_resource_tradeoffs.png",
        )

        emit(
            factory_selection_figure(
                analysis["factory_choice_summary"]
            ),
            "optimal_factory_selection.png",
        )

        emit(
            comparison_figure(
                summaries,
                "physical_error_rate",
                ("code_distance", PHYSICAL_QUBITS, RUNTIME),
                ("Code distance", "Physical qubits", "Recovery runtime"),
                "Physical error rate sensitivity",
            ),
            "physical_error_sensitivity.png",
        )

        emit(
            comparison_figure(
                summaries,
                "cycle_time_us",
                (PHYSICAL_QUBITS, RUNTIME, T_BUDGET),
                ("Physical qubits", "Recovery runtime", "T-budget"),
                "Surface-code cycle duration sensitivity",
            ),
            "cycle_duration_sensitivity.png",
        )

        emit(
            comparison_figure(
                summaries,
                "epsilon_per_rotation",
                ("serial_runtime_s", RUNTIME, T_BUDGET),
                ("Single execution", "Recovery runtime", "T-budget"),
                "Synthesis precision versus recovery costs",
            ),
            "physical_precision_tradeoffs.png",
        )

        emit(
            certification_figure(
                datasets["reference_recovery"]
            ),
            "recovery_certification_coverage.png",
        )

        emit(
            joint_pareto_figure(
                datasets["factory_recovery"],
                analysis["physical_pareto_fronts"],
            ),
            "joint_physical_pareto.png",
        )

    return sorted(filenames)
