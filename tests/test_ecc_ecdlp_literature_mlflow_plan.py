import json

import pytest

from analyze_ecc_ecdlp_literature_physical import digest

from ecc_ecdlp_literature_mlflow_plan import (
    EXPERIMENT_NAME,
    build_import_plan,
    normalized_metric_projection,
)


@pytest.fixture(scope="module")
def plan():
    return build_import_plan()


def test_experiment_identity(plan):
    assert plan["experiment_name"] == EXPERIMENT_NAME

    assert plan["snapshot_sha256"] == (
        "884dd7aa27293977b9556a6cbc9231e8ce"
        "962aca259916ef0199018d320a69d7"
    )


def test_expected_run_coverage(plan):
    assert plan["run_count"] == 118

    assert plan["run_kind_counts"] == {
        "logical_profile": 51,
        "physical_profile": 57,
        "snapshot_summary": 1,
        "source_coverage": 9,
    }


def test_run_identities_are_unique(plan):
    keys = [
        spec["run_key"]
        for spec in plan["specs"]
    ]

    assert len(set(keys)) == len(keys)


def test_all_observations_preserved(plan):
    identifiers = []

    for spec in plan["specs"]:
        if spec["run_kind"] not in {
            "logical_profile",
            "physical_profile",
        }:
            continue

        profile = json.loads(
            spec["artifacts"][
                "evidence/resource_profile.json"
            ]
        )

        record_key = (
            "records"
            if spec["run_kind"] == "logical_profile"
            else "observations"
        )

        identifiers.extend(
            row["normalized"]["observation_id"]
            for row in profile[record_key]
        )

    assert len(identifiers) == 195
    assert len(set(identifiers)) == 195


def test_unrepresented_source_retained(plan):
    sources = [
        spec for spec in plan["specs"]
        if spec["run_kind"] == "source_coverage"
    ]

    missing = [
        spec for spec in sources
        if spec["metrics"]["observation_count"] == 0
    ]

    assert len(missing) == 1

    assert missing[0]["params"]["source_id"] == (
        "chevignard_2026"
    )


def test_all_artifact_hashes_match(plan):
    for spec in plan["specs"]:
        for name, expected in spec[
            "artifact_sha256"
        ].items():
            assert digest(
                spec["artifacts"][name]
            ) == expected


def test_snapshot_contains_all_research_directories(plan):
    summary = next(
        spec for spec in plan["specs"]
        if spec["run_kind"] == "snapshot_summary"
    )

    directories = {
        name.split("/")[1]
        for name in summary["artifacts"]
    }

    assert directories == {
        "consolidated",
        "logical_comparability",
        "logical_tradeoffs",
        "qarw_comparison",
        "physical_comparison",
        "scientific_reports",
    }

    assert plan["research_artifact_count"] == 59


def test_all_scientific_figures_in_summary_run(plan):
    summary = next(
        spec for spec in plan["specs"]
        if spec["run_kind"] == "snapshot_summary"
    )

    figures = [
        name for name in summary["artifacts"]
        if name.startswith("research/scientific_reports/")
        and name.endswith(".png")
    ]

    assert len(figures) == 9


def test_inequality_projection_is_not_a_point():
    record = {
        "normalized": {
            "metric_id": "logical_qubits",
            "scope": "single_execution",
            "relation": "lt",
            "value_kind": "estimated_upper_bound",
            "values": [{
                "numerator": "1450",
                "denominator": "1",
            }],
        }
    }

    metrics = normalized_metric_projection(record)

    assert metrics == {
        "reported__logical_qubits__single_execution__lt"
        "__estimated_upper_bound__bound_endpoint": 1450.0,
    }


def test_approximate_runtime_semantics_preserved():
    record = {
        "normalized": {
            "metric_id": "runtime_s",
            "scope": "amortized_per_result",
            "relation": "approx",
            "value_kind": "estimate",
            "values": [{
                "numerator": "15",
                "denominator": "2",
            }],
        }
    }

    metrics = normalized_metric_projection(record)

    assert metrics == {
        "reported__runtime_s__amortized_per_result__approx"
        "__estimate__reported_point": 7.5,
    }


def test_snapshot_summary_restrictions(plan):
    summary = next(
        spec for spec in plan["specs"]
        if spec["run_kind"] == "snapshot_summary"
    )

    assert summary["metrics"][
        "cross_source_rankings_calculated"
    ] == 0

    assert summary["metrics"][
        "production_scale_predictions_calculated"
    ] == 0

    assert summary["metrics"][
        "controlled_physical_contrast_count"
    ] == 4


def test_import_plan_reproducibility(plan):
    repeated = build_import_plan()

    assert repeated == plan
