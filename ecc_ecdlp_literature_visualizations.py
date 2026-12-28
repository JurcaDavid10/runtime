"""Reproducible scientific visualizations for ECDLP literature analysis."""

import io
from collections import Counter, defaultdict
from fractions import Fraction

import matplotlib as mpl
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.ticker import FixedLocator, ScalarFormatter


BLUE = "#2563A6"
TEAL = "#168A83"
ORANGE = "#C76B28"
GRAY = "#9CA3AF"
INK = "#263449"

SOURCE_LABELS = {
    "babbush_2026": "Babbush (2026)",
    "chevignard_2026": "Chevignard (2026)",
    "garn_kan_2025": "Garn & Kan (2025)",
    "haner_2020": "Häner (2020)",
    "litinski_2023": "Litinski (2023)",
    "luo_2026": "Luo (2026)",
    "roetteler_2017": "Roetteler (2017)",
    "schrottenloher_2026": "Schrottenloher (2026)",
    "webber_2022": "Webber (2022)",
    "qarw_reference": "QARW reference",
}

FIGURE_CAPTIONS = {
    "literature_source_coverage.png": (
        "Published observation coverage by registered source. "
        "Counts represent evidence availability, not performance."
    ),
    "workload_field_domains.png": (
        "Known field domains only. QARW reference configurations "
        "and literature observations are distinct evidence units."
    ),
    "comparison_restrictions.png": (
        "Logical and physical comparison decisions under their "
        "respective semantic policies."
    ),
    "logical_variant_evidence.png": (
        "Source-linked logical architecture variant coverage. "
        "All metric assessments remain contextual."
    ),
    "logical_reported_profiles.png": (
        "Descriptive reported Häner 256-bit resource profiles. "
        "No numerical improvement ratio or dominance conclusion."
    ),
    "controlled_hardware_contrasts.png": (
        "Webber published approximate resource estimates under "
        "explicitly matched logical circuit inputs."
    ),
    "qarw_physical_resource_scaling.png": (
        "Modeled QARW physical resource medians and configuration "
        "ranges for the full-width reference cohort."
    ),
    "qarw_execution_recovery.png": (
        "Separate median single-execution and 99 percent confidence "
        "recovery runtime estimates. The medians are not paired ratios."
    ),
    "hardware_assumption_coverage.png": (
        "Reported hardware assumption coverage. Missing and "
        "explicitly unknown values remain distinct in the dataset."
    ),
}


def source_label(source):
    return SOURCE_LABELS.get(source, source)


def new_figure(figsize):
    figure = Figure(
        figsize=figsize,
        layout="constrained",
    )

    FigureCanvasAgg(figure)

    return figure


def png_bytes(figure):
    buffer = io.BytesIO()

    figure.savefig(
        buffer,
        format="png",
        dpi=160,
        facecolor="white",
        metadata={"Software": "QARW scientific reporting"},
    )

    figure.clear()

    return buffer.getvalue()


def reported_point(row):
    """Return a descriptive point, never a bound or interval."""
    if row["relation"] not in {"eq", "approx"}:
        return None

    values = row["normalized_values"]

    if len(values) != 1:
        return None

    value = Fraction(
        int(values[0]["numerator"]),
        int(values[0]["denominator"]),
    )

    if value <= 0:
        return None

    return float(value)


def label_bars(axis, bars):
    axis.bar_label(
        bars,
        padding=4,
        fontsize=9,
    )


def plot_source_coverage(analysis):
    rows = analysis["datasets"]["scientific_source_coverage"]

    labels = [
        source_label(row["source_id"])
        for row in rows
    ]

    logical = [row["logical_count"] for row in rows]
    physical = [row["physical_count"] for row in rows]

    figure = new_figure((9.5, 6))
    axis = figure.subplots()

    axis.barh(
        labels, logical, color=BLUE, label="Logical"
    )

    axis.barh(
        labels,
        physical,
        left=logical,
        color=TEAL,
        label="Physical",
    )

    totals = [
        left + right
        for left, right in zip(logical, physical)
    ]

    for index, total in enumerate(totals):
        axis.text(total + 1, index, str(total), va="center")

    axis.set_xlim(0, max(totals) * 1.15)
    axis.invert_yaxis()
    axis.set_xlabel("Admitted published observations")
    axis.set_title("ECDLP literature source coverage")
    axis.legend(loc="lower right")

    return figure


def plot_field_domains(analysis):
    rows = analysis["datasets"][
        "scientific_field_domain_coverage"
    ]

    figure = new_figure((12, 6))
    axes = figure.subplots(1, 2)

    for axis, field_type in zip(
        axes, ("prime", "binary")
    ):
        selected = [
            row for row in rows
            if row["field_type"] == field_type
            and row["field_bits"] is not None
        ]

        sources = sorted({
            row["source_id"]
            for row in selected
        })

        positions = {
            source: index
            for index, source in enumerate(sources)
        }

        seen = set()

        for row in selected:
            key = (
                row["source_id"],
                row["field_bits"],
            )

            if key in seen:
                continue

            seen.add(key)

            qarw = row["evidence_origin"] == "qarw_generated"

            axis.scatter(
                row["field_bits"],
                positions[row["source_id"]],
                color=ORANGE if qarw else BLUE,
                marker="D" if qarw else "o",
                s=45,
                zorder=3,
            )

        axis.set_yticks(
            range(len(sources)),
            [source_label(source) for source in sources],
        )

        axis.invert_yaxis()
        axis.set_xscale("log")
        axis.set_xlim(2.5, 700)

        axis.xaxis.set_major_locator(
            FixedLocator([3, 5, 9, 32, 128, 256, 512])
        )

        axis.xaxis.set_major_formatter(ScalarFormatter())
        axis.set_xlabel("Field width (bits, log scale)")
        axis.set_title(f"{field_type.capitalize()} fields")
        axis.grid(axis="x", alpha=0.2)

    figure.suptitle(
        "Workload domains — QARW (orange) and published sources (blue)"
    )

    return figure


def plot_comparison_restrictions(analysis):
    summary = analysis["summary"]

    logical = summary["logical_pair_status_counts"]
    physical = summary["physical_pair_status_counts"]

    figure = new_figure((10, 4))
    axes = figure.subplots(1, 2)

    labels = ["Logical", "Physical"]

    values = [
        logical.get("contextual_only", 0),
        physical.get("contextual_only", 0),
    ]

    bars = axes[0].barh(labels, values, color=GRAY)
    label_bars(axes[0], bars)

    axes[0].set_xlim(0, max(values) * 1.2)
    axes[0].set_title("Contextual-only assessments")
    axes[0].set_xlabel("Pair count")

    values = [
        logical.get("comparable", 0),
        physical.get("controlled_source_contrast", 0),
    ]

    bars = axes[1].barh(labels, values, color=TEAL)
    label_bars(axes[1], bars)

    axes[1].set_xlim(0, max(values + [1]) * 1.35)
    axes[1].set_title("Comparable / controlled-source contrasts")
    axes[1].set_xlabel("Pair count")

    figure.suptitle("Comparison decisions under distinct semantic policies")

    return figure


def plot_logical_variants(analysis):
    rows = analysis["datasets"]["logical_variant_evidence"]

    metric_counts = Counter(
        row["source_id"] for row in rows
    )

    variants = defaultdict(set)

    for row in rows:
        variants[row["source_id"]].add(row["variant_pair_id"])

    sources = sorted(metric_counts)

    labels = [source_label(source) for source in sources]

    figure = new_figure((11, 4.5))
    axes = figure.subplots(1, 2)

    values = [
        len(variants[source])
        for source in sources
    ]

    bars = axes[0].barh(labels, values, color=BLUE)
    label_bars(axes[0], bars)

    axes[0].set_xlim(0, max(values) * 1.3)
    axes[0].set_title("Architecture variant pairs")
    axes[0].set_xlabel("Pair count")

    values = [
        metric_counts[source]
        for source in sources
    ]

    bars = axes[1].barh(labels, values, color=GRAY)
    label_bars(axes[1], bars)

    axes[1].set_xlim(0, max(values) * 1.3)
    axes[1].set_title("Contextual metric assessments")
    axes[1].set_xlabel("Assessment count")

    figure.suptitle("Logical architecture evidence — descriptive only")

    return figure


def plot_logical_profiles(analysis):
    rows = [
        row
        for row in analysis["datasets"]["logical_reported_resources"]
        if row["source_id"] == "haner_2020"
        and row["field_type"] == "prime"
        and row["field_bits"] == 256
        and row["scope"] == "single_execution"
    ]

    figure = new_figure((11, 4.8))
    axes = figure.subplots(1, 2)

    for axis, metric, title, color in zip(
        axes,
        ("logical_qubits", "t_count"),
        ("Logical qubits", "T-count"),
        (BLUE, TEAL),
    ):
        selected = sorted(
            (
                row for row in rows
                if row["metric_id"] == metric
                and reported_point(row) is not None
            ),
            key=lambda row: row["scenario_id"],
        )

        if not selected:
            axis.text(
                0.5, 0.5,
                "No supported point estimates",
                ha="center",
                va="center",
                transform=axis.transAxes,
            )
            axis.set_title(title)
            continue

        labels = [
            row["scenario_id"]
            .replace("haner_2020_p256_", "")
            .replace("_", " ")
            for row in selected
        ]

        values = [
            reported_point(row)
            for row in selected
        ]

        bars = axis.barh(labels, values, color=color)

        axis.bar_label(
            bars,
            labels=[
                row["reported_value"]
                for row in selected
            ],
            padding=4,
            fontsize=9,
        )

        axis.set_xlim(0, max(values) * 1.4)
        axis.set_title(title)
        axis.set_xlabel("Reported resource value")

    figure.suptitle(
        "Häner: reported 256-bit logical resource profiles — descriptive only"
    )

    return figure


def webber_observations(analysis):
    observations = {}

    for contrast in analysis["datasets"][
        "controlled_hardware_evidence"
    ]:
        for side in ("left", "right"):
            row = contrast[side]

            observations[row["observation_id"]] = {
                "resource": row,
                "assumptions": contrast[f"{side}_assumptions"],
            }

    return list(observations.values())


def plot_hardware_contrasts(analysis):
    observations = webber_observations(analysis)

    runtime_rows = sorted(
        (
            row for row in observations
            if row["assumptions"]["physical_error_rate"] == "1e-3"
        ),
        key=lambda row: int(
            row["assumptions"]["maximum_runtime_seconds"]
        ),
        reverse=True,
    )

    error_rows = sorted(
        (
            row for row in observations
            if row["assumptions"]["maximum_runtime_seconds"] == "3600"
        ),
        key=lambda row: float(
            row["assumptions"]["physical_error_rate"]
        ),
        reverse=True,
    )

    figure = new_figure((11, 4.8))
    axes = figure.subplots(1, 2)

    panels = (
        (
            runtime_rows,
            "maximum_runtime_label",
            "Fixed physical error rate: 10⁻³",
            "Maximum runtime constraint",
        ),
        (
            error_rows,
            "physical_error_rate",
            "Fixed maximum runtime: one hour",
            "Physical error rate",
        ),
    )

    for axis, (rows, key, title, xlabel) in zip(axes, panels):
        labels = [
            row["assumptions"][key]
            for row in rows
        ]

        values = [
            reported_point(row["resource"])
            for row in rows
        ]

        if not values or any(value is None for value in values):
            raise ValueError("Invalid controlled hardware point data")

        positions = list(range(len(values)))

        axis.scatter(
            positions, values, color=TEAL, s=68, zorder=3
        )

        for index, (row, value) in enumerate(zip(rows, values)):
            axis.annotate(
                "≈ " + row["resource"]["reported_value"],
                (index, value),
                xytext=(0, 9),
                textcoords="offset points",
                ha="center",
                fontsize=9,
            )

        axis.set_xticks(positions, labels)
        axis.set_xlim(-0.4, len(values) - 0.6)
        axis.set_yscale("log")
        axis.set_ylim(min(values) * 0.5, max(values) * 2.5)
        axis.set_title(title)
        axis.set_xlabel(xlabel)
        axis.set_ylabel("Reported physical qubits (log scale)")

    figure.suptitle(
        "Webber: controlled approximate physical resource contrasts"
    )

    return figure


def sorted_qarw_fields(analysis):
    return sorted(
        analysis["datasets"]["qarw_reference_field_ranges"],
        key=lambda row: row["modulus"],
    )


def plot_qarw_physical_scaling(analysis):
    rows = sorted_qarw_fields(analysis)

    labels = [str(row["modulus"]) for row in rows]
    positions = list(range(len(rows)))

    figure = new_figure((11, 5))
    axes = figure.subplots(1, 2)

    for axis, metric, ylabel, color in zip(
        axes,
        ("total_physical_qubits", "serial_runtime_s"),
        ("Physical qubits", "Modeled serial runtime (seconds)"),
        (BLUE, TEAL),
    ):
        ranges = [row["resource_ranges"][metric] for row in rows]

        minimum = [row["minimum"] for row in ranges]
        medians = [row["median"] for row in ranges]
        maximum = [row["maximum"] for row in ranges]

        axis.errorbar(
            positions,
            medians,
            yerr=[
                [m - low for m, low in zip(medians, minimum)],
                [high - m for m, high in zip(medians, maximum)],
            ],
            fmt="o-",
            color=color,
            capsize=4,
            label="Median and min–max range",
        )

        axis.set_yscale("log")
        axis.set_xticks(positions, labels, rotation=35)
        axis.set_xlabel("QARW toy-field modulus")
        axis.set_ylabel(ylabel + " (log scale)")
        axis.legend(fontsize=8)
        axis.grid(axis="y", alpha=0.2)

    figure.suptitle(
        "QARW modeled physical resource scaling — reference workloads"
    )

    return figure


def plot_execution_recovery(analysis):
    rows = sorted_qarw_fields(analysis)

    labels = [str(row["modulus"]) for row in rows]
    positions = list(range(len(rows)))

    figure = new_figure((9.5, 5))
    axis = figure.subplots()

    for metric, label, color, marker in (
        (
            "serial_runtime_s",
            "Median modeled single execution",
            BLUE,
            "o",
        ),
        (
            "physical_runtime_s_99_percent_upper_bound",
            "Median 99% confidence recovery cost bound",
            ORANGE,
            "s",
        ),
    ):
        values = [
            row["resource_ranges"][metric]["median"]
            for row in rows
        ]

        axis.plot(
            positions,
            values,
            marker=marker,
            color=color,
            linewidth=1.8,
            label=label,
        )

    axis.set_xticks(positions, labels, rotation=35)
    axis.set_yscale("log")
    axis.set_xlabel("QARW toy-field modulus")
    axis.set_ylabel("Modeled runtime (seconds, log scale)")
    axis.set_title("Single execution versus recovery-adjusted runtime")
    axis.legend()
    axis.grid(axis="y", alpha=0.2)

    return figure


def plot_hardware_assumption_coverage(analysis):
    rows = analysis["datasets"]["hardware_assumption_coverage"]

    fields = (
        ("hardware_platform", "Platform"),
        ("error_correction_code", "Error correction"),
        ("physical_error_rate", "Physical error"),
        ("code_cycle_time_microseconds", "Cycle time"),
        ("code_distance", "Code distance"),
        ("factory_model", "Factory model"),
        ("reaction_time_model", "Reaction model"),
        ("amortization_basis", "Amortization"),
        ("recovery_probability", "Recovery probability"),
    )

    sources = sorted({
        row["source_id"] for row in rows
    })

    lookup = {
        (row["source_id"], row["assumption"]): row
        for row in rows
    }

    matrix = []
    annotations = []

    for source in sources:
        matrix_row = []
        annotation_row = []

        for key, _ in fields:
            row = lookup[(source, key)]

            reported = row["reported_count"]
            total = row["observation_count"]

            matrix_row.append(reported / total)
            annotation_row.append(f"{reported}/{total}")

        matrix.append(matrix_row)
        annotations.append(annotation_row)

    figure = new_figure((12, 4.8))
    axis = figure.subplots()

    image = axis.imshow(
        matrix,
        cmap="Blues",
        vmin=0,
        vmax=1,
        aspect="auto",
    )

    axis.set_xticks(
        range(len(fields)),
        [label for _, label in fields],
        rotation=35,
        ha="right",
    )

    axis.set_yticks(
        range(len(sources)),
        [source_label(source) for source in sources],
    )

    for i, row in enumerate(matrix):
        for j, value in enumerate(row):
            axis.text(
                j, i,
                annotations[i][j],
                color="white" if value > 0.55 else INK,
                ha="center",
                va="center",
            )

    figure.colorbar(
        image,
        ax=axis,
        label="Reported fraction",
    )

    axis.set_title(
        "Hardware assumption coverage — reported / total observations"
    )

    return figure


PLOT_FUNCTIONS = {
    "literature_source_coverage.png": plot_source_coverage,
    "workload_field_domains.png": plot_field_domains,
    "comparison_restrictions.png": plot_comparison_restrictions,
    "logical_variant_evidence.png": plot_logical_variants,
    "logical_reported_profiles.png": plot_logical_profiles,
    "controlled_hardware_contrasts.png": plot_hardware_contrasts,
    "qarw_physical_resource_scaling.png": plot_qarw_physical_scaling,
    "qarw_execution_recovery.png": plot_execution_recovery,
    "hardware_assumption_coverage.png": (
        plot_hardware_assumption_coverage
    ),
}


def build_visualizations(analysis):
    style = {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 12,
        "axes.labelsize": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titleweight": "bold",
        "figure.titlesize": 13,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    }

    with mpl.rc_context(style):
        return {
            filename: png_bytes(function(analysis))
            for filename, function in PLOT_FUNCTIONS.items()
        }
