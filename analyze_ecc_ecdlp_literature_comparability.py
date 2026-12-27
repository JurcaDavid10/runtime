"""Generate conservative pairwise ECDLP literature assessments."""

from __future__ import annotations

import argparse
import hashlib

from collections import Counter, defaultdict
from dataclasses import asdict, is_dataclass
from itertools import combinations
from math import comb
from pathlib import Path

from consolidate_ecc_ecdlp_literature import (
    DEFAULT_OUTPUT as DEFAULT_CONSOLIDATED,
    DEFAULT_OBSERVATIONS,
    DEFAULT_REGISTRY,
    MANIFEST_FILENAME,
    build_consolidated_dataset,
    build_snapshot_payloads,
    compact_json,
    csv_bytes,
    json_bytes,
    publish_artifacts,
    resource_level,
    sha256_file,
    verify_snapshot,
)

from ecc_ecdlp_literature_normalization import (
    assess_observation_comparability,
)


DEFAULT_OUTPUT_ROOT = DEFAULT_CONSOLIDATED.parent

SCHEMA_VERSION = 1

STATUSES = (
    "comparable",
    "contextual_only",
    "incompatible",
)


def complete_status_counts(values) -> dict:
    counts = Counter(values)

    unknown = set(counts) - set(STATUSES)

    if unknown:
        raise ValueError(f"Unknown comparison statuses: {unknown}")

    return {
        status: counts[status]
        for status in STATUSES
    }


def assessment_dict(assessment) -> dict:
    if is_dataclass(assessment):
        result = asdict(assessment)

    elif isinstance(assessment, dict):
        result = dict(assessment)

    elif hasattr(assessment, "_asdict"):
        result = assessment._asdict()

    else:
        raise TypeError(
            f"Unsupported assessment type: {type(assessment)}"
        )

    if result["status"] not in STATUSES:
        raise ValueError(
            f"Unsupported assessment status: {result['status']}"
        )

    reasons = result["reasons"]

    if not isinstance(reasons, (list, tuple)):
        raise ValueError("Invalid assessment reasons")

    if not all(
        isinstance(reason, str) and reason
        for reason in reasons
    ):
        raise ValueError("Invalid assessment reason")

    return {
        "status": result["status"],
        "reasons": sorted(set(reasons)),
    }


def observation_reference(observation: dict) -> dict:
    context = observation["context"]

    return {
        "observation_id": observation["observation_id"],
        "source_id": observation["source_id"],
        "edition_identifier": observation["edition_identifier"],
        "scenario_id": observation["scenario_id"],
        "field_type": context["field_type"],
        "field_bits": context["field_bits"],
        "curve_id": context["curve_id"],
        "scope": context["scope"],
        "value_kind": context["value_kind"],
        "definition_id": context["definition_id"],
    }


def assess_pair(
    left: dict,
    right: dict,
    *,
    registry_path: Path = DEFAULT_REGISTRY,
) -> dict:
    left, right = sorted(
        (left, right),
        key=lambda item: item["observation_id"],
    )

    left_id = left["observation_id"]
    right_id = right["observation_id"]

    if left_id == right_id:
        raise ValueError("Self-comparison is not supported")

    metric_id = left["context"]["metric_id"]

    if metric_id != right["context"]["metric_id"]:
        raise ValueError("Pairwise assessment requires matching metrics")

    assessment = assessment_dict(
        assess_observation_comparability(
            left,
            right,
            registry_path=registry_path,
        )
    )

    pair_id = hashlib.sha256(
        json_bytes([left_id, right_id])
    ).hexdigest()

    return {
        "pair_id": pair_id,
        "metric_id": metric_id,
        "resource_level": resource_level(metric_id),
        "left": observation_reference(left),
        "right": observation_reference(right),
        "source_relationship": (
            "within_source"
            if left["source_id"] == right["source_id"]
            else "cross_source"
        ),
        "status": assessment["status"],
        "reasons": assessment["reasons"],
        "direct_context_comparable": (
            assessment["status"] == "comparable"
        ),
        "numerical_comparison_performed": False,
    }


def build_summary(
    observations: list[dict],
    pairs: list[dict],
    selected_level: str,
) -> dict:
    metric_counts = Counter(
        item["context"]["metric_id"]
        for item in observations
    )

    possible = comb(len(observations), 2)

    same_metric = sum(
        comb(count, 2)
        for count in metric_counts.values()
    )

    if len(pairs) != same_metric:
        raise ValueError("Pairwise assessment cardinality mismatch")

    if len({item["pair_id"] for item in pairs}) != len(pairs):
        raise ValueError("Duplicate pairwise assessment")

    by_metric = {}

    for metric_id, count in sorted(metric_counts.items()):
        selected = [
            pair
            for pair in pairs
            if pair["metric_id"] == metric_id
        ]

        if len(selected) != comb(count, 2):
            raise ValueError(
                f"Metric pair cardinality mismatch: {metric_id}"
            )

        by_metric[metric_id] = {
            "observation_count": count,
            "assessed_pairs": len(selected),
            "status_counts": complete_status_counts(
                pair["status"]
                for pair in selected
            ),
        }

    relationships = {}

    for relationship in ("within_source", "cross_source"):
        selected = [
            pair
            for pair in pairs
            if pair["source_relationship"] == relationship
        ]

        relationships[relationship] = {
            "assessed_pairs": len(selected),
            "status_counts": complete_status_counts(
                pair["status"]
                for pair in selected
            ),
        }

    reason_counts = Counter(
        reason
        for pair in pairs
        for reason in pair["reasons"]
    )

    status_counts = complete_status_counts(
        pair["status"]
        for pair in pairs
    )

    return {
        "resource_level": selected_level,
        "observation_count": len(observations),
        "source_count": len({
            item["source_id"]
            for item in observations
        }),
        "metric_count": len(metric_counts),
        "possible_unordered_pairs": possible,
        "same_metric_pairs": same_metric,
        "assessed_pairs": len(pairs),
        "excluded_different_metric_pairs": possible - same_metric,
        "status_counts": status_counts,
        "metric_coverage": by_metric,
        "source_relationship_counts": relationships,
        "reason_counts": dict(sorted(reason_counts.items())),
        "reason_counting_policy": (
            "Each distinct reason is counted once per affected pair."
        ),
        "comparison_policy": "same_metric_context_assessment_only",
        "numerical_comparisons_calculated": 0,
    }


def build_pairwise_analysis(
    consolidated: dict,
    *,
    input_snapshot_sha256: str,
    selected_level: str = "logical",
    registry_path: Path = DEFAULT_REGISTRY,
) -> dict:
    if selected_level not in ("logical", "physical"):
        raise ValueError("Unsupported resource level")

    observations = sorted(
        (
            record["observation"]
            for record in consolidated["records"]
            if resource_level(
                record["observation"]["context"]["metric_id"]
            ) == selected_level
        ),
        key=lambda item: item["observation_id"],
    )

    grouped = defaultdict(list)

    for observation in observations:
        metric_id = observation["context"]["metric_id"]

        grouped[metric_id].append(observation)

    pairs = []

    for metric_id in sorted(grouped):
        for left, right in combinations(grouped[metric_id], 2):
            pairs.append(
                assess_pair(
                    left,
                    right,
                    registry_path=registry_path,
                )
            )

    return {
        "schema_version": SCHEMA_VERSION,
        "analysis_kind": "ecdlp_literature_pairwise_comparability",
        "input_snapshot_sha256": input_snapshot_sha256,
        "resource_level": selected_level,
        "pairs": pairs,
        "summary": build_summary(
            observations,
            pairs,
            selected_level,
        ),
    }


PAIR_COLUMNS = (
    "pair_id",
    "resource_level",
    "metric_id",
    "left_observation_id",
    "right_observation_id",
    "left_source_id",
    "right_source_id",
    "left_scenario_id",
    "right_scenario_id",
    "source_relationship",
    "status",
    "direct_context_comparable",
    "numerical_comparison_performed",
    "reasons_json",
    "left_context_json",
    "right_context_json",
)


def pair_csv_row(pair: dict) -> dict:
    return {
        "pair_id": pair["pair_id"],
        "resource_level": pair["resource_level"],
        "metric_id": pair["metric_id"],
        "left_observation_id": pair["left"]["observation_id"],
        "right_observation_id": pair["right"]["observation_id"],
        "left_source_id": pair["left"]["source_id"],
        "right_source_id": pair["right"]["source_id"],
        "left_scenario_id": pair["left"]["scenario_id"],
        "right_scenario_id": pair["right"]["scenario_id"],
        "source_relationship": pair["source_relationship"],
        "status": pair["status"],
        "direct_context_comparable": pair["direct_context_comparable"],
        "numerical_comparison_performed": (
            pair["numerical_comparison_performed"]
        ),
        "reasons_json": compact_json(pair["reasons"]),
        "left_context_json": compact_json(pair["left"]),
        "right_context_json": compact_json(pair["right"]),
    }


def build_analysis_artifacts(
    analysis: dict,
    *,
    parent_manifest_sha256: str,
) -> dict[str, bytes]:
    common = {
        "schema_version": analysis["schema_version"],
        "analysis_kind": analysis["analysis_kind"],
        "input_snapshot_sha256": analysis["input_snapshot_sha256"],
        "resource_level": analysis["resource_level"],
    }

    payloads = {
        "pairwise_assessments.json": json_bytes({
            **common,
            "pairs": analysis["pairs"],
        }),
        "pairwise_assessments.csv": csv_bytes(
            PAIR_COLUMNS,
            (
                pair_csv_row(pair)
                for pair in analysis["pairs"]
            ),
        ),
        "comparability_summary.json": json_bytes({
            **common,
            **analysis["summary"],
        }),
    }

    manifest = {
        **common,
        "manifest_kind": "ecdlp_literature_comparability_manifest",
        "parent_manifest_sha256": parent_manifest_sha256,
        "implementation_sha256": {
            Path(__file__).name: sha256_file(
                Path(__file__).resolve()
            ),
        },
        "output_sha256": {
            name: hashlib.sha256(payload).hexdigest()
            for name, payload in sorted(payloads.items())
        },
        "output_bytes": {
            name: len(payload)
            for name, payload in sorted(payloads.items())
        },
        "coverage": {
            "observation_count": analysis["summary"]["observation_count"],
            "assessed_pairs": analysis["summary"]["assessed_pairs"],
            "status_counts": analysis["summary"]["status_counts"],
            "numerical_comparisons_calculated": 0,
        },
    }

    manifest["snapshot_sha256"] = hashlib.sha256(
        json_bytes(manifest)
    ).hexdigest()

    return {
        **payloads,
        "comparability_manifest.json": json_bytes(manifest),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)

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
        "--output-dir",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--resource-level",
        choices=("logical", "physical"),
        default="logical",
    )

    parser.add_argument(
        "--verify-only",
        action="store_true",
    )

    args = parser.parse_args()

    output_dir = args.output_dir or (
        DEFAULT_OUTPUT_ROOT
        / f"{args.resource_level}_comparability"
    )

    consolidated = build_consolidated_dataset(
        args.observations,
        args.registry,
    )

    # Reject stale or modified parent artifacts.
    publish_artifacts(
        args.consolidated_dir,
        build_snapshot_payloads(
            consolidated,
            registry_path=args.registry,
            observations_path=args.observations,
        ),
        verify_only=True,
    )

    parent = verify_snapshot(args.consolidated_dir)

    parent_manifest_path = (
        args.consolidated_dir / MANIFEST_FILENAME
    )

    parent_manifest_sha256 = sha256_file(parent_manifest_path)

    analysis = build_pairwise_analysis(
        consolidated,
        input_snapshot_sha256=parent["snapshot_sha256"],
        selected_level=args.resource_level,
        registry_path=args.registry,
    )

    payloads = build_analysis_artifacts(
        analysis,
        parent_manifest_sha256=parent_manifest_sha256,
    )

    result = publish_artifacts(
        output_dir,
        payloads,
        verify_only=args.verify_only,
    )

    # Confirm all generated artifact bytes.
    publish_artifacts(
        output_dir,
        payloads,
        verify_only=True,
    )

    summary = analysis["summary"]

    print("=" * 72)
    print("ECDLP LITERATURE PAIRWISE COMPARABILITY ANALYSIS")
    print("=" * 72)

    print("Resource level:", args.resource_level)
    print("Input snapshot:", parent["snapshot_sha256"])
    print("Observations:", summary["observation_count"])
    print("Possible pairs:", summary["possible_unordered_pairs"])
    print("Assessed pairs:", summary["assessed_pairs"])

    print(
        "Excluded different-metric pairs:",
        summary["excluded_different_metric_pairs"],
    )

    print("\nSTATUS COUNTS")

    for status, count in summary["status_counts"].items():
        print(f"{status:28s} {count:5d}")

    print("\nSOURCE RELATIONSHIPS")

    for name, values in summary[
        "source_relationship_counts"
    ].items():
        print(f"{name:28s} {values['assessed_pairs']:5d}")

    print("\nCOMPARABILITY REASONS")

    for reason, count in sorted(
        summary["reason_counts"].items(),
        key=lambda item: (-item[1], item[0]),
    ):
        print(f"{count:5d}  {reason}")

    print()
    print("Numerical comparisons calculated: 0")
    print("Output directory:", output_dir)
    print("Artifacts written:", result["written"])
    print("Artifacts unchanged:", result["unchanged"])

    print("\nARTIFACT SHA-256")

    for name, payload in payloads.items():
        print(f"{name}: {hashlib.sha256(payload).hexdigest()}")

    print()
    print("PASS: ECDLP literature comparability analysis completed.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
