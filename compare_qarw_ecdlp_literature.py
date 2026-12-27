"""Reproducible methodological comparison of QARW and ECDLP literature."""

import argparse
import csv
import hashlib
import io
import json

from collections import Counter, defaultdict
from pathlib import Path

from analyze_ecc_ecdlp_literature_tradeoffs import (
    DEFAULT_COMPARABILITY,
    DEFAULT_CONSOLIDATED,
    DEFAULT_OBSERVATIONS,
    DEFAULT_REGISTRY,
    DEFAULT_OUTPUT as DEFAULT_TRADEOFFS,
    build_tradeoff_analysis,
    build_tradeoff_artifacts,
    verify_parent_snapshots,
)

from consolidate_ecc_ecdlp_literature import (
    json_bytes,
    publish_artifacts,
    sha256_file,
)

from ecc_ecdlp_literature_registry_v2 import (
    load_registry_v2,
)


QARW_ROOT = (
    DEFAULT_CONSOLIDATED.parent.parent
    / "ecc_parameterized_ecdlp_logical"
)

DEFAULT_OUTPUT = (
    DEFAULT_CONSOLIDATED.parent / "qarw_comparison"
)

QARW_METRICS = (
    "logical_qubits",
    "t_count",
    "clifford_count",
    "t_depth_lower_bound",
    "t_depth_upper_bound",
)

COMMON_METRIC_LABELS = {
    "logical_qubits",
    "t_count",
    "clifford_count",
}

ANALYSIS_KIND = "qarw_ecdlp_literature_methodological_comparison"


def load_json(path):
    return json.loads(
        path.read_text(encoding="utf-8")
    )


def canonical_digest(value):
    return hashlib.sha256(
        json_bytes(value)
    ).hexdigest()


def verify_qarw_output_manifest(directory, required_names):
    candidates = []

    for path in sorted(directory.glob("*manifest*.json")):
        manifest = load_json(path)

        hashes = manifest.get("output_sha256", {})

        names = {
            Path(name).name
            for name in hashes
        }

        if set(required_names) <= names:
            candidates.append((path, hashes))

    if len(candidates) != 1:
        raise ValueError(
            f"Expected one matching output manifest in {directory}"
        )

    manifest_path, hashes = candidates[0]

    verified = {}

    for name, expected in hashes.items():
        artifact = directory / name

        if not artifact.is_file():
            artifact = Path(name)

        artifact = artifact.resolve()

        if not artifact.is_relative_to(directory.resolve()):
            raise ValueError(
                f"Manifest output escapes directory: {artifact}"
            )

        if sha256_file(artifact) != expected:
            raise ValueError(
                f"QARW output hash mismatch: {artifact}"
            )

        verified[
            str(artifact.relative_to(directory.resolve()))
        ] = expected

    if not set(required_names) <= set(verified):
        raise ValueError(
            "Required QARW artifacts were not verified"
        )

    return {
        "manifest_path": manifest_path.name,
        "manifest_sha256": sha256_file(manifest_path),
        "verified_output_sha256": verified,
    }


def load_verified_qarw_inputs(root=QARW_ROOT):
    data_dir = root / "end_to_end_resources"
    report_dir = root / "comparison_reports"

    data_manifest = verify_qarw_output_manifest(
        data_dir,
        {"logical_resources.json"},
    )

    report_manifest = verify_qarw_output_manifest(
        report_dir,
        {
            "summary_metrics.json",
            "full_width_scaling.json",
            "parameterized_ecdlp_logical_report.md",
        },
    )

    return {
        "records": load_json(
            data_dir / "logical_resources.json"
        ),
        "reported_summary": load_json(
            report_dir / "summary_metrics.json"
        ),
        "full_width_records": load_json(
            report_dir / "full_width_scaling.json"
        ),
        "manifests": {
            "end_to_end_resources": data_manifest,
            "comparison_reports": report_manifest,
        },
    }


def build_qarw_summary(records):
    if not records:
        raise ValueError("Empty QARW logical dataset")

    identifiers = {
        record["job_id"]
        for record in records
    }

    if len(identifiers) != len(records):
        raise ValueError("Duplicate QARW job identifiers")

    for record in records:
        if record["field_bits"] != record["modulus"].bit_length():
            raise ValueError("QARW field-width mismatch")

        for metric in QARW_METRICS:
            value = record[metric]

            if type(value) is not int or value < 0:
                raise ValueError(
                    f"Invalid QARW resource value: {metric}"
                )

        if (
            record["t_depth_lower_bound"]
            > record["t_depth_upper_bound"]
        ):
            raise ValueError("Invalid QARW depth bounds")

    widths = sorted({
        record["field_bits"]
        for record in records
    })

    return {
        "evidence_origin": "qarw_generated",
        "configuration_count": len(records),
        "full_width_configuration_count": sum(
            record["k_bits"]
            == record["ell_bits"]
            == record["full_scalar_width"]
            for record in records
        ),
        "field_type": "prime",
        "field_bits": widths,
        "moduli": sorted({
            record["modulus"]
            for record in records
        }),
        "resource_status_counts": dict(Counter(
            record["status"]
            for record in records
        )),
        "resource_scope_counts": dict(Counter(
            record["resource_scope"]
            for record in records
        )),
        "probability_scope_counts": dict(Counter(
            record["probability_scope"]
            for record in records
        )),
        "architectures": sorted({
            record["architecture"]
            for record in records
        }),
        "compositions": sorted({
            record["composition"]
            for record in records
        }),
        "mcx_policies": sorted({
            record["mcx_policy"]
            for record in records
        }),
        "stage_policies": sorted({
            record["stage_policy"]
            for record in records
        }),
        "rotation_precisions": sorted({
            record["epsilon_per_rotation"]
            for record in records
        }),
        "finite_conservative_bound_count": sum(
            bool(record["finite_conservative_shot_bound"])
            for record in records
        ),
        "resource_ranges": {
            metric: {
                "minimum": min(
                    record[metric]
                    for record in records
                ),
                "maximum": max(
                    record[metric]
                    for record in records
                ),
            }
            for metric in QARW_METRICS
        },
        "production_scale_extrapolation": False,
    }


def build_source_comparisons(
    qarw_summary,
    profiles,
    registry,
):
    registered = {
        source["source_id"]: source
        for source in registry["sources"]
    }

    grouped = defaultdict(list)

    for profile in profiles:
        grouped[profile["source_id"]].append(profile)

    qarw_domains = {
        ("prime", width)
        for width in qarw_summary["field_bits"]
    }

    seen = set()
    rows = []

    for source_id, source_profiles in sorted(grouped.items()):
        source = registered[source_id]

        records = [
            record["observation"]
            for profile in source_profiles
            for record in profile["records"]
        ]

        identifiers = {
            record["observation_id"]
            for record in records
        }

        if len(identifiers) != len(records) or seen & identifiers:
            raise ValueError("Duplicate literature observations")

        seen.update(identifiers)

        contexts = [
            record["context"]
            for record in records
        ]

        metrics = Counter(
            context["metric_id"]
            for context in contexts
        )

        known_domains = {
            (context["field_type"], context["field_bits"])
            for context in contexts
            if context["field_type"] is not None
            and context["field_bits"] is not None
        }

        unknown_width = sum(
            context["field_bits"] is None
            for context in contexts
        )

        overlapping = sum(
            (context["field_type"], context["field_bits"])
            in qarw_domains
            for context in contexts
        )

        shared_labels = sorted(
            set(metrics) & COMMON_METRIC_LABELS
        )

        reasons = [
            "no_established_equivalent_execution_contract",
            "source_specific_resource_definitions",
            "different_evidence_and_workload_contexts",
        ]

        if not known_domains & qarw_domains:
            reasons.append("no_known_shared_field_domain")

        if unknown_width:
            reasons.append("unknown_literature_field_width")

        if any(
            context["field_type"] != "prime"
            for context in contexts
        ):
            reasons.append("different_or_unknown_field_type")

        if any(
            context["scope"] != "single_execution"
            for context in contexts
        ):
            reasons.append("non_single_execution_scope_present")

        rows.append({
            "source_id": source_id,
            "title": source["title"],
            "edition_identifier": source["edition"]["identifier"],
            "source_url": source["edition"]["url"],
            "study_scope": source["study_scope"],
            "evidence_origin": "published_literature",
            "observation_count": len(records),
            "profile_count": len(source_profiles),
            "observation_ids": sorted(identifiers),
            "profile_ids": sorted(
                profile["profile_id"]
                for profile in source_profiles
            ),
            "known_field_widths": sorted({
                context["field_bits"]
                for context in contexts
                if context["field_bits"] is not None
            }),
            "field_types": sorted({
                context["field_type"] or "unknown"
                for context in contexts
            }),
            "unknown_field_width_observation_count": unknown_width,
            "known_domain_overlap_observation_count": overlapping,
            "scope_counts": dict(Counter(
                context["scope"]
                for context in contexts
            )),
            "value_kind_counts": dict(Counter(
                context["value_kind"]
                for context in contexts
            )),
            "metric_observation_counts": dict(metrics),
            "shared_metric_labels": shared_labels,
            "shared_metric_label_observation_count": sum(
                metrics[metric]
                for metric in shared_labels
            ),
            "t_depth_related_observation_count": metrics["t_depth"],
            "comparison_status": "contextual_only",
            "restriction_reasons": sorted(reasons),
            "numerical_comparison_allowed": False,
            "numerical_comparison_performed": False,
        })

    return rows


def build_comparison(
    qarw_records,
    profiles,
    registry,
    input_provenance,
):
    qarw = build_qarw_summary(qarw_records)

    sources = build_source_comparisons(
        qarw,
        profiles,
        registry,
    )

    summary = {
        "qarw_configuration_count": qarw[
            "configuration_count"
        ],
        "qarw_full_width_configuration_count": qarw[
            "full_width_configuration_count"
        ],
        "literature_source_count": len(sources),
        "literature_profile_count": len(profiles),
        "literature_observation_count": sum(
            row["observation_count"]
            for row in sources
        ),
        "shared_metric_label_observation_count": sum(
            row["shared_metric_label_observation_count"]
            for row in sources
        ),
        "t_depth_related_observation_count": sum(
            row["t_depth_related_observation_count"]
            for row in sources
        ),
        "unknown_field_width_observation_count": sum(
            row["unknown_field_width_observation_count"]
            for row in sources
        ),
        "known_domain_overlap_observation_count": sum(
            row["known_domain_overlap_observation_count"]
            for row in sources
        ),
        "source_comparison_status_counts": dict(Counter(
            row["comparison_status"]
            for row in sources
        )),
        "numerical_comparisons_calculated": 0,
        "cross_source_rankings_calculated": 0,
        "production_scale_predictions_calculated": 0,
    }

    return {
        "schema_version": 1,
        "analysis_kind": ANALYSIS_KIND,
        "input_provenance": input_provenance,
        "qarw": qarw,
        "sources": sources,
        "summary": summary,
    }


def render_report(analysis):
    qarw = analysis["qarw"]
    summary = analysis["summary"]

    lines = [
        "# QARW versus published ECDLP literature",
        "",
        "## Scope",
        "",
        "This analysis compares resource-estimation methodologies.",
        "QARW results describe independently implemented toy workloads.",
        "Published observations retain their source-specific semantics.",
        "This is not a production-scale resource extrapolation.",
        "",
        "## Evidence coverage",
        "",
        "| Measurement | Count |",
        "|---|---:|",
    ]

    for key in (
        "qarw_configuration_count",
        "qarw_full_width_configuration_count",
        "literature_source_count",
        "literature_profile_count",
        "literature_observation_count",
        "shared_metric_label_observation_count",
        "t_depth_related_observation_count",
        "unknown_field_width_observation_count",
        "known_domain_overlap_observation_count",
    ):
        lines.append(
            f"| {key.replace('_', ' ').capitalize()} "
            f"| {summary[key]:,} |"
        )

    lines.extend([
        "",
        "## QARW logical resource coverage",
        "",
        "The following ranges describe QARW configurations only.",
        "",
        "| Metric | Minimum | Maximum |",
        "|---|---:|---:|",
    ])

    for metric, bounds in qarw["resource_ranges"].items():
        lines.append(
            f"| {metric} | {bounds['minimum']:,} "
            f"| {bounds['maximum']:,} |"
        )

    lines.extend([
        "",
        "## Literature methodology coverage",
        "",
        "| Source | Observations | Profiles | Field widths |",
        "|---|---:|---:|---|",
    ])

    for row in analysis["sources"]:
        widths = ", ".join(
            str(width)
            for width in row["known_field_widths"]
        )

        if row["unknown_field_width_observation_count"]:
            widths = (
                f"{widths}, unknown"
                if widths
                else "unknown"
            )

        lines.append(
            f"| [{row['source_id']}]({row['source_url']}) "
            f"| {row['observation_count']} "
            f"| {row['profile_count']} | {widths} |"
        )

    for row in analysis["sources"]:
        lines.extend([
            "",
            f"### {row['source_id']}",
            "",
            f"Registered study scope: {row['study_scope']}.",
            "",
            "Reported metrics: "
            + ", ".join(sorted(row["metric_observation_counts"]))
            + ".",
            "",
            "Shared metric names: "
            + (", ".join(row["shared_metric_labels"]) or "none")
            + ".",
            "",
            "Restrictions: "
            + ", ".join(row["restriction_reasons"])
            + ".",
            "",
            "Classification: contextual only.",
        ])

    lines.extend([
        "",
        "## Scientific interpretation",
        "",
        "- QARW provides explicit reversible arithmetic construction,",
        "  calibrated Clifford+T resource estimates and matched",
        "  optimization experiments on its implemented workloads.",
        "- Published studies provide complementary circuit and resource",
        "  estimates under their respective mathematical and execution",
        "  assumptions.",
        "- Shared metric names indicate reporting overlap, not numerical",
        "  metric equivalence.",
        "- QARW T-depth bounds are distinct from a published T-depth",
        "  estimate.",
        "- Prime-field and binary-field circuit costs are not pooled.",
        "- Component, batch and amortized costs retain their scopes.",
        "- QARW recovery bounds are conditional and are not physical",
        "  hardware measurements.",
        "- No cross-source resource ratios, rankings or production-scale",
        "  predictions are calculated.",
        "",
        "## Conclusion",
        "",
        "QARW contributes a reproducible framework for investigating",
        "resource accounting and optimization choices on reference",
        "ECDLP workloads. The literature provides a broader scientific",
        "context without establishing numerical equivalence to those",
        "workloads.",
        "",
    ])

    return "\n".join(lines).encode("utf-8")


def build_artifacts(analysis):
    stream = io.StringIO(newline="")

    fields = (
        "source_id",
        "edition_identifier",
        "observation_count",
        "profile_count",
        "known_field_widths",
        "field_types",
        "shared_metric_labels",
        "comparison_status",
        "restriction_reasons",
        "numerical_comparison_allowed",
    )

    writer = csv.DictWriter(
        stream,
        fieldnames=fields,
        lineterminator="\n",
    )

    writer.writeheader()

    for source in analysis["sources"]:
        row = {}

        for field in fields:
            value = source[field]

            row[field] = (
                json.dumps(value, sort_keys=True)
                if isinstance(value, (list, dict))
                else value
            )

        writer.writerow(row)

    artifacts = {
        "methodology_comparison.json": json_bytes(analysis),
        "methodology_comparison.csv": stream.getvalue().encode(
            "utf-8"
        ),
        "comparison_summary.json": json_bytes({
            "qarw": analysis["qarw"],
            "summary": analysis["summary"],
        }),
        "qarw_literature_comparison_report.md": render_report(
            analysis
        ),
    }

    manifest = {
        "schema_version": 1,
        "analysis_kind": ANALYSIS_KIND,
        "input_provenance": analysis["input_provenance"],
        "implementation_sha256": {
            Path(__file__).name: sha256_file(
                Path(__file__).resolve()
            ),
        },
        "output_sha256": {
            name: hashlib.sha256(payload).hexdigest()
            for name, payload in artifacts.items()
        },
        "output_bytes": {
            name: len(payload)
            for name, payload in artifacts.items()
        },
        "coverage": analysis["summary"],
    }

    manifest["snapshot_sha256"] = canonical_digest(
        manifest
    )

    artifacts["comparison_manifest.json"] = json_bytes(
        manifest
    )

    return artifacts


def build_verified_comparison():
    qarw_inputs = load_verified_qarw_inputs()

    parents = verify_parent_snapshots(
        observations_path=DEFAULT_OBSERVATIONS,
        registry_path=DEFAULT_REGISTRY,
        consolidated_dir=DEFAULT_CONSOLIDATED,
        comparability_dir=DEFAULT_COMPARABILITY,
    )

    tradeoff = build_tradeoff_analysis(
        parents["consolidated"],
        parents["pairwise"],
        consolidation_snapshot_sha256=parents[
            "consolidation_manifest"
        ]["snapshot_sha256"],
        comparability_snapshot_sha256=parents[
            "comparability_manifest"
        ]["snapshot_sha256"],
    )

    tradeoff_artifacts = build_tradeoff_artifacts(
        tradeoff,
        consolidation_manifest_sha256=parents[
            "consolidation_manifest_sha256"
        ],
        comparability_manifest_sha256=parents[
            "comparability_manifest_sha256"
        ],
    )

    publish_artifacts(
        DEFAULT_TRADEOFFS,
        tradeoff_artifacts,
        verify_only=True,
    )

    tradeoff_manifest = json.loads(
        tradeoff_artifacts["tradeoff_manifest.json"]
    )

    provenance = {
        "qarw_manifests": qarw_inputs["manifests"],
        "literature_consolidation_snapshot_sha256": parents[
            "consolidation_manifest"
        ]["snapshot_sha256"],
        "literature_comparability_snapshot_sha256": parents[
            "comparability_manifest"
        ]["snapshot_sha256"],
        "literature_tradeoff_snapshot_sha256": tradeoff_manifest[
            "snapshot_sha256"
        ],
        "literature_tradeoff_manifest_sha256": sha256_file(
            DEFAULT_TRADEOFFS / "tradeoff_manifest.json"
        ),
        "literature_registry_sha256": sha256_file(
            DEFAULT_REGISTRY
        ),
    }

    analysis = build_comparison(
        qarw_inputs["records"],
        tradeoff["profiles"],
        load_registry_v2(),
        provenance,
    )

    derived_full_width_ids = {
        record["job_id"]
        for record in qarw_inputs["records"]
        if (
            record["k_bits"]
            == record["ell_bits"]
            == record["full_scalar_width"]
        )
    }

    reported_full_width_ids = {
        record["job_id"]
        for record in qarw_inputs["full_width_records"]
    }

    if (
        len(reported_full_width_ids)
        != len(qarw_inputs["full_width_records"])
        or derived_full_width_ids != reported_full_width_ids
        or analysis["qarw"]["full_width_configuration_count"]
        != len(reported_full_width_ids)
    ):
        raise ValueError("QARW full-width coverage mismatch")

    return analysis


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--verify-only",
        action="store_true",
    )

    args = parser.parse_args()

    analysis = build_verified_comparison()
    payloads = build_artifacts(analysis)

    result = publish_artifacts(
        DEFAULT_OUTPUT,
        payloads,
        verify_only=args.verify_only,
    )

    publish_artifacts(
        DEFAULT_OUTPUT,
        payloads,
        verify_only=True,
    )

    manifest = json.loads(
        payloads["comparison_manifest.json"]
    )

    print("=" * 72)
    print("QARW VERSUS PUBLISHED ECDLP LITERATURE")
    print("=" * 72)

    for key, value in analysis["summary"].items():
        print(f"{key}: {value}")

    print("Artifacts written:", result["written"])
    print("Artifacts unchanged:", result["unchanged"])
    print("Snapshot SHA-256:", manifest["snapshot_sha256"])

    print("\nPASS: QARW literature comparison completed.")


if __name__ == "__main__":
    main()
