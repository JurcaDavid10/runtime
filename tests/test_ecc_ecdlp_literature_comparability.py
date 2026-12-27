"""Regression tests for ECDLP literature pairwise comparability."""

import copy
import csv
import hashlib
import io
import json

from collections import Counter, defaultdict
from itertools import combinations
from math import comb

import pytest

from analyze_ecc_ecdlp_literature_comparability import (
    assess_pair,
    build_pairwise_analysis,
    build_analysis_artifacts,
)

from consolidate_ecc_ecdlp_literature import (
    DEFAULT_OUTPUT,
    MANIFEST_FILENAME,
    build_consolidated_dataset,
    json_bytes,
    publish_artifacts,
    resource_level,
    sha256_file,
    verify_snapshot,
)

from ecc_ecdlp_literature_normalization import (
    assess_observation_comparability,
)


@pytest.fixture(scope="module")
def consolidated():
    return build_consolidated_dataset()


@pytest.fixture(scope="module")
def parent_manifest():
    return verify_snapshot(DEFAULT_OUTPUT)


@pytest.fixture(scope="module")
def logical_observations(consolidated):
    return [
        record["observation"]
        for record in consolidated["records"]
        if resource_level(
            record["observation"]["context"]["metric_id"]
        ) == "logical"
    ]


@pytest.fixture(scope="module")
def analysis(consolidated, parent_manifest):
    return build_pairwise_analysis(
        consolidated,
        input_snapshot_sha256=parent_manifest[
            "snapshot_sha256"
        ],
        selected_level="logical",
    )


@pytest.fixture(scope="module")
def payloads(analysis):
    return build_analysis_artifacts(
        analysis,
        parent_manifest_sha256=sha256_file(
            DEFAULT_OUTPUT / MANIFEST_FILENAME
        ),
    )


@pytest.fixture
def babbush_pair(logical_observations):
    observations = {
        observation["observation_id"]: observation
        for observation in logical_observations
    }

    return (
        copy.deepcopy(
            observations[
                "babbush_2026_low_gates_logical_qubits"
            ]
        ),
        copy.deepcopy(
            observations[
                "babbush_2026_low_qubits_logical_qubits"
            ]
        ),
    )


def test_complete_same_metric_pair_coverage(
    logical_observations,
    analysis,
):
    groups = defaultdict(list)

    for observation in logical_observations:
        groups[observation["context"]["metric_id"]].append(
            observation["observation_id"]
        )

    expected = {
        tuple(sorted((left, right)))
        for identifiers in groups.values()
        for left, right in combinations(identifiers, 2)
    }

    actual = {
        (
            pair["left"]["observation_id"],
            pair["right"]["observation_id"],
        )
        for pair in analysis["pairs"]
    }

    assert actual == expected
    assert len(analysis["pairs"]) == len(expected)

    summary = analysis["summary"]

    assert summary["observation_count"] == len(
        logical_observations
    )

    assert summary["assessed_pairs"] == len(expected)

    assert summary["possible_unordered_pairs"] == comb(
        len(logical_observations), 2
    )

    assert summary["excluded_different_metric_pairs"] == (
        comb(len(logical_observations), 2) - len(expected)
    )


def test_pair_identifiers_unique_and_canonical(analysis):
    identifiers = set()

    for pair in analysis["pairs"]:
        left = pair["left"]["observation_id"]
        right = pair["right"]["observation_id"]

        assert left < right

        expected_id = hashlib.sha256(
            json_bytes([left, right])
        ).hexdigest()

        assert pair["pair_id"] == expected_id
        assert pair["pair_id"] not in identifiers

        identifiers.add(pair["pair_id"])


def test_comparison_status_summary(analysis):
    actual = Counter(
        pair["status"]
        for pair in analysis["pairs"]
    )

    expected = {
        status: actual[status]
        for status in (
            "comparable",
            "contextual_only",
            "incompatible",
        )
    }

    assert analysis["summary"]["status_counts"] == expected

    for pair in analysis["pairs"]:
        assert pair["direct_context_comparable"] == (
            pair["status"] == "comparable"
        )


def test_unknown_execution_contract_blocks_comparison(
    logical_observations,
    analysis,
):
    observations = {
        item["observation_id"]: item
        for item in logical_observations
    }

    for pair in analysis["pairs"]:
        left = observations[
            pair["left"]["observation_id"]
        ]

        right = observations[
            pair["right"]["observation_id"]
        ]

        if (
            left["context"]["execution_contract_id"] is None
            or right["context"]["execution_contract_id"] is None
        ):
            assert pair["status"] != "comparable"

            assert (
                "missing:execution_contract_id"
                in pair["reasons"]
            )


def test_no_numerical_comparisons_performed(analysis):
    assert (
        analysis["summary"]["numerical_comparisons_calculated"]
        == 0
    )

    for pair in analysis["pairs"]:
        assert pair["numerical_comparison_performed"] is False

        assert "ratio" not in pair
        assert "percentage_improvement" not in pair
        assert "ranking" not in pair


def test_reason_counts_match_pair_records(analysis):
    expected = Counter()

    for pair in analysis["pairs"]:
        reasons = pair["reasons"]

        assert reasons == sorted(set(reasons))

        expected.update(reasons)

    assert analysis["summary"]["reason_counts"] == dict(
        expected
    )


def test_source_relationship_classification(analysis):
    expected = Counter()

    for pair in analysis["pairs"]:
        relationship = (
            "within_source"
            if pair["left"]["source_id"]
            == pair["right"]["source_id"]
            else "cross_source"
        )

        assert pair["source_relationship"] == relationship

        expected[relationship] += 1

    for relationship, count in expected.items():
        assert (
            analysis["summary"]["source_relationship_counts"]
            [relationship]["assessed_pairs"]
            == count
        )


def test_pair_assessment_matches_existing_semantic_engine(
    babbush_pair,
):
    left, right = babbush_pair

    expected = assess_observation_comparability(
        left,
        right,
    )

    actual = assess_pair(left, right)

    assert actual["status"] == expected.status

    assert actual["reasons"] == sorted(
        set(expected.reasons)
    )


def test_pair_assessment_is_symmetric(babbush_pair):
    left, right = babbush_pair

    assert assess_pair(left, right) == assess_pair(right, left)


def test_self_comparison_is_rejected(babbush_pair):
    left, _ = babbush_pair

    with pytest.raises(ValueError):
        assess_pair(left, left)


def test_different_metrics_are_rejected(logical_observations):
    left = logical_observations[0]

    right = next(
        observation
        for observation in logical_observations
        if observation["context"]["metric_id"]
        != left["context"]["metric_id"]
    )

    with pytest.raises(ValueError):
        assess_pair(left, right)


def test_synthetic_equivalent_execution_contract(
    babbush_pair,
):
    left, right = babbush_pair

    # Synthetic test fixtures only.
    # No published literature observations are modified.
    contract = "test_equivalent_execution_contract"

    left["context"]["execution_contract_id"] = contract
    right["context"]["execution_contract_id"] = contract

    result = assess_pair(left, right)

    assert result["status"] == "comparable"
    assert result["direct_context_comparable"] is True

    # Contextual equivalence does not itself authorize
    # a numerical comparison by this engine.
    assert result["numerical_comparison_performed"] is False


def test_synthetic_different_execution_contracts(
    babbush_pair,
):
    left, right = babbush_pair

    left["context"]["execution_contract_id"] = (
        "test_execution_contract_a"
    )

    right["context"]["execution_contract_id"] = (
        "test_execution_contract_b"
    )

    result = assess_pair(left, right)

    assert result["status"] == "contextual_only"

    assert (
        "different:execution_contract_id"
        in result["reasons"]
    )

    assert result["direct_context_comparable"] is False


def test_csv_preserves_pairwise_assessments(
    analysis,
    payloads,
):
    rows = list(
        csv.DictReader(
            io.StringIO(
                payloads["pairwise_assessments.csv"].decode(
                    "utf-8"
                )
            )
        )
    )

    pairs = {
        pair["pair_id"]: pair
        for pair in analysis["pairs"]
    }

    assert len(rows) == len(pairs)

    assert {row["pair_id"] for row in rows} == set(pairs)

    for row in rows:
        pair = pairs[row["pair_id"]]

        assert row["metric_id"] == pair["metric_id"]
        assert row["status"] == pair["status"]

        assert (
            row["source_relationship"]
            == pair["source_relationship"]
        )

        assert json.loads(row["reasons_json"]) == (
            pair["reasons"]
        )


def test_manifest_verifies_parent_and_artifacts(
    parent_manifest,
    payloads,
):
    manifest = json.loads(
        payloads["comparability_manifest.json"]
    )

    assert manifest["input_snapshot_sha256"] == (
        parent_manifest["snapshot_sha256"]
    )

    assert manifest["parent_manifest_sha256"] == sha256_file(
        DEFAULT_OUTPUT / MANIFEST_FILENAME
    )

    artifact_names = set(payloads) - {
        "comparability_manifest.json"
    }

    assert set(manifest["output_sha256"]) == artifact_names

    assert set(manifest["output_bytes"]) == artifact_names

    for name in artifact_names:
        assert hashlib.sha256(payloads[name]).hexdigest() == (
            manifest["output_sha256"][name]
        )

        assert len(payloads[name]) == (
            manifest["output_bytes"][name]
        )

    unsigned = dict(manifest)

    snapshot = unsigned.pop("snapshot_sha256")

    assert hashlib.sha256(
        json_bytes(unsigned)
    ).hexdigest() == snapshot


def test_generation_is_deterministic(
    consolidated,
    parent_manifest,
    payloads,
):
    repeated = build_pairwise_analysis(
        consolidated,
        input_snapshot_sha256=parent_manifest[
            "snapshot_sha256"
        ],
        selected_level="logical",
    )

    repeated_payloads = build_analysis_artifacts(
        repeated,
        parent_manifest_sha256=sha256_file(
            DEFAULT_OUTPUT / MANIFEST_FILENAME
        ),
    )

    assert repeated_payloads == payloads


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


def test_physical_resource_level_is_supported(
    consolidated,
    parent_manifest,
):
    physical = [
        item["observation"]
        for item in consolidated["records"]
        if resource_level(
            item["observation"]["context"]["metric_id"]
        ) == "physical"
    ]

    counts = Counter(
        item["context"]["metric_id"]
        for item in physical
    )

    expected_pairs = sum(
        comb(count, 2)
        for count in counts.values()
    )

    result = build_pairwise_analysis(
        consolidated,
        input_snapshot_sha256=parent_manifest[
            "snapshot_sha256"
        ],
        selected_level="physical",
    )

    assert result["resource_level"] == "physical"

    assert result["summary"]["observation_count"] == len(
        physical
    )

    assert len(result["pairs"]) == expected_pairs

    for pair in result["pairs"]:
        assert pair["resource_level"] == "physical"
        assert pair["numerical_comparison_performed"] is False
