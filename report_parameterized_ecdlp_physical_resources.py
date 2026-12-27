"""Consolidated parameterized ECDLP physical resource reports."""

import argparse
import json

from collections import Counter
from pathlib import Path

import matplotlib
import qiskit

from benchmark_ecc_parameterized_addition_logical import (
    verify_manifest,
)

from benchmark_ecc_parameterized_ecdlp_logical import (
    write_dataset,
)

from benchmark_ecc_parameterized_ecdlp_physical_recovery import (
    sha256_file,
)

from ecc_parameterized_ecdlp_physical_comparisons import (
    COMPARISON_SPECS,
    collect_comparisons,
    require,
)

from ecc_parameterized_ecdlp_physical_scaling import (
    collect_scaling,
)

from ecc_parameterized_ecdlp_physical_pareto import (
    OBJECTIVES,
    collect_pareto,
)

from ecc_parameterized_ecdlp_physical_visualizations import (
    write_visualizations,
)


ROOT = Path(__file__).resolve().parent

PHYSICAL_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_physical"
)

INPUT_DIRECTORY = (
    PHYSICAL_DIRECTORY / "integrated_recovery"
)

DEFAULT_OUTPUT_DIRECTORY = (
    PHYSICAL_DIRECTORY / "comparison_reports"
)

SOURCE_FILES = (
    "report_parameterized_ecdlp_physical_resources.py",
    "ecc_parameterized_ecdlp_physical_comparisons.py",
    "ecc_parameterized_ecdlp_physical_scaling.py",
    "ecc_parameterized_ecdlp_physical_pareto.py",
    "ecc_parameterized_ecdlp_physical_visualizations.py",
)

INPUT_COUNTS = {
    "reference_recovery": 20640,
    "factory_recovery": 2592,
    "hardware_recovery": 11664,
}

RUNTIME = "physical_runtime_s_99_percent_upper_bound"
SPACE_TIME = "physical_qubit_seconds_99_percent_upper_bound"
T_BUDGET = "physical_t_count_99_percent_upper_bound"


def load_verified_inputs():

    provenance = {
        "source_sha256": {},
        "input_sha256": {},
    }

    verify_manifest(
        INPUT_DIRECTORY,
        provenance,
    )

    for filename in SOURCE_FILES:

        provenance["source_sha256"][filename] = (
            sha256_file(ROOT / filename)
        )

    datasets = {}

    for name, count in sorted(
        INPUT_COUNTS.items()
    ):

        rows = json.loads(
            (INPUT_DIRECTORY / f"{name}.json").read_text()
        )

        require(
            len(rows) == count,
            f"Unexpected input coverage: {name}",
        )

        require(
            len({
                row["job_id"]
                for row in rows
            }) == count,
            f"Duplicate input IDs: {name}",
        )

        datasets[name] = rows

    return datasets, provenance


def collect_analysis(datasets):

    analysis = {
        **collect_comparisons(datasets),
        **collect_scaling(datasets),
        **collect_pareto(datasets),
    }

    require(
        len(analysis) == 11,
        "Unexpected analytical dataset count.",
    )

    require(
        sum(
            len(rows)
            for rows in analysis.values()
        ) == 34294,
        "Incomplete analytical coverage.",
    )

    return analysis


def export_datasets(analysis):

    exported = {
        name: rows
        for name, rows in analysis.items()
        if name != "matched_comparisons"
    }

    comparisons = analysis["matched_comparisons"]

    for dimension in COMPARISON_SPECS:

        exported[
            f"matched_comparisons_{dimension}"
        ] = [
            row
            for row in comparisons
            if row["dimension"] == dimension
        ]

    require(
        len(exported) == 15,
        "Unexpected exported dataset count.",
    )

    require(
        sum(
            len(rows)
            for rows in exported.values()
        ) == 34294,
        "Incomplete exported analytical coverage.",
    )

    return exported


def build_summary(datasets, analysis):

    source_rows = [
        row
        for rows in datasets.values()
        for row in rows
    ]

    joint = [
        row
        for row in analysis["physical_pareto_fronts"]
        if row["scope"] == "joint_circuit_factory"
    ]

    return {
        "source_dataset_counts": {
            name: len(rows)
            for name, rows in sorted(datasets.items())
        },
        "source_configuration_count": len(source_rows),
        "recovery_status_counts": dict(
            Counter(
                row["recovery_status"]
                for row in source_rows
            )
        ),
        "increased_shot_bound_count": sum(
            row["shot_bound_increased"] is True
            for row in source_rows
        ),
        "analytical_dataset_counts": {
            name: len(rows)
            for name, rows in sorted(analysis.items())
        },
        "analytical_record_count": sum(
            len(rows)
            for rows in analysis.values()
        ),
        "same_width_comparison_count": sum(
            row["same_field_width"]
            for row in analysis["adjacent_field_comparisons"]
        ),
        "factory_choice_summary": analysis[
            "factory_choice_summary"
        ],
        "physical_pareto_summary": analysis[
            "physical_pareto_summary"
        ],
        "joint_pareto_distribution": {
            field: {
                str(value): count
                for value, count in sorted(
                    Counter(
                        row[field]
                        for row in joint
                    ).items()
                )
            }
            for field in (
                "architecture",
                "composition",
                "inversion_schedule",
                "mcx_policy",
                "epsilon_per_rotation",
                "factories",
            )
        },
        "field_scaling_summary": analysis[
            "field_scaling_summary"
        ],
    }


def render_report(summary, analysis):

    lines = [
        "# Parameterized ECDLP physical resource analysis",
        "",
        "## Scope and methodological assumptions",
        "",
        "Conditional projections using the serial surface-code scenario model.",
        "The recovery confidence target is 99% under independent, "
        "identical sequential execution assumptions.",
        "The physical failure bound is composed additively with "
        "the synthesis-adjusted recovery interval.",
        "",
        "## Dataset coverage",
        "",
        "| Source dataset | Scenario records |",
        "|---|---:|",
    ]

    for name, count in summary[
        "source_dataset_counts"
    ].items():

        lines.append(
            f"| {name} | {count:,} |"
        )

    lines.extend([
        f'| Total | {summary["source_configuration_count"]:,} |',
        "",
        "### Recovery certification",
        "",
        "| Status | Configuration records |",
        "|---|---:|",
    ])

    for status, count in sorted(
        summary["recovery_status_counts"].items()
    ):

        lines.append(
            f"| {status} | {count:,} |"
        )

    lines.extend([
        "",
        "Increased conservative shot bounds: "
        f'{summary["increased_shot_bound_count"]:,}.',
        "",
        "![Recovery certification](recovery_certification_coverage.png)",
        "",
        "## Matched resource comparisons",
        "",
        "Percentages are medians of individual matched percentage changes, "
        "not changes between population-wide medians.",
        "Each metric excludes pairs without a defined relative change.",
        "",
        "| Dimension | From | To | Physical qubits | Single runtime | "
        "Recovery runtime | Recovery T-budget | Qubit-seconds |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])

    indexed = {
        (
            row["dimension"],
            row["source_level"],
            row["target_level"],
            row["metric"],
        ): row["median_change_percent"]
        for row in analysis["comparison_summary"]
    }

    for dimension, spec in COMPARISON_SPECS.items():

        levels = spec["levels"]

        for source, target in zip(
            levels,
            levels[1:],
        ):

            values = []

            for metric in (
                "total_physical_qubits",
                "serial_runtime_s",
                RUNTIME,
                T_BUDGET,
                SPACE_TIME,
            ):

                value = indexed[
                    (dimension, source, target, metric)
                ]

                values.append(
                    f"{value:+.2f}%"
                    if value is not None
                    else "Unavailable"
                )

            lines.append(
                f"| {dimension} | {source:g} | {target:g} | "
                + " | ".join(values)
                + " |"
            )

    lines.extend([
        "",
        "![Factory trade-offs](factory_resource_tradeoffs.png)",
        "",
        "![Physical error sensitivity](physical_error_sensitivity.png)",
        "",
        "![Cycle duration sensitivity](cycle_duration_sensitivity.png)",
        "",
        "![Synthesis precision](physical_precision_tradeoffs.png)",
        "",
        "### Recovery certification transitions",
        "",
        "| Dimension | From | To | Transition | Records |",
        "|---|---:|---:|---|---:|",
    ])

    for row in analysis["recovery_transitions"]:

        for transition, count in row[
            "recovery_transition_counts"
        ].items():

            lines.append(
                f'| {row["dimension"]} | '
                f'{row["source_level"]:g} | '
                f'{row["target_level"]:g} | '
                f"{transition} | {count:,} |"
            )

    lines.extend([
        "",
        "## Full-width physical scaling",
        "",
        "Reference residual magic-state error: 1e-12.",
        "Each field contributes 48 configurations under common hardware assumptions.",
        "",
        "| Modulus | Field bits | Minimum qubits | Maximum qubits | "
        "Minimum runtime (h) | Median runtime (h) | Maximum runtime (h) |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ])

    for row in summary["field_scaling_summary"]:

        qubits = row["resource_ranges"][
            "total_physical_qubits"
        ]

        runtime = row["resource_ranges"][RUNTIME]

        lines.append(
            f'| {row["modulus"]} | {row["field_bits"]} | '
            f'{qubits["minimum"]:,} | {qubits["maximum"]:,} | '
            f'{runtime["minimum"] / 3600:.4f} | '
            f'{runtime["median"] / 3600:.4f} | '
            f'{runtime["maximum"] / 3600:.4f} |'
        )

    lines.extend([
        "",
        "Same-width field comparisons: "
        f'{summary["same_width_comparison_count"]}.',
        "",
        "![Physical qubit scaling](physical_qubit_scaling.png)",
        "",
        "![Recovery runtime scaling](physical_recovery_runtime_scaling.png)",
        "",
        "## Objective-specific factory selection",
        "",
        "| Objective | Optimal factory counts | Configurations |",
        "|---|---|---:|",
    ])

    for row in summary["factory_choice_summary"]:

        factories = ", ".join(
            map(str, row["optimal_factory_counts"])
        )

        lines.append(
            f'| {row["objective"]} | {factories} | '
            f'{row["configuration_count"]:,} |'
        )

    lines.extend([
        "",
        "![Optimal factory counts](optimal_factory_selection.png)",
        "",
        "## Physical Pareto optimization",
        "",
        "All objectives are minimized:",
        "",
    ])

    lines.extend(
        f"- {objective}"
        for objective in OBJECTIVES
    )

    lines.extend([
        "",
        "| Scope | Groups | Certified | Non-dominated records | "
        "Unique vectors | Empty groups |",
        "|---|---:|---:|---:|---:|---:|",
    ])

    for row in summary["physical_pareto_summary"]:

        lines.append(
            f'| {row["scope"]} | '
            f'{row["comparison_group_count"]:,} | '
            f'{row["certified_count"]:,} | '
            f'{row["nondominated_count"]:,} | '
            f'{row["unique_nondominated_vectors"]:,} | '
            f'{row["empty_group_count"]:,} |'
        )

    lines.extend([
        "",
        "### Joint circuit and factory Pareto distribution",
        "",
        "| Parameter | Value | Records |",
        "|---|---|---:|",
    ])

    for field, counts in summary[
        "joint_pareto_distribution"
    ].items():

        for value, count in counts.items():

            lines.append(
                f"| {field} | {value} | {count:,} |"
            )

    lines.extend([
        "",
        "![Joint physical Pareto front](joint_physical_pareto.png)",
        "",
        "## Interpretation and limitations",
        "",
        "- Physical resources are conditional model projections, "
        "not measured hardware performance.",
        "- Residual magic-state error is exogenous; "
        "a concrete factory implementation is not established.",
        "- The serial model excludes detailed routing, injection "
        "and orchestration overhead.",
        "- Recovery budgets require valid physical failure bounds "
        "and independent repeated executions.",
        "- A zero probability lower bound does not establish "
        "that recovery is impossible.",
        "- Factory optima depend on the objective and workload.",
        "- Pareto fronts retain equivalent objective vectors and "
        "exclude uncertified recovery costs.",
        "- Cross-field comparisons are descriptive and policy-matched; "
        "they are not an asymptotic scaling law.",
        "- Reference and sensitivity scenario overlap is intentional.",
        "- No production-scale elliptic curve resource extrapolation "
        "is established by this study.",
        "",
    ])

    return "\n".join(lines)


def write_report_artifacts(
    datasets,
    analysis,
    provenance,
    directory,
):

    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    exported = export_datasets(analysis)

    filenames = []

    for name, rows in sorted(exported.items()):

        write_dataset(
            directory,
            name,
            rows,
        )

        filenames.extend([
            f"{name}.csv",
            f"{name}.json",
        ])

    summary = build_summary(
        datasets,
        analysis,
    )

    (
        directory / "summary_metrics.json"
    ).write_text(
        json.dumps(
            summary,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
    )

    filenames.append("summary_metrics.json")

    figures = write_visualizations(
        datasets,
        analysis,
        directory,
    )

    filenames.extend(figures)

    report_name = (
        "parameterized_ecdlp_physical_report.md"
    )

    (directory / report_name).write_text(
        render_report(summary, analysis)
    )

    filenames.append(report_name)

    require(
        len(filenames) == 41
        and len(set(filenames)) == 41,
        "Incorrect report artifact coverage.",
    )

    manifest = {
        "report": (
            "ecc_parameterized_ecdlp_physical_resource_analysis"
        ),
        "model": "surface_code_serial_scenario_v1",
        "qiskit_version": qiskit.__version__,
        "matplotlib_version": matplotlib.__version__,
        "confidence": 0.99,
        "analytical_record_count": 34294,
        "analytical_dataset_count": 11,
        "exported_dataset_count": len(exported),
        "dataset_counts": {
            name: len(rows)
            for name, rows in sorted(exported.items())
        },
        "source_dataset_counts": summary[
            "source_dataset_counts"
        ],
        "pareto_objectives": list(OBJECTIVES),
        "visualizations": figures,
        "report_filename": report_name,
        "source_sha256": provenance["source_sha256"],
        "input_sha256": provenance["input_sha256"],
        "output_sha256": {
            filename: sha256_file(directory / filename)
            for filename in sorted(filenames)
        },
    }

    (
        directory / "report_manifest.json"
    ).write_text(
        json.dumps(
            manifest,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
    )

    return manifest


def main():

    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )

    args = parser.parse_args()

    print("Verifying integrated physical recovery resources.")

    datasets, provenance = load_verified_inputs()

    print("Collecting physical resource analysis.")

    analysis = collect_analysis(datasets)

    print("Writing analytical datasets and visualizations.")

    manifest = write_report_artifacts(
        datasets,
        analysis,
        provenance,
        args.output_dir,
    )

    print("\n=== CONSOLIDATED PHYSICAL REPORT SUMMARY ===")

    for name, count in manifest[
        "dataset_counts"
    ].items():

        print(f"{name}: {count:,}")

    print(
        "\nExported datasets:",
        manifest["exported_dataset_count"],
    )

    print(
        "Analytical records:",
        f'{manifest["analytical_record_count"]:,}',
    )

    print(
        "Visualizations:",
        len(manifest["visualizations"]),
    )

    print(
        "Verified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print("Outputs:", args.output_dir)

    print(
        "PASS: Consolidated parameterized ECDLP "
        "physical resource reports generated."
    )


if __name__ == "__main__":
    main()
