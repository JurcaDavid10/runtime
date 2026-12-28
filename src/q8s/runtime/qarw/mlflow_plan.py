"""Deterministic publication plans for verified QARW reports.

Planning performs no MLflow operations. Exact observations
remain available in artifacts independently of scalar metric
representability in the tracking backend.
"""

from __future__ import annotations

import hashlib
import json
import math

from collections import Counter
from pathlib import Path

from .physical_resources import _canonical_json

from .reporting import verify_scientific_report

from .snapshots import (
    _unique_json_object,
    _reject_json_constant,
)


PUBLICATION_SCHEMA_VERSION = 1

DEFAULT_EXPERIMENT_NAME = (
    "QARW-Unified-Resource-Analysis"
)

MAX_SAFE_METRIC_INTEGER = (1 << 53) - 1

MAX_PARAMETER_LENGTH = 500


def _digest(value):
    return hashlib.sha256(
        _canonical_json(value).encode("utf-8")
    ).hexdigest()


def _json_bytes(value):
    return (
        json.dumps(
            value,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        ) + "\n"
    ).encode("utf-8")


def _load_json(data):
    return json.loads(
        data,
        object_pairs_hook=_unique_json_object,
        parse_constant=_reject_json_constant,
    )


def _file_metadata(data):
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "byte_count": len(data),
    }


def _validate_experiment_name(name):
    if (
        not isinstance(name, str)
        or not name
        or name != name.strip()
        or len(name) > 200
        or any(ord(char) < 32 for char in name)
    ):
        raise ValueError(
            "Invalid MLflow experiment name"
        )

    return name


def _read_verified_report_files(bundle):
    directory = Path(bundle.directory)
    manifest = bundle.manifest

    files = {}

    for name, expected in (
        manifest["artifacts"].items()
    ):
        if (
            Path(name).name != name
            or "\\" in name
            or name in {".", ".."}
        ):
            raise ValueError(
                f"Unsafe report artifact name: {name}"
            )

        path = directory / name

        if (
            path.is_symlink()
            or not path.is_file()
        ):
            raise ValueError(
                f"Invalid report artifact: {name}"
            )

        data = path.read_bytes()

        if _file_metadata(data) != expected:
            raise ValueError(
                f"Report artifact changed: {name}"
            )

        files[name] = data

    manifest_path = (
        directory / "report_manifest.json"
    )

    if (
        manifest_path.is_symlink()
        or not manifest_path.is_file()
    ):
        raise ValueError(
            "Invalid report manifest file"
        )

    manifest_data = manifest_path.read_bytes()

    if _canonical_json(
        _load_json(manifest_data)
    ) != _canonical_json(manifest):
        raise ValueError(
            "Report manifest changed after verification"
        )

    files["report_manifest.json"] = manifest_data

    return dict(sorted(files.items()))


def _project_metrics(candidates):
    """Project only safely representable scalar metrics."""

    metrics = {}
    omitted = {}

    for name, value in sorted(candidates.items()):
        if type(value) is int:
            if abs(value) > MAX_SAFE_METRIC_INTEGER:
                omitted[name] = (
                    "integer_precision_limit"
                )
                continue

        elif type(value) is float:
            if not math.isfinite(value):
                omitted[name] = "nonfinite_value"
                continue

        else:
            omitted[name] = (
                "not_available_or_non_numeric"
            )
            continue

        metrics[name] = value

    return metrics, omitted


def _project_parameters(candidates):
    parameters = {}
    omitted = []

    for name, value in sorted(candidates.items()):
        if isinstance(value, str):
            rendered = value
        else:
            rendered = _canonical_json(value)

        if len(rendered) > MAX_PARAMETER_LENGTH:
            omitted.append(name)
            continue

        parameters[name] = rendered

    return parameters, omitted


def _prefixed_metrics(prefix, values):
    if values is None:
        return {}

    return {
        f"{prefix}.{name}": value
        for name, value in values.items()
    }


def _summary_metrics(summary, run_count, file_count):
    metrics = {
        "summary.run_count": run_count,
        "summary.report_artifact_count": (
            file_count - 1
        ),
    }

    groups = (
        ("compiler", "compiler_summary"),
        ("logical", "logical_summary"),
        ("physical", "physical_summary"),
    )

    for prefix, field in groups:
        values = summary.get(field)

        if values is None:
            continue

        for name, value in values.items():
            if type(value) in (int, float):
                metrics[
                    f"summary.{prefix}.{name}"
                ] = value

    return metrics


def _inline_artifact(value):
    return {
        "source": "inline_json",
        "data": value,
        **_file_metadata(_json_bytes(value)),
    }


def _build_plan_and_files(
    directory,
    experiment_name,
):
    experiment_name = _validate_experiment_name(
        experiment_name
    )

    bundle = verify_scientific_report(
        directory
    )

    files = _read_verified_report_files(bundle)

    payload = _load_json(
        files["workflow_result.json"]
    )

    analysis = _load_json(
        files["workflow_analysis.json"]
    )

    summary = _load_json(
        files["summary.json"]
    )

    plan = {
        "schema_version": (
            PUBLICATION_SCHEMA_VERSION
        ),
        "analysis_kind": (
            "qarw_mlflow_publication_plan"
        ),
        "experiment_name": experiment_name,
        "report_sha256": bundle.report_sha256,
        "workflow_snapshot_sha256": (
            bundle.snapshot_sha256
        ),
        "metric_projection_policy": {
            "max_safe_integer": (
                MAX_SAFE_METRIC_INTEGER
            ),
            "nonfinite_metrics_permitted": False,
            "unavailable_metrics_permitted": False,
            "exact_observations_preserved": True,
        },
        "report_files": {
            name: _file_metadata(data)
            for name, data in files.items()
        },
        "runs": [],
    }

    def add_run(
        *,
        kind,
        observation_id,
        name,
        status,
        parameters,
        metric_candidates,
        observation,
        attach_report=False,
    ):
        key = _digest({
            "schema_version": (
                PUBLICATION_SCHEMA_VERSION
            ),
            "experiment_name": experiment_name,
            "report_sha256": (
                bundle.report_sha256
            ),
            "run_kind": kind,
            "observation_id": observation_id,
        })

        metrics, omitted_metrics = (
            _project_metrics(metric_candidates)
        )

        params, omitted_params = (
            _project_parameters(parameters)
        )

        specification = {
            "publication_key": key,
            "run_kind": kind,
            "run_name": name,
            "observation_id": observation_id,
            "result_status": status,
            "tags": {
                "qarw.publication_key": key,
                "qarw.run_kind": kind,
                "qarw.result_status": status,
                "qarw.observation_id": (
                    observation_id
                ),
                "qarw.report_sha256": (
                    bundle.report_sha256
                ),
                "qarw.workflow_snapshot_sha256": (
                    bundle.snapshot_sha256
                ),
                "qarw.workflow_kind": (
                    payload["command"]
                ),
                "qarw.source_sha256": (
                    payload["circuit_input"]["sha256"]
                ),
            },
            "params": params,
            "metrics": metrics,
            "omitted_metrics": omitted_metrics,
            "omitted_parameters": omitted_params,
        }

        configuration_artifact = (
            dict(specification)
        )

        artifacts = {
            "configuration.json": (
                _inline_artifact(
                    configuration_artifact
                )
            ),
            "observation.json": (
                _inline_artifact(observation)
            ),
        }

        if attach_report:
            for filename, metadata in (
                plan["report_files"].items()
            ):
                artifacts[
                    f"report/{filename}"
                ] = {
                    "source": "report_file",
                    "report_name": filename,
                    **metadata,
                }

        specification["artifacts"] = (
            dict(sorted(artifacts.items()))
        )

        plan["runs"].append(specification)

    compiler = analysis["compiler_analysis"]

    if compiler is not None:
        for row in compiler["run_metrics"]:
            index = row["configuration_index"]

            if payload["command"] == "study":
                original_run = (
                    payload["result"]["runs"][index]
                )

            else:
                original_run = payload["result"]

            metrics = _prefixed_metrics(
                "compiler",
                row["structural_metrics"],
            )

            metrics.update(
                _prefixed_metrics(
                    "compiler",
                    row["timing_metrics"],
                )
            )

            parameters = {
                **row["configuration"],
                "configuration_index": index,
                "configuration_id": (
                    row["configuration_id"]
                ),
            }

            add_run(
                kind="compiler_configuration",
                observation_id=(
                    row["configuration_id"]
                ),
                name=f"QARW compiler C{index + 1}",
                status=row["status"],
                parameters=parameters,
                metric_candidates=metrics,
                observation={
                    "analysis": row,
                    "run": original_run,
                },
            )

    logical = analysis["logical_resource_report"]

    if logical is not None:
        resources = logical["resources"]

        metrics = {
            name: resources[name]
            for name in (
                "logical_qubits",
                "t_count",
                "t_depth",
                "clifford_count",
                "magic_states",
            )
        }

        add_run(
            kind="logical_profile",
            observation_id=_digest(logical),
            name="QARW logical resource profile",
            status="completed",
            parameters={
                **logical["configuration"],
                "model_id": (
                    logical["methodology"]["model_id"]
                ),
                "circuit_scope": (
                    logical["circuit_scope"]
                ),
            },
            metric_candidates=_prefixed_metrics(
                "logical",
                metrics,
            ),
            observation=logical,
        )

    physical = analysis["physical_analysis"]

    if physical is not None:
        if payload["command"] == "resources":
            resource_result = payload["result"]
        else:
            resource_result = payload["resources"]

        original_study = resource_result["physical"]

        for row in physical["scenario_metrics"]:
            index = row["scenario_index"]

            add_run(
                kind="physical_scenario",
                observation_id=row["scenario_id"],
                name=f"QARW physical S{index + 1}",
                status=row["status"],
                parameters={
                    **row["assumptions"],
                    "scenario_index": index,
                    "scenario_id": row["scenario_id"],
                    "model_id": physical["model_id"],
                },
                metric_candidates=_prefixed_metrics(
                    "physical",
                    row["physical_metrics"],
                ),
                observation={
                    "analysis": row,
                    "scenario": (
                        original_study["scenarios"][
                            index
                        ]
                    ),
                    "study_id": (
                        original_study["study_id"]
                    ),
                    "logical_input_sha256": (
                        original_study[
                            "logical_input_sha256"
                        ]
                    ),
                    "methodology": (
                        original_study["methodology"]
                    ),
                },
            )

    add_run(
        kind="report_summary",
        observation_id=bundle.report_sha256,
        name="QARW scientific report summary",
        status=summary["workflow_status"],
        parameters={
            "workflow_kind": (
                summary["workflow_kind"]
            ),
            "report_sha256": (
                bundle.report_sha256
            ),
        },
        metric_candidates=_summary_metrics(
            summary,
            len(plan["runs"]) + 1,
            len(files),
        ),
        observation={
            "summary": summary,
            "manifest": bundle.manifest,
        },
        attach_report=True,
    )

    keys = [
        run["publication_key"]
        for run in plan["runs"]
    ]

    if len(set(keys)) != len(keys):
        raise ValueError(
            "Duplicate publication identities"
        )

    plan["plan_sha256"] = _digest(plan)

    return plan, files


def build_mlflow_publication_plan(
    directory,
    experiment_name=DEFAULT_EXPERIMENT_NAME,
):
    """Build a verified plan without contacting MLflow."""

    plan, _ = _build_plan_and_files(
        directory,
        experiment_name,
    )

    return plan


def _verified_plan_and_files(directory, plan):
    if not isinstance(plan, dict):
        raise TypeError(
            "Expected a publication plan dictionary"
        )

    expected, files = _build_plan_and_files(
        directory,
        plan.get("experiment_name"),
    )

    if _canonical_json(plan) != (
        _canonical_json(expected)
    ):
        raise ValueError(
            "Publication plan does not match verified report"
        )

    return expected, files


def verify_mlflow_publication_plan(
    directory,
    plan,
):
    """Independently regenerate and verify a saved plan."""

    verified, _ = _verified_plan_and_files(
        directory,
        plan,
    )

    return verified


def prepare_mlflow_publication(
    directory,
    plan,
):
    """Return verified plan and exact artifact bytes."""

    verified, files = _verified_plan_and_files(
        directory,
        plan,
    )

    materialized = {}

    for run in verified["runs"]:
        artifacts = {}

        for path, spec in (
            run["artifacts"].items()
        ):
            if spec["source"] == "inline_json":
                data = _json_bytes(spec["data"])

            elif spec["source"] == "report_file":
                data = files[spec["report_name"]]

            else:
                raise ValueError(
                    "Unknown publication artifact source"
                )

            metadata = _file_metadata(data)

            if (
                metadata["sha256"] != spec["sha256"]
                or metadata["byte_count"]
                != spec["byte_count"]
            ):
                raise ValueError(
                    f"Publication artifact mismatch: {path}"
                )

            artifacts[path] = data

        materialized[
            run["publication_key"]
        ] = artifacts

    return verified, materialized


def summarize_mlflow_publication_plan(plan):
    runs = plan["runs"]

    return {
        "experiment_name": plan["experiment_name"],
        "schema_version": plan["schema_version"],
        "report_sha256": plan["report_sha256"],
        "workflow_snapshot_sha256": (
            plan["workflow_snapshot_sha256"]
        ),
        "plan_sha256": plan["plan_sha256"],
        "run_count": len(runs),
        "run_kind_counts": dict(sorted(Counter(
            run["run_kind"]
            for run in runs
        ).items())),
        "report_artifact_count": (
            len(plan["report_files"]) - 1
        ),
        "report_file_count": (
            len(plan["report_files"])
        ),
        "total_run_artifact_count": sum(
            len(run["artifacts"])
            for run in runs
        ),
        "omitted_metric_count": sum(
            len(run["omitted_metrics"])
            for run in runs
        ),
    }
