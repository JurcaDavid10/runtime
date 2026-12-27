"""Consolidated parameterized ECDLP logical resource report."""

import argparse
import json

from collections import Counter
from pathlib import Path
from statistics import median

import qiskit

from benchmark_ecc_parameterized_addition_logical import (
    verify_manifest,
)

from benchmark_ecc_parameterized_ecdlp_logical import (
    write_dataset,
    sha256_file,
    precision_summary,
)

from ecc_parameterized_ecdlp_logical_comparisons import (
    collect_comparisons,
    summarize_comparisons,
)

from ecc_parameterized_ecdlp_logical_scaling import (
    collect_scaling,
)

from ecc_parameterized_ecdlp_logical_precision import (
    collect_precision_analysis,
)

from ecc_parameterized_ecdlp_logical_pareto import (
    collect_pareto_analysis,
)


from ecc_parameterized_ecdlp_logical_visualizations import (
    MATPLOTLIB_VERSION,
    PLOT_FILES,
    write_visualizations,
)

ROOT = Path(__file__).resolve().parent

LOGICAL_ROOT = (
    ROOT / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_logical"
)

INPUT_DIRECTORY = LOGICAL_ROOT / "end_to_end_resources"

DEFAULT_OUTPUT_DIRECTORY = LOGICAL_ROOT / "comparison_reports"

SOURCE_FILES = (
    "ecc_parameterized_ecdlp_logical_visualizations.py",
    "report_parameterized_ecdlp_logical_resources.py",
    "ecc_parameterized_ecdlp_logical_comparisons.py",
    "ecc_parameterized_ecdlp_logical_scaling.py",
    "ecc_parameterized_ecdlp_logical_precision.py",
    "ecc_parameterized_ecdlp_logical_pareto.py",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write_json(path, data):
    path.write_text(
        json.dumps(
            data,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
    )


def load_verified_resources():
    provenance = {
        "source_sha256": {},
        "input_sha256": {},
    }

    manifest = verify_manifest(
        INPUT_DIRECTORY,
        provenance,
    )

    for filename in SOURCE_FILES:
        provenance["source_sha256"][filename] = (
            sha256_file(ROOT / filename)
        )

    logical = json.loads(
        (
            INPUT_DIRECTORY / "logical_resources.json"
        ).read_text()
    )

    require(
        len(logical)
        == manifest["dataset_counts"]["logical_resources"]
        == 4128,
        "Unexpected logical resource dataset size.",
    )

    return logical, provenance


def collect_report_datasets(logical):
    comparisons = collect_comparisons(logical)

    return {
        "matched_comparisons": comparisons,

        "comparison_summary": (
            summarize_comparisons(comparisons)
        ),

        **collect_scaling(logical),

        **collect_precision_analysis(logical),

        **collect_pareto_analysis(logical),
    }


def representative_policy(row):
    return (
        row["architecture"] == "exact_mcx"
        and row["composition"] == "controlled_copy"
        and row["stage_policy"] == "skip_identity"
        and row["mcx_policy"] == "rccx_chain"
    )


def summarize_same_width(datasets):
    rows = datasets["same_width_comparisons"]

    pairs = sorted({
        (row["baseline_modulus"], row["alternative_modulus"])
        for row in rows
    })

    summary = []

    for smaller, larger in pairs:
        matched = [
            row for row in rows
            if row["baseline_modulus"] == smaller
            and row["alternative_modulus"] == larger
        ]

        summary.append({
            "baseline_modulus": smaller,
            "alternative_modulus": larger,
            "comparison_count": len(matched),
            "median_ratios": {
                metric: median(
                    row["metrics"][metric]["growth_ratio"]
                    for row in matched
                )
                for metric in (
                    "logical_qubits",
                    "t_count",
                    "clifford_count",
                    "t_depth_upper_bound",
                )
            },
        })

    return summary


def summarize_precision_choices(datasets):
    result = {}

    choices = datasets["precision_choices"]

    for objective in (
        "best_certified_single_run",
        "best_expected_t_cost",
        "best_99_percent_t_cost",
    ):
        counts = Counter(
            tuple(row[objective]["best_precisions"])
            for row in choices
        )

        result[objective] = [
            {
                "precisions": list(precisions),
                "count": count,
            }
            for precisions, count in sorted(counts.items())
        ]

    return result


def summarize_pareto(logical, datasets):
    index = {
        row["job_id"]: row
        for row in logical
    }

    result = {}

    for scope in (
        "single_execution",
        "certified_recovery_99",
    ):
        groups = [
            row for row in datasets["pareto_group_summary"]
            if row["scope"] == scope
        ]

        ids = {
            job_id
            for row in datasets["pareto_frontiers"]
            if row["scope"] == scope
            for job_id in row["equivalent_job_ids"]
        }

        result[scope] = {
            "workload_count": len(groups),

            **{
                field: sum(row[field] for row in groups)
                for field in (
                    "eligible_count",
                    "excluded_count",
                    "frontier_vector_count",
                    "frontier_configuration_count",
                    "dominated_configuration_count",
                )
            },

            "empty_frontier_count": sum(
                row["frontier_vector_count"] == 0
                for row in groups
            ),

            "frontier_policy_counts": {
                field: dict(sorted(Counter(
                    str(index[job_id][field])
                    for job_id in sorted(ids)
                ).items()))
                for field in (
                    "architecture",
                    "composition",
                    "stage_policy",
                    "mcx_policy",
                    "epsilon_per_rotation",
                )
            },
        }

    return result


def summarize_architecture_interactions(datasets):
    comparisons = datasets["matched_comparisons"]

    results = []

    for composition in ("candidate_copy", "controlled_copy"):
        for policy in ("ccx_chain", "rccx_chain"):
            matched = [
                row for row in comparisons
                if row["dimension"] == "architecture"
                and row["matched_parameters"]["composition"]
                == composition
                and row["matched_parameters"]["mcx_policy"]
                == policy
            ]

            results.append({
                "composition": composition,
                "mcx_policy": policy,
                "comparison_count": len(matched),
                "median_t_reduction_percent": median(
                    row["metrics"]["t_count"]["reduction_percent"]
                    for row in matched
                ),
            })

    return results


def build_summary(logical, datasets):
    moduli = sorted({
        row["modulus"]
        for row in logical
    })

    representative = [
        row for row in datasets["full_width_scaling"]
        if representative_policy(row)
        and row["epsilon_per_rotation"] == 1e-4
    ]

    precision_example = [
        row for row in logical
        if representative_policy(row)
        and row["modulus"] == max(moduli)
        and row["k_bits"] == row["ell_bits"]
        == row["full_scalar_width"]
    ]

    return {
        "logical_configuration_count": len(logical),

        "moduli": moduli,

        "dataset_counts": {
            name: len(rows)
            for name, rows in datasets.items()
        },

        "resource_ranges": {
            metric: {
                "minimum": min(row[metric] for row in logical),
                "maximum": max(row[metric] for row in logical),
            }
            for metric in (
                "logical_qubits",
                "t_count",
                "clifford_count",
                "t_depth_lower_bound",
                "t_depth_upper_bound",
            )
        },

        "comparison_summary": datasets["comparison_summary"],
        "architecture_lowering_interactions": (
            summarize_architecture_interactions(datasets)
        ),

        "same_width_summary": summarize_same_width(datasets),

        "precision_summary": precision_summary(logical),

        "precision_choices": summarize_precision_choices(datasets),

        "pareto_summary": summarize_pareto(logical, datasets),

        "representative_full_width_scaling": sorted(
            representative,
            key=lambda row: row["modulus"],
        ),

        "representative_precision_example": sorted(
            precision_example,
            key=lambda row: row["epsilon_per_rotation"],
            reverse=True,
        ),

        "identity_stage_coverage": {
            policy: sum(
                row["skipped_identity_stages"]
                for row in logical
                if row["stage_policy"] == policy
            )
            for policy in ("dense", "skip_identity")
        },

        "inversion_schedules": sorted({
            row["inversion_schedule"]
            for row in logical
        }),
    }


def render_report(summary):
    counts = summary["dataset_counts"]

    lines = [
        "# Parameterized ECDLP Logical Resource Analysis",
        "",
        "## Experimental coverage",
        "",
        f"- Logical configurations: "
        f'{summary["logical_configuration_count"]:,}.',
        f"- Prime fields: {len(summary['moduli'])}.",
        "- Moduli: " + ", ".join(map(str, summary["moduli"])),
        f'- Matched binary comparisons: '
        f'{counts["matched_comparisons"]:,}.',
        f'- Full-width scaling points: '
        f'{counts["full_width_scaling"]:,}.',
        f'- Matched same-width comparisons: '
        f'{counts["same_width_comparisons"]:,}.',
        f'- Precision comparisons: '
        f'{counts["precision_tradeoffs"]:,}.',
        "",
        "## Resource ranges",
        "",
        "| Metric | Minimum | Maximum |",
        "|---|---:|---:|",
    ]

    for metric, values in summary["resource_ranges"].items():
        lines.append(
            f'| {metric} | {values["minimum"]:,} '
            f'| {values["maximum"]:,} |'
        )

    lines.extend([
        "",
        "## Matched optimization comparisons",
        "",
        "Positive percentages indicate resource reductions.",
        "Negative percentages indicate resource increases.",
        "Medians summarize the evaluated configurations.",
        "",
        "| Alternative | Qubits | T-count | Clifford | T-depth UB |",
        "|---|---:|---:|---:|---:|",
    ])

    for row in summary["comparison_summary"]:
        if row["scope"] != "all_configurations":
            continue

        values = [
            row["metrics"][metric]["median_reduction_percent"]
            for metric in (
                "logical_qubits",
                "t_count",
                "clifford_count",
                "t_depth_upper_bound",
            )
        ]

        lines.append(
            f'| {row["alternative_value"]} | '
            + " | ".join(f"{value:+.2f}%" for value in values)
            + " |"
        )

    lines.extend([
        "",
        "## Representative full-width scaling",
        "",
        "Policy: exact_mcx, controlled_copy, skip_identity, "
        "rccx_chain, epsilon=1e-4.",
        "",
        "| Modulus | Field bits | Qubits | T-count | "
        "Fourier T-share | Recovery lower bound |",
        "|---:|---:|---:|---:|---:|---:|",
    ])

    for row in summary["representative_full_width_scaling"]:
        lines.append(
            f'| {row["modulus"]} | {row["field_bits"]} '
            f'| {row["logical_qubits"]:,} '
            f'| {row["t_count"]:,} '
            f'| {row["fourier_t_share_percent"]:.4f}% '
            f'| {row["recovery_probability_lower_bound"]:.6f} |'
        )

    lines.extend([
        "",
        "## Same-width cross-field comparisons",
        "",
        "| Moduli | Matched pairs | Median qubit ratio | "
        "Median T-count ratio |",
        "|---|---:|---:|---:|",
    ])

    for row in summary["same_width_summary"]:
        ratios = row["median_ratios"]

        lines.append(
            f'| {row["baseline_modulus"]} -> '
            f'{row["alternative_modulus"]} '
            f'| {row["comparison_count"]:,} '
            f'| {ratios["logical_qubits"]:.6f} '
            f'| {ratios["t_count"]:.6f} |'
        )

    lines.extend([
        "",
        "## Precision and recovery-cost analysis",
        "",
        "| Epsilon | Configurations | Positive certified bounds | "
        "No finite shot bound |",
        "|---|---:|---:|---:|",
    ])

    for row in summary["precision_summary"]:
        lines.append(
            f'| {row["epsilon_per_rotation"]:.0e} '
            f'| {row["configuration_count"]:,} '
            f'| {row["positive_recovery_lower_bound_count"]:,} '
            f'| {row["unbounded_conservative_shot_count"]:,} |'
        )

    lines.extend([
        "",
        "### Minimum certified 99% recovery T-budget",
        "",
        "| Best tested precision | Configuration groups |",
        "|---|---:|",
    ])

    for row in summary["precision_choices"]["best_99_percent_t_cost"]:
        label = ", ".join(
            f"{value:.0e}"
            for value in row["precisions"]
        ) or "No finite certified bound"

        lines.append(f'| {label} | {row["count"]:,} |')

    lines.extend([
        "",
        "## Pareto analysis",
        "",
        "| Objective scope | Eligible | Nondominated | "
        "Frontier vectors | Excluded |",
        "|---|---:|---:|---:|---:|",
    ])

    for scope, row in summary["pareto_summary"].items():
        lines.append(
            f'| {scope} | {row["eligible_count"]:,} '
            f'| {row["frontier_configuration_count"]:,} '
            f'| {row["frontier_vector_count"]:,} '
            f'| {row["excluded_count"]:,} |'
        )

    lines.extend([
        "",
        "Equivalent objective vectors preserve all matching job IDs.",
        "",
        "## Methodological limitations",
        "",
        "- These are unsimplified logical resource estimates, "
        "not physical hardware measurements.",
        "- T-depth upper bounds are not measured execution depths.",
        "- Recovery bounds assume ideal preparation and oracle, "
        "with synthesis-only error.",
        "- Recovery budgets assume independent serial repetitions.",
        "- Missing finite bounds do not prove recovery impossible.",
        "- Matched pairs isolate one selected optimization parameter.",
        "- Cross-field comparisons also vary curve and subgroup parameters.",
        "- No extrapolation to production 256-bit curves is performed.",
        "- The inversion schedule is fixed in the evaluated dataset.",
        "- Identity-stage skipping gives no savings in these workloads.",
        "- Pareto optimality is limited to tested configurations "
        "and selected objectives.",
        "",
    ])

    findings = [
        "## Interpretation of results",
        "",
        "### Architecture and lowering interactions",
        "",
        "| Composition | MCX lowering | Median T-count reduction "
        "from clean RCCX |",
        "|---|---|---:|",
    ]

    for row in summary["architecture_lowering_interactions"]:
        findings.append(
            f'| {row["composition"]} | {row["mcx_policy"]} | '
            f'{row["median_t_reduction_percent"]:+.2f}% |'
        )

    findings.extend([
        "",
        "### Representative precision trade-off",
        "",
        "| Epsilon | Single-run T-count | Recovery lower bound | "
        "Shots for 99% confidence | Certified T-budget |",
        "|---:|---:|---:|---:|---:|",
    ])

    for row in summary["representative_precision_example"]:
        findings.append(
            f'| {row["epsilon_per_rotation"]:.0e} '
            f'| {row["t_count"]:,} '
            f'| {row["recovery_probability_lower_bound"]:.6f} '
            f'| {row["minimum_shots_99_percent_upper_bound"]} '
            f'| {row["t_count_99_percent_upper_bound"]:,} |'
        )

    findings.extend([
        "",
        "### Nondominated optimization policies",
        "",
    ])

    for scope, row in summary["pareto_summary"].items():
        findings.append(f"- {scope}:")

        for field in ("architecture", "composition", "mcx_policy"):
            values = row["frontier_policy_counts"][field]

            findings.append(
                f"  - {field}: " + ", ".join(values)
            )

    findings.extend([
        "",
        "These findings apply only to the evaluated workloads "
        "and selected objective functions.",
        "",
    ])

    position = lines.index("## Methodological limitations")

    lines[position:position] = findings

    lines.extend([
        "## Scientific visualizations",
        "",
    ])

    for filename, title in PLOT_FILES.items():
        lines.append(f"- [{title}]({filename})")

    lines.append("")

    return "\n".join(lines)


def write_report_artifacts(
    logical,
    datasets,
    provenance,
    directory,
):
    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    hashes = {}

    for name, rows in datasets.items():
        hashes.update(
            write_dataset(directory, name, rows)
        )

    summary = build_summary(logical, datasets)

    write_json(
        directory / "summary_metrics.json",
        summary,
    )

    report_path = (
        directory / "parameterized_ecdlp_logical_report.md"
    )

    report_path.write_text(
        render_report(summary),
        encoding="utf-8",
    )

    for filename in (
        "summary_metrics.json",
        report_path.name,
    ):
        hashes[filename] = sha256_file(
            directory / filename
        )

    figure_files = write_visualizations(
        logical,
        datasets,
        summary,
        directory,
    )

    for filename in figure_files:
        hashes[filename] = sha256_file(
            directory / filename
        )

    manifest = {
        "report": "parameterized_ecdlp_logical_resource_analysis",

        "qiskit_version": qiskit.__version__,

        "matplotlib_version": MATPLOTLIB_VERSION,

        "dataset_counts": summary["dataset_counts"],

        "logical_configuration_count": len(logical),

        "source_sha256": provenance["source_sha256"],

        "input_sha256": provenance["input_sha256"],

        "output_sha256": hashes,
    }

    write_json(
        directory / "report_manifest.json",
        manifest,
    )

    return manifest


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )

    args = parser.parse_args()

    print("Verifying logical benchmark provenance.")

    logical, provenance = load_verified_resources()

    print("Collecting consolidated analytical datasets.")

    datasets = collect_report_datasets(logical)

    manifest = write_report_artifacts(
        logical,
        datasets,
        provenance,
        args.output_dir,
    )

    print("\n=== CONSOLIDATED REPORT SUMMARY ===")

    for name, count in manifest["dataset_counts"].items():
        print(f"{name}: {count:,}")

    print(
        "\nVerified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print("Outputs:", args.output_dir)

    print("PASS: Consolidated logical resource report generated.")


if __name__ == "__main__":
    main()
