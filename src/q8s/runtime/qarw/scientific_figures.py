"""Scientific figures for verified unified QARW reports."""

from __future__ import annotations

import io
import json

from .physical_resources import _canonical_json

from .snapshots import (
    VerifiedWorkflowSnapshot,
    verify_workflow_snapshot,
)


FIGURE_SCHEMA_VERSION = 1

FIGURE_DPI = 140

MAX_PROFILE_ROWS = 32
MAX_CONTRAST_ROWS = 24


def _figure(
    panels,
    title,
    height,
):
    from matplotlib.figure import Figure

    from matplotlib.backends.backend_agg import (
        FigureCanvasAgg,
    )

    figure = Figure(
        figsize=(4.3 * panels, height),
        layout="constrained",
    )

    FigureCanvasAgg(figure)

    figure.suptitle(
        title,
        fontsize=12,
        fontweight="semibold",
    )

    return figure


def _png_bytes(figure):
    destination = io.BytesIO()

    figure.savefig(
        destination,
        format="png",
        dpi=FIGURE_DPI,
        facecolor="white",
        metadata={
            "Software": "QARW scientific figures schema 1",
        },
    )

    result = destination.getvalue()

    figure.clear()

    return result


def _coverage(total, displayed, scope):
    return {
        "analysis_scope": scope,
        "total_observation_count": total,
        "displayed_observation_count": displayed,
        "omitted_observation_count": (
            total - displayed
        ),
        "selection_policy": (
            "first_observations_in_declared_order"
        ),
    }


def _profile_panels(
    rows,
    fields,
    *,
    row_label,
    metric_key,
    unavailable_label,
    title,
):
    selected = rows[:MAX_PROFILE_ROWS]

    count = len(selected)

    height = max(
        3.8,
        0.31 * count + 1.8,
    )

    figure = _figure(
        len(fields),
        (
            f"{title}\n"
            f"Showing {count} of {len(rows)} observations"
        ),
        height,
    )

    axes = figure.subplots(
        1,
        len(fields),
        sharey=True,
        squeeze=False,
    )[0]

    labels = [
        row_label(row)
        for row in selected
    ]

    positions = list(
        range(count)
    )

    for axis_index, (axis, field) in enumerate(
        zip(axes, fields)
    ):
        metric, label = field

        values = []

        for index, row in enumerate(selected):
            resources = row[metric_key]

            if resources is None:
                axis.text(
                    0.06,
                    index,
                    unavailable_label,
                    transform=axis.get_yaxis_transform(),
                    va="center",
                    color="#6b7280",
                    fontsize=8,
                )
                continue

            value = resources[metric]

            values.append(value)

            axis.scatter(
                value,
                index,
                color="#2563a6",
                s=30,
                clip_on=False,
                zorder=3,
            )

        maximum = max(
            values,
            default=0,
        )

        axis.set_xlim(
            0,
            maximum * 1.12 if maximum else 1,
        )

        axis.set_xlabel(label)

        axis.set_yticks(
            positions,
            labels,
        )

        axis.tick_params(
            axis="y",
            labelleft=axis_index == 0,
        )

        axis.ticklabel_format(
            axis="x",
            style="sci",
            scilimits=(-3, 5),
            useMathText=True,
        )

        axis.grid(
            axis="x",
            alpha=0.2,
        )

        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)

    # Reserve space above and below every declared row,
    # including rows without numerical resource values.
    axes[0].set_ylim(
        max(count - 0.5, 0.5),
        -0.5,
    )

    return _png_bytes(figure), count


def _contrast_panels(
    pairs,
    fields,
    *,
    row_label,
    title,
):
    selected = pairs[:MAX_CONTRAST_ROWS]

    count = len(selected)

    figure = _figure(
        len(fields),
        (
            f"{title}\n"
            f"Showing {count} of {len(pairs)} "
            "authorized contrasts"
        ),
        max(4.0, count * 0.38 + 2.0),
    )

    axes = figure.subplots(
        1,
        len(fields),
        sharey=True,
        squeeze=False,
    )[0]

    labels = [
        row_label(pair)
        for pair in selected
    ]

    positions = list(
        range(count)
    )

    for axis_index, (axis, field) in enumerate(
        zip(axes, fields)
    ):
        metric, label = field

        values = []

        for index, pair in enumerate(selected):
            value = pair["metrics"][metric][
                "relative_change_pct"
            ]

            if value is None:
                axis.text(
                    0.06,
                    index,
                    "Undefined baseline",
                    transform=axis.get_yaxis_transform(),
                    va="center",
                    fontsize=8,
                    color="#6b7280",
                )
                continue

            values.append(abs(value))

            if value == 0:
                # A zero-width bar would be invisible.
                # Explicitly distinguish zero change from
                # an unavailable numerical comparison.
                axis.scatter(
                    0,
                    index,
                    color="#148681",
                    s=24,
                    zorder=4,
                )

                axis.annotate(
                    "0%",
                    (0, index),
                    xytext=(6, 0),
                    textcoords="offset points",
                    va="center",
                    fontsize=8,
                    color="#148681",
                )

            else:
                axis.barh(
                    index,
                    value,
                    color="#148681",
                    height=0.58,
                )

        extent = max(
            values,
            default=0,
        )

        extent = extent * 1.12 if extent else 1

        axis.set_xlim(
            -extent,
            extent,
        )

        axis.axvline(
            0,
            color="#4b5563",
            linewidth=0.8,
        )

        axis.set_yticks(
            positions,
            labels,
        )

        axis.tick_params(
            axis="y",
            labelleft=axis_index == 0,
        )

        axis.set_xlabel(label)

        axis.grid(
            axis="x",
            alpha=0.2,
        )

        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)

    # Reserve space above and below every declared row,
    # including rows without numerical resource values.
    axes[0].set_ylim(
        max(count - 0.5, 0.5),
        -0.5,
    )

    return _png_bytes(figure), count


def _logical_profile(logical):
    resources = logical["resources"]

    figure = _figure(
        3,
        "Logical resources — exact Clifford+T estimation",
        6.0,
    )

    axes = figure.subplots(
        2,
        2,
    ).flatten()

    panels = [
        (
            ["Logical qubits"],
            [resources["logical_qubits"]],
            "Allocated qubits",
        ),
        (
            ["T", "Clifford"],
            [
                resources["t_count"],
                resources["clifford_count"],
            ],
            "Gate count",
        ),
        (
            ["T-depth"],
            [resources["t_depth"]],
            "Dependency-aware T layers",
        ),
        (
            ["Magic states"],
            [resources["magic_states"]],
            "Logical magic-state demand",
        ),
    ]

    for axis, (labels, values, title) in zip(
        axes,
        panels,
    ):
        bars = axis.bar(
            labels,
            values,
            color="#2563a6",
            width=0.55,
        )

        maximum = max(values, default=0)

        axis.set_ylim(
            0,
            maximum * 1.2 if maximum else 1,
        )

        axis.bar_label(
            bars,
            labels=[
                f"{value:,}"
                for value in values
            ],
            padding=4,
            fontsize=9,
        )

        axis.set_title(
            title,
            fontsize=10,
        )

        axis.grid(
            axis="y",
            alpha=0.2,
        )

        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)

    return _png_bytes(figure)


def _physical_coverage(physical):
    counts = physical["summary"][
        "comparison_status_counts"
    ]

    labels = [
        "Controlled",
        "Contextual",
        "Infeasible",
    ]

    values = [
        counts.get(
            "controlled_model_contrast",
            0,
        ),
        counts.get(
            "contextual_multiple_assumptions",
            0,
        ),
        counts.get(
            "unavailable_infeasible_scenario",
            0,
        ),
    ]

    figure = _figure(
        2,
        "Physical comparison decisions",
        3.6,
    )

    axis = figure.subplots()

    bars = axis.barh(
        labels,
        values,
        color=[
            "#148681",
            "#9ca3af",
            "#d39a45",
        ],
    )

    axis.bar_label(
        bars,
        padding=4,
    )

    axis.set_xlim(
        0,
        max(values) * 1.2 if max(values) else 1,
    )

    axis.invert_yaxis()

    axis.set_xlabel(
        "Pairwise assessment count"
    )

    axis.grid(
        axis="x",
        alpha=0.2,
    )

    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)

    return _png_bytes(figure)


def build_scientific_figures(
    snapshot: VerifiedWorkflowSnapshot,
) -> dict[str, bytes]:
    """
    Render optional figures from admitted snapshot data.

    Matplotlib is imported only when figures are requested.
    """

    if not isinstance(
        snapshot,
        VerifiedWorkflowSnapshot,
    ):
        raise TypeError(
            "Expected a VerifiedWorkflowSnapshot"
        )

    verified = verify_workflow_snapshot(
        snapshot.payload
    )

    if (
        snapshot.snapshot_sha256
        != verified.snapshot_sha256
        or _canonical_json(snapshot.analysis)
        != _canonical_json(verified.analysis)
    ):
        raise ValueError(
            "Invalid verified snapshot for figures"
        )

    import matplotlib

    analysis = verified.analysis

    compiler = analysis["compiler_analysis"]
    logical = analysis["logical_resource_report"]
    physical = analysis["physical_analysis"]

    artifacts = {}
    coverage = {}

    style = {
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 9,
        "axes.facecolor": "white",
        "figure.facecolor": "white",
        "axes.unicode_minus": False,
        "text.usetex": False,
    }

    with matplotlib.rc_context(style):
        if compiler is not None:
            rows = compiler["run_metrics"]

            name = "compiler_structural_profile.png"

            image, count = _profile_panels(
                rows,
                [
                    ("depth", "Circuit depth"),
                    ("operation_count", "Operations"),
                    (
                        "two_qubit_gate_count",
                        "Two-qubit gates",
                    ),
                ],
                row_label=lambda row: (
                    f"C{row['configuration_index'] + 1}"
                ),
                metric_key="structural_metrics",
                unavailable_label="Failed",
                title=(
                    "Compiler output profiles — "
                    "basis-dependent descriptive observations"
                ),
            )

            artifacts[name] = image

            coverage[name] = _coverage(
                len(rows),
                count,
                "descriptive_compiler_profiles",
            )

            pairs = [
                pair
                for pair in compiler.get(
                    "matched_comparisons",
                    [],
                )
                if pair["numerical_comparison_performed"]
            ]

            if pairs:
                indexes = {
                    row["configuration_id"]: (
                        row["configuration_index"] + 1
                    )
                    for row in rows
                }

                name = "compiler_controlled_contrasts.png"

                image, count = _contrast_panels(
                    pairs,
                    [
                        ("depth", "Depth change (%)"),
                        (
                            "operation_count",
                            "Operation change (%)",
                        ),
                        (
                            "two_qubit_gate_count",
                            "Two-qubit gate change (%)",
                        ),
                    ],
                    row_label=lambda pair: (
                        f"C{indexes[pair['left_configuration_id']]}"
                        f" -> "
                        f"C{indexes[pair['right_configuration_id']]}"
                    ),
                    title=(
                        "Controlled compiler structural contrasts"
                    ),
                )

                artifacts[name] = image

                coverage[name] = _coverage(
                    len(pairs),
                    count,
                    "authorized_compiler_structural_contrasts",
                )

        if logical is not None:
            name = "logical_resource_profile.png"

            artifacts[name] = _logical_profile(
                logical
            )

            coverage[name] = _coverage(
                1,
                1,
                "logical_resource_profile",
            )

        if physical is not None:
            rows = physical["scenario_metrics"]

            name = "physical_resource_scenarios.png"

            image, count = _profile_panels(
                rows,
                [
                    (
                        "total_physical_qubits",
                        "Modeled physical qubits",
                    ),
                    (
                        "serial_runtime_s",
                        "Modeled serial runtime (s)",
                    ),
                ],
                row_label=lambda row: (
                    f"S{row['scenario_index'] + 1}"
                ),
                metric_key="physical_metrics",
                unavailable_label="Infeasible",
                title=(
                    "Physical resource scenarios — "
                    "conditional model projections"
                ),
            )

            artifacts[name] = image

            coverage[name] = _coverage(
                len(rows),
                count,
                "descriptive_physical_scenarios",
            )

            name = "physical_comparison_coverage.png"

            artifacts[name] = _physical_coverage(
                physical
            )

            count = physical["summary"][
                "pairwise_assessment_count"
            ]

            coverage[name] = _coverage(
                count,
                count,
                "all_physical_comparison_decisions",
            )

            pairs = [
                pair
                for pair in physical["pairwise_assessments"]
                if pair["numerical_comparison_performed"]
            ]

            if pairs:
                name = "physical_controlled_contrasts.png"

                image, count = _contrast_panels(
                    pairs,
                    [
                        (
                            "total_physical_qubits",
                            "Physical qubit change (%)",
                        ),
                        (
                            "serial_runtime_s",
                            "Modeled runtime change (%)",
                        ),
                    ],
                    row_label=lambda pair: (
                        f"S{pair['left_scenario_index'] + 1}"
                        f" -> "
                        f"S{pair['right_scenario_index'] + 1}"
                        f" ({pair['comparison_dimension']})"
                    ),
                    title=(
                        "Controlled physical model contrasts"
                    ),
                )

                artifacts[name] = image

                coverage[name] = _coverage(
                    len(pairs),
                    count,
                    "authorized_physical_model_contrasts",
                )

    metadata = {
        "schema_version": FIGURE_SCHEMA_VERSION,
        "analysis_kind": "qarw_scientific_figure_metadata",
        "workflow_snapshot_sha256": (
            snapshot.snapshot_sha256
        ),
        "matplotlib_version": matplotlib.__version__,
        "dpi": FIGURE_DPI,
        "rendering_backend": "Agg",
        "figure_count": len(artifacts),
        "figures": coverage,
        "hardware_measurements_visualized": False,
        "compiler_timing_improvement_visualized": False,
    }

    artifacts["figure_metadata.json"] = (
        json.dumps(
            metadata,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        ) + "\n"
    ).encode("utf-8")

    return dict(sorted(artifacts.items()))
