"""Verified import plan for ECDLP literature benchmarking."""

import math
from collections import Counter
from fractions import Fraction
from pathlib import Path

from consolidate_ecc_ecdlp_literature import json_bytes

from analyze_ecc_ecdlp_literature_physical import digest

from ecc_ecdlp_literature_reporting import (
    load_verified_reporting_inputs,
    LITERATURE_ROOT,
)

from report_ecc_ecdlp_literature import (
    build_verified_report,
    publish_report,
    OUTPUT_DIRECTORY,
    MANIFEST_NAME,
)


EXPERIMENT_NAME = "QARW-ECC-ECDLP-Literature-Benchmarking"

DEFAULT_TRACKING_URI = "http://127.0.0.1:5002"

IMPORT_SCHEMA_VERSION = 1


def scalar_parameter(value):
    if isinstance(value, str):
        return value

    return json_bytes(value).decode("utf-8").strip()


def normalized_metric_projection(record):
    """Project normalized values without erasing their semantics."""
    normalized = record["normalized"]

    metric = normalized["metric_id"]
    scope = normalized["scope"]
    relation = normalized["relation"]
    kind = normalized["value_kind"]

    prefix = f"reported__{metric}__{scope}__{relation}__{kind}"

    result = {}

    values = normalized["values"]

    for index, value in enumerate(values, start=1):
        fraction = Fraction(
            int(value["numerator"]),
            int(value["denominator"]),
        )

        projected = float(fraction)

        if not math.isfinite(projected):
            raise ValueError("Nonfinite MLflow metric projection")

        if len(values) == 1 and relation in {"eq", "approx"}:
            suffix = "reported_point"

        elif len(values) == 1:
            suffix = "bound_endpoint"

        else:
            suffix = f"endpoint_{index}"

        result[f"{prefix}__{suffix}"] = projected

    return result


def make_run_spec(
    run_key,
    run_name,
    kind,
    snapshot_id,
    params,
    metrics,
    artifacts,
):
    parameters = {
        key: scalar_parameter(value)
        for key, value in sorted(params.items())
    }

    numerical_metrics = {}

    for key, value in sorted(metrics.items()):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"Invalid MLflow metric: {key}")

        numerical_metrics[key] = float(value)

    tags = {
        "qarw.literature.snapshot": snapshot_id,
        "qarw.literature.run_key": run_key,
        "qarw.literature.run_kind": kind,
        "qarw.literature.import_schema": str(
            IMPORT_SCHEMA_VERSION
        ),
    }

    artifact_hashes = {
        name: digest(payload)
        for name, payload in sorted(artifacts.items())
    }

    identity = {
        "run_key": run_key,
        "run_name": run_name,
        "run_kind": kind,
        "params": parameters,
        "metrics": numerical_metrics,
        "tags": tags,
        "artifact_sha256": artifact_hashes,
    }

    return {
        **identity,
        "run_plan_sha256": digest(json_bytes(identity)),
        "artifacts": artifacts,
    }


def read_verified_artifact(directory, name, expected):
    directory = Path(directory).resolve()
    path = (directory / name).resolve()

    if not path.is_relative_to(directory):
        raise ValueError("Artifact path escapes parent directory")

    payload = path.read_bytes()

    if digest(payload) != expected:
        raise ValueError(f"Artifact digest mismatch: {path}")

    return payload


def collect_research_artifacts(
    report_payloads,
    manifest,
    root=LITERATURE_ROOT,
):
    artifacts = {}

    for name, payload in sorted(report_payloads.items()):
        artifacts[
            f"research/scientific_reports/{name}"
        ] = payload

    for directory, parent in sorted(
        manifest["parent_manifests"].items()
    ):
        base = root / directory

        manifest_name = parent["manifest_path"]

        artifacts[
            f"research/{directory}/{manifest_name}"
        ] = read_verified_artifact(
            base,
            manifest_name,
            parent["manifest_sha256"],
        )

        for name, expected in sorted(
            parent["verified_output_sha256"].items()
        ):
            target = f"research/{directory}/{name}"

            if target in artifacts:
                raise ValueError("Duplicate research artifact path")

            artifacts[target] = read_verified_artifact(
                base,
                name,
                expected,
            )

    return artifacts


def make_source_spec(source, snapshot_id):
    source_id = source["source_id"]

    edition = source.get("edition") or {}

    params = {
        "run_kind": "source_coverage",
        "source_id": source_id,
        "edition_identifier": edition.get("identifier"),
        "publication_year": source["publication_year"],
        "publication_status": source["publication_status"],
        "observation_coverage_status": source[
            "observation_coverage_status"
        ],
        "registry_quantitative_review_status": source[
            "registry_quantitative_review_status"
        ],
    }

    metric_fields = (
        "observation_count",
        "logical_count",
        "physical_count",
        "source_reviewed_count",
        "pending_count",
    )

    metrics = {
        key: source[key]
        for key in metric_fields
    }

    return make_run_spec(
        run_key=f"source:{source_id}",
        run_name=f"Source | {source_id}",
        kind="source_coverage",
        snapshot_id=snapshot_id,
        params=params,
        metrics=metrics,
        artifacts={
            "evidence/source_coverage.json": json_bytes(source),
        },
    )


def make_profile_spec(profile, level, snapshot_id):
    record_key = (
        "records" if level == "logical"
        else "observations"
    )

    rows = profile[record_key]

    if not rows:
        raise ValueError("Empty literature resource profile")

    contexts = [
        row["observation"]["context"]
        for row in rows
    ]

    field_types = sorted({
        context["field_type"]
        for context in contexts
        if context.get("field_type") is not None
    })

    field_widths = sorted({
        context["field_bits"]
        for context in contexts
        if context.get("field_bits") is not None
    })

    scopes = sorted({
        row["normalized"]["scope"]
        for row in rows
    })

    profile_identity = {
        "resource_level": level,
        "source_id": profile["source_id"],
        "edition_identifier": profile["edition_identifier"],
        "scenario_id": profile["scenario_id"],
        "observation_ids": sorted(
            row["normalized"]["observation_id"]
            for row in rows
        ),
    }

    profile_key = digest(json_bytes(profile_identity))

    params = {
        "run_kind": "resource_profile",
        "resource_level": level,
        "source_id": profile["source_id"],
        "edition_identifier": profile["edition_identifier"],
        "scenario_id": profile["scenario_id"],
        "field_types": field_types,
        "field_widths": field_widths,
        "scopes": scopes,
        "profile_key": profile_key,
        "metric_projection": (
            "float64_projection_exact_values_retained_in_artifacts"
        ),
        "numerical_equivalence_assumed": False,
    }

    if len(field_widths) == 1:
        params["field_bits"] = field_widths[0]

    if len(scopes) == 1:
        params["scope"] = scopes[0]

    metrics = {
        "observation_count": len(rows),
        "distinct_metric_count": len({
            row["normalized"]["metric_id"]
            for row in rows
        }),
        "scope_count": len(scopes),
    }

    for record in rows:
        projection = normalized_metric_projection(record)

        for key, value in projection.items():
            if key in metrics:
                raise ValueError(
                    f"Ambiguous duplicate profile metric: {key}"
                )

            metrics[key] = value

    return make_run_spec(
        run_key=f"{level}_profile:{profile_key}",
        run_name=(
            f"{level.capitalize()} | "
            f"{profile['source_id']} | "
            f"{profile['scenario_id']}"
        ),
        kind=f"{level}_profile",
        snapshot_id=snapshot_id,
        params=params,
        metrics=metrics,
        artifacts={
            "evidence/resource_profile.json": json_bytes(profile),
        },
    )


def make_summary_spec(
    manifest,
    snapshot_id,
    research_artifacts,
):
    summary = manifest["summary"]

    metrics = {
        key: value
        for key, value in summary.items()
        if isinstance(value, (int, float))
        and not isinstance(value, bool)
    }

    for key, value in summary.items():
        if isinstance(value, dict):
            for name, count in value.items():
                if (
                    isinstance(count, (int, float))
                    and not isinstance(count, bool)
                ):
                    metrics[f"{key}__{name}"] = count

    metrics["verified_parent_manifest_count"] = len(
        manifest["parent_manifests"]
    )

    metrics["scientific_visualization_count"] = len(
        manifest["visualizations"]
    )

    metrics["verified_research_artifact_count"] = len(
        research_artifacts
    )

    return make_run_spec(
        run_key="snapshot_summary",
        run_name=f"Literature snapshot | {snapshot_id[:12]}",
        kind="snapshot_summary",
        snapshot_id=snapshot_id,
        params={
            "run_kind": "snapshot_summary",
            "analysis_kind": manifest["report_kind"],
            "scientific_snapshot_sha256": snapshot_id,
            "production_scale_extrapolation": False,
            "cross_source_rankings": False,
        },
        metrics=metrics,
        artifacts=research_artifacts,
    )


def build_import_plan():
    report_payloads, manifest = build_verified_report()

    # Require the permanent scientific snapshot to exist and
    # reproduce byte-for-byte before planning any import.
    publish_report(
        OUTPUT_DIRECTORY,
        report_payloads,
        verify_only=True,
    )

    snapshot_id = manifest["snapshot_sha256"]

    inputs = load_verified_reporting_inputs()

    research_artifacts = collect_research_artifacts(
        report_payloads,
        manifest,
    )

    specs = []

    for source in inputs["source_coverage"]:
        specs.append(
            make_source_spec(source, snapshot_id)
        )

    for profile in inputs["logical_profiles"]:
        specs.append(
            make_profile_spec(
                profile, "logical", snapshot_id
            )
        )

    for profile in inputs["physical_profiles"]:
        specs.append(
            make_profile_spec(
                profile, "physical", snapshot_id
            )
        )

    specs.sort(key=lambda spec: spec["run_key"])

    specs.append(
        make_summary_spec(
            manifest,
            snapshot_id,
            research_artifacts,
        )
    )

    run_keys = [
        spec["run_key"]
        for spec in specs
    ]

    if len(set(run_keys)) != len(specs):
        raise ValueError("Duplicate MLflow run identities")

    counts = dict(sorted(Counter(
        spec["run_kind"]
        for spec in specs
    ).items()))

    plan_identity = {
        "experiment_name": EXPERIMENT_NAME,
        "snapshot_sha256": snapshot_id,
        "import_schema_version": IMPORT_SCHEMA_VERSION,
        "run_plan_sha256": {
            spec["run_key"]: spec["run_plan_sha256"]
            for spec in specs
        },
    }

    return {
        **plan_identity,
        "plan_sha256": digest(json_bytes(plan_identity)),
        "run_count": len(specs),
        "run_kind_counts": counts,
        "research_artifact_count": len(research_artifacts),
        "total_run_artifact_count": sum(
            len(spec["artifacts"])
            for spec in specs
        ),
        "specs": specs,
    }


def plan_summary(plan):
    return {
        key: value
        for key, value in plan.items()
        if key not in {"specs", "run_plan_sha256"}
    }
