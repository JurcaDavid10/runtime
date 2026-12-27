"""Deterministic descriptive logical ECDLP resource trade-offs."""

import argparse
import copy
import csv
import hashlib
import io
import json

from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from analyze_ecc_ecdlp_literature_comparability import (
    build_pairwise_analysis,
    build_analysis_artifacts,
)

from consolidate_ecc_ecdlp_literature import (
    DEFAULT_OUTPUT as DEFAULT_CONSOLIDATED,
    DEFAULT_OBSERVATIONS,
    DEFAULT_REGISTRY,
    MANIFEST_FILENAME,
    build_consolidated_dataset,
    build_snapshot_payloads,
    json_bytes,
    publish_artifacts,
    resource_level,
    sha256_file,
    verify_snapshot,
)


SCHEMA_VERSION = 1

DEFAULT_COMPARABILITY = (
    DEFAULT_CONSOLIDATED.parent / "logical_comparability"
)

DEFAULT_OUTPUT = (
    DEFAULT_CONSOLIDATED.parent / "logical_tradeoffs"
)

ANALYSIS_KIND = "ecdlp_literature_logical_tradeoffs"

PROFILE_FIELDS = (
    "source_id",
    "edition_identifier",
    "scenario_id",
    "field_type",
    "field_bits",
    "curve_id",
    "scope",
    "workload_id",
    "component_id",
)

GATE_METRICS = frozenset({
    "t_count",
    "toffoli_count",
    "ccz_count",
    "cnot_count",
    "clifford_count",
})

DEPTH_METRICS = frozenset({
    "t_depth",
    "toffoli_depth",
    "circuit_depth",
})

STATUSES = (
    "comparable",
    "contextual_only",
    "incompatible",
)


def canonical_digest(value):
    return hashlib.sha256(json_bytes(value)).hexdigest()


def compact_json(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )


def status_counts(assessments):
    counts = Counter(
        assessment["status"]
        for assessment in assessments
    )

    unknown = set(counts) - set(STATUSES)

    if unknown:
        raise ValueError(f"Unknown assessment statuses: {unknown}")

    return {
        status: counts[status]
        for status in STATUSES
    }


def profile_identity(observation):
    context = observation["context"]

    return {
        "source_id": observation["source_id"],
        "edition_identifier": observation["edition_identifier"],
        "scenario_id": observation["scenario_id"],
        "field_type": context["field_type"],
        "field_bits": context["field_bits"],
        "curve_id": context["curve_id"],
        "scope": context["scope"],
        "workload_id": context["workload_id"],
        "component_id": context["component_id"],
    }


def build_resource_profiles(consolidated):
    grouped = defaultdict(list)
    identities = {}
    observation_ids = set()

    for record in consolidated["records"]:
        observation = record["observation"]
        normalized = record["normalized"]

        metric = observation["context"]["metric_id"]

        if resource_level(metric) != "logical":
            continue

        identifier = observation["observation_id"]

        if identifier in observation_ids:
            raise ValueError(
                f"Duplicate logical observation: {identifier}"
            )

        if normalized["observation_id"] != identifier:
            raise ValueError(
                f"Normalization identity mismatch: {identifier}"
            )

        if normalized["metric_id"] != metric:
            raise ValueError(
                f"Normalization metric mismatch: {identifier}"
            )

        observation_ids.add(identifier)

        identity = profile_identity(observation)

        profile_id = canonical_digest(identity)

        if (
            profile_id in identities
            and identities[profile_id] != identity
        ):
            raise ValueError("Profile identifier collision")

        identities[profile_id] = identity
        grouped[profile_id].append(copy.deepcopy(record))

    profiles = []

    for profile_id in sorted(grouped):
        records = sorted(
            grouped[profile_id],
            key=lambda record: (
                record["observation"]["context"]["metric_id"],
                record["observation"]["observation_id"],
            ),
        )

        counts = Counter(
            record["observation"]["context"]["metric_id"]
            for record in records
        )

        metrics = set(counts)

        duplicate_metrics = sorted(
            metric
            for metric, count in counts.items()
            if count > 1
        )

        contracts = {
            record["observation"]["context"][
                "execution_contract_id"
            ]
            for record in records
        }

        profiles.append({
            "profile_id": profile_id,
            **identities[profile_id],
            "observation_count": len(records),
            "metric_count": len(metrics),
            "metric_ids": sorted(metrics),
            "duplicate_metric_ids": duplicate_metrics,
            "execution_contract_ids": sorted(
                contracts,
                key=lambda value: (
                    value is not None,
                    value or "",
                ),
            ),
            "contains_unknown_execution_contract": (
                None in contracts
            ),
            "has_width_gate_counts": (
                "logical_qubits" in metrics
                and bool(metrics & GATE_METRICS)
            ),
            "has_width_depth": (
                "logical_qubits" in metrics
                and bool(metrics & DEPTH_METRICS)
            ),
            "aggregation_kind": "reported_scenario_association",
            "execution_equivalence_established": False,
            "records": records,
        })

    if sum(
        profile["observation_count"]
        for profile in profiles
    ) != len(observation_ids):
        raise ValueError("Logical profile coverage mismatch")

    return profiles


def variant_group_identity(profile):
    return {
        field: profile[field]
        for field in PROFILE_FIELDS
        if field != "scenario_id"
    }


def metric_observations(profile):
    if profile["duplicate_metric_ids"]:
        raise ValueError(
            "Cannot select a unique observation per metric"
        )

    return {
        record["observation"]["context"]["metric_id"]:
        record["observation"]
        for record in profile["records"]
    }


def build_assessment_lookup(pairwise_analysis):
    if pairwise_analysis["resource_level"] != "logical":
        raise ValueError("Logical pairwise analysis required")

    lookup = {}

    for pair in pairwise_analysis["pairs"]:
        key = tuple(sorted((
            pair["left"]["observation_id"],
            pair["right"]["observation_id"],
        )))

        if key in lookup:
            raise ValueError(
                f"Duplicate pairwise assessment: {key}"
            )

        if pair["resource_level"] != "logical":
            raise ValueError(
                "Non-logical assessment in logical analysis"
            )

        if pair["numerical_comparison_performed"]:
            raise ValueError(
                "Unexpected numerical comparison in parent data"
            )

        lookup[key] = pair

    return lookup


def build_variant_comparisons(
    profiles,
    pairwise_analysis,
):
    lookup = build_assessment_lookup(pairwise_analysis)

    groups = defaultdict(list)

    for profile in profiles:
        if profile["duplicate_metric_ids"]:
            continue

        group_id = canonical_digest(
            variant_group_identity(profile)
        )

        groups[group_id].append(profile)

    comparisons = []

    for group_id, group in sorted(groups.items()):
        ordered = sorted(
            group,
            key=lambda profile: profile["profile_id"],
        )

        for left, right in combinations(ordered, 2):
            left_metrics = metric_observations(left)
            right_metrics = metric_observations(right)

            common = sorted(
                set(left_metrics) & set(right_metrics)
            )

            if "logical_qubits" not in common:
                continue

            if not set(common) & (
                GATE_METRICS | DEPTH_METRICS
            ):
                continue

            assessments = []

            for metric in common:
                left_observation = left_metrics[metric]
                right_observation = right_metrics[metric]

                identifiers = tuple(sorted((
                    left_observation["observation_id"],
                    right_observation["observation_id"],
                )))

                if identifiers not in lookup:
                    raise ValueError(
                        f"Missing parent assessment: {identifiers}"
                    )

                parent = lookup[identifiers]

                if parent["metric_id"] != metric:
                    raise ValueError(
                        "Parent assessment metric mismatch"
                    )

                if parent["source_relationship"] != "within_source":
                    raise ValueError(
                        "Unexpected cross-source variant assessment"
                    )

                assessments.append({
                    "pair_id": parent["pair_id"],
                    "metric_id": metric,
                    "left_observation_id": (
                        left_observation["observation_id"]
                    ),
                    "right_observation_id": (
                        right_observation["observation_id"]
                    ),
                    "status": parent["status"],
                    "reasons": list(parent["reasons"]),
                    "direct_context_comparable": (
                        parent["direct_context_comparable"]
                    ),
                })

            comparisons.append({
                "variant_pair_id": canonical_digest([
                    left["profile_id"],
                    right["profile_id"],
                ]),
                "variant_group_id": group_id,
                **variant_group_identity(left),
                "left_profile_id": left["profile_id"],
                "right_profile_id": right["profile_id"],
                "left_scenario_id": left["scenario_id"],
                "right_scenario_id": right["scenario_id"],
                "shared_metric_count": len(common),
                "shared_metric_ids": common,
                "status_counts": status_counts(assessments),
                "metric_assessments": assessments,
                "comparison_kind": (
                    "descriptive_within_source_variant"
                ),
                "numerical_comparison_performed": False,
                "dominance_assessment_performed": False,
            })

    comparisons.sort(
        key=lambda comparison: comparison["variant_pair_id"]
    )

    identifiers = {
        comparison["variant_pair_id"]
        for comparison in comparisons
    }

    if len(identifiers) != len(comparisons):
        raise ValueError("Duplicate variant pair identifiers")

    return comparisons


def build_summary(profiles, comparisons):
    assessments = [
        assessment
        for comparison in comparisons
        for assessment in comparison["metric_assessments"]
    ]

    combination_counts = Counter(
        ",".join(profile["metric_ids"])
        for profile in profiles
    )

    return {
        "observation_count": sum(
            profile["observation_count"]
            for profile in profiles
        ),
        "profile_count": len(profiles),
        "source_count": len({
            profile["source_id"]
            for profile in profiles
        }),
        "profiles_by_source": dict(Counter(
            profile["source_id"]
            for profile in profiles
        )),
        "profiles_by_scope": dict(Counter(
            profile["scope"]
            for profile in profiles
        )),
        "profiles_by_field_type": dict(Counter(
            profile["field_type"] or "unknown"
            for profile in profiles
        )),
        "profiles_by_observation_count": {
            str(size): count
            for size, count in Counter(
                profile["observation_count"]
                for profile in profiles
            ).items()
        },
        "metric_combination_count": len(
            combination_counts
        ),
        "profiles_by_metric_combination": dict(
            combination_counts
        ),
        "width_gate_profile_count": sum(
            profile["has_width_gate_counts"]
            for profile in profiles
        ),
        "width_depth_profile_count": sum(
            profile["has_width_depth"]
            for profile in profiles
        ),
        "duplicate_metric_profile_count": sum(
            bool(profile["duplicate_metric_ids"])
            for profile in profiles
        ),
        "unknown_execution_contract_profile_count": sum(
            profile["contains_unknown_execution_contract"]
            for profile in profiles
        ),
        "variant_group_count": len({
            comparison["variant_group_id"]
            for comparison in comparisons
        }),
        "variant_pair_count": len(comparisons),
        "variant_pairs_by_source": dict(Counter(
            comparison["source_id"]
            for comparison in comparisons
        )),
        "variant_metric_assessment_count": len(assessments),
        "variant_metric_status_counts": status_counts(
            assessments
        ),
        "variant_restriction_reason_counts": dict(Counter(
            reason
            for assessment in assessments
            for reason in assessment["reasons"]
        )),
        "numerical_comparisons_calculated": 0,
        "dominance_assessments_calculated": 0,
        "cross_source_rankings_calculated": 0,
        "comparison_policy": (
            "source_linked_descriptive_resource_profiles"
        ),
    }


def build_tradeoff_analysis(
    consolidated,
    pairwise_analysis,
    *,
    consolidation_snapshot_sha256,
    comparability_snapshot_sha256,
):
    if (
        pairwise_analysis["input_snapshot_sha256"]
        != consolidation_snapshot_sha256
    ):
        raise ValueError(
            "Pairwise analysis parent snapshot mismatch"
        )

    profiles = build_resource_profiles(consolidated)

    comparisons = build_variant_comparisons(
        profiles,
        pairwise_analysis,
    )

    summary = build_summary(profiles, comparisons)

    if (
        summary["observation_count"]
        != pairwise_analysis["summary"]["observation_count"]
    ):
        raise ValueError(
            "Comparison and profile observation counts differ"
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "analysis_kind": ANALYSIS_KIND,
        "resource_level": "logical",
        "consolidation_snapshot_sha256": (
            consolidation_snapshot_sha256
        ),
        "comparability_snapshot_sha256": (
            comparability_snapshot_sha256
        ),
        "profiles": profiles,
        "comparisons": comparisons,
        "summary": summary,
    }


def csv_payload(columns, rows):
    stream = io.StringIO(newline="")

    writer = csv.DictWriter(
        stream,
        fieldnames=columns,
        lineterminator="\n",
    )

    writer.writeheader()
    writer.writerows(rows)

    return stream.getvalue().encode("utf-8")


PROFILE_COLUMNS = (
    "profile_id",
    *PROFILE_FIELDS,
    "observation_count",
    "metric_count",
    "metric_ids_json",
    "duplicate_metric_ids_json",
    "execution_contract_ids_json",
    "contains_unknown_execution_contract",
    "has_width_gate_counts",
    "has_width_depth",
    "records_json",
)

VARIANT_COLUMNS = (
    "variant_pair_id",
    "variant_group_id",
    "source_id",
    "edition_identifier",
    "field_type",
    "field_bits",
    "curve_id",
    "scope",
    "workload_id",
    "component_id",
    "left_profile_id",
    "right_profile_id",
    "left_scenario_id",
    "right_scenario_id",
    "shared_metric_count",
    "shared_metric_ids_json",
    "status_counts_json",
    "metric_assessments_json",
    "numerical_comparison_performed",
    "dominance_assessment_performed",
)


def profile_csv_row(profile):
    row = {
        field: profile[field]
        for field in PROFILE_COLUMNS
        if not field.endswith("_json")
    }

    for field in (
        "metric_ids",
        "duplicate_metric_ids",
        "execution_contract_ids",
        "records",
    ):
        row[f"{field}_json"] = compact_json(profile[field])

    return row


def variant_csv_row(comparison):
    row = {
        field: comparison[field]
        for field in VARIANT_COLUMNS
        if not field.endswith("_json")
    }

    for field in (
        "shared_metric_ids",
        "status_counts",
        "metric_assessments",
    ):
        row[f"{field}_json"] = compact_json(
            comparison[field]
        )

    return row


def build_tradeoff_artifacts(
    analysis,
    *,
    consolidation_manifest_sha256,
    comparability_manifest_sha256,
):
    common = {
        field: analysis[field]
        for field in (
            "schema_version",
            "analysis_kind",
            "resource_level",
            "consolidation_snapshot_sha256",
            "comparability_snapshot_sha256",
        )
    }

    payloads = {
        "resource_profiles.json": json_bytes({
            **common,
            "profiles": analysis["profiles"],
        }),
        "resource_profiles.csv": csv_payload(
            PROFILE_COLUMNS,
            [
                profile_csv_row(profile)
                for profile in analysis["profiles"]
            ],
        ),
        "variant_comparisons.json": json_bytes({
            **common,
            "comparisons": analysis["comparisons"],
        }),
        "variant_comparisons.csv": csv_payload(
            VARIANT_COLUMNS,
            [
                variant_csv_row(comparison)
                for comparison in analysis["comparisons"]
            ],
        ),
        "tradeoff_summary.json": json_bytes({
            **common,
            "summary": analysis["summary"],
        }),
    }

    manifest = {
        **common,
        "manifest_kind": "ecdlp_literature_tradeoff_manifest",
        "parent_manifest_sha256": {
            "consolidation": consolidation_manifest_sha256,
            "comparability": comparability_manifest_sha256,
        },
        "implementation_sha256": {
            Path(__file__).name: sha256_file(
                Path(__file__).resolve()
            ),
        },
        "output_sha256": {
            name: hashlib.sha256(payload).hexdigest()
            for name, payload in payloads.items()
        },
        "output_bytes": {
            name: len(payload)
            for name, payload in payloads.items()
        },
        "coverage": {
            key: analysis["summary"][key]
            for key in (
                "observation_count",
                "profile_count",
                "variant_group_count",
                "variant_pair_count",
                "variant_metric_assessment_count",
                "variant_metric_status_counts",
                "numerical_comparisons_calculated",
            )
        },
    }

    manifest["snapshot_sha256"] = canonical_digest(
        manifest
    )

    payloads["tradeoff_manifest.json"] = json_bytes(
        manifest
    )

    return payloads


def verify_parent_snapshots(
    *,
    observations_path,
    registry_path,
    consolidated_dir,
    comparability_dir,
):
    consolidated = build_consolidated_dataset(
        observations_path=observations_path,
        registry_path=registry_path,
    )

    consolidated_payloads = build_snapshot_payloads(
        consolidated,
        registry_path=registry_path,
        observations_path=observations_path,
    )

    publish_artifacts(
        consolidated_dir,
        consolidated_payloads,
        verify_only=True,
    )

    consolidation_manifest = verify_snapshot(
        consolidated_dir
    )

    consolidation_digest = sha256_file(
        consolidated_dir / MANIFEST_FILENAME
    )

    pairwise = build_pairwise_analysis(
        consolidated,
        input_snapshot_sha256=consolidation_manifest[
            "snapshot_sha256"
        ],
        selected_level="logical",
        registry_path=registry_path,
    )

    pairwise_payloads = build_analysis_artifacts(
        pairwise,
        parent_manifest_sha256=consolidation_digest,
    )

    publish_artifacts(
        comparability_dir,
        pairwise_payloads,
        verify_only=True,
    )

    comparability_manifest_path = (
        comparability_dir / "comparability_manifest.json"
    )

    comparability_manifest = json.loads(
        comparability_manifest_path.read_text(
            encoding="utf-8"
        )
    )

    return {
        "consolidated": consolidated,
        "pairwise": pairwise,
        "consolidation_manifest": consolidation_manifest,
        "comparability_manifest": comparability_manifest,
        "consolidation_manifest_sha256": consolidation_digest,
        "comparability_manifest_sha256": sha256_file(
            comparability_manifest_path
        ),
    }


def main():
    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--observations",
        type=Path,
        default=DEFAULT_OBSERVATIONS,
    )

    parser.add_argument(
        "--registry",
        type=Path,
        default=DEFAULT_REGISTRY,
    )

    parser.add_argument(
        "--consolidated-dir",
        type=Path,
        default=DEFAULT_CONSOLIDATED,
    )

    parser.add_argument(
        "--comparability-dir",
        type=Path,
        default=DEFAULT_COMPARABILITY,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    parser.add_argument(
        "--verify-only",
        action="store_true",
    )

    args = parser.parse_args()

    parents = verify_parent_snapshots(
        observations_path=args.observations,
        registry_path=args.registry,
        consolidated_dir=args.consolidated_dir,
        comparability_dir=args.comparability_dir,
    )

    analysis = build_tradeoff_analysis(
        parents["consolidated"],
        parents["pairwise"],
        consolidation_snapshot_sha256=parents[
            "consolidation_manifest"
        ]["snapshot_sha256"],
        comparability_snapshot_sha256=parents[
            "comparability_manifest"
        ]["snapshot_sha256"],
    )

    payloads = build_tradeoff_artifacts(
        analysis,
        consolidation_manifest_sha256=parents[
            "consolidation_manifest_sha256"
        ],
        comparability_manifest_sha256=parents[
            "comparability_manifest_sha256"
        ],
    )

    output_dir = args.output_dir.resolve()

    protected = (
        args.consolidated_dir.resolve(),
        args.comparability_dir.resolve(),
        args.observations.resolve().parent,
        args.registry.resolve().parent,
    )

    if output_dir in protected:
        raise ValueError(
            "Output directory overlaps a protected input directory"
        )

    result = publish_artifacts(
        output_dir,
        payloads,
        verify_only=args.verify_only,
    )

    publish_artifacts(
        output_dir,
        payloads,
        verify_only=True,
    )

    summary = analysis["summary"]

    manifest = json.loads(
        payloads["tradeoff_manifest.json"]
    )

    print("=" * 72)
    print("ECDLP LITERATURE LOGICAL RESOURCE TRADE-OFF ANALYSIS")
    print("=" * 72)

    print(
        "Logical observations:",
        summary["observation_count"],
    )

    print("Resource profiles:", summary["profile_count"])
    print("Represented sources:", summary["source_count"])

    print(
        "Distinct metric combinations:",
        summary["metric_combination_count"],
    )

    print(
        "Width and gate-count profiles:",
        summary["width_gate_profile_count"],
    )

    print(
        "Width and depth profiles:",
        summary["width_depth_profile_count"],
    )

    print(
        "Duplicate-metric profiles:",
        summary["duplicate_metric_profile_count"],
    )

    print("\nPROFILE COVERAGE")

    for source, count in sorted(
        summary["profiles_by_source"].items()
    ):
        print(f"{source:35s} {count:5d}")

    print("\nVARIANT COMPARISON COVERAGE")

    print(
        "Candidate variant groups:",
        summary["variant_group_count"],
    )

    print(
        "Candidate scenario pairs:",
        summary["variant_pair_count"],
    )

    print(
        "Candidate metric assessments:",
        summary["variant_metric_assessment_count"],
    )

    for source, count in sorted(
        summary["variant_pairs_by_source"].items()
    ):
        print(f"{source:35s} {count:5d}")

    print("\nVARIANT METRIC ASSESSMENT STATUSES")

    for status, count in (
        summary["variant_metric_status_counts"].items()
    ):
        print(f"{status:28s} {count:5d}")

    print(
        "\nNumerical comparisons calculated:",
        summary["numerical_comparisons_calculated"],
    )

    print(
        "Dominance assessments calculated:",
        summary["dominance_assessments_calculated"],
    )

    print(
        "Cross-source rankings calculated:",
        summary["cross_source_rankings_calculated"],
    )

    print("Output directory:", output_dir)
    print("Artifacts written:", result["written"])
    print("Artifacts unchanged:", result["unchanged"])
    print("Snapshot SHA-256:", manifest["snapshot_sha256"])

    print("\nARTIFACT SHA-256")

    for name, payload in payloads.items():
        print(
            f"{name}: "
            f"{hashlib.sha256(payload).hexdigest()}"
        )

    print("\nPASS: Logical trade-off analysis completed.")


if __name__ == "__main__":
    main()
