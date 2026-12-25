"""Integrity-checked reports for conditional ECDLP physical resource scenarios."""

from __future__ import annotations

import argparse
import json
import math

from collections import Counter
from dataclasses import asdict
from pathlib import Path

import benchmark_ecc_ecdlp_physical_resources as inputs
import benchmark_ecc_ecdlp_surface_code as surface
import benchmark_ecc_ecdlp_factory_tradeoffs as factory
import benchmark_ecc_ecdlp_hardware_sensitivity as sensitivity


ROOT = Path(
    "benchmark_outputs/ecc_ecdlp/physical_resources"
)

DEFAULT_OUTPUT = ROOT / "comparison_reports"

ARCHITECTURES = ("baseline", "optimized_rccx")
POLICIES = ("ccx_chain", "rccx_chain")

COLORS = ("#64748b", "#2563eb")

STATUSES = ("OK", "INFEASIBLE", "NOT_EVALUATED")

STATUS_COLORS = ("#15803d", "#dc2626", "#d97706")

STATUS_LABELS = (
    "Feasible in model",
    "Infeasible",
    "Not evaluated",
)

PLOTS = (
    "scenario_coverage.png",
    "architecture_tradeoffs.png",
    "factory_scaling.png",
    "factory_pareto_space_time.png",
    "physical_error_sensitivity.png",
    "magic_error_feasibility.png",
    "cycle_time_scaling.png",
)


def read_dataset(
    directory, stage, scenarios, logical, source_hashes
):
    directory = Path(directory)

    mb = (
        directory / "experiment_manifest.json"
    ).read_bytes()

    manifest = json.loads(mb)

    if (
        manifest.get("schema_version") != 1
        or manifest.get("stage") != stage
        or manifest.get("model") != surface.MODEL
        or manifest.get("source_sha256") != source_hashes
        or manifest.get("scenario_assumptions") != {
            name: asdict(a)
            for name, a in scenarios.items()
        }
    ):
        raise ValueError(
            f"{directory.name}: manifest or provenance mismatch"
        )

    digests = {
        "experiment_manifest.json": inputs.sha256(mb)
    }

    records = None

    for name in (
        "physical_resources.json",
        "physical_resources.csv",
    ):
        content = (directory / name).read_bytes()
        digest = inputs.sha256(content)

        if digest != manifest.get(
            "output_sha256", {}
        ).get(name):
            raise ValueError(
                f"{directory.name}: SHA-256 mismatch: {name}"
            )

        digests[name] = digest

        if name.endswith(".json"):
            records = json.loads(content)

    jobs = {
        row["job_id"]: row for row in logical
    }

    expected = {
        (name, job)
        for name in scenarios
        for job in jobs
    }

    seen = set()

    for row in records:

        name = row["scenario_id"]
        job = row["job_id"]

        key = (name, job)

        if key not in expected or key in seen:
            raise ValueError(
                f"{directory.name}: invalid scenario coverage"
            )

        seen.add(key)

        if row["scenario_job_id"] != f"{job}__{name}":
            raise ValueError(
                f"{job}: scenario identity mismatch"
            )

        if any(
            row.get(k) != v
            for k, v in jobs[job].items()
        ):
            raise ValueError(
                f"{job}: logical provenance mismatch"
            )

        if any(
            row.get(k) != v
            for k, v in asdict(scenarios[name]).items()
        ):
            raise ValueError(
                f"{job}: hardware assumption mismatch"
            )

        status = row["physical_status"]

        unavailable = (
            jobs[job]["physical_input_status"]
            == "UNAVAILABLE"
        )

        if (
            status not in STATUSES
            or (status == "NOT_EVALUATED") != unavailable
        ):
            raise ValueError(
                f"{job}: invalid physical status"
            )

        if status == "OK":

            if not (
                row["code_distance"] >= 3
                and row["code_distance"] % 2 == 1
                and row["total_physical_qubits"] > 0
                and math.isfinite(row["serial_runtime_s"])
                and row["serial_runtime_s"] >= 0
                and 0 <= row["modeled_failure_union_bound"]
                <= row["failure_budget"]
            ):
                raise ValueError(
                    f"{job}: inconsistent feasible resources"
                )

        elif any(
            k in row
            for k in (
                "code_distance",
                "total_physical_qubits",
                "serial_runtime_s",
            )
        ):
            raise ValueError(
                f"{job}: non-feasible row contains physical estimates"
            )

    if (
        seen != expected
        or len(records) != manifest.get("configurations")
    ):
        raise ValueError(
            f"{directory.name}: configuration count mismatch"
        )

    if dict(
        Counter(r["physical_status"] for r in records)
    ) != manifest.get("status_counts"):
        raise ValueError(
            f"{directory.name}: status counts mismatch"
        )

    return records, digests


def load_datasets(root, logical_source_dir):
    root = Path(root)

    logical, provenance = surface.load_physical_inputs(
        root / "logical_inputs",
        logical_source_dir,
    )

    specs = {
        "reference_scenarios": (
            surface.STAGE,
            surface.DEFAULT_SCENARIOS,
        ),

        "factory_tradeoffs": (
            factory.STAGE,
            factory.make_scenarios(),
        ),

        "hardware_sensitivity": (
            sensitivity.STAGE,
            sensitivity.make_scenarios(),
        ),
    }

    datasets, hashes = {}, {}

    for name, (stage, scenarios) in specs.items():

        upstream = dict(provenance)

        if name != "reference_scenarios":
            upstream["reference_scenarios"] = (
                hashes["reference_scenarios"]
            )

        datasets[name], hashes[name] = read_dataset(
            root / name,
            stage,
            scenarios,
            logical,
            upstream,
        )

    return datasets, {
        "logical_inputs": provenance,
        "physical_datasets": hashes,
    }


def select(rows, **filters):
    return [
        r for r in rows
        if all(
            r.get(k) == v
            for k, v in filters.items()
        )
    ]


def one(rows, **filters):
    group = select(rows, **filters)

    if len(group) != 1:
        raise ValueError(
            f"Expected one comparison configuration: {filters}"
        )

    return group[0]


def build_summary(datasets):
    ref = datasets["reference_scenarios"]
    fac = datasets["factory_tradeoffs"]
    sen = datasets["hardware_sensitivity"]

    common = {
        "k_bits": 5,
        "ell_bits": 5,
        "epsilon_per_rotation": 0.001,
        "physical_status": "OK",
    }

    def project(row, keys):
        return {
            key: row[key]
            for key in keys
        }

    core = (
        "architecture",
        "mcx_policy",
        "code_distance",
        "total_physical_qubits",
        "serial_runtime_s",
    )

    reference = []
    factories = []
    error_rates = []
    cycle_times = []

    for arch in ARCHITECTURES:

        for policy in POLICIES:
            reference.append(
                project(
                    one(
                        ref,
                        **common,
                        architecture=arch,
                        mcx_policy=policy,
                        scenario_id="low_magic_error",
                    ),
                    core,
                )
            )

        filters = {
            **common,
            "architecture": arch,
            "mcx_policy": "ccx_chain",
        }

        for n in factory.FACTORY_COUNTS:
            factories.append(
                project(
                    one(fac, **filters, factories=n),
                    (
                        *core,
                        "factories",
                        "pareto_efficient",
                        "modeled_physical_qubit_seconds",
                        "factory_fraction_of_serial_time",
                    ),
                )
            )

        for p in sensitivity.PHYSICAL_ERROR_RATES:
            error_rates.append(
                project(
                    one(
                        sen,
                        **filters,
                        physical_error_rate=p,
                        residual_magic_error=1e-10,
                        cycle_time_us=1.0,
                    ),
                    (*core, "physical_error_rate"),
                )
            )

        for cycle in sensitivity.CYCLE_TIMES_US:
            cycle_times.append(
                project(
                    one(
                        sen,
                        **filters,
                        physical_error_rate=1e-3,
                        residual_magic_error=1e-10,
                        cycle_time_us=cycle,
                    ),
                    (*core, "cycle_time_us"),
                )
            )

    magic = []

    for rate in sensitivity.MAGIC_ERROR_RATES:

        group = select(
            sen,
            physical_error_rate=1e-3,
            residual_magic_error=rate,
            cycle_time_us=1.0,
        )

        magic.append({
            "residual_magic_error": rate,

            "status_counts": dict(
                Counter(
                    r["physical_status"]
                    for r in group
                )
            ),
        })

    best = {
        arch: min(
            select(factories, architecture=arch),
            key=lambda r: r["modeled_physical_qubit_seconds"],
        )
        for arch in ARCHITECTURES
    }

    return {
        "scope": (
            "Conditional ECDLP surface-code scenarios "
            "on the toy curve over F_17"
        ),

        "total_scenario_records": sum(
            len(rows) for rows in datasets.values()
        ),

        "coverage": {
            name: dict(
                Counter(
                    r["physical_status"] for r in rows
                )
            )
            for name, rows in datasets.items()
        },

        "reference_comparison": reference,
        "factory_comparison": factories,
        "minimum_tested_space_time": best,
        "physical_error_comparison": error_rates,
        "magic_error_feasibility": magic,
        "cycle_time_comparison": cycle_times,

        "comparison_selection": {
            "k_bits": 5,
            "ell_bits": 5,
            "epsilon_per_rotation": 0.001,
            "factory_and_sensitivity_policy": "ccx_chain",
        },
    }


def plot_reports(summary, out):
    import matplotlib

    matplotlib.use("Agg")

    import matplotlib.pyplot as plt
    from matplotlib.ticker import ScalarFormatter

    plt.rcParams.update({
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titleweight": "bold",
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    })

    def save(fig, name, title):
        fig.suptitle(
            title, fontsize=14, fontweight="bold"
        )

        fig.text(
            0.5, 0.015,
            "Conditional surface-code model | toy ECDLP over F17 | not hardware predictions",
            ha="center",
            fontsize=8,
            color="#555555",
        )

        fig.tight_layout(
            rect=(0, 0.05, 1, 0.94)
        )

        fig.savefig(out / name, dpi=180)
        plt.close(fig)

    def style(ax, ylabel):
        ax.set_ylabel(ylabel)
        ax.grid(axis="y", alpha=0.2)
        ax.set_axisbelow(True)

    def stacked(ax, groups, labels, normalize=False):
        totals = [
            sum(g.values()) for g in groups
        ]
        bottom = [0] * len(groups)

        for status, color, label in zip(
            STATUSES, STATUS_COLORS, STATUS_LABELS
        ):
            values = [
                g.get(status, 0) for g in groups
            ]

            heights = [
                100 * v / total if normalize else v
                for v, total in zip(values, totals)
            ]

            bars = ax.bar(
                labels, heights,
                bottom=bottom,
                color=color,
                label=label,
            )

            for bar, value, height, base in zip(
                bars, values, heights, bottom
            ):
                if value:
                    ax.text(
                        bar.get_x() + bar.get_width()/2,
                        base + height/2,
                        str(value),
                        ha="center",
                        va="center",
                        color="white",
                        fontsize=9,
                        fontweight="bold",
                    )

            bottom = [
                a + b for a, b in zip(bottom, heights)
            ]

        style(
            ax,
            "Share of records (%)"
            if normalize else "Scenario records",
        )

        ax.legend(
            loc="lower center",
            bbox_to_anchor=(0.5, 1.01),
            ncol=3,
            fontsize=8,
        )

    # 1. Dataset coverage.
    fig, ax = plt.subplots(figsize=(8, 5))

    coverage = summary["coverage"]

    labels = [
        f"{label}\n(n={sum(group.values()):,})"
        for label, group in zip(
            ["Reference", "Factory sweep", "Hardware sensitivity"],
            coverage.values(),
        )
    ]

    stacked(
        ax,
        list(coverage.values()),
        labels,
        normalize=True,
    )

    save(
        fig,
        "scenario_coverage.png",
        "Physical scenario coverage (includes repeated controls)",
    )

    # 2. Architecture comparison.
    fig, axes = plt.subplots(
        1, 2, figsize=(10, 4.7)
    )

    records = summary["reference_comparison"]

    for ax, metric, scale, label in zip(
        axes,
        ("total_physical_qubits", "serial_runtime_s"),
        (1000, 60),
        ("Physical qubits (thousands)", "Serial runtime (min)"),
    ):
        for i, arch in enumerate(ARCHITECTURES):
            values = [
                one(
                    records,
                    architecture=arch,
                    mcx_policy=p,
                )[metric] / scale
                for p in POLICIES
            ]

            bars = ax.bar(
                [
                    j + (i-0.5)*0.36
                    for j in range(len(POLICIES))
                ],
                values,
                width=0.36,
                color=COLORS[i],
                label=arch,
            )

            ax.bar_label(
                bars, fmt="%.1f", padding=2, fontsize=8
            )

        ax.set_xticks(
            range(len(POLICIES)),
            ["CCX chain", "RCCX chain"],
        )

        ax.margins(y=0.16)
        style(ax, label)

    axes[0].legend(
        loc="upper left", fontsize=8
    )

    save(
        fig,
        "architecture_tradeoffs.png",
        "Architecture comparison | full-width reference",
    )

    # 3. Factory scaling.
    fig, axes = plt.subplots(
        1, 2, figsize=(10, 4.7)
    )

    records = summary["factory_comparison"]

    for i, arch in enumerate(ARCHITECTURES):

        group = select(records, architecture=arch)

        xs = [r["factories"] for r in group]

        axes[0].plot(
            xs,
            [r["total_physical_qubits"]/1000 for r in group],
            "o-",
            color=COLORS[i],
            label=arch,
        )

        axes[1].plot(
            xs,
            [r["serial_runtime_s"]/60 for r in group],
            "o-",
            color=COLORS[i],
            label=arch,
        )

    for ax, label in zip(
        axes,
        (
            "Physical qubits (thousands)",
            "Serial runtime (min)",
        ),
    ):
        ax.set_xscale("log", base=2)
        ax.set_xticks(factory.FACTORY_COUNTS)
        ax.xaxis.set_major_formatter(ScalarFormatter())
        ax.set_xlabel("Requested factories")
        style(ax, label)

    axes[0].legend(fontsize=8)

    save(
        fig,
        "factory_scaling.png",
        "Magic-state factory scaling | full-width CCX policy",
    )

    # 4. Pareto frontier and space-time cost.
    fig, axes = plt.subplots(
        1, 2, figsize=(11, 5)
    )

    for i, arch in enumerate(ARCHITECTURES):

        group = select(records, architecture=arch)

        frontier = [
            r for r in group if r["pareto_efficient"]
        ]

        axes[0].plot(
            [
                r["total_physical_qubits"]/1000
                for r in frontier
            ],
            [
                r["serial_runtime_s"]/60
                for r in frontier
            ],
            "o-",
            color=COLORS[i],
            label=arch,
        )

        for r in group:

            x = r["total_physical_qubits"]/1000
            y = r["serial_runtime_s"]/60

            if not r["pareto_efficient"]:
                axes[0].scatter(
                    x, y,
                    marker="x",
                    s=45,
                    color=COLORS[i],
                )

            axes[0].annotate(
                str(r["factories"]),
                (x, y),
                xytext=(3, 5 if i == 0 else -12),
                textcoords="offset points",
                fontsize=8,
            )

        axes[1].plot(
            [r["factories"] for r in group],
            [
                r["modeled_physical_qubit_seconds"]/1e6
                for r in group
            ],
            "o-",
            color=COLORS[i],
        )

        best = summary["minimum_tested_space_time"][arch]

        axes[1].scatter(
            best["factories"],
            best["modeled_physical_qubit_seconds"]/1e6,
            marker="*",
            s=130,
            color=COLORS[i],
            zorder=5,
        )

    axes[0].set_xlabel("Physical qubits (thousands)")
    style(axes[0], "Serial runtime (min)")

    axes[0].legend(fontsize=8)

    axes[0].set_title(
        "Pareto frontier (× = dominated; labels = factories)"
    )

    axes[1].set_xscale("log", base=2)
    axes[1].set_xticks(factory.FACTORY_COUNTS)
    axes[1].xaxis.set_major_formatter(ScalarFormatter())
    axes[1].set_xlabel("Requested factories")

    style(
        axes[1], "Modeled qubit-seconds (millions)"
    )

    axes[1].set_title(
        "Space-time cost (★ = tested minimum)"
    )

    save(
        fig,
        "factory_pareto_space_time.png",
        "Factory resource trade-offs",
    )

    # 5. Physical error sensitivity.
    fig, axes = plt.subplots(
        1, 3, figsize=(12, 4.7)
    )

    for i, arch in enumerate(ARCHITECTURES):

        group = select(
            summary["physical_error_comparison"],
            architecture=arch,
        )

        for ax, metric, scale in zip(
            axes,
            (
                "code_distance",
                "total_physical_qubits",
                "serial_runtime_s",
            ),
            (1, 1000, 60),
        ):
            ax.plot(
                range(len(group)),
                [r[metric]/scale for r in group],
                "o-",
                color=COLORS[i],
                label=arch,
            )

    for ax, label in zip(
        axes,
        (
            "Code distance",
            "Physical qubits (thousands)",
            "Serial runtime (min)",
        ),
    ):
        ax.set_xticks(
            range(3), ["1e-4", "1e-3", "3e-3"]
        )

        ax.set_xlabel("Physical error per cycle")
        style(ax, label)

    axes[0].legend(fontsize=8)

    save(
        fig,
        "physical_error_sensitivity.png",
        "Physical error rate sensitivity | full-width CCX policy",
    )

    # 6. Magic-state fidelity and feasibility.
    fig, ax = plt.subplots(figsize=(8, 5))

    magic = summary["magic_error_feasibility"]

    stacked(
        ax,
        [r["status_counts"] for r in magic],
        [f"{r['residual_magic_error']:g}" for r in magic],
    )

    ax.set_xlabel(
        "Residual magic-state error (fixed physical error 1e-3, 1 µs cycle)"
    )

    save(
        fig,
        "magic_error_feasibility.png",
        "Residual magic-state error and model feasibility",
    )

    # 7. Cycle-time scaling.
    fig, ax = plt.subplots(figsize=(7, 5))

    for i, arch in enumerate(ARCHITECTURES):

        group = select(
            summary["cycle_time_comparison"],
            architecture=arch,
        )

        ax.loglog(
            [r["cycle_time_us"] for r in group],
            [r["serial_runtime_s"]/60 for r in group],
            "o-",
            color=COLORS[i],
            label=arch,
        )

    ax.set_xticks(
        sensitivity.CYCLE_TIMES_US,
        ["0.1", "1", "10"],
    )

    ax.set_xlabel("Surface-code cycle time (µs)")

    style(ax, "Serial runtime (min, log scale)")

    ax.legend()

    save(
        fig,
        "cycle_time_scaling.png",
        "Cycle-time scaling | fixed per-cycle physical error",
    )


def write_report(summary, hashes, out):
    out = Path(out)

    out.mkdir(
        parents=True, exist_ok=True
    )

    inputs.write_json(
        out / "summary_metrics.json", summary
    )

    plot_reports(summary, out)

    lines = [
        "# Conditional ECDLP physical resource analysis",
        "",
        summary["scope"] + ".",
        "",
        "These estimates use validated component-composed logical resources, "
        "not a constructed full ECDLP circuit or a demonstrated hardware architecture.",
        "",
        f"Total scenario records (including repeated controls): {summary['total_scenario_records']}.",
        "",
        "## Scenario coverage",
        "",
        "| Experiment | Feasible in model | Infeasible | Not evaluated |",
        "|---|---:|---:|---:|",
    ]

    for name, counts in summary["coverage"].items():
        lines.append(
            f"| {name} | {counts.get('OK', 0)} | "
            f"{counts.get('INFEASIBLE', 0)} | "
            f"{counts.get('NOT_EVALUATED', 0)} |"
        )

    lines += [
        "",
        "## Minimum tested space-time cost",
        "",
        "Full-width 5+5, CCX policy, epsilon 0.001; among the tested factory counts.",
        "",
        "| Architecture | Factories | Physical qubits | Runtime (s) | Modeled qubit-seconds |",
        "|---|---:|---:|---:|---:|",
    ]

    for arch, row in (
        summary["minimum_tested_space_time"].items()
    ):
        lines.append(
            f"| {arch} | {row['factories']} | "
            f"{row['total_physical_qubits']:,} | "
            f"{row['serial_runtime_s']:.3f} | "
            f"{row['modeled_physical_qubit_seconds']:,.2f} |"
        )

    lines += [
        "",
        "## Limitations",
        "",
        "- Surface-code model parameters and residual factory fidelity are hypothetical.",
        "- The serial model does not establish a routed, parallel, or executable physical schedule.",
        "- Rotation synthesis approximation is separate from the modeled failure budget.",
        "- Unmet logical precision remains unavailable, not physically infeasible.",
        "- Results are not extrapolated to real-world cryptographic curve sizes.",
        "",
        "## Figures",
        "",
    ]

    lines += [
        f"- [{name}]({name})"
        for name in PLOTS
    ]

    (out / "physical_resource_report.md").write_text(
        "\n".join(lines)+"\n",
        encoding="utf-8",
    )

    artifacts = (
        "summary_metrics.json",
        "physical_resource_report.md",
        *PLOTS,
    )

    manifest = {
        "schema_version": 1,
        "stage": "ecdlp_physical_comparison_reports",
        "model": surface.MODEL,
        "input_sha256": hashes,

        "total_scenario_records": (
            summary["total_scenario_records"]
        ),

        "output_sha256": {
            name: inputs.sha256(
                (out / name).read_bytes()
            )
            for name in artifacts
        },
    }

    inputs.write_json(
        out / "report_manifest.json",
        manifest,
    )

    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
    )

    parser.add_argument(
        "--logical-source-dir",
        type=Path,
        default=inputs.DEFAULT_INPUT,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    args = parser.parse_args(argv)

    try:
        datasets, hashes = load_datasets(
            args.root,
            args.logical_source_dir,
        )

        summary = build_summary(datasets)

        manifest = write_report(
            summary,
            hashes,
            args.output_dir,
        )

    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")

    print("QARW ECDLP PHYSICAL COMPARISON REPORTS")

    print(
        f"Verified scenario records: "
        f"{summary['total_scenario_records']}"
    )

    print(f"Figures: {len(PLOTS)}")

    print(
        f"Manifested artifacts: "
        f"{len(manifest['output_sha256'])}"
    )

    print(f"Saved: {args.output_dir.resolve()}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
