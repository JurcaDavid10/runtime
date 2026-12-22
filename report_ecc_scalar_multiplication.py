"""Generate reproducible comparative ECC scalar resource figures from saved results.

No circuits are built or compiled. Missing compiler measurements are left as
gaps, and guard-aborted attempts appear only in status and guard-cost figures.
"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import EngFormatter, MaxNLocator, ScalarFormatter
import numpy as np

from benchmark_ecc_scalar_multiplication import (
    ARCHITECTURES, OUTPUT_ROOT, make_plan as construction_plan, write_json,
)
from benchmark_ecc_scalar_compiler import (
    EXPECTED_BASIS, OPERATION, make_plan as compiler_plan,
    load_construction_reference, validate_compiler_result,
)
from benchmark_ecc_scalar_logical import (
    POLICIES, DECOMPOSITION_METHOD, make_plan as logical_plan,
    validate_logical_result,
)
from consolidate_ecc_scalar_compiler import make_comparisons as compiler_comparisons
from consolidate_ecc_scalar_logical import (
    make_comparisons as logical_comparisons, validate_predictions,
    PREDICTION_METRICS,
)
from validate_ecc_scalar_composition import (
    METHOD, METRICS as COMPOSITION_METRICS, COUNT_METRICS,
    compare_prediction, make_plan as component_plan,
)


WIDTHS = (1, 2, 3, 4, 5)
LEVELS = (0, 2)
GIB = 1024**3
TERMINAL = {"measured", "aborted_memory_guard", "aborted_timeout"}
ARCH_LABELS = {"baseline": "Baseline", "optimized_rccx": "Optimized RCCX"}
COLORS = {"baseline": "#2468a2", "optimized_rccx": "#c05227"}
POLICY_LABELS = {"ccx_chain": "CCX chain", "rccx_chain": "RCCX chain"}
STYLE = {"ccx_chain": ("-", "o"), "rccx_chain": ("--", "s")}
STATUS_COLORS = {"measured": "#277c66", "aborted_memory_guard": "#d57b2e",
                 "aborted_timeout": "#7955a2"}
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


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_input(root, relative, hashes):
    raw = (root / relative).read_bytes()
    hashes[str(relative)] = hashlib.sha256(raw).hexdigest()
    return json.loads(raw)


def index_rows(rows, label):
    require(isinstance(rows, list), f"{label}: expected a row list")
    result = {}
    for row in rows:
        key = row["job_id"]
        require(key not in result, f"{label}: duplicate configuration {key}")
        result[key] = row
    return result


def numeric(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def validate_ledger(manifest, plan, resources, label, full=False):
    """Use manifest jobs as the status ledger; no synthetic measurements."""
    jobs = index_rows(manifest["jobs"], label)
    expected = {job["job_id"]: job for job in plan}
    require(set(jobs) == set(expected), f"{label}: incomplete or unexpected job matrix")
    measured_ids = {key for key, job in jobs.items() if job["status"] == "measured"}
    require(measured_ids == set(resources), f"{label}: job status and resource rows disagree")
    require(not full or len(measured_ids) == len(expected), f"{label}: measurements incomplete")
    for key, job in jobs.items():
        require(all(job[field] == value for field, value in expected[key].items()),
                f"{label}: configuration metadata mismatch: {key}")
        status = job["status"]
        require(status in TERMINAL, f"{label}: unsupported terminal status {status}")
        require(numeric(job["peak_rss_bytes"]) and numeric(job["elapsed_seconds"]),
                f"{label}: invalid observed guard costs")
        if status == "measured":
            require(job["guard_status"] == "completed" and job["return_code"] == 0,
                    f"{label}: invalid successful job")
        else:
            require(job["guard_status"] == status and bool(job.get("reason")),
                    f"{label}: invalid abort record")
    return jobs


def require_reference(manifest, construction_hash, stage):
    require(manifest.get("stage") == stage and manifest.get("operation") == OPERATION,
            f"{stage}: incompatible manifest")
    require(manifest.get("construction_reference_sha256") == construction_hash,
            f"{stage}: construction reference hash mismatch")


def load_study(root):
    root = Path(root)
    hashes = {}
    construction_relative = Path("construction_first/construction_resources.json")
    construction = index_rows(read_input(root, construction_relative, hashes), "construction")
    construction_by_key, construction_hash = load_construction_reference(root / construction_relative)
    require(hashes[str(construction_relative)] == construction_hash,
            "Construction input changed during reading")
    c_manifest = read_input(root, "construction_first/experiment_manifest.json", hashes)
    require(c_manifest.get("operation") == OPERATION
            and c_manifest.get("status") == "measurements_complete",
            "Construction study not complete")
    c_jobs = validate_ledger(c_manifest, construction_plan("construction"),
                             construction, "construction", full=True)

    compiler = index_rows(read_input(root, "compiler_consolidated/compiler_resources.json", hashes),
                          "compiler")
    p_manifest = read_input(root, "compiler_consolidated/experiment_manifest.json", hashes)
    require_reference(p_manifest, construction_hash, "compiler_consolidation")
    require(p_manifest["basis_gates"] == list(EXPECTED_BASIS), "Unexpected compiler basis")
    require(p_manifest["status"] in {"measurements_complete", "complete_with_unmeasured_configurations"},
            "Compiler study not finalized")
    p_plan = compiler_plan("scaling")
    p_jobs = validate_ledger(p_manifest, p_plan, compiler, "compiler")
    require(p_manifest["measured_count"] == len(compiler)
            and p_manifest["expected_count"] == len(p_plan), "Compiler manifest counts disagree")
    for key, row in compiler.items():
        validate_compiler_result(row, p_jobs[key],
                                 construction_by_key[(row["architecture"], row["scalar_bits"])])
    p_pairs = compiler_comparisons(p_plan, p_jobs, compiler)
    require(p_pairs == read_input(root, "compiler_consolidated/architecture_comparison.json", hashes),
            "Compiler comparisons differ from their validated inputs")

    logical_relative = "logical_consolidated/logical_resources.json"
    logical = index_rows(read_input(root, logical_relative, hashes), "logical")
    l_manifest = read_input(root, "logical_consolidated/experiment_manifest.json", hashes)
    require_reference(l_manifest, construction_hash, "logical_consolidation")
    require(l_manifest["status"] == "measurements_complete"
            and l_manifest["decomposition_method"] == DECOMPOSITION_METHOD
            and l_manifest["source_is_untranspiled"] is True, "Logical study incompatible or incomplete")
    l_plan = logical_plan("scaling")
    l_jobs = validate_ledger(l_manifest, l_plan, logical, "logical", full=True)
    require(l_manifest["measured_count"] == len(logical)
            and l_manifest["expected_count"] == len(l_plan), "Logical manifest counts disagree")
    for key, row in logical.items():
        validate_logical_result(row, l_jobs[key],
                                construction_by_key[(row["architecture"], row["scalar_bits"])])
    l_arch = logical_comparisons(l_plan, l_jobs, logical, "architecture")
    l_policy = logical_comparisons(l_plan, l_jobs, logical, "mcx_policy")
    require(l_arch == read_input(root, "logical_consolidated/architecture_comparison.json", hashes),
            "Logical architecture comparisons disagree")
    require(l_policy == read_input(root, "logical_consolidated/policy_comparison.json", hashes),
            "Logical policy comparisons disagree")
    empirical = validate_predictions(l_plan, l_jobs, logical)
    require(empirical == read_input(root, "logical_consolidated/scaling_prediction_validation.json", hashes),
            "Empirical predictions disagree")

    components = index_rows(
        read_input(root, "composition_validated/component_profiles.json", hashes), "components")
    m_manifest = read_input(root, "composition_validated/experiment_manifest.json", hashes)
    require_reference(m_manifest, construction_hash, "composition")
    require(m_manifest["method"] == METHOD
            and m_manifest["decomposition_method"] == DECOMPOSITION_METHOD
            and m_manifest["source_is_untranspiled"] is True
            and m_manifest["full_scalar_circuit_constructed"] is False
            and m_manifest["status"] == "predictions_validated"
            and m_manifest["logical_reference_sha256"] == hashes[logical_relative]
            and m_manifest["logical_manifest_sha256"] == hashes["logical_consolidated/experiment_manifest.json"],
            "Composition metadata or logical reference mismatch")
    m_jobs = validate_ledger(m_manifest, component_plan(), components, "components", full=True)
    for key, profile in components.items():
        require(all(profile[field] == m_jobs[key][field]
                    for field in ("job_id", "architecture", "mcx_policy")),
                f"Component metadata mismatch: {key}")
    predictions = index_rows(
        read_input(root, "composition_validated/composition_predictions.json", hashes), "composition")
    require(set(predictions) == set(logical), "Composition prediction matrix is incomplete")
    for key, row in predictions.items():
        component_id = f"{row['architecture']}_{row['mcx_policy']}"
        require(row["component_job_id"] == component_id and component_id in components,
                "Composition component identity mismatch")
        require(row["component_applications"] == row["scalar_bits"], "Invalid component application count")
        predicted = {field: row[field] for field in (
            "job_id", "architecture", "scalar_bits", "mcx_policy", "component_job_id",
            "component_applications", "constant_x_operations",
        )}
        predicted.update({metric: row[f"predicted_{metric}"] for metric in COMPOSITION_METRICS})
        require(compare_prediction(predicted, logical[key]) == row, "Composition comparison mismatch")
    matches = sum(row["prediction_status"] == "exact_match" for row in predictions.values())
    metric_matches = sum(row["matched_metric_count"] for row in predictions.values())
    require(matches == len(logical) == m_manifest["exact_prediction_count"]
            and metric_matches == len(logical)*len(COMPOSITION_METRICS)
            == m_manifest["exact_metric_count"] == m_manifest["expected_metric_count"]
            and m_manifest["predictions_compared"] == m_manifest["expected_prediction_count"] == len(logical),
            "Composition manifest counts disagree")

    return {
        "construction": construction, "compiler": compiler, "logical": logical,
        "components": components, "composition": predictions, "empirical": empirical,
        "compiler_pairs": p_pairs, "logical_architecture_pairs": l_arch,
        "logical_policy_pairs": l_policy, "input_hashes": hashes,
        "jobs": {"construction": c_jobs, "compiler": p_jobs, "logical": l_jobs,
                 "components": m_jobs},
        "manifests": {"construction": c_manifest, "compiler": p_manifest,
                      "logical": l_manifest, "components": m_manifest},
    }


def values_for(rows, metric, **filters):
    """Return one value per planned width; absent rows produce NaN gaps."""
    by_width = {}
    for row in rows:
        if all(row.get(field) == value for field, value in filters.items()):
            bits = row["scalar_bits"]
            require(bits not in by_width, f"Duplicate series width: {bits}, {filters}")
            value = row.get(metric)
            by_width[bits] = float("nan") if value is None else value
    return [by_width.get(bits, float("nan")) for bits in WIDTHS]


def summarize(study):
    coverage = {}
    for family, jobs in study["jobs"].items():
        measured = [job for job in jobs.values() if job["status"] == "measured"]
        coverage[family] = {
            "planned": len(jobs), "measured": len(measured),
            "status_counts": dict(Counter(job["status"] for job in jobs.values())),
            "peak_rss_gib_measured": max((job["peak_rss_bytes"] / GIB for job in measured), default=None),
            "peak_rss_gib_all_attempts": max((job["peak_rss_bytes"] / GIB for job in jobs.values()), default=None),
            "worker_elapsed_seconds_all_attempts": sum(job["elapsed_seconds"] for job in jobs.values()),
        }
    compiler_levels = []
    for level in LEVELS:
        matched = [row for row in study["compiler_pairs"]
                   if row["optimization_level"] == level and row["comparison_status"] == "matched"]
        compiler_levels.append({
            "optimization_level": level,
            "matched_widths": [row["scalar_bits"] for row in matched],
            "matched_pairs": len(matched),
            **{
                f"mean_rccx_change_pct_{metric}": (
                    mean(row[f"rccx_change_pct_{metric}"] for row in matched) if matched else None
                )
                for metric in ("compiled_operations", "compiled_depth", "cx_count")
            },
        })
    empirical = study["empirical"]
    holdout = [row for row in empirical if row["model_subset"] == "holdout"]
    return {
        "scope": {"field_modulus": 17, "curve_order": 19, "base_point": [5, 1],
                  "scalar_widths": list(WIDTHS), "compiler_basis": list(EXPECTED_BASIS),
                  "compiler_seed": 42, "compiler_optimization_levels": list(LEVELS)},
        "coverage": coverage,
        "compiler_matched_changes": compiler_levels,
        "logical_five_bit": [
            {key: row[key] for key in ("architecture", "mcx_policy", "logical_qubits",
                                       "t_count", "t_depth", "clifford_count")}
            for row in study["logical"].values() if row["scalar_bits"] == 5
        ],
        "logical_architecture_comparisons": study["logical_architecture_pairs"],
        "logical_policy_comparisons": study["logical_policy_pairs"],
        "empirical": {
            "configurations": len(empirical),
            "exact_metrics": sum(row[f"error_{metric}"] == 0 for row in empirical for metric in PREDICTION_METRICS),
            "metrics": len(empirical)*len(PREDICTION_METRICS),
            "holdout_configurations": len(holdout),
            "holdout_exact_metrics": sum(row[f"error_{metric}"] == 0 for row in holdout for metric in PREDICTION_METRICS),
            "holdout_metrics": len(holdout)*len(PREDICTION_METRICS),
        },
        "composition": {
            "components": len(study["components"]),
            "configurations": len(study["composition"]),
            "exact_configurations": sum(r["prediction_status"] == "exact_match" for r in study["composition"].values()),
            "exact_metrics": sum(r["matched_metric_count"] for r in study["composition"].values()),
            "metrics": len(study["composition"])*len(COMPOSITION_METRICS),
        },
        "limitations": [
            "Fixed toy elliptic curve, scalar widths one to five; not a field-size scaling study.",
            "Compiler comparisons use measured matched pairs, never zeros for aborts.",
            "Compiler results use u/CX basis with no hardware routing target.",
            "Logical T-depth follows the dependency scheduler, not global T-depth optimization.",
            "Logical resources are not surface-code physical resource estimates.",
            "Elapsed times and sampled peak RSS describe the local benchmark environment.",
        ],
    }


def setup_style():
    plt.rcParams.update({
        "font.size": 10, "axes.titlesize": 11, "axes.labelsize": 10,
        "figure.titlesize": 15, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.alpha": 0.22, "figure.facecolor": "white",
        "savefig.facecolor": "white", "legend.frameon": False,
    })


def axis_format(ax, label, *, compact=True):
    ax.set_xlabel("Scalar register width (bits)")
    ax.set_xticks(WIDTHS)
    ax.set_ylabel(label)
    ax.set_xlim(0.7, 5.3)
    if compact:
        ax.yaxis.set_major_formatter(EngFormatter(sep=""))
    else:
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))


def legend_bottom(fig, handles, columns):
    fig.legend(handles=handles, loc="lower center", ncol=columns,
               bbox_to_anchor=(0.5, 0.008), fontsize=9)


def finish(fig, output, filename, bottom=0.11):
    fig.tight_layout(rect=(0, bottom, 1, 0.94))
    fig.savefig(output / filename, dpi=170, bbox_inches="tight")
    plt.close(fig)


def arch_handles():
    return [Line2D([], [], color=COLORS[arch], marker="o", label=ARCH_LABELS[arch])
            for arch in ARCHITECTURES]


def logical_handles():
    return [
        Line2D([], [], color=COLORS[arch], linestyle=STYLE[policy][0],
               marker=STYLE[policy][1], markerfacecolor="none", label=f"{ARCH_LABELS[arch]} / {POLICY_LABELS[policy]}")
        for arch in ARCHITECTURES for policy in POLICIES
    ]


def plot_arch(ax, rows, metric, **filters):
    for arch in ARCHITECTURES:
        ax.plot(WIDTHS, values_for(rows, metric, architecture=arch, **filters),
                color=COLORS[arch], marker="o", linewidth=1.8)


def plot_logical(ax, rows, metric):
    for arch in ARCHITECTURES:
        for policy in POLICIES:
            line, marker = STYLE[policy]
            ax.plot(WIDTHS, values_for(rows, metric, architecture=arch, mcx_policy=policy),
                    color=COLORS[arch], linestyle=line, marker=marker,
                    markerfacecolor="none", linewidth=1.8,
                    markersize=7 if arch == "baseline" else 4)


def construction_figure(study, output):
    fig, axes = plt.subplots(2, 2, figsize=(10, 7))
    fig.suptitle("ECC scalar multiplication — source circuit scaling")
    metrics = [("source_qubits", "Source qubits"), ("source_operations", "Source operations"),
               ("source_depth", "Source depth"), ("construction_seconds", "Construction time (s)")]
    for ax, (metric, label) in zip(axes.flat, metrics):
        plot_arch(ax, study["construction"].values(), metric)
        axis_format(ax, label, compact=metric != "source_qubits")
        if metric == "construction_seconds":
            ax.yaxis.set_major_formatter(ScalarFormatter())
    legend_bottom(fig, arch_handles(), 2)
    finish(fig, output, FIGURES[0])


def compiler_figure(study, output):
    fig, axes = plt.subplots(2, 3, figsize=(13, 7))
    fig.suptitle("Compiler scaling — u/CX basis, seed 42 (gaps = unmeasured)")
    for r, level in enumerate(LEVELS):
        for ax, (metric, label) in zip(axes[r], (
            ("compiled_operations", "Compiled operations"), ("compiled_depth", "Compiled depth"),
            ("cx_count", "CX gates"),
        )):
            plot_arch(ax, study["compiler"].values(), metric, optimization_level=level)
            axis_format(ax, label)
            ax.set_title(f"Optimization level {level}")
    legend_bottom(fig, arch_handles(), 2)
    finish(fig, output, FIGURES[1])


def coverage_matrix(study):
    jobs = study["jobs"]["compiler"]
    return [[next(job["status"] for job in jobs.values()
                  if job["architecture"] == arch and job["optimization_level"] == level
                  and job["scalar_bits"] == bits)
             for bits in WIDTHS] for level in LEVELS for arch in ARCHITECTURES]


def coverage_figure(study, output):
    codes = {status: i for i, status in enumerate(STATUS_COLORS)}
    statuses = coverage_matrix(study)
    matrix = [[codes[status] for status in row] for row in statuses]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    fig.suptitle("Compiler benchmark completion — planned configurations")
    ax.grid(False)
    ax.imshow(matrix, cmap=ListedColormap(list(STATUS_COLORS.values())),
              norm=BoundaryNorm(np.arange(-0.5, len(codes)+0.5), len(codes)), aspect="auto")
    ax.set_xticks(range(len(WIDTHS)), labels=WIDTHS)
    ax.set_yticks(range(4), labels=[f"{ARCH_LABELS[arch]} / L{level}"
                                    for level in LEVELS for arch in ARCHITECTURES])
    ax.set_xlabel("Scalar register width (bits)")
    labels = {"measured": "Measured", "aborted_memory_guard": "Memory\nabort",
              "aborted_timeout": "Timeout"}
    for i, row in enumerate(statuses):
        for j, status in enumerate(row):
            ax.text(j, i, labels[status], ha="center", va="center", color="white", fontsize=9)
    legend_bottom(fig, [Patch(color=color, label=status.replace("_", " "))
                       for status, color in STATUS_COLORS.items()], 3)
    finish(fig, output, FIGURES[2], bottom=0.15)


def matched_figure(study, output):
    fig, axes = plt.subplots(1, 3, figsize=(12, 4))
    fig.suptitle("Matched compiler comparisons — optimized RCCX vs baseline")
    matches = [row for row in study["compiler_pairs"] if row["comparison_status"] == "matched"]
    for ax, (metric, label) in zip(axes, (("compiled_operations", "Compiled operations"),
                                         ("compiled_depth", "Compiled depth"), ("cx_count", "CX count"))):
        for level, color, marker in ((0, "#2468a2", "o"), (2, "#c05227", "s")):
            ax.plot(WIDTHS, values_for(matches, f"rccx_change_pct_{metric}", optimization_level=level),
                    color=color, marker=marker, label=f"L{level}")
        ax.axhline(0, color="#555555", linewidth=0.8)
        axis_format(ax, "Optimized − baseline (%)")
        ax.set_title(label)
    legend_bottom(fig, [Line2D([], [], color=c, marker=m, label=f"L{level}")
                       for level, c, m in ((0, "#2468a2", "o"), (2, "#c05227", "s"))], 2)
    finish(fig, output, FIGURES[3], bottom=0.16)


def logical_figure(study, output):
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5))
    fig.suptitle("Logical Clifford+T resource scaling")
    for ax, (metric, label) in zip(axes.flat, (
        ("logical_qubits", "Logical qubits"), ("t_count", "T / Tdg count"),
        ("t_depth", "Dependency-aware T-depth"), ("clifford_count", "Clifford count"),
    )):
        plot_logical(ax, study["logical"].values(), metric)
        axis_format(ax, label, compact=metric != "logical_qubits")
    legend_bottom(fig, logical_handles(), 2)
    finish(fig, output, FIGURES[4], bottom=0.14)


def logical_tradeoff_figure(study, output):
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.7))
    fig.suptitle("Logical architecture and lowering-policy trade-offs — five bits")
    rows = [row for row in study["logical"].values() if row["scalar_bits"] == 5]
    labels = [f"{ARCH_LABELS[row['architecture']]}\n{POLICY_LABELS[row['mcx_policy']]}"
              for row in rows]
    for ax, metric, label in ((axes[0], "t_count", "T / Tdg count"),
                              (axes[1], "t_depth", "Dependency-aware T-depth")):
        bars = ax.bar(range(len(rows)), [row[metric] for row in rows],
                      color=[COLORS[row["architecture"]] for row in rows],
                      hatch=["" if row["mcx_policy"] == "ccx_chain" else "//" for row in rows])
        ax.set_xticks(range(len(rows)), labels=labels, fontsize=8)
        ax.set_ylabel(label)
        ax.yaxis.set_major_formatter(EngFormatter(sep=""))
        ax.margins(y=0.22)
        ax.bar_label(bars, labels=[f"{row['logical_qubits']} Q" for row in rows], padding=3, fontsize=9)
    finish(fig, output, FIGURES[5], bottom=0.035)


def guard_figure(study, output):
    fig, axes = plt.subplots(3, 2, figsize=(11, 10))
    fig.suptitle("Classical worker costs — measured and aborted attempts")
    for row_idx, family in enumerate(("construction", "compiler", "logical")):
        jobs = list(study["jobs"][family].values())
        # Offsets make peer experiments visible; x-axis remains scalar width.
        configs = [(arch, suffix) for arch in ARCHITECTURES for suffix in
                   (LEVELS if family == "compiler" else POLICIES if family == "logical" else (None,))]
        for ax, metric, label in (
            (axes[row_idx, 0], "peak_rss_bytes", "Sampled peak RSS (GiB)"),
            (axes[row_idx, 1], "elapsed_seconds", "Worker elapsed time (s)"),
        ):
            for i, (arch, suffix) in enumerate(configs):
                subset = [job for job in jobs if job["architecture"] == arch
                          and (suffix is None or job.get("optimization_level") == suffix
                               or job.get("mcx_policy") == suffix)]
                offset = (i - (len(configs)-1)/2) * 0.09
                for status in TERMINAL:
                    selected = [job for job in subset if job["status"] == status]
                    ax.scatter([job["scalar_bits"]+offset for job in selected],
                               [job[metric]/GIB if metric == "peak_rss_bytes" else job[metric]
                                for job in selected], color=COLORS[arch],
                               marker=("s" if suffix in (2, "rccx_chain") else "o")
                               if status == "measured" else "x",
                               s=35 if status == "measured" else 65)
            if metric == "peak_rss_bytes":
                limit = study["manifests"][family]["guard_limits"]["memory_limit_bytes"]/GIB
                ax.axhline(limit, color="#555555", linestyle=":", linewidth=1)
            ax.set_title(family.capitalize())
            axis_format(ax, label)
            ax.yaxis.set_major_formatter(ScalarFormatter())
    handles = arch_handles() + [Line2D([], [], color="#444", marker="o", linestyle="none", label="Measured L0 / CCX"),
                               Line2D([], [], color="#444", marker="s", linestyle="none", label="Measured L2 / RCCX"),
                               Line2D([], [], color="#444", marker="x", linestyle="none", label="Aborted attempt"),
                               Line2D([], [], color="#555", linestyle=":", label="RSS guard limit")]
    legend_bottom(fig, handles, 3)
    finish(fig, output, FIGURES[6], bottom=0.11)


def prediction_figure(study, output):
    ordered = [job["job_id"] for job in logical_plan("scaling")]
    empirical = index_rows(study["empirical"], "empirical")
    composition = study["composition"]
    empirical_matrix = [[int(empirical[key][f"error_{m}"] == 0) for m in PREDICTION_METRICS]
                        for key in ordered]
    composition_matrix = [
        [int(composition[key][f"error_{m}"] == 0 if m in COUNT_METRICS
             else composition[key][f"match_{m}"]) for m in COMPOSITION_METRICS]
        for key in ordered
    ]
    labels = [f"{'B' if study['logical'][key]['architecture']=='baseline' else 'O'} · "
              f"{study['logical'][key]['scalar_bits']}b · "
              f"{'CCX' if study['logical'][key]['mcx_policy']=='ccx_chain' else 'RCCX'}"
              for key in ordered]
    names = {
        "source_qubits": "Source Q", "source_depth": "Source depth",
        "source_operations": "Source ops", "lowered_qubits": "Lowered Q",
        "lowered_depth": "Lowered depth", "lowered_operations": "Lowered ops",
        "added_clean_ancillas": "Scratch Q", "logical_qubits": "Logical Q",
        "t_count": "T-count", "t_depth": "T-depth", "clifford_count": "Clifford",
        "magic_states": "Magic states", "source_gate_counts": "Source gate mix",
        "gate_counts": "Logical gate mix",
    }
    fig, axes = plt.subplots(1, 2, figsize=(13, 8), gridspec_kw={"width_ratios": [3, 9]})
    fig.suptitle("Empirical and independent compositional prediction validation")
    for ax, matrix, metrics, name in (
        (axes[0], empirical_matrix, PREDICTION_METRICS, "Empirical"),
        (axes[1], composition_matrix, COMPOSITION_METRICS, "Compositional"),
    ):
        ax.grid(False)
        ax.imshow(matrix, cmap=ListedColormap(["#c85252", "#277c66"]), vmin=0, vmax=1, aspect="auto")
        ax.set_xticks(range(len(metrics)), labels=[names[m] for m in metrics], rotation=50, ha="right")
        ax.set_yticks(range(len(ordered)), labels=labels if ax is axes[0] else [""] * len(ordered))
        ax.set_title(f"{name}: {sum(map(sum, matrix))}/{len(matrix)*len(metrics)} exact")
        for r in (3.5, 7.5, 11.5, 15.5):
            ax.axhline(r, color="white", linewidth=1.2)
        for i, row in enumerate(matrix):
            for j, value in enumerate(row):
                ax.text(j, i, "=" if value else "!", color="white", fontsize=8,
                        ha="center", va="center")
    axes[0].axhline(11.5, color="#262626", linewidth=2)
    axes[0].set_ylabel("B = baseline, O = optimized; bottom 8 rows = empirical holdout")
    legend_bottom(fig, [Patch(color="#277c66", label="Exact match"),
                       Patch(color="#c85252", label="Mismatch")], 2)
    finish(fig, output, FIGURES[7], bottom=0.09)


PLOTTERS = (construction_figure, compiler_figure, coverage_figure, matched_figure,
            logical_figure, logical_tradeoff_figure, guard_figure, prediction_figure)


def generate(root, output):
    root, output = Path(root), Path(output)
    if output.exists():
        raise FileExistsError(f"Output directory already exists: {output}")
    study = load_study(root)
    summary = summarize(study)
    output.mkdir(parents=True, exist_ok=False)
    setup_style()
    for plotter in PLOTTERS:
        plotter(study, output)
    write_json(output / "summary_metrics.json", summary)
    manifest = {
        "schema_version": 1, "stage": "scalar_comparison_report",
        "operation": OPERATION, "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_root": str(root), "input_sha256": study["input_hashes"],
        "matplotlib_version": matplotlib.__version__, "figure_count": len(FIGURES),
        "status": "complete",
        "output_sha256": {name: sha256(output / name) for name in (*FIGURES, "summary_metrics.json")},
    }
    write_json(output / "report_manifest.json", manifest)
    return summary, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=OUTPUT_ROOT)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    output = args.output_dir or args.input_root / "comparison_reports"
    try:
        summary, manifest = generate(args.input_root, output)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    print(f"Figures generated: {manifest['figure_count']}")
    for name, info in summary["coverage"].items():
        print(f"{name}: {info['measured']}/{info['planned']} measured")
    print(f"Empirical exact metrics: {summary['empirical']['exact_metrics']}/{summary['empirical']['metrics']}")
    print(f"Composition exact metrics: {summary['composition']['exact_metrics']}/{summary['composition']['metrics']}")
    print(f"Output: {output}")


if __name__ == "__main__":
    main()
