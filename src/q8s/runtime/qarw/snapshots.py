"""Verified admission of completed QARW workflow reports."""

from __future__ import annotations

import hashlib
import json
import re

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from pathlib import Path
from uuid import UUID

from .comparisons import (
    _extract_run_metrics,
    analyze_profiling_study,
)

from .physical_resources import (
    _canonical_json,
    _digest,
)

from .requests import (
    _unique_json_object,
    _reject_json_constant,
)

from .study import (
    ProfileStudyResult,
    compilation_configuration_id,
    _digest as _compiler_digest,
)

from .workflow import parse_workflow_request

from .workflow_analysis import (
    verify_logical_report,
    analyze_physical_study,
)


def _require_keys(value, expected, name):
    if (
        not isinstance(value, dict)
        or set(value) != set(expected)
    ):
        raise ValueError(
            f"Invalid {name} fields"
        )


def _require_schema(value, kind):
    if (
        type(value.get("schema_version")) is not int
        or value["schema_version"] != 1
        or value.get("analysis_kind") != kind
    ):
        raise ValueError(
            f"Invalid {kind} schema"
        )


def _require_equal(left, right, message):
    if _canonical_json(left) != _canonical_json(right):
        raise ValueError(message)


def _validate_circuit_input(
    metadata,
    source_path=None,
):
    _require_keys(
        metadata,
        (
            "filename",
            "format",
            "sha256",
            "byte_count",
        ),
        "circuit input",
    )

    filename = metadata["filename"]

    if (
        not isinstance(filename, str)
        or not filename
        or filename in (".", "..")
        or "/" in filename
        or "\\" in filename
    ):
        raise ValueError(
            "Invalid source circuit filename"
        )

    formats = {
        ".qpy": "qpy",
        ".qasm": "openqasm2",
    }

    suffix = Path(filename).suffix.lower()

    if (
        suffix not in formats
        or metadata["format"] != formats[suffix]
    ):
        raise ValueError(
            "Source circuit format mismatch"
        )

    digest = metadata["sha256"]

    if (
        not isinstance(digest, str)
        or re.fullmatch(r"[0-9a-f]{64}", digest) is None
    ):
        raise ValueError(
            "Invalid source circuit SHA-256"
        )

    if (
        type(metadata["byte_count"]) is not int
        or metadata["byte_count"] < 1
    ):
        raise ValueError(
            "Invalid source circuit byte count"
        )

    if source_path is None:
        return False

    supplied = Path(source_path).read_bytes()

    if (
        len(supplied) != metadata["byte_count"]
        or hashlib.sha256(supplied).hexdigest() != digest
    ):
        raise ValueError(
            "Source circuit file provenance mismatch"
        )

    return True


def _validate_circuit_metrics(metrics):
    _require_keys(
        metrics,
        (
            "num_qubits",
            "depth",
            "operation_count",
            "gate_counts",
            "two_qubit_gate_count",
            "two_qubit_depth",
        ),
        "compiler circuit metrics",
    )

    for name in (
        "num_qubits",
        "depth",
        "operation_count",
        "two_qubit_gate_count",
        "two_qubit_depth",
    ):
        value = metrics[name]

        if type(value) is not int or value < 0:
            raise ValueError(
                f"Invalid compiler circuit metric: {name}"
            )

    counts = metrics["gate_counts"]

    if not isinstance(counts, dict) or any(
        not isinstance(name, str)
        or not name
        or type(value) is not int
        or value < 0
        for name, value in counts.items()
    ):
        raise ValueError(
            "Invalid compiler gate counts"
        )


def _validate_profile(
    profile,
    configuration,
):
    _require_keys(
        profile,
        (
            "schema_version",
            "analysis_kind",
            "configuration",
            "input_metrics",
            "output_metrics",
            "compiler_summary",
            "provenance",
        ),
        "compiler profile",
    )

    _require_schema(
        profile,
        "circuit_compilation_profile",
    )

    _require_equal(
        profile["configuration"],
        configuration.to_dict(),
        "Compiler profile configuration mismatch",
    )

    _validate_circuit_metrics(
        profile["input_metrics"]
    )

    _validate_circuit_metrics(
        profile["output_metrics"]
    )

    provenance = profile["provenance"]

    if (
        not isinstance(provenance, dict)
        or not isinstance(
            provenance.get("compilation"),
            dict,
        )
        or not isinstance(
            provenance["compilation"].get("passes"),
            list,
        )
    ):
        raise ValueError(
            "Invalid compiler provenance record"
        )

    if not isinstance(
        profile["compiler_summary"],
        dict,
    ):
        raise ValueError(
            "Invalid compiler summary"
        )


def _analyze_single_profile(
    profile,
    configuration,
):
    _validate_profile(
        profile,
        configuration,
    )

    identifier = compilation_configuration_id(
        configuration
    )

    # Reuse the existing compiler record validator.
    # This synthetic validation container is not a
    # published or independently executed study.
    study = ProfileStudyResult(
        study_id="single_profile_validation",
        configuration_plan_sha256=_compiler_digest({
            "schema_version": 1,
            "configuration_ids": [identifier],
        }),
        input_metrics=deepcopy(
            profile["input_metrics"]
        ),
        runs=({
            "configuration_index": 0,
            "configuration_id": identifier,
            "configuration": configuration.to_dict(),
            "status": "completed",
            "profile": deepcopy(profile),
            "error": None,
        },),
    )

    rows = _extract_run_metrics(study)

    return {
        "schema_version": 1,
        "analysis_kind": "single_compiler_profile",
        "configuration": deepcopy(
            profile["configuration"]
        ),
        "input_metrics": deepcopy(
            profile["input_metrics"]
        ),
        "output_metrics": deepcopy(
            profile["output_metrics"]
        ),
        "compiler_summary": deepcopy(
            profile["compiler_summary"]
        ),
        "comparison_performed": False,
        "run_metrics": rows,
    }


def _analyze_saved_study(
    payload,
    request,
):
    _require_keys(
        payload,
        (
            "schema_version",
            "analysis_kind",
            "study_id",
            "configuration_plan_sha256",
            "input_metrics",
            "summary",
            "runs",
        ),
        "compiler study",
    )

    _require_schema(
        payload,
        "compilation_profile_study",
    )

    try:
        study_id = UUID(
            payload["study_id"]
        )
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError(
            "Invalid compiler study identity"
        ) from exc

    if (
        study_id.version != 4
        or str(study_id) != payload["study_id"]
    ):
        raise ValueError(
            "Invalid compiler study identity"
        )

    _validate_circuit_metrics(
        payload["input_metrics"]
    )

    runs = payload["runs"]

    if (
        not isinstance(runs, list)
        or len(runs) != len(request.configurations)
    ):
        raise ValueError(
            "Compiler study configuration coverage mismatch"
        )

    for index, (run, configuration) in enumerate(
        zip(runs, request.configurations)
    ):
        _require_keys(
            run,
            (
                "configuration_index",
                "configuration_id",
                "configuration",
                "status",
                "profile",
                "error",
            ),
            "compiler run",
        )

        if (
            type(run["configuration_index"]) is not int
            or run["configuration_index"] != index
        ):
            raise ValueError(
                "Compiler run ordering mismatch"
            )

        _require_equal(
            run["configuration"],
            configuration.to_dict(),
            "Compiler run configuration mismatch",
        )

        if run["status"] == "completed":
            _validate_profile(
                run["profile"],
                configuration,
            )

        elif run["status"] == "failed":
            if request.profiling.on_error != "record":
                raise ValueError(
                    "Failed compiler run conflicts "
                    "with request error policy"
                )

            _require_keys(
                run["error"],
                ("type", "message"),
                "compiler run error",
            )

            if (
                not isinstance(run["error"]["type"], str)
                or not run["error"]["type"]
                or not isinstance(
                    run["error"]["message"],
                    str,
                )
            ):
                raise ValueError(
                    "Invalid compiler run error"
                )

        else:
            raise ValueError(
                "Unknown compiler run status"
            )

    study = ProfileStudyResult(
        study_id=payload["study_id"],
        configuration_plan_sha256=(
            payload["configuration_plan_sha256"]
        ),
        input_metrics=deepcopy(
            payload["input_metrics"]
        ),
        runs=tuple(deepcopy(runs)),
    )

    analysis = analyze_profiling_study(
        study
    )

    _require_equal(
        study.to_dict(),
        payload,
        "Compiler study summary mismatch",
    )

    return study, analysis


def _analyze_saved_resources(
    payload,
    request,
):
    _require_keys(
        payload,
        (
            "schema_version",
            "analysis_kind",
            "circuit_scope",
            "execution_performed",
            "logical",
            "physical",
        ),
        "resource result",
    )

    _require_schema(
        payload,
        "source_circuit_resource_estimation",
    )

    if (
        payload["circuit_scope"] != "provided_circuit"
        or payload["execution_performed"] is not False
    ):
        raise ValueError(
            "Invalid resource result scope"
        )

    logical = payload["logical"]

    verified = verify_logical_report(
        logical
    )

    _require_equal(
        verified.configuration.to_dict(),
        request.logical.to_dict(),
        "Logical resource configuration mismatch",
    )

    physical = payload["physical"]

    if not request.physical_scenarios:
        if physical is not None:
            raise ValueError(
                "Unexpected physical scenario results"
            )

        return deepcopy(logical), None

    if not isinstance(physical, dict):
        raise ValueError(
            "Missing physical scenario results"
        )

    analysis = analyze_physical_study(
        physical,
        max_scenarios=request.max_scenarios,
    )

    _require_equal(
        physical["logical_input"],
        logical,
        "Physical and logical input mismatch",
    )

    _require_equal(
        [
            scenario["assumptions"]
            for scenario in physical["scenarios"]
        ],
        [
            asdict(assumptions)
            for assumptions in request.physical_scenarios
        ],
        "Physical scenario assumptions mismatch",
    )

    return deepcopy(logical), analysis


@dataclass(frozen=True)
class VerifiedWorkflowSnapshot:
    """Immutable serialized workflow and verified analysis."""

    snapshot_sha256: str
    source_file_verified: bool

    _payload_json: str = field(repr=False)
    _analysis_json: str = field(repr=False)

    @property
    def payload(self) -> dict:
        return json.loads(
            self._payload_json
        )

    @property
    def analysis(self) -> dict:
        return json.loads(
            self._analysis_json
        )

    @property
    def verification(self) -> dict:
        return {
            "workflow_snapshot_sha256": (
                self.snapshot_sha256
            ),
            "source_file_verified": (
                self.source_file_verified
            ),
            "source_verification_scope": (
                "provided_file_bytes_verified"
                if self.source_file_verified
                else "recorded_source_metadata_only"
            ),
            "compiler_execution_repeated": False,
            "quantum_execution_performed": False,
            "physical_model_reconciliation_performed": (
                self.analysis["physical_analysis"]
                is not None
            ),
        }


def verify_workflow_snapshot(
    payload: dict,
    *,
    source_path=None,
) -> VerifiedWorkflowSnapshot:
    """
    Admit a completed CLI result without rerunning the circuit
    or its compiler configurations.
    """

    if not isinstance(payload, dict):
        raise TypeError(
            "Expected a workflow result object"
        )

    expected_fields = {
        "schema_version",
        "command",
        "status",
        "circuit_input",
        "request",
        "execution_performed",
        "result",
        "analysis",
    }

    if "resources" in payload:
        expected_fields.add("resources")

    _require_keys(
        payload,
        expected_fields,
        "workflow result",
    )

    if (
        type(payload["schema_version"]) is not int
        or payload["schema_version"] != 1
        or payload["execution_performed"] is not False
    ):
        raise ValueError(
            "Unsupported workflow result schema or scope"
        )

    request = parse_workflow_request(
        payload["request"]
    )

    _require_equal(
        payload["request"],
        request.to_dict(),
        "Noncanonical workflow request",
    )

    command = payload["command"]

    if (
        command not in ("profile", "study", "resources")
        or request.kind != command
    ):
        raise ValueError(
            "Workflow result command mismatch"
        )

    source_verified = _validate_circuit_input(
        payload["circuit_input"],
        source_path,
    )

    compiler = None
    compiler_input = None
    logical = None
    physical = None

    expected_status = "completed"

    if command == "profile":
        compiler = _analyze_single_profile(
            payload["result"],
            request.configurations[0],
        )

        compiler_input = payload["result"][
            "input_metrics"
        ]

    elif command == "study":
        study, compiler = _analyze_saved_study(
            payload["result"],
            request,
        )

        compiler_input = study.input_metrics

        _require_equal(
            payload["analysis"],
            compiler,
            "Embedded compiler analysis mismatch",
        )

        if study.summary["failed_count"]:
            expected_status = (
                "completed_with_failures"
                if study.summary["completed_count"]
                else "failed"
            )

    if command != "study" and payload["analysis"] is not None:
        raise ValueError(
            "Unexpected embedded compiler analysis"
        )

    if payload["status"] != expected_status:
        raise ValueError(
            "Workflow completion status mismatch"
        )

    if command == "resources":
        if "resources" in payload:
            raise ValueError(
                "Duplicate standalone resource result"
            )

        logical, physical = _analyze_saved_resources(
            payload["result"],
            request.resources,
        )

    elif request.resources is not None:
        if "resources" not in payload:
            raise ValueError(
                "Missing combined resource result"
            )

        logical, physical = _analyze_saved_resources(
            payload["resources"],
            request.resources,
        )

    elif "resources" in payload:
        raise ValueError(
            "Unexpected combined resource result"
        )

    if (
        compiler_input is not None
        and logical is not None
        and compiler_input["num_qubits"]
        != logical["resources"]["logical_qubits"]
    ):
        raise ValueError(
            "Compiler and logical input width mismatch"
        )

    analysis = {
        "schema_version": 1,
        "analysis_kind": "unified_workflow_analysis",
        "kind": command,
        "execution_performed": False,
        "compiler_analysis": compiler,
        "logical_resource_report": logical,
        "physical_analysis": physical,
        "cross_resource_level_comparisons_performed": False,
    }

    return VerifiedWorkflowSnapshot(
        snapshot_sha256=_digest(payload),
        source_file_verified=source_verified,
        _payload_json=_canonical_json(payload),
        _analysis_json=_canonical_json(analysis),
    )


def load_workflow_snapshot(
    path,
    *,
    source_path=None,
) -> VerifiedWorkflowSnapshot:
    """Read and verify a local completed workflow JSON file."""

    payload = json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=_unique_json_object,
        parse_constant=_reject_json_constant,
    )

    return verify_workflow_snapshot(
        payload,
        source_path=source_path,
    )
