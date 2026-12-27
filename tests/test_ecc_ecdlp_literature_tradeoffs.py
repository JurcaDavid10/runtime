"""Regression tests for descriptive ECDLP logical resource profiles."""

import copy
import csv
import hashlib
import io
import json

from collections import Counter
from itertools import combinations

import pytest

from analyze_ecc_ecdlp_literature_tradeoffs import (
    DEFAULT_COMPARABILITY,
    DEFAULT_CONSOLIDATED,
    DEFAULT_OBSERVATIONS,
    DEFAULT_OUTPUT,
    DEFAULT_REGISTRY,
    DEPTH_METRICS,
    GATE_METRICS,
    PROFILE_FIELDS,
    build_resource_profiles,
    build_variant_comparisons,
    build_tradeoff_analysis,
    build_tradeoff_artifacts,
    verify_parent_snapshots,
)

from consolidate_ecc_ecdlp_literature import (
    json_bytes,
    publish_artifacts,
    resource_level,
)


@pytest.fixture(scope="module")
def parents():
    return verify_parent_snapshots(
        observations_path=DEFAULT_OBSERVATIONS,
        registry_path=DEFAULT_REGISTRY,
        consolidated_dir=DEFAULT_CONSOLIDATED,
        comparability_dir=DEFAULT_COMPARABILITY,
    )


@pytest.fixture(scope="module")
def logical_records(parents):
    return [
        record
        for record in parents["consolidated"]["records"]
        if resource_level(
            record["observation"]["context"]["metric_id"]
        ) == "logical"
    ]


def generate_analysis(parents):
    return build_tradeoff_analysis(
        parents["consolidated"],
        parents["pairwise"],
        consolidation_snapshot_sha256=parents[
            "consolidation_manifest"
        ]["snapshot_sha256"],
        comparability_snapshot_sha256=parents[
            "comparability_manifest"
        ]["snapshot_sha256"],
    )


@pytest.fixture(scope="module")
def analysis(parents):
    return generate_analysis(parents)


@pytest.fixture(scope="module")
def payloads(parents, analysis):
    return build_tradeoff_artifacts(
        analysis,
        consolidation_manifest_sha256=parents[
            "consolidation_manifest_sha256"
        ],
        comparability_manifest_sha256=parents[
            "comparability_manifest_sha256"
        ],
    )


def test_all_logical_records_preserved_exactly(
    logical_records,
    analysis,
):
    expected = {
        record["observation"]["observation_id"]: record
        for record in logical_records
    }

    actual = {}

    for profile in analysis["profiles"]:
        for record in profile["records"]:
            identifier = record["observation"][
                "observation_id"
            ]

            assert identifier not in actual

            actual[identifier] = record

    assert actual == expected


def test_profile_identifiers_and_context_consistency(
    analysis,
):
    identifiers = set()

    for profile in analysis["profiles"]:
        identity = {
            field: profile[field]
            for field in PROFILE_FIELDS
        }

        expected = hashlib.sha256(
            json_bytes(identity)
        ).hexdigest()

        assert profile["profile_id"] == expected
        assert expected not in identifiers

        identifiers.add(expected)

        for record in profile["records"]:
            observation = record["observation"]

            for field in PROFILE_FIELDS:
                value = (
                    observation[field]
                    if field in observation
                    else observation["context"][field]
                )

                assert profile[field] == value


def test_resource_vector_coverage_flags(analysis):
    for profile in analysis["profiles"]:
        counts = Counter(
            record["observation"]["context"]["metric_id"]
            for record in profile["records"]
        )

        metrics = set(counts)

        assert profile["metric_ids"] == sorted(metrics)
        assert profile["metric_count"] == len(metrics)

        assert profile["observation_count"] == sum(
            counts.values()
        )

        assert profile["duplicate_metric_ids"] == sorted(
            metric
            for metric, count in counts.items()
            if count > 1
        )

        assert profile["has_width_gate_counts"] == (
            "logical_qubits" in metrics
            and bool(metrics & GATE_METRICS)
        )

        assert profile["has_width_depth"] == (
            "logical_qubits" in metrics
            and bool(metrics & DEPTH_METRICS)
        )


def test_profile_records_are_independent_copies(parents):
    source = parents["consolidated"]

    original = copy.deepcopy(source)

    profiles = build_resource_profiles(source)

    profiles[0]["records"][0]["observation"]["notes"].append(
        "Synthetic mutation test"
    )

    assert source == original


def test_duplicate_observation_is_rejected(
    parents,
    logical_records,
):
    consolidated = copy.deepcopy(
        parents["consolidated"]
    )

    consolidated["records"].append(
        copy.deepcopy(logical_records[0])
    )

    with pytest.raises(
        ValueError,
        match="Duplicate logical observation",
    ):
        build_resource_profiles(consolidated)


def test_normalization_identity_and_metric_mismatch_rejected(
    logical_records,
):
    invalid_identity = copy.deepcopy(logical_records[0])

    invalid_identity["normalized"]["observation_id"] = (
        "test_invalid_identity"
    )

    with pytest.raises(
        ValueError,
        match="Normalization identity mismatch",
    ):
        build_resource_profiles({
            "records": [invalid_identity]
        })

    invalid_metric = copy.deepcopy(logical_records[0])

    invalid_metric["normalized"]["metric_id"] = (
        "test_invalid_metric"
    )

    with pytest.raises(
        ValueError,
        match="Normalization metric mismatch",
    ):
        build_resource_profiles({
            "records": [invalid_metric]
        })


def test_ambiguous_duplicate_metric_profile_is_preserved(
    parents,
    logical_records,
):
    consolidated = copy.deepcopy(
        parents["consolidated"]
    )

    original = next(
        record
        for record in logical_records
        if record["observation"]["source_id"] == "babbush_2026"
        and record["observation"]["scenario_id"] == "low_gates"
        and record["observation"]["context"]["metric_id"]
        == "logical_qubits"
    )

    duplicate = copy.deepcopy(original)

    identifier = "test_duplicate_metric_observation"

    duplicate["observation"]["observation_id"] = identifier
    duplicate["normalized"]["observation_id"] = identifier

    consolidated["records"].append(duplicate)

    profiles = build_resource_profiles(consolidated)

    ambiguous = next(
        profile
        for profile in profiles
        if profile["source_id"] == "babbush_2026"
        and profile["scenario_id"] == "low_gates"
    )

    assert ambiguous["duplicate_metric_ids"] == [
        "logical_qubits"
    ]

    assert ambiguous["observation_count"] == 3

    comparisons = build_variant_comparisons(
        profiles,
        parents["pairwise"],
    )

    for comparison in comparisons:
        assert ambiguous["profile_id"] not in (
            comparison["left_profile_id"],
            comparison["right_profile_id"],
        )


def test_complete_candidate_variant_coverage(analysis):
    expected = set()

    fields = [
        field
        for field in PROFILE_FIELDS
        if field != "scenario_id"
    ]

    for left, right in combinations(
        analysis["profiles"], 2
    ):
        if any(
            left[field] != right[field]
            for field in fields
        ):
            continue

        if (
            left["duplicate_metric_ids"]
            or right["duplicate_metric_ids"]
        ):
            continue

        shared = (
            set(left["metric_ids"])
            & set(right["metric_ids"])
        )

        if "logical_qubits" not in shared:
            continue

        if not shared & (GATE_METRICS | DEPTH_METRICS):
            continue

        expected.add(tuple(sorted((
            left["profile_id"],
            right["profile_id"],
        ))))

    actual = {
        tuple(sorted((
            comparison["left_profile_id"],
            comparison["right_profile_id"],
        )))
        for comparison in analysis["comparisons"]
    }

    assert actual == expected

    assert len(actual) == len(
        analysis["comparisons"]
    )


def test_variant_assessments_preserve_parent_semantics(
    analysis,
    parents,
):
    parent_pairs = {
        pair["pair_id"]: pair
        for pair in parents["pairwise"]["pairs"]
    }

    profiles = {
        profile["profile_id"]: profile
        for profile in analysis["profiles"]
    }

    for comparison in analysis["comparisons"]:
        left = profiles[comparison["left_profile_id"]]
        right = profiles[comparison["right_profile_id"]]

        assert left["source_id"] == right["source_id"]

        assert left["edition_identifier"] == (
            right["edition_identifier"]
        )

        left_ids = {
            record["observation"]["observation_id"]
            for record in left["records"]
        }

        right_ids = {
            record["observation"]["observation_id"]
            for record in right["records"]
        }

        for assessment in comparison["metric_assessments"]:
            parent = parent_pairs[assessment["pair_id"]]

            assert assessment["left_observation_id"] in left_ids
            assert assessment["right_observation_id"] in right_ids

            assert {
                assessment["left_observation_id"],
                assessment["right_observation_id"],
            } == {
                parent["left"]["observation_id"],
                parent["right"]["observation_id"],
            }

            assert assessment["metric_id"] == parent["metric_id"]
            assert assessment["status"] == parent["status"]
            assert assessment["reasons"] == parent["reasons"]

            assert assessment["direct_context_comparable"] == (
                parent["direct_context_comparable"]
            )


def test_numerical_comparison_and_dominance_are_disabled(
    analysis,
):
    summary = analysis["summary"]

    assert summary["numerical_comparisons_calculated"] == 0
    assert summary["dominance_assessments_calculated"] == 0
    assert summary["cross_source_rankings_calculated"] == 0

    for profile in analysis["profiles"]:
        assert profile["execution_equivalence_established"] is False

    for comparison in analysis["comparisons"]:
        assert (
            comparison["numerical_comparison_performed"]
            is False
        )

        assert (
            comparison["dominance_assessment_performed"]
            is False
        )


def test_summary_coverage_matches_records(analysis):
    profiles = analysis["profiles"]
    comparisons = analysis["comparisons"]
    summary = analysis["summary"]

    assert summary["profile_count"] == len(profiles)

    assert summary["observation_count"] == sum(
        len(profile["records"])
        for profile in profiles
    )

    assert summary["profiles_by_source"] == dict(Counter(
        profile["source_id"]
        for profile in profiles
    ))

    assert summary["profiles_by_scope"] == dict(Counter(
        profile["scope"]
        for profile in profiles
    ))

    assert summary["variant_pair_count"] == len(
        comparisons
    )

    assert summary["variant_group_count"] == len({
        comparison["variant_group_id"]
        for comparison in comparisons
    })

    assessments = [
        assessment
        for comparison in comparisons
        for assessment in comparison["metric_assessments"]
    ]

    assert summary["variant_metric_assessment_count"] == len(
        assessments
    )

    counts = Counter(
        assessment["status"]
        for assessment in assessments
    )

    assert summary["variant_metric_status_counts"] == {
        status: counts[status]
        for status in (
            "comparable",
            "contextual_only",
            "incompatible",
        )
    }

    assert summary["variant_restriction_reason_counts"] == (
        dict(Counter(
            reason
            for assessment in assessments
            for reason in assessment["reasons"]
        ))
    )


def test_babbush_strict_estimated_bounds_are_preserved(
    analysis,
):
    profiles = [
        profile
        for profile in analysis["profiles"]
        if profile["source_id"] == "babbush_2026"
    ]

    assert len(profiles) == 2

    values = {}

    for profile in profiles:
        for record in profile["records"]:
            observation = record["observation"]
            normalized = record["normalized"]

            assert observation["context"]["value_kind"] == (
                "estimated_upper_bound"
            )

            assert observation["reported_value"]["relation"] == "lt"
            assert normalized["relation"] == "lt"

            values[
                profile["scenario_id"],
                observation["context"]["metric_id"],
            ] = normalized["values"]

    expected = {
        ("low_qubits", "logical_qubits"): "1200",
        ("low_qubits", "toffoli_count"): "90000000",
        ("low_gates", "logical_qubits"): "1450",
        ("low_gates", "toffoli_count"): "70000000",
    }

    for key, value in expected.items():
        assert values[key] == [{
            "numerator": value,
            "denominator": "1",
        }]


def test_analysis_independent_of_input_order(
    parents,
    analysis,
):
    reordered = copy.deepcopy(parents)

    reordered["consolidated"]["records"].reverse()
    reordered["pairwise"]["pairs"].reverse()

    assert generate_analysis(reordered) == analysis


def test_missing_parent_assessment_is_rejected(
    analysis,
    parents,
):
    pairwise = copy.deepcopy(parents["pairwise"])

    identifier = analysis["comparisons"][0][
        "metric_assessments"
    ][0]["pair_id"]

    pairwise["pairs"] = [
        pair
        for pair in pairwise["pairs"]
        if pair["pair_id"] != identifier
    ]

    with pytest.raises(
        ValueError,
        match="Missing parent assessment",
    ):
        build_variant_comparisons(
            analysis["profiles"],
            pairwise,
        )


def test_mismatched_parent_snapshot_is_rejected(parents):
    with pytest.raises(
        ValueError,
        match="parent snapshot mismatch",
    ):
        build_tradeoff_analysis(
            parents["consolidated"],
            parents["pairwise"],
            consolidation_snapshot_sha256="0" * 64,
            comparability_snapshot_sha256=parents[
                "comparability_manifest"
            ]["snapshot_sha256"],
        )


def test_csv_roundtrip_preserves_structured_records(
    analysis,
    payloads,
):
    profile_rows = list(csv.DictReader(io.StringIO(
        payloads["resource_profiles.csv"].decode("utf-8")
    )))

    variant_rows = list(csv.DictReader(io.StringIO(
        payloads["variant_comparisons.csv"].decode("utf-8")
    )))

    profiles = {
        profile["profile_id"]: profile
        for profile in analysis["profiles"]
    }

    comparisons = {
        comparison["variant_pair_id"]: comparison
        for comparison in analysis["comparisons"]
    }

    assert len(profile_rows) == len(profiles)
    assert len(variant_rows) == len(comparisons)

    assert {
        row["profile_id"] for row in profile_rows
    } == set(profiles)

    assert {
        row["variant_pair_id"] for row in variant_rows
    } == set(comparisons)

    for row in profile_rows:
        profile = profiles[row["profile_id"]]

        assert json.loads(row["records_json"]) == (
            profile["records"]
        )

        assert json.loads(row["metric_ids_json"]) == (
            profile["metric_ids"]
        )

        assert int(row["observation_count"]) == (
            profile["observation_count"]
        )

    for row in variant_rows:
        comparison = comparisons[row["variant_pair_id"]]

        assert json.loads(row["metric_assessments_json"]) == (
            comparison["metric_assessments"]
        )

        assert json.loads(row["status_counts_json"]) == (
            comparison["status_counts"]
        )


def test_manifest_verifies_parent_and_artifacts(
    parents,
    payloads,
):
    manifest = json.loads(
        payloads["tradeoff_manifest.json"]
    )

    assert manifest["consolidation_snapshot_sha256"] == (
        parents["consolidation_manifest"]["snapshot_sha256"]
    )

    assert manifest["comparability_snapshot_sha256"] == (
        parents["comparability_manifest"]["snapshot_sha256"]
    )

    assert manifest["parent_manifest_sha256"] == {
        "consolidation": parents[
            "consolidation_manifest_sha256"
        ],
        "comparability": parents[
            "comparability_manifest_sha256"
        ],
    }

    names = set(payloads) - {"tradeoff_manifest.json"}

    assert set(manifest["output_sha256"]) == names
    assert set(manifest["output_bytes"]) == names

    for name in names:
        assert hashlib.sha256(payloads[name]).hexdigest() == (
            manifest["output_sha256"][name]
        )

        assert len(payloads[name]) == (
            manifest["output_bytes"][name]
        )

    snapshot = manifest.pop("snapshot_sha256")

    assert hashlib.sha256(
        json_bytes(manifest)
    ).hexdigest() == snapshot


def test_artifact_publication_is_idempotent(
    tmp_path,
    payloads,
):
    initial = publish_artifacts(
        tmp_path,
        payloads,
    )

    assert initial["written"] == len(payloads)
    assert initial["unchanged"] == 0

    repeated = publish_artifacts(
        tmp_path,
        payloads,
    )

    assert repeated["written"] == 0
    assert repeated["unchanged"] == len(payloads)

    verified = publish_artifacts(
        tmp_path,
        payloads,
        verify_only=True,
    )

    assert verified["written"] == 0
    assert verified["unchanged"] == len(payloads)


def test_published_snapshot_matches_rebuilt_artifacts(
    payloads,
):
    for name, expected in payloads.items():
        path = DEFAULT_OUTPUT / name

        assert path.is_file()
        assert path.read_bytes() == expected
