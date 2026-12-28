"""Deterministic scientific reports from verified QARW snapshots."""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import re

from dataclasses import dataclass, field, replace
from pathlib import Path

from .comparisons import (
    STRUCTURAL_METRICS,
    TIMING_METRICS,
)

from .physical_resources import (
    _canonical_json,
    _digest,
)

from .requests import (
    _unique_json_object,
    _reject_json_constant,
)

from .snapshots import (
    VerifiedWorkflowSnapshot,
    load_workflow_snapshot,
    verify_workflow_snapshot,
)

from .workflow_analysis import PHYSICAL_METRICS


REPORT_SCHEMA_VERSION = 1

MANIFEST_NAME = "report_manifest.json"

LOGICAL_METRICS = (
    "logical_qubits",
    "t_count",
    "t_depth",
    "clifford_count",
    "magic_states",
)


def _json_bytes(value) -> bytes:
    return (
        json.dumps(
            value,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        ) + "\n"
    ).encode("utf-8")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _csv_cell(value):
    if value is None:
        return ""

    if isinstance(value, bool):
        return "true" if value else "false"

    if isinstance(value, (dict, list, tuple)):
        return _canonical_json(value)

    if isinstance(value, str):
        # Protect spreadsheet applications against
        # interpreting supplied text as a formula.
        stripped = value.lstrip()

        if (
            stripped.startswith(("=", "+", "-", "@"))
            or value.startswith(("\t", "\r", "\n"))
        ):
            return "'" + value

    return value


def _csv_bytes(fields, rows) -> bytes:
    stream = io.StringIO(newline="")

    writer = csv.DictWriter(
        stream,
        fieldnames=fields,
        lineterminator="\n",
    )

    writer.writeheader()

    for row in rows:
        writer.writerow({
            field: _csv_cell(row.get(field))
            for field in fields
        })

    return stream.getvalue().encode("utf-8")


def _read_json(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=_unique_json_object,
        parse_constant=_reject_json_constant,
    )


def _validated_snapshot(snapshot):
    if not isinstance(
        snapshot,
        VerifiedWorkflowSnapshot,
    ):
        raise TypeError(
            "Expected a VerifiedWorkflowSnapshot"
        )

    if type(snapshot.source_file_verified) is not bool:
        raise ValueError(
            "Invalid source verification status"
        )

    verified = verify_workflow_snapshot(
        snapshot.payload
    )

    if (
        verified.snapshot_sha256
        != snapshot.snapshot_sha256
    ):
        raise ValueError(
            "Workflow snapshot identity mismatch"
        )

    if (
        _canonical_json(verified.analysis)
        != _canonical_json(snapshot.analysis)
    ):
        raise ValueError(
            "Workflow snapshot analysis mismatch"
        )

    # Retain the source-file verification recorded
    # during the original snapshot admission.
    return replace(
        verified,
        source_file_verified=(
            snapshot.source_file_verified
        ),
    )


def _summary(snapshot):
    analysis = snapshot.analysis
    payload = snapshot.payload

    compiler = analysis["compiler_analysis"]
    logical = analysis["logical_resource_report"]
    physical = analysis["physical_analysis"]

    compiler_summary = None

    if compiler is not None:
        if compiler["analysis_kind"] == (
            "single_compiler_profile"
        ):
            compiler_summary = {
                "configuration_count": 1,
                "completed_count": 1,
                "failed_count": 0,
                "numerical_comparison_count": 0,
            }
        else:
            compiler_summary = compiler["summary"]

    logical_summary = None

    if logical is not None:
        logical_summary = {
            name: logical["resources"][name]
            for name in LOGICAL_METRICS
        }

    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "analysis_kind": "qarw_scientific_report_summary",
        "workflow_snapshot_sha256": (
            snapshot.snapshot_sha256
        ),
        "workflow_kind": payload["command"],
        "workflow_status": payload["status"],
        "circuit_input": payload["circuit_input"],
        "compiler_summary": compiler_summary,
        "logical_summary": logical_summary,
        "physical_summary": (
            physical["summary"]
            if physical is not None
            else None
        ),
        "source_verification": snapshot.verification,
        "cross_resource_level_comparisons_performed": False,
    }


def _compiler_artifacts(compiler):
    fields = [
        "configuration_index",
        "configuration_id",
        "status",
        "optimization_level",
        "basis_gates",
        "seed_transpiler",
        "top_n",
        "topology",
        "initial_layout",
        *STRUCTURAL_METRICS,
        *TIMING_METRICS,
        "error_type",
        "error_message",
    ]

    rows = []

    for run in compiler["run_metrics"]:
        configuration = run["configuration"]
        error = run["error"] or {}

        rows.append({
            "configuration_index": (
                run["configuration_index"]
            ),
            "configuration_id": (
                run["configuration_id"]
            ),
            "status": run["status"],
            **configuration,
            **(run["structural_metrics"] or {}),
            **(run["timing_metrics"] or {}),
            "error_type": error.get("type"),
            "error_message": error.get("message"),
        })

    comparison_fields = [
        "comparison_dimension",
        "left_configuration_id",
        "right_configuration_id",
        "left_value",
        "right_value",
        "status",
        "numerical_comparison_performed",
        "timing_comparison_performed",
        "metric",
        "left",
        "right",
        "delta",
        "relative_change_pct",
    ]

    comparison_rows = []

    for comparison in compiler.get(
        "matched_comparisons",
        [],
    ):
        base = {
            key: value
            for key, value in comparison.items()
            if key != "metrics"
        }

        if comparison["metrics"]:
            for name, metrics in sorted(
                comparison["metrics"].items()
            ):
                comparison_rows.append({
                    **base,
                    "metric": name,
                    **metrics,
                })
        else:
            comparison_rows.append(base)

    return {
        "compiler_runs.csv": _csv_bytes(
            fields,
            rows,
        ),
        "compiler_comparisons.csv": _csv_bytes(
            comparison_fields,
            comparison_rows,
        ),
    }


def _logical_artifacts(logical):
    resources = logical["resources"]

    rows = [
        {
            "metric": name,
            "value": resources[name],
            "resource_level": "logical",
        }
        for name in LOGICAL_METRICS
    ]

    gates = [
        {
            "gate": name,
            "count": value,
        }
        for name, value in sorted(
            resources["gate_counts"].items()
        )
    ]

    return {
        "logical_resources.csv": _csv_bytes(
            ("metric", "value", "resource_level"),
            rows,
        ),
        "logical_gate_counts.csv": _csv_bytes(
            ("gate", "count"),
            gates,
        ),
    }


def _physical_artifacts(
    physical,
    raw_physical,
):
    scenario_rows = physical[
        "scenario_metrics"
    ]

    assumption_fields = sorted(
        scenario_rows[0]["assumptions"]
    )

    fields = [
        "scenario_index",
        "scenario_id",
        "status",
        "reason_code",
        "reason",
        *assumption_fields,
        *PHYSICAL_METRICS,
        "diagnostic_magic_failure_union_term",
        "diagnostic_remaining_patch_failure_budget",
        "diagnostic_residual_magic_error_ceiling_exclusive",
    ]

    rows = []

    for scenario, raw in zip(
        scenario_rows,
        raw_physical["scenarios"],
    ):
        model = raw["model_result"]

        rows.append({
            "scenario_index": scenario["scenario_index"],
            "scenario_id": scenario["scenario_id"],
            "status": scenario["status"],
            "reason_code": scenario["reason_code"],
            "reason": scenario["reason"],
            **scenario["assumptions"],
            **(scenario["physical_metrics"] or {}),
            "diagnostic_magic_failure_union_term": (
                model["magic_failure_union_term"]
            ),
            "diagnostic_remaining_patch_failure_budget": (
                model["remaining_patch_failure_budget"]
            ),
            "diagnostic_residual_magic_error_ceiling_exclusive": (
                model[
                    "residual_magic_error_ceiling_exclusive"
                ]
            ),
        })

    comparison_fields = [
        "left_scenario_index",
        "right_scenario_index",
        "left_scenario_id",
        "right_scenario_id",
        "left_status",
        "right_status",
        "left_reason_code",
        "right_reason_code",
        "changed_assumption_count",
        "changed_assumptions",
        "comparison_dimension",
        "status",
        "numerical_comparison_performed",
        "actual_hardware_comparison_performed",
        "metric",
        "unit",
        "left",
        "right",
        "delta",
        "relative_change_pct",
        "relative_change_status",
    ]

    comparisons = []

    for pair in physical["pairwise_assessments"]:
        base = {
            key: value
            for key, value in pair.items()
            if key != "metrics"
        }

        if pair["metrics"]:
            for name, metrics in sorted(
                pair["metrics"].items()
            ):
                comparisons.append({
                    **base,
                    "metric": name,
                    **metrics,
                })
        else:
            # Preserve the assessment, but do not
            # invent a metric for infeasible scenarios.
            comparisons.append(base)

    return {
        "physical_scenarios.csv": _csv_bytes(
            fields,
            rows,
        ),
        "physical_comparisons.csv": _csv_bytes(
            comparison_fields,
            comparisons,
        ),
    }


def _markdown_cell(value):
    if value is None:
        return "Not available"

    if isinstance(value, float):
        value = format(value, ".8g")

    value = html.escape(str(value))

    return (
        value.replace("|", "\\|")
        .replace("`", "\\`")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def _table(headers, rows):
    return [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(
            "---" for _ in headers
        ) + " |",
        *[
            "| " + " | ".join(
                _markdown_cell(value)
                for value in row
            ) + " |"
            for row in rows
        ],
    ]


def _scientific_report(snapshot, summary):
    analysis = snapshot.analysis

    compiler = analysis["compiler_analysis"]
    logical = analysis["logical_resource_report"]
    physical = analysis["physical_analysis"]

    source = summary["circuit_input"]

    lines = [
        "# QARW Scientific Resource Report",
        "",
        "## Workflow provenance",
        "",
        f"- Snapshot SHA-256: `{snapshot.snapshot_sha256}`",
        f"- Workflow: {summary['workflow_kind']}",
        f"- Status: {summary['workflow_status']}",
        f"- Circuit file: {_markdown_cell(source['filename'])}",
        f"- Circuit format: {source['format']}",
        f"- Source SHA-256: `{source['sha256']}`",
        f"- Source byte count: {source['byte_count']}",
        (
            "- Source verification scope: "
            + snapshot.verification[
                "source_verification_scope"
            ]
        ),
        "",
        "Original compiler observations are preserved. "
        "No circuit or compiler execution was repeated "
        "during report generation.",
        "",
        "## Compiler profiling",
        "",
    ]

    if compiler is None:
        lines.extend([
            "Compiler profiling was not requested.",
            "",
        ])
    else:
        compiler_summary = summary["compiler_summary"]

        lines.extend([
            f"- Configurations: {compiler_summary['configuration_count']}",
            f"- Completed: {compiler_summary['completed_count']}",
            f"- Failed: {compiler_summary['failed_count']}",
            (
                "- Authorized structural comparisons: "
                f"{compiler_summary['numerical_comparison_count']}"
            ),
            "",
        ])

        rows = []

        for run in compiler["run_metrics"]:
            config = run["configuration"]

            structural = run["structural_metrics"] or {}

            timing = run["timing_metrics"] or {}

            rows.append([
                run["configuration_index"] + 1,
                config["optimization_level"],
                config["seed_transpiler"],
                run["status"],
                structural.get("depth"),
                structural.get("operation_count"),
                structural.get("two_qubit_gate_count"),
                timing.get("compilation_wall_time_s"),
            ])

        lines.extend(_table(
            [
                "Run",
                "Optimization",
                "Seed",
                "Status",
                "Depth",
                "Operations",
                "Two-qubit gates",
                "Compiler wall time (s)",
            ],
            rows,
        ))

        lines.extend([
            "",
            "Compiler wall time is not quantum circuit "
            "execution runtime. Timing improvement "
            "comparisons are not performed.",
            "",
        ])

    lines.extend([
        "## Logical resource estimation",
        "",
    ])

    if logical is None:
        lines.extend([
            "Logical estimation was not requested.",
            "",
        ])
    else:
        lines.extend(_table(
            ["Metric", "Value"],
            [
                [
                    name,
                    logical["resources"][name],
                ]
                for name in LOGICAL_METRICS
            ],
        ))

        lines.extend([
            "",
            "Logical resources describe the supplied "
            "supported circuit implementation.",
            "T-depth is dependency-aware and is not "
            "globally optimized.",
            "",
        ])

    lines.extend([
        "## Conditional physical resource scenarios",
        "",
    ])

    if physical is None:
        lines.extend([
            "Physical estimation was not requested.",
            "",
        ])
    else:
        counts = physical["summary"]

        lines.extend([
            f"- Scenarios: {counts['scenario_count']}",
            f"- Feasible: {counts['feasible_count']}",
            f"- Infeasible: {counts['infeasible_count']}",
            (
                "- Pairwise assessments: "
                f"{counts['pairwise_assessment_count']}"
            ),
            (
                "- Authorized model contrasts: "
                f"{counts['numerical_comparison_count']}"
            ),
            "",
        ])

        rows = []

        for scenario in physical["scenario_metrics"]:
            assumptions = scenario["assumptions"]

            metrics = scenario["physical_metrics"] or {}

            rows.append([
                scenario["scenario_index"] + 1,
                assumptions["physical_error_rate"],
                assumptions["factories"],
                scenario["status"],
                metrics.get("code_distance"),
                metrics.get("total_physical_qubits"),
                metrics.get("serial_runtime_s"),
                scenario["reason_code"],
            ])

        lines.extend(_table(
            [
                "Scenario",
                "Physical error rate",
                "Configured factories",
                "Status",
                "Code distance",
                "Modeled physical qubits",
                "Modeled runtime (s)",
                "Diagnostic",
            ],
            rows,
        ))

        lines.extend([
            "",
            "### Authorized physical contrasts",
            "",
            "Differences are oriented from left to right "
            "in declared scenario order.",
            "",
        ])

        rows = []

        for pair in physical["pairwise_assessments"]:
            if not pair["numerical_comparison_performed"]:
                continue

            qubits = pair["metrics"][
                "total_physical_qubits"
            ]

            runtime = pair["metrics"][
                "serial_runtime_s"
            ]

            rows.append([
                pair["left_scenario_index"] + 1,
                pair["right_scenario_index"] + 1,
                pair["comparison_dimension"],
                qubits["delta"],
                qubits["relative_change_pct"],
                runtime["delta"],
                runtime["relative_change_pct"],
            ])

        if rows:
            lines.extend(_table(
                [
                    "Left",
                    "Right",
                    "Changed assumption",
                    "Physical qubit difference",
                    "Qubit change (%)",
                    "Runtime difference (s)",
                    "Runtime change (%)",
                ],
                rows,
            ))
        else:
            lines.append(
                "No numerical physical contrasts "
                "were authorized."
            )

        lines.extend([
            "",
            "Multiple-assumption changes remain contextual. "
            "Infeasible scenarios retain diagnostics without "
            "fabricated physical resource values.",
            "",
        ])

    lines.extend([
        "## Methodological limitations",
        "",
        "- Compiler, logical and physical resource levels "
        "have distinct metric semantics.",
        "- No cross-resource-level numerical comparisons "
        "or cross-workload rankings are established.",
        "- Physical projections use a conditional serial "
        "surface-code model, not measured hardware performance.",
        "- No physical hardware execution, calibrated schedule "
        "or arbitrary rotation synthesis is established.",
        "- Snapshot identities establish content identity, "
        "not independent authentication of the original source.",
        "",
    ])

    return ("\n".join(lines) + "\n").encode("utf-8")


def build_scientific_report_artifacts(
    snapshot: VerifiedWorkflowSnapshot,
    *,
    include_figures: bool = False,
) -> dict[str, bytes]:
    """Build deterministic textual artifacts in memory."""

    if type(include_figures) is not bool:
        raise ValueError(
            "include_figures must be a boolean"
        )

    snapshot = _validated_snapshot(snapshot)

    payload = snapshot.payload
    analysis = snapshot.analysis

    summary = _summary(snapshot)

    artifacts = {
        "workflow_result.json": _json_bytes(
            payload
        ),
        "workflow_analysis.json": _json_bytes(
            analysis
        ),
        "snapshot_verification.json": _json_bytes(
            snapshot.verification
        ),
        "summary.json": _json_bytes(
            summary
        ),
        "scientific_report.md": _scientific_report(
            snapshot,
            summary,
        ),
    }

    compiler = analysis["compiler_analysis"]
    logical = analysis["logical_resource_report"]
    physical = analysis["physical_analysis"]

    if compiler is not None:
        artifacts.update(
            _compiler_artifacts(compiler)
        )

    if logical is not None:
        artifacts.update(
            _logical_artifacts(logical)
        )

    if physical is not None:
        resources = (
            payload["result"]
            if payload["command"] == "resources"
            else payload["resources"]
        )

        artifacts.update(
            _physical_artifacts(
                physical,
                resources["physical"],
            )
        )

    if include_figures:
        from .scientific_figures import (
            build_scientific_figures,
        )

        figures = build_scientific_figures(
            snapshot
        )

        artifacts.update(figures)

        lines = [
            "",
            "## Scientific figures",
            "",
            "Figures preserve the existing comparison "
            "policy. Displayed subsets are selected in "
            "declared order and documented in figure metadata.",
            "",
        ]

        for name in sorted(figures):
            if name.endswith(".png"):
                lines.append(
                    f"- [{name}]({name})"
                )

        lines.append("")
        lines.append(
            "See [figure metadata](figure_metadata.json)."
        )

        artifacts["scientific_report.md"] += (
            "\n".join(lines) + "\n"
        ).encode("utf-8")

    return dict(sorted(artifacts.items()))


def _build_manifest(
    snapshot,
    artifacts,
    *,
    include_figures=False,
):
    body = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "analysis_kind": "qarw_scientific_report_manifest",
        "workflow_snapshot_sha256": (
            snapshot.snapshot_sha256
        ),
        "include_figures": include_figures,
        "artifacts": {
            name: {
                "sha256": _sha256(data),
                "byte_count": len(data),
            }
            for name, data in sorted(
                artifacts.items()
            )
        },
    }

    return {
        **body,
        "report_sha256": _digest(body),
    }


@dataclass(frozen=True)
class ScientificReportBundle:
    """Verified scientific report directory."""

    directory: Path
    source_file_reverified: bool

    _manifest_json: str = field(repr=False)

    @property
    def manifest(self) -> dict:
        return json.loads(
            self._manifest_json
        )

    @property
    def report_sha256(self) -> str:
        return self.manifest["report_sha256"]

    @property
    def snapshot_sha256(self) -> str:
        return self.manifest[
            "workflow_snapshot_sha256"
        ]

    @property
    def artifact_count(self) -> int:
        return len(
            self.manifest["artifacts"]
        )


def verify_scientific_report(
    directory,
    *,
    source_path=None,
) -> ScientificReportBundle:
    """
    Verify artifact hashes and reproduce the textual
    artifacts from the admitted workflow snapshot.
    """

    directory = Path(directory)

    if (
        not directory.is_dir()
        or directory.is_symlink()
    ):
        raise ValueError(
            "Invalid scientific report directory"
        )

    manifest_path = directory / MANIFEST_NAME

    if (
        not manifest_path.is_file()
        or manifest_path.is_symlink()
    ):
        raise ValueError(
            "Missing or invalid report manifest"
        )

    manifest = _read_json(manifest_path)

    if (
        not isinstance(manifest, dict)
        or type(manifest.get("schema_version")) is not int
        or manifest["schema_version"] != REPORT_SCHEMA_VERSION
        or manifest.get("analysis_kind")
        != "qarw_scientific_report_manifest"
        or type(manifest.get("include_figures")) is not bool
    ):
        raise ValueError(
            "Unsupported scientific report manifest"
        )

    entries = manifest.get("artifacts")

    if not isinstance(entries, dict) or not entries:
        raise ValueError(
            "Invalid report artifact manifest"
        )

    for name in entries:
        if (
            re.fullmatch(
                r"[a-z0-9_]+\.(json|csv|md|png)",
                name,
            ) is None
            or name == MANIFEST_NAME
        ):
            raise ValueError(
                f"Unsafe report artifact name: {name}"
            )

    expected_names = set(entries) | {
        MANIFEST_NAME,
    }

    actual_names = {
        path.name
        for path in directory.iterdir()
    }

    if actual_names != expected_names:
        raise ValueError(
            "Report artifact coverage mismatch"
        )

    actual = {}

    for name, record in entries.items():
        path = directory / name

        if (
            not path.is_file()
            or path.is_symlink()
        ):
            raise ValueError(
                f"Invalid report artifact: {name}"
            )

        data = path.read_bytes()

        expected = {
            "sha256": _sha256(data),
            "byte_count": len(data),
        }

        if _canonical_json(record) != _canonical_json(expected):
            raise ValueError(
                f"Report artifact hash mismatch: {name}"
            )

        actual[name] = data

    body = dict(manifest)

    report_sha256 = body.pop(
        "report_sha256",
        None,
    )

    if report_sha256 != _digest(body):
        raise ValueError(
            "Report manifest identity mismatch"
        )

    snapshot = load_workflow_snapshot(
        directory / "workflow_result.json",
        source_path=source_path,
    )

    independently_verified = (
        snapshot.source_file_verified
    )

    recorded = _read_json(
        directory / "snapshot_verification.json"
    )

    if (
        not isinstance(recorded, dict)
        or type(recorded.get("source_file_verified"))
        is not bool
    ):
        raise ValueError(
            "Invalid recorded source verification"
        )

    snapshot = replace(
        snapshot,
        source_file_verified=recorded[
            "source_file_verified"
        ],
    )

    expected = build_scientific_report_artifacts(
        snapshot,
        include_figures=manifest["include_figures"],
    )

    if set(expected) != set(actual):
        raise ValueError(
            "Unexpected scientific report artifact set"
        )

    for name, data in expected.items():
        if actual[name] != data:
            raise ValueError(
                f"Scientific report content mismatch: {name}"
            )

    expected_manifest = _build_manifest(
        snapshot,
        expected,
        include_figures=manifest["include_figures"],
    )

    if (
        _canonical_json(expected_manifest)
        != _canonical_json(manifest)
    ):
        raise ValueError(
            "Scientific report manifest mismatch"
        )

    return ScientificReportBundle(
        directory=directory,
        source_file_reverified=independently_verified,
        _manifest_json=_canonical_json(manifest),
    )


def export_scientific_report(
    snapshot: VerifiedWorkflowSnapshot,
    directory,
    *,
    include_figures: bool = False,
) -> ScientificReportBundle:
    """
    Write a new scientific report directory.

    Existing directories and files are never overwritten.
    The manifest is written after all research artifacts.
    """

    artifacts = build_scientific_report_artifacts(
        snapshot,
        include_figures=include_figures,
    )

    manifest = _build_manifest(
        snapshot,
        artifacts,
        include_figures=include_figures,
    )

    directory = Path(directory)

    directory.mkdir(
        parents=False,
        exist_ok=False,
    )

    created = []

    try:
        for name, data in (
            *artifacts.items(),
            (
                MANIFEST_NAME,
                _json_bytes(manifest),
            ),
        ):
            destination = directory / name

            with destination.open("xb") as handle:
                created.append(destination)
                handle.write(data)

        return verify_scientific_report(
            directory
        )

    except BaseException:
        for path in reversed(created):
            path.unlink(missing_ok=True)

        try:
            directory.rmdir()
        except OSError:
            pass

        raise
