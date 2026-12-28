"""CLI integration for verified QARW scientific reports."""

from pathlib import Path

from .snapshots import load_workflow_snapshot

from .reporting import (
    export_scientific_report,
    verify_scientific_report,
)

from .mlflow_plan import (
    DEFAULT_EXPERIMENT_NAME,
    build_mlflow_publication_plan,
    summarize_mlflow_publication_plan,
)

from .mlflow_publication import (
    publish_mlflow_plan,
    verify_published_mlflow_plan,
)


REPORTING_COMMANDS = frozenset({
    "report",
    "verify-report",
    "mlflow",
})


def _add_output_argument(parser):
    parser.add_argument(
        "--output",
        default="-",
        help=(
            "JSON output path, or '-' for standard "
            "output; existing files are never overwritten"
        ),
    )


def add_reporting_commands(commands):
    """Register reporting and publication subcommands."""

    report = commands.add_parser(
        "report",
        help="Generate a verified scientific report",
    )

    report.add_argument(
        "--result",
        required=True,
        type=Path,
        help="Existing QARW workflow result JSON",
    )

    report.add_argument(
        "--report-dir",
        required=True,
        type=Path,
        help="New scientific report directory",
    )

    report.add_argument(
        "--source",
        type=Path,
        help="Original circuit file for byte verification",
    )

    report.add_argument(
        "--figures",
        action="store_true",
        help="Include scientific PNG visualizations",
    )

    _add_output_argument(report)

    verify = commands.add_parser(
        "verify-report",
        help="Verify an existing scientific report",
    )

    verify.add_argument(
        "--report-dir",
        required=True,
        type=Path,
        help="Existing scientific report directory",
    )

    verify.add_argument(
        "--source",
        type=Path,
        help="Original circuit file for independent verification",
    )

    _add_output_argument(verify)

    mlflow = commands.add_parser(
        "mlflow",
        help="Plan, publish or verify an MLflow research snapshot",
    )

    mlflow.add_argument(
        "--report-dir",
        required=True,
        type=Path,
        help="Verified scientific report directory",
    )

    mlflow.add_argument(
        "--experiment-name",
        default=DEFAULT_EXPERIMENT_NAME,
        help="Destination MLflow experiment",
    )

    mlflow.add_argument(
        "--tracking-uri",
        help="Explicit tracking URI for publication or verification",
    )

    mlflow.add_argument(
        "--expected-plan-sha256",
        help="Require a specific reviewed publication plan identity",
    )

    mode = mlflow.add_mutually_exclusive_group(
        required=True
    )

    mode.add_argument(
        "--plan-only",
        action="store_true",
        help="Build and verify a plan without connecting to MLflow",
    )

    mode.add_argument(
        "--publish",
        action="store_true",
        help="Explicitly publish missing verified observations",
    )

    mode.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify existing MLflow publication without modifying it",
    )

    _add_output_argument(mlflow)


def _validate_report_output_scope(args):
    """Prevent operational outputs modifying report contents."""

    if args.output == "-":
        return

    output = Path(args.output).resolve()

    report = args.report_dir.resolve()

    if output.is_relative_to(report):
        raise ValueError(
            "CLI output must be outside the scientific "
            "report directory"
        )


def _report_result(bundle):
    manifest = bundle.manifest

    return {
        "report_directory": str(bundle.directory),
        "report_sha256": bundle.report_sha256,
        "workflow_snapshot_sha256": (
            bundle.snapshot_sha256
        ),
        "artifact_count": bundle.artifact_count,
        "include_figures": manifest["include_figures"],
        "source_file_reverified": (
            bundle.source_file_reverified
        ),
    }


def _execute_report(args):
    snapshot = load_workflow_snapshot(
        args.result,
        source_path=args.source,
    )

    bundle = export_scientific_report(
        snapshot,
        args.report_dir,
        include_figures=args.figures,
    )

    if args.source is not None:
        bundle = verify_scientific_report(
            args.report_dir,
            source_path=args.source,
        )

    return {
        "schema_version": 1,
        "command": "report",
        "status": "completed",
        "execution_performed": False,
        "compiler_execution_repeated": False,
        "result": _report_result(bundle),
    }, 0


def _execute_verify_report(args):
    bundle = verify_scientific_report(
        args.report_dir,
        source_path=args.source,
    )

    return {
        "schema_version": 1,
        "command": "verify-report",
        "status": "verified",
        "execution_performed": False,
        "compiler_execution_repeated": False,
        "result": _report_result(bundle),
    }, 0


def _validate_expected_plan(expected, plan):
    if expected is None:
        return

    if (
        len(expected) != 64
        or any(
            char not in "0123456789abcdef"
            for char in expected
        )
    ):
        raise ValueError(
            "Invalid expected publication plan SHA-256"
        )

    if expected != plan["plan_sha256"]:
        raise ValueError(
            "Publication plan does not match the "
            "expected SHA-256 identity"
        )


def _execute_mlflow(args):
    if args.plan_only:
        if args.tracking_uri is not None:
            raise ValueError(
                "--tracking-uri is not required "
                "or accepted in offline plan-only mode"
            )

    elif (
        args.tracking_uri is None
        or not args.tracking_uri.strip()
    ):
        raise ValueError(
            "--tracking-uri is required for publication "
            "or read-only MLflow verification"
        )

    plan = build_mlflow_publication_plan(
        args.report_dir,
        experiment_name=args.experiment_name,
    )

    _validate_expected_plan(
        args.expected_plan_sha256,
        plan,
    )

    if args.plan_only:
        mode = "plan_only"
        status = "planned"

        result = summarize_mlflow_publication_plan(
            plan
        )

    elif args.publish:
        mode = "publish"
        status = "published"

        result = publish_mlflow_plan(
            args.report_dir,
            plan,
            tracking_uri=args.tracking_uri,
        )

    else:
        mode = "verify_only"
        status = "verified"

        result = verify_published_mlflow_plan(
            args.report_dir,
            plan,
            tracking_uri=args.tracking_uri,
        )

    return {
        "schema_version": 1,
        "command": "mlflow",
        "status": status,
        "mode": mode,
        "execution_performed": False,
        "compiler_execution_repeated": False,
        "tracking_accessed": not args.plan_only,
        "publication_requested": args.publish,
        "result": result,
    }, 0


def execute_reporting_command(args):
    _validate_report_output_scope(args)

    if args.command == "report":
        return _execute_report(args)

    if args.command == "verify-report":
        return _execute_verify_report(args)

    if args.command == "mlflow":
        return _execute_mlflow(args)

    raise ValueError(
        f"Unknown reporting command: {args.command}"
    )
