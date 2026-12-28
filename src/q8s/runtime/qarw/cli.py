"""Command-line interface for the unified QARW workflow."""

import argparse
import json
import os
import sys
import tempfile

from importlib.metadata import version
from pathlib import Path

from .comparisons import analyze_profiling_study
from .inputs import load_circuit
from .requests import run_profiling_request

from .workflow import (
    load_workflow_request,
    run_workflow_request,
)


from .report_cli import (
    REPORTING_COMMANDS,
    add_reporting_commands,
    execute_reporting_command,
)


def build_parser():
    """Construct the QARW argument parser."""

    parser = argparse.ArgumentParser(
        prog="qarw",
        description=(
            "Unified quantum circuit and compiler "
            "resource profiling"
        ),
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"qarw {version('q8s.runtime')}",
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    descriptions = {
        "validate": (
            "Validate circuit and workflow configuration"
        ),
        "profile": (
            "Run a single compiler profiling configuration"
        ),
        "study": (
            "Run and analyze a compiler configuration study"
        ),
        "resources": (
            "Estimate logical and physical resources"
        ),
    }

    for name, description in descriptions.items():
        command = commands.add_parser(
            name,
            help=description,
            description=description,
        )

        command.add_argument(
            "--circuit",
            required=True,
            type=Path,
            help="OpenQASM 2 or QPY circuit file",
        )

        command.add_argument(
            "--config",
            required=True,
            type=Path,
            help="Versioned JSON workflow request",
        )

        command.add_argument(
            "--output",
            default="-",
            help=(
                "JSON output path, or '-' for "
                "standard output; existing files "
                "are never overwritten"
            ),
        )

    add_reporting_commands(commands)

    return parser


def _validate_output_path(output):
    if output == "-":
        return

    destination = Path(output)

    if destination.exists() or destination.is_symlink():
        raise FileExistsError(
            f"Output already exists: {destination}"
        )

    if not destination.parent.is_dir():
        raise FileNotFoundError(
            f"Output directory does not exist: "
            f"{destination.parent}"
        )


def _write_json(payload, output):
    """Publish JSON without replacing an existing file."""

    serialized = json.dumps(
        payload,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    ) + "\n"

    if output == "-":
        sys.stdout.write(serialized)
        return

    _validate_output_path(output)

    destination = Path(output)

    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)

            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())

        # Publish the completed file without overwriting
        # a destination created after the preflight check.
        os.link(
            temporary_path,
            destination,
        )

    finally:
        if temporary_path is not None:
            temporary_path.unlink(
                missing_ok=True
            )


def _validate_circuit_compatibility(
    circuit,
    request,
):
    """
    Check basic circuit/configuration compatibility.

    This does not invoke Qiskit compilation or establish
    that all requested gates can be transpiled.
    """

    issues = []

    for index, configuration in enumerate(
        request.configurations
    ):
        topology = configuration.topology

        if (
            topology is not None
            and circuit.num_qubits > topology.num_qubits
        ):
            issues.append({
                "configuration_index": index,
                "reason": "topology_capacity_exceeded",
                "message": (
                    "Circuit exceeds topology qubit capacity"
                ),
            })

        layout = configuration.initial_layout

        if (
            layout is not None
            and len(layout) != circuit.num_qubits
        ):
            issues.append({
                "configuration_index": index,
                "reason": "initial_layout_length_mismatch",
                "message": (
                    "Initial layout must map every input qubit"
                ),
            })

    validation = {
        "configuration_count": len(
            request.configurations
        ),
        "validation_scope": (
            "file_loading_configuration_and_basic_"
            "topology_compatibility"
        ),
        "compilation_performed": False,
        "compatibility_issues": issues,
    }

    if request.resources is not None:
        validation.update({
            "validation_scope": (
                "file_loading_configuration_and_basic_"
                "topology_and_resource_compatibility"
            ),
            "resource_configuration_present": True,
            "resource_estimation_performed": False,
            "logical_gate_compatibility_checked": False,
            "physical_scenario_count": len(
                request.resources.physical_scenarios
            ),
        })

        if circuit.num_qubits < 1:
            issues.append({
                "configuration_index": None,
                "reason": "logical_qubit_count_zero",
                "message": (
                    "Resource estimation requires "
                    "at least one qubit"
                ),
            })

    return validation


def _execute_command(args):
    """Execute one CLI operation and construct its result."""

    _validate_output_path(args.output)

    if args.command in REPORTING_COMMANDS:
        return execute_reporting_command(args)

    request = load_workflow_request(
        args.config
    )

    if (
        args.command != "validate"
        and request.kind != args.command
    ):
        raise ValueError(
            f"Command '{args.command}' requires a "
            f"'{args.command}' configuration; "
            f"received '{request.kind}'"
        )

    source = load_circuit(
        args.circuit
    )

    payload = {
        "schema_version": 1,
        "command": args.command,
        "status": None,
        "circuit_input": source.to_dict(),
        "request": request.to_dict(),
        "execution_performed": False,
        "result": None,
        "analysis": None,
    }

    if args.command == "validate":
        validation = _validate_circuit_compatibility(
            source.circuit,
            request,
        )

        payload["result"] = validation

        if validation["compatibility_issues"]:
            payload["status"] = "invalid"
            return payload, 1

        payload["status"] = "validated"

        return payload, 0

    if request.resources is not None:
        workflow = run_workflow_request(
            source.circuit,
            request,
        )

        resources = workflow.resources.to_dict()

        if args.command == "resources":
            payload["result"] = resources
            payload["status"] = "completed"

            return payload, 0

        payload["resources"] = resources
        result = workflow.profiling

    else:
        result = run_profiling_request(
            source.circuit,
            request.profiling,
        )

    payload["result"] = result.to_dict()

    if args.command == "profile":
        payload["status"] = "completed"

        return payload, 0

    payload["analysis"] = analyze_profiling_study(
        result
    )

    summary = result.summary

    if summary["failed_count"]:
        payload["status"] = (
            "completed_with_failures"
            if summary["completed_count"]
            else "failed"
        )

        return payload, 3

    payload["status"] = "completed"

    return payload, 0


def main(argv=None):
    """Run the CLI and return an integer exit status."""

    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        payload, exit_status = _execute_command(
            args
        )

        _write_json(
            payload,
            args.output,
        )

        if args.output != "-":
            print(
                f"QARW results written to: {args.output}",
                file=sys.stderr,
            )

        return exit_status

    except KeyboardInterrupt:
        print(
            "qarw: operation interrupted",
            file=sys.stderr,
        )
        return 130

    except Exception as error:
        print(
            f"qarw: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
