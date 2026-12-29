"""Reproduce the QARW research case studies offline."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from .quantum_arithmetic.generate_workloads import (
    generate_workloads as generate_arithmetic,
)

from .elliptic_curve.generate_workload import (
    generate_workload as generate_ecc,
)


EXAMPLES = Path(__file__).resolve().parent


def read_json(path):
    return json.loads(
        path.read_text(encoding="utf-8")
    )


def write_json(path, value):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2)
        handle.write("\n")


def copy_file(source, destination):
    with destination.open("xb") as handle:
        handle.write(source.read_bytes())


def sha256(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def execute(arguments, output):
    subprocess.run(
        [
            sys.executable,
            "-m",
            "q8s.runtime.qarw",
            *map(str, arguments),
            "--output",
            str(output),
        ],
        check=True,
    )


def prepare_cases(output_dir, selection):
    cases = []

    if selection in {"all", "generic"}:
        directory = output_dir / "generic"
        directory.mkdir()

        copy_file(
            EXAMPLES / "generic_circuit/workload.qasm",
            directory / "workload.qasm",
        )

        cases.append((
            "generic",
            directory,
            "workload.qasm",
            EXAMPLES / "generic_circuit/study.json",
        ))

    if selection in {"all", "arithmetic"}:
        directory = output_dir / "quantum_arithmetic"

        generate_arithmetic(directory)

        for architecture in (
            "exact_ccx_chain",
            "clean_rccx",
        ):
            cases.append((
                f"arithmetic_{architecture}",
                directory / architecture,
                "workload.qpy",
                EXAMPLES / "quantum_arithmetic/study.json",
            ))

    if selection in {"all", "ecc"}:
        directory = output_dir / "elliptic_curve"

        generate_ecc(directory)

        cases.append((
            "elliptic_curve",
            directory,
            "workload.qpy",
            EXAMPLES / "elliptic_curve/study.json",
        ))

    return cases


def run_case(name, directory, source_name, config, figures):
    print(f"\n=== CASE STUDY: {name} ===", flush=True)

    source = directory / source_name
    local_config = directory / "study.json"

    copy_file(config, local_config)

    arguments = [
        "--circuit", str(source),
        "--config", str(local_config),
    ]

    validation_path = directory / "validation.json"

    with validation_path.open("x", encoding="utf-8") as handle:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "q8s.runtime.qarw",
                "validate",
                *arguments,
            ],
            stdout=handle,
            check=True,
        )

    require(
        read_json(validation_path)["status"] == "validated",
        "Input validation failed",
    )

    workflow = directory / "workflow_result.json"

    execute(
        ["study", *arguments],
        workflow,
    )

    report_dir = directory / "scientific_report"

    report_arguments = [
        "report",
        "--result", str(workflow),
        "--source", str(source),
        "--report-dir", str(report_dir),
    ]

    if figures:
        report_arguments.append("--figures")

    execute(
        report_arguments,
        directory / "report_receipt.json",
    )

    execute(
        [
            "verify-report",
            "--report-dir", str(report_dir),
            "--source", str(source),
        ],
        directory / "verification.json",
    )

    verification = read_json(
        directory / "verification.json"
    )

    require(
        verification["status"] == "verified",
        "Report verification failed",
    )

    verified_report = verification["result"]

    require(
        verified_report["source_file_reverified"],
        "Source file was not reverified",
    )

    execute(
        [
            "mlflow",
            "--report-dir", str(report_dir),
            "--plan-only",
        ],
        directory / "publication_plan.json",
    )

    publication = read_json(
        directory / "publication_plan.json"
    )

    require(
        publication["status"] == "planned",
        "Publication planning failed",
    )

    require(
        publication["tracking_accessed"] is False,
        "Offline planning accessed MLflow",
    )

    plan = publication["result"]
    summary = read_json(report_dir / "summary.json")

    require(
        summary["circuit_input"]["sha256"] == sha256(source),
        "Source identity mismatch",
    )

    require(
        plan["report_sha256"]
        == verified_report["report_sha256"],
        "Report identity mismatch",
    )

    require(
        summary["compiler_summary"]["completed_count"] == 8,
        "Unexpected compiler coverage",
    )

    require(
        summary["physical_summary"]["scenario_count"] == 4,
        "Unexpected physical scenario coverage",
    )

    require(
        plan["run_count"] == 14,
        "Unexpected publication run count",
    )

    print(f"PASS: {name} workflow verified.", flush=True)

    return {
        "case": name,
        "source_sha256": sha256(source),
        "configuration_sha256": sha256(local_config),
        "workflow_snapshot_sha256": (
            verified_report["workflow_snapshot_sha256"]
        ),
        "report_sha256": plan["report_sha256"],
        "plan_sha256": plan["plan_sha256"],
        "compiler_summary": summary["compiler_summary"],
        "logical_summary": summary["logical_summary"],
        "physical_summary": summary["physical_summary"],
        "report_artifact_count": (
            plan["report_artifact_count"]
        ),
        "planned_runs": plan["run_count"],
        "planned_run_artifacts": (
            plan["total_run_artifact_count"]
        ),
    }


def run_case_studies(
    output_dir,
    selection="all",
    figures=True,
):
    require(
        selection in {"all", "generic", "arithmetic", "ecc"},
        "Unsupported case study selection",
    )

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=False)

    results = []

    for name, directory, source, config in prepare_cases(
        output_dir,
        selection,
    ):
        result = run_case(
            name,
            directory,
            source,
            config,
            figures,
        )

        result["report_directory"] = str(
            (directory / "scientific_report").relative_to(
                output_dir
            )
        )

        results.append(result)

    summary = {
        "schema_version": 1,
        "selection": selection,
        "include_figures": figures,
        "workflow_count": len(results),
        "completed_compiler_configurations": sum(
            r["compiler_summary"]["completed_count"]
            for r in results
        ),
        "planned_mlflow_runs": sum(
            r["planned_runs"] for r in results
        ),
        "planned_mlflow_run_artifacts": sum(
            r["planned_run_artifacts"] for r in results
        ),
        "mlflow_publication_performed": False,
        "cases": results,
    }

    write_json(
        output_dir / "case_studies_summary.json",
        summary,
    )

    print("\n=== CASE STUDIES COMPLETED ===")
    print(json.dumps(summary, indent=2))

    return summary


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
    )

    parser.add_argument(
        "--case",
        choices=["all", "generic", "arithmetic", "ecc"],
        default="all",
    )

    parser.add_argument(
        "--no-figures",
        action="store_true",
    )

    args = parser.parse_args()

    run_case_studies(
        args.output_dir,
        selection=args.case,
        figures=not args.no_figures,
    )


if __name__ == "__main__":
    main()
