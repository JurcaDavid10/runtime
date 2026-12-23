"""Generate validated comparative ECC double-scalar resource reports."""

import argparse
import json

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import EngFormatter

from benchmark_ecc_scalar_multiplication import write_json

from benchmark_ecc_double_scalar_multiplication import (
    OUTPUT_ROOT,
    ARCHITECTURES,
    make_plan as construction_plan,
)

from benchmark_ecc_double_scalar_compiler import (
    OPERATION,
    EXPECTED_BASIS,
    make_plan as compiler_plan,
    load_construction_reference,
)

from benchmark_ecc_double_scalar_logical import (
    POLICIES,
    make_plan as logical_plan,
)

from consolidate_ecc_double_scalar_compiler import (
    PREDICTION_METRICS,
    validate_source,
    build_l0_predictions,
)

from validate_ecc_double_scalar_composition import (
    load_logical_reference,
    validate_worker_result,
    make_component_plan,
    METRICS,
)

from validate_ecc_scalar_composition import COUNT_METRICS

from report_ecc_scalar_multiplication import (
    WIDTHS,
    LEVELS,
    GIB,
    COLORS,
    ARCH_LABELS,
    POLICY_LABELS,
    STYLE,
    require,
    sha256,
    index_rows,
    numeric,
    setup_style,
    axis_format,
    legend_bottom,
    finish,
    arch_handles,
    logical_handles,
)


FIGURES = (
    "construction_scaling.png",
    "compiler_scaling.png",
    "compiler_coverage.png",
    "compiler_matched_comparison.png",
    "logical_scaling.png",
    "logical_tradeoffs.png",
    "memory_and_runtime.png",
    "prediction_validation.png",
)

STATUS_COLORS = {
    "measured": "#277c66",
    "aborted_memory_guard": "#d57b2e",
    "aborted_timeout": "#7955a2",
    "not_attempted_policy": "#a0a5ad",
}


def load_study(root):

    root = Path(root).resolve()

    hashes = {}

    def record(path):

        path = Path(path)

        digest = sha256(path)

        hashes[str(path.relative_to(root))] = digest

        return digest

    def read(path):

        record(path)

        return json.loads(
            Path(path).read_text()
        )

    def verify_outputs(directory, manifest):

        for filename, digest in manifest["output_sha256"].items():

            require(
                record(directory / filename) == digest,
                f"Output integrity mismatch: {filename}",
            )

    def collect_attempts(sessions, resource_name, expected):

        attempts = []
        successful = set()

        for directory in sessions:

            manifest = read(
                directory / "experiment_manifest.json"
            )

            require(
                manifest["operation"] == OPERATION,
                f"Unexpected benchmark operation: {directory}",
            )

            rows = index_rows(
                read(directory / resource_name),
                directory.name,
            )

            limits = manifest["guard_limits"]

            consumed = set()

            for job in manifest["jobs"]:

                job_id = job["job_id"]

                require(
                    job_id in expected,
                    f"Unexpected configuration: {job_id}",
                )

                require(
                    numeric(job["elapsed_seconds"])
                    and numeric(job["peak_rss_bytes"]),
                    f"Invalid guard costs: {job_id}",
                )

                attempts.append({
                    **job,
                    "source_run": directory.name,
                    "memory_limit_bytes": limits["memory_limit_bytes"],
                })

                result_path = (
                    directory / "jobs" / job_id / "result.json"
                )

                log_path = (
                    directory / "jobs" / job_id / "worker.log"
                )

                if log_path.is_file():

                    record(log_path)

                if job["status"] == "measured":

                    require(
                        job["guard_status"] == "completed"
                        and job["return_code"] == 0,
                        f"Invalid measured status: {job_id}",
                    )

                    require(
                        job_id not in successful,
                        f"Duplicate measurement: {job_id}",
                    )

                    row = rows[job_id]

                    require(
                        read(result_path) == row,
                        f"Worker result mismatch: {job_id}",
                    )

                    require(
                        all(
                            expected[job_id][key] == value
                            for key, value in row.items()
                        ),
                        f"Consolidated result mismatch: {job_id}",
                    )

                    consumed.add(job_id)
                    successful.add(job_id)

                else:

                    require(
                        job["status"] in (
                            "aborted_memory_guard",
                            "aborted_timeout",
                        )
                        and job_id not in rows,
                        f"Invalid unmeasured attempt: {job_id}",
                    )

                    if result_path.is_file():

                        record(result_path)

            require(
                consumed == set(rows),
                f"Orphan resource rows: {directory}",
            )

        require(
            successful == set(expected),
            "Raw benchmark coverage disagrees with consolidation.",
        )

        return attempts

    # Construction reference.

    construction_path = (
        root
        / "consolidated_construction"
        / "construction_resources.json"
    )

    references, construction_hash = (
        load_construction_reference(construction_path)
    )

    construction = index_rows(
        read(construction_path),
        "construction",
    )

    require(
        hashes[str(construction_path.relative_to(root))]
        == construction_hash,
        "Construction reference hash mismatch.",
    )

    require(
        set(construction) == {
            job["job_id"]
            for job in construction_plan("construction")
        },
        "Incomplete construction coverage.",
    )

    construction_manifest = (
        construction_path.parent / "consolidation_manifest.json"
    )

    if construction_manifest.is_file():

        record(construction_manifest)

    construction_attempts = collect_attempts(
        [
            root / "construction_first",
            root / "construction_retry_7gib",
        ],
        "construction_resources.json",
        construction,
    )

    # Compiler resources, attempts and prediction model.

    candidates = list(
        root.glob("*/compiler_l0_predictions.json")
    )

    require(
        len(candidates) == 1,
        "Expected one consolidated compiler dataset.",
    )

    compiler_dir = candidates[0].parent

    compiler_manifest = read(
        compiler_dir / "consolidation_manifest.json"
    )

    require(
        compiler_manifest["operation"] == OPERATION
        and compiler_manifest["stage"] == "compiler"
        and compiler_manifest["status"] == "validated_partial_compiler_dataset"
        and compiler_manifest["basis_gates"] == list(EXPECTED_BASIS)
        and compiler_manifest["construction_reference_sha256"]
        == construction_hash,
        "Invalid compiler consolidation manifest.",
    )

    plan = compiler_plan("scaling")

    expected_jobs = {
        job["job_id"]: job
        for job in plan
    }

    compiler = index_rows(
        read(compiler_dir / "compiler_resources.json"),
        "compiler",
    )

    compiler_attempts = read(
        compiler_dir / "compiler_attempts.json"
    )

    compiler_status = index_rows(
        read(compiler_dir / "configuration_summary.json"),
        "compiler coverage",
    )

    compiler_predictions = read(
        compiler_dir / "compiler_l0_predictions.json"
    )

    rebuilt_measurements = {}
    rebuilt_attempts = []

    for source in compiler_manifest["sources"]:

        directory = (
            root / Path(source["source_run"]).name
        )

        rows, attempts, metadata = validate_source(
            directory,
            expected_jobs,
            references,
            construction_hash,
        )

        require(
            all(
                metadata[key] == source[key]
                for key in metadata
                if key != "source_run"
            ),
            f"Compiler source provenance mismatch: {directory}",
        )

        for filename, digest in metadata["file_sha256"].items():

            require(
                record(directory / filename) == digest,
                f"Compiler raw artifact hash mismatch: {filename}",
            )

        for row in rows:

            row["source_run"] = source["source_run"]

            require(
                row["job_id"] not in rebuilt_measurements,
                "Duplicate successful compiler measurement.",
            )

            rebuilt_measurements[row["job_id"]] = row

        for attempt in attempts:

            attempt["source_run"] = source["source_run"]
            rebuilt_attempts.append(attempt)

    require(
        rebuilt_measurements == compiler,
        "Compiler measurements disagree with raw evidence.",
    )

    require(
        rebuilt_attempts == compiler_attempts,
        "Compiler attempt ledger mismatch.",
    )

    require(
        set(compiler_status) == set(expected_jobs),
        "Compiler coverage matrix is incomplete.",
    )

    for job_id, job in expected_jobs.items():

        status = compiler_status[job_id]

        require(
            all(status[key] == value for key, value in job.items()),
            f"Compiler status metadata mismatch: {job_id}",
        )

        attempts = [
            row for row in compiler_attempts
            if row["job_id"] == job_id
        ]

        require(
            status["attempt_count"] == len(attempts),
            f"Compiler attempt count mismatch: {job_id}",
        )

        if attempts:

            selected = (
                next(
                    row for row in attempts
                    if row["status"] == "measured"
                )
                if job_id in compiler
                else attempts[-1]
            )

            require(
                status == {
                    **selected,
                    "attempt_count": len(attempts),
                },
                f"Compiler selected attempt mismatch: {job_id}",
            )

        else:

            require(
                status["status"] == "not_attempted_policy"
                and job_id not in compiler,
                f"Incorrect deferred status: {job_id}",
            )

    require(
        compiler_manifest["planned_configurations"] == len(plan)
        and compiler_manifest["measured_configurations"] == len(compiler)
        and compiler_manifest["total_attempts"] == len(compiler_attempts),
        "Compiler manifest counts disagree.",
    )

    require(
        build_l0_predictions(list(compiler.values()), plan)
        == compiler_predictions,
        "Compiler prediction reconstruction mismatch.",
    )

    # Logical resources.

    logical_dir = root / "logical_consolidated"

    logical_path = logical_dir / "logical_resources.json"

    logical, logical_hashes = load_logical_reference(
        logical_path,
        construction_path,
    )

    logical_manifest = read(
        logical_dir / "consolidation_manifest.json"
    )

    verify_outputs(logical_dir, logical_manifest)

    logical_attempts = collect_attempts(
        [
            root / Path(session).name
            for session in logical_manifest["source_sessions"]
        ],
        "logical_resources.json",
        logical,
    )

    # Independently validated compositional predictions.

    composition_dir = root / "composition_validated"

    composition_manifest = read(
        composition_dir / "experiment_manifest.json"
    )

    verify_outputs(
        composition_dir,
        composition_manifest,
    )

    require(
        composition_manifest["prediction_validation_status"]
        == "predictions_validated"
        and composition_manifest["full_double_scalar_circuit_constructed"] is False
        and composition_manifest["fitted_to_double_scalar_measurements"] is False
        and all(
            composition_manifest[key] == value
            for key, value in logical_hashes.items()
        ),
        "Invalid composition provenance.",
    )

    components = index_rows(
        read(composition_dir / "component_profiles.json"),
        "components",
    )

    composition = index_rows(
        read(composition_dir / "composition_predictions.json"),
        "composition",
    )

    require(
        set(composition) == set(logical),
        "Composition prediction coverage is incomplete.",
    )

    component_jobs = index_rows(
        composition_manifest["jobs"],
        "component jobs",
    )

    require(
        set(component_jobs) == set(components)
        == {job["job_id"] for job in make_component_plan()},
        "Incomplete component coverage.",
    )

    component_attempts = []

    for job_id, job in component_jobs.items():

        require(
            job["status"] == "measured"
            and job["guard_status"] == "completed"
            and job["return_code"] == 0,
            f"Component not successfully measured: {job_id}",
        )

        result = read(
            composition_dir / "jobs" / job_id / "result.json"
        )

        record(
            composition_dir / "jobs" / job_id / "worker.log"
        )

        component, comparisons = validate_worker_result(
            result,
            job,
            logical,
        )

        require(
            component == components[job_id],
            f"Component profile mismatch: {job_id}",
        )

        for comparison in comparisons:

            require(
                comparison == composition[comparison["job_id"]],
                "Composition comparison reconstruction mismatch.",
            )

        component_attempts.append({
            **job,
            "source_run": composition_dir.name,
            "memory_limit_bytes": (
                composition_manifest["guard_limits"]["memory_limit_bytes"]
            ),
        })

    exact_metrics = sum(
        row["matched_metric_count"]
        for row in composition.values()
    )

    require(
        exact_metrics == len(logical) * len(METRICS)
        == composition_manifest["exact_metric_count"]
        == composition_manifest["expected_metric_count"],
        "Composition metric counts disagree.",
    )

    return {
        "construction": construction,
        "compiler": compiler,
        "compiler_status": compiler_status,
        "compiler_predictions": compiler_predictions,
        "logical": logical,
        "components": components,
        "composition": composition,
        "input_hashes": hashes,
        "attempts": {
            "construction": construction_attempts,
            "compiler": compiler_attempts,
            "logical": logical_attempts,
            "components": component_attempts,
        },
    }


def values_for(rows, metric, **filters):

    indexed = {}

    for row in rows:

        if all(
            row.get(key) == value
            for key, value in filters.items()
        ):

            width = row["k_bits"]

            require(
                width == row["ell_bits"]
                and width not in indexed,
                "Unexpected or duplicate symmetric width.",
            )

            indexed[width] = row[metric]

    return [
        indexed.get(width, float("nan"))
        for width in WIDTHS
    ]


def matched_compiler(study):

    rows = list(study["compiler"].values())

    result = []

    for level in LEVELS:

        for width in WIDTHS:

            pair = {
                row["architecture"]: row
                for row in rows
                if row["optimization_level"] == level
                and row["k_bits"] == row["ell_bits"] == width
            }

            if set(pair) != set(ARCHITECTURES):

                continue

            baseline = pair["baseline"]
            optimized = pair["optimized_rccx"]

            result.append({
                "k_bits": width,
                "ell_bits": width,
                "optimization_level": level,
                **{
                    metric: 100 * (
                        optimized[metric] - baseline[metric]
                    ) / baseline[metric]
                    for metric in (
                        "compiled_operations",
                        "compiled_depth",
                        "cx_count",
                    )
                },
            })

    return result


def summarize(study):

    coverage = {}

    for family, attempts in study["attempts"].items():

        successful = [
            row for row in attempts
            if row["status"] == "measured"
        ]

        planned = (
            len(study["compiler_status"])
            if family == "compiler"
            else len(study[family])
        )

        coverage[family] = {
            "planned": planned,
            "measured": len(study[family]),
            "attempts": len(attempts),
            "attempt_status_counts": dict(
                Counter(row["status"] for row in attempts)
            ),
            "peak_rss_gib_measured": max(
                (
                    row["peak_rss_bytes"] / GIB
                    for row in successful
                ),
                default=None,
            ),
            "peak_rss_gib_all_attempts": max(
                (
                    row["peak_rss_bytes"] / GIB
                    for row in attempts
                ),
                default=None,
            ),
            "worker_elapsed_seconds_all_attempts": sum(
                row["elapsed_seconds"]
                for row in attempts
            ),
        }

    held_out = [
        row for row in study["compiler_predictions"]
        if row["prediction_kind"] == "held_out_validation"
    ]

    full_width = [
        row for row in study["logical"].values()
        if row["k_bits"] == row["ell_bits"] == 5
    ]

    baseline = next(
        row for row in full_width
        if row["architecture"] == "baseline"
        and row["mcx_policy"] == "ccx_chain"
    )

    tradeoffs = [
        {
            "architecture": row["architecture"],
            "mcx_policy": row["mcx_policy"],
            **{
                metric: row[metric]
                for metric in (
                    "logical_qubits",
                    "t_count",
                    "t_depth",
                    "clifford_count",
                )
            },
            **{
                f"change_pct_{metric}": 100 * (
                    row[metric] - baseline[metric]
                ) / baseline[metric]
                for metric in (
                    "logical_qubits",
                    "t_count",
                    "t_depth",
                    "clifford_count",
                )
            },
        }
        for row in full_width
    ]

    return {
        "scope": {
            "field_modulus": 17,
            "curve_order": 19,
            "base_g": [5, 1],
            "base_q": [0, 6],
            "widths_per_scalar": list(WIDTHS),
            "compiler_basis": list(EXPECTED_BASIS),
            "compiler_seed": 42,
            "compiler_levels": list(LEVELS),
        },
        "coverage": coverage,
        "compiler_configuration_status_counts": dict(
            Counter(
                row["status"]
                for row in study["compiler_status"].values()
            )
        ),
        "compiler_matched_changes_pct": matched_compiler(study),
        "compiler_l0_prediction": {
            "held_out_metric_checks": len(held_out),
            "maximum_observed_relative_error_percent": max(
                (
                    row["relative_error_percent"]
                    for row in held_out
                    if row["relative_error_percent"] is not None
                ),
                default=None,
            ),
            "unmeasured_extrapolations": sum(
                row["prediction_kind"] == "unmeasured_extrapolation"
                for row in study["compiler_predictions"]
            ),
            "l2_predictions_generated": False,
        },
        "full_width_logical_tradeoffs": tradeoffs,
        "composition": {
            "components": len(study["components"]),
            "configurations": len(study["composition"]),
            "exact_configurations": sum(
                row["prediction_status"] == "exact_match"
                for row in study["composition"].values()
            ),
            "exact_metrics": sum(
                row["matched_metric_count"]
                for row in study["composition"].values()
            ),
            "metrics": len(study["composition"]) * len(METRICS),
        },
        "limitations": [
            "Fixed toy curve; no field-size scaling claim.",
            "Only symmetric scalar widths were benchmarked.",
            "Compiler extrapolations beyond width two are unvalidated.",
            "No L2 extrapolations.",
            "Compiler basis is u/CX without a hardware routing target.",
            "Logical T-depth follows the dependency scheduler.",
            "Logical resources are not physical surface-code estimates.",
            "Sampled RSS and runtime describe the local benchmark environment.",
        ],
    }


def format_axis(ax, label, compact=True):

    axis_format(ax, label, compact=compact)

    ax.set_xlabel("Bits per scalar (k and ell)")


def plot_arch(ax, rows, metric, **filters):

    for arch in ARCHITECTURES:

        ax.plot(
            WIDTHS,
            values_for(
                rows,
                metric,
                architecture=arch,
                **filters,
            ),
            color=COLORS[arch],
            marker="o",
            linewidth=1.8,
        )


def construction_figure(study, output):

    fig, axes = plt.subplots(2, 2, figsize=(10, 7))

    fig.suptitle("Double-scalar multiplication — construction scaling")

    for ax, metric, label in zip(
        axes.flat,
        (
            "source_qubits",
            "source_operations",
            "source_depth",
            "construction_seconds",
        ),
        (
            "Source qubits",
            "Source operations",
            "Source depth",
            "Construction time (s)",
        ),
    ):

        plot_arch(
            ax,
            study["construction"].values(),
            metric,
        )

        format_axis(
            ax,
            label,
            compact=metric != "source_qubits",
        )

    legend_bottom(fig, arch_handles(), 2)

    finish(fig, output, FIGURES[0])


def compiler_figure(study, output):

    fig, axes = plt.subplots(2, 3, figsize=(13, 7.5))

    fig.suptitle(
        "Compiler resources — measured and extrapolated L0 results"
    )

    for i, level in enumerate(LEVELS):

        for ax, metric, label in zip(
            axes[i],
            (
                "compiled_operations",
                "compiled_depth",
                "cx_count",
            ),
            (
                "Compiled operations",
                "Compiled depth",
                "CX gates",
            ),
        ):

            plot_arch(
                ax,
                study["compiler"].values(),
                metric,
                optimization_level=level,
            )

            if level == 0:

                for arch in ARCHITECTURES:

                    predicted = [
                        row for row in study["compiler_predictions"]
                        if row["architecture"] == arch
                        and row["metric"] == metric
                        and row["prediction_kind"] == "unmeasured_extrapolation"
                    ]

                    predicted.sort(
                        key=lambda row: row["k_bits"]
                    )

                    ax.plot(
                        [row["k_bits"] for row in predicted],
                        [row["predicted_value"] for row in predicted],
                        color=COLORS[arch],
                        linestyle="--",
                        marker="o",
                        markerfacecolor="none",
                        linewidth=1.5,
                    )

            ax.set_title(f"Optimization level {level}")

            format_axis(ax, label)

    legend_bottom(
        fig,
        arch_handles() + [
            Line2D(
                [], [], color="#444", marker="o",
                label="Measured",
            ),
            Line2D(
                [], [], color="#444", marker="o",
                markerfacecolor="none", linestyle="--",
                label="Unvalidated extrapolation",
            ),
        ],
        4,
    )

    finish(fig, output, FIGURES[1], bottom=0.15)


def coverage_matrix(study):

    jobs = study["compiler_status"].values()

    return [
        [
            next(
                row["status"]
                for row in jobs
                if row["architecture"] == arch
                and row["optimization_level"] == level
                and row["k_bits"] == row["ell_bits"] == width
            )
            for width in WIDTHS
        ]
        for level in LEVELS
        for arch in ARCHITECTURES
    ]


def coverage_figure(study, output):

    statuses = coverage_matrix(study)

    codes = {
        status: i
        for i, status in enumerate(STATUS_COLORS)
    }

    matrix = [
        [codes[status] for status in row]
        for row in statuses
    ]

    fig, ax = plt.subplots(figsize=(9, 4))

    fig.suptitle("Compiler coverage — unique configurations")

    ax.grid(False)

    ax.imshow(
        matrix,
        cmap=ListedColormap(list(STATUS_COLORS.values())),
        norm=BoundaryNorm(
            np.arange(-0.5, len(codes) + 0.5),
            len(codes),
        ),
        aspect="auto",
    )

    ax.set_xticks(range(len(WIDTHS)), labels=WIDTHS)

    ax.set_yticks(
        range(4),
        labels=[
            f"{ARCH_LABELS[arch]} / L{level}"
            for level in LEVELS
            for arch in ARCHITECTURES
        ],
    )

    ax.set_xlabel("Bits per scalar")

    labels = {
        "measured": "Measured",
        "aborted_memory_guard": "Memory\nabort",
        "aborted_timeout": "Timeout",
        "not_attempted_policy": "Deferred",
    }

    for i, row in enumerate(statuses):

        for j, status in enumerate(row):

            ax.text(
                j, i, labels[status],
                color="white",
                ha="center",
                va="center",
            )

    legend_bottom(
        fig,
        [
            Patch(color=color, label=labels[status].replace("\n", " "))
            for status, color in STATUS_COLORS.items()
        ],
        4,
    )

    finish(fig, output, FIGURES[2], bottom=0.17)


def matched_figure(study, output):

    rows = matched_compiler(study)

    fig, axes = plt.subplots(1, 3, figsize=(12, 4.5))

    fig.suptitle("Matched compiler comparisons — optimized versus baseline")

    for ax, metric in zip(
        axes,
        (
            "compiled_operations",
            "compiled_depth",
            "cx_count",
        ),
    ):

        for level, color, marker in (
            (0, "#2468a2", "o"),
            (2, "#c05227", "s"),
        ):

            ax.plot(
                WIDTHS,
                values_for(
                    rows,
                    metric,
                    optimization_level=level,
                ),
                color=color,
                marker=marker,
                label=f"L{level}",
            )

        ax.axhline(0, color="#555", linewidth=0.8)

        ax.set_title(metric.replace("_", " "))

        format_axis(ax, "Optimized minus baseline (%)")

        ax.legend()

    finish(fig, output, FIGURES[3], bottom=0.04)


def logical_figure(study, output):

    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5))

    fig.suptitle("Double-scalar logical Clifford+T resource scaling")

    for ax, metric, label in zip(
        axes.flat,
        ("logical_qubits", "t_count", "t_depth", "clifford_count"),
        ("Logical qubits", "T-count", "Dependency-aware T-depth", "Clifford count"),
    ):

        for arch in ARCHITECTURES:

            for policy in POLICIES:

                line, marker = STYLE[policy]

                ax.plot(
                    WIDTHS,
                    values_for(
                        study["logical"].values(),
                        metric,
                        architecture=arch,
                        mcx_policy=policy,
                    ),
                    color=COLORS[arch],
                    linestyle=line,
                    marker=marker,
                    markerfacecolor="none",
                    markersize=7 if arch == "baseline" else 4,
                )

        format_axis(
            ax,
            label,
            compact=metric != "logical_qubits",
        )

    legend_bottom(fig, logical_handles(), 2)

    finish(fig, output, FIGURES[4], bottom=0.15)


def logical_tradeoff_figure(study, output):

    rows = [
        row for row in study["logical"].values()
        if row["k_bits"] == row["ell_bits"] == 5
    ]

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8))

    fig.suptitle("Full-width logical resource trade-offs — 5 + 5 bits")

    labels = [
        f"{ARCH_LABELS[row['architecture']]}\n"
        f"{POLICY_LABELS[row['mcx_policy']]}"
        for row in rows
    ]

    for ax, metric, label in zip(
        axes,
        ("t_count", "t_depth"),
        ("T-count", "Dependency-aware T-depth"),
    ):

        bars = ax.bar(
            range(len(rows)),
            [row[metric] for row in rows],
            color=[
                COLORS[row["architecture"]]
                for row in rows
            ],
            hatch=[
                "" if row["mcx_policy"] == "ccx_chain" else "//"
                for row in rows
            ],
        )

        ax.set_xticks(
            range(len(rows)),
            labels=labels,
            fontsize=8,
        )

        ax.set_ylabel(label)

        ax.yaxis.set_major_formatter(EngFormatter(sep=""))

        ax.margins(y=0.22)

        ax.bar_label(
            bars,
            labels=[
                f"{row['logical_qubits']} Q"
                for row in rows
            ],
            padding=4,
        )

    finish(fig, output, FIGURES[5], bottom=0.04)


def guard_figure(study, output):

    fig, axes = plt.subplots(3, 2, figsize=(11, 10))

    fig.suptitle("Classical benchmark costs — every recorded attempt")

    for i, family in enumerate(
        ("construction", "compiler", "logical")
    ):

        rows = study["attempts"][family]

        for j, metric, label in (
            (0, "peak_rss_bytes", "Sampled peak RSS (GiB)"),
            (1, "elapsed_seconds", "Worker elapsed time (s)"),
        ):

            ax = axes[i, j]

            for width in WIDTHS:

                selected = [
                    row for row in rows
                    if row["k_bits"] == width
                ]

                offsets = np.linspace(
                    -0.22,
                    0.22,
                    len(selected),
                ) if len(selected) > 1 else [0]

                for offset, row in zip(offsets, selected):

                    x = width + offset

                    measured = row["status"] == "measured"

                    color = COLORS[row["architecture"]]

                    value = row[metric]

                    if j == 0:

                        value /= GIB

                        ax.scatter(
                            x,
                            row["memory_limit_bytes"] / GIB,
                            marker="_",
                            color="#555",
                            s=65,
                        )

                    ax.scatter(
                        x,
                        value,
                        marker="o" if measured else "x",
                        color=color,
                        s=40 if measured else 75,
                    )

            ax.set_title(family.capitalize())

            format_axis(ax, label)

    legend_bottom(
        fig,
        arch_handles() + [
            Line2D([], [], color="#444", marker="o",
                   linestyle="none", label="Measured attempt"),
            Line2D([], [], color="#444", marker="x",
                   linestyle="none", label="Aborted attempt"),
            Line2D([], [], color="#555", marker="_",
                   linestyle="none", label="Attempt-specific RSS limit"),
        ],
        3,
    )

    finish(fig, output, FIGURES[6], bottom=0.12)


def prediction_figure(study, output):

    ordered = [
        job["job_id"]
        for job in logical_plan("scaling")
    ]

    matrix = [
        [
            int(
                study["composition"][job_id][f"error_{metric}"] == 0
                if metric in COUNT_METRICS
                else study["composition"][job_id][f"match_{metric}"]
            )
            for metric in METRICS
        ]
        for job_id in ordered
    ]

    fig, axes = plt.subplots(
        2, 1,
        figsize=(13, 10),
        gridspec_kw={"height_ratios": [5, 1.5]},
    )

    fig.suptitle("Independent composition and compiler prediction validation")

    ax = axes[0]

    ax.grid(False)

    ax.imshow(
        matrix,
        cmap=ListedColormap(["#c85252", "#277c66"]),
        vmin=0,
        vmax=1,
        aspect="auto",
    )

    ax.set_xticks(
        range(len(METRICS)),
        labels=[
            metric.replace("_", " ")
            for metric in METRICS
        ],
        rotation=40,
        ha="right",
    )

    ax.set_yticks(
        range(len(ordered)),
        labels=[
            job_id.replace("optimized_rccx", "O")
            .replace("baseline", "B")
            .replace("_chain", "")
            for job_id in ordered
        ],
        fontsize=8,
    )

    ax.set_title(
        f"Independent composition: {sum(map(sum, matrix))}/"
        f"{len(matrix) * len(METRICS)} exact matches"
    )

    for i, row in enumerate(matrix):

        for j, value in enumerate(row):

            ax.text(
                j, i, "=" if value else "!",
                color="white",
                ha="center",
                va="center",
            )

    held_out = [
        row for row in study["compiler_predictions"]
        if row["prediction_kind"] == "held_out_validation"
    ]

    errors = [
        [
            next(
                row["relative_error_percent"]
                for row in held_out
                if row["architecture"] == arch
                and row["metric"] == metric
            )
            for metric in PREDICTION_METRICS
        ]
        for arch in ARCHITECTURES
    ]

    ax = axes[1]

    ax.grid(False)

    ax.imshow(
        errors,
        cmap="Blues",
        aspect="auto",
    )

    ax.set_xticks(
        range(len(PREDICTION_METRICS)),
        labels=[
            metric.replace("_", " ")
            for metric in PREDICTION_METRICS
        ],
        rotation=15,
    )

    ax.set_yticks(
        range(len(ARCHITECTURES)),
        labels=[
            ARCH_LABELS[arch]
            for arch in ARCHITECTURES
        ],
    )

    ax.set_title("Compiler L0 held-out width 2 — observed relative error (%)")

    maximum = max(map(max, errors))

    for i, row in enumerate(errors):

        for j, value in enumerate(row):

            ax.text(
                j, i, f"{value:.6f}%",
                ha="center",
                va="center",
                color=(
                    "white"
                    if maximum and value > maximum * 0.55
                    else "#222"
                ),
            )

    finish(fig, output, FIGURES[7], bottom=0.04)


PLOTTERS = (
    construction_figure,
    compiler_figure,
    coverage_figure,
    matched_figure,
    logical_figure,
    logical_tradeoff_figure,
    guard_figure,
    prediction_figure,
)


def generate(root, output):

    root = Path(root)
    output = Path(output)

    if output.exists():

        raise FileExistsError(
            f"Output directory already exists: {output}"
        )

    study = load_study(root)

    summary = summarize(study)

    output.mkdir(parents=True, exist_ok=False)

    setup_style()

    for plotter in PLOTTERS:

        plotter(study, output)

    write_json(
        output / "summary_metrics.json",
        summary,
    )

    manifest = {
        "schema_version": 1,
        "stage": "double_scalar_comparison_report",
        "operation": OPERATION,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_root": str(root),
        "input_sha256": study["input_hashes"],
        "matplotlib_version": matplotlib.__version__,
        "figure_count": len(FIGURES),
        "status": "complete",
        "output_sha256": {
            filename: sha256(output / filename)
            for filename in (
                *FIGURES,
                "summary_metrics.json",
            )
        },
    }

    write_json(
        output / "report_manifest.json",
        manifest,
    )

    return summary, manifest


def main():

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--input-root",
        type=Path,
        default=OUTPUT_ROOT,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
    )

    args = parser.parse_args()

    output = (
        args.output_dir
        or args.input_root / "comparison_reports"
    )

    try:

        summary, manifest = generate(
            args.input_root,
            output,
        )

    except (OSError, ValueError, KeyError, TypeError) as exc:

        parser.error(str(exc))

    print(f"Figures generated: {manifest['figure_count']}")

    for name, row in summary["coverage"].items():

        print(
            f"{name}: {row['measured']}/{row['planned']} measured; "
            f"{row['attempts']} attempts"
        )

    composition = summary["composition"]

    print(
        f"Composition exact metrics: "
        f"{composition['exact_metrics']}/"
        f"{composition['metrics']}"
    )

    print(f"Output directory: {output}")


if __name__ == "__main__":

    main()
