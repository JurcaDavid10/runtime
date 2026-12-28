from copy import deepcopy
from fractions import Fraction

import pytest

from ecc_ecdlp_literature_physical import (
    assess_physical_pair,
    build_physical_pairwise_analysis,
    build_physical_profiles,
    build_physical_summary,
    changed_fields,
    positive_point_value,
    select_physical_observations,
)


def make_record(
    identifier,
    value,
    *,
    runtime="3600",
    label="1 hour",
    error="1e-3",
):
    context = {
        "metric_id": "total_physical_qubits",
        "scope": "single_execution",
        "value_kind": "estimate",
        "definition_id": "webber_2022_physical_qubit_footprint",
        "workload_id": "ecdlp",
        "field_type": "prime",
        "field_bits": 256,
        "curve_id": "secp256k1",
        "physical_assumption_id": identifier,
        "execution_contract_id": None,
        "recovery_model_id": None,
    }

    normalized = {
        "observation_id": identifier,
        "source_id": "webber_2022",
        "edition_identifier": "synthetic_test_edition",
        "scenario_id": identifier,
        "metric_id": context["metric_id"],
        "scope": context["scope"],
        "value_kind": context["value_kind"],
        "canonical_unit": "qubits",
        "evidence_review_status": "source_reviewed",
        "relation": "eq",
        "values": [{
            "numerator": str(value),
            "denominator": "1",
        }],
    }

    observation = {
        **{
            key: normalized[key]
            for key in (
                "observation_id",
                "source_id",
                "edition_identifier",
                "scenario_id",
            )
        },
        "context": context,
        "assumptions": {
            "maximum_runtime_seconds": runtime,
            "maximum_runtime_label": label,
            "physical_error_rate": error,
            "factory_model": "autoccz",
            "logical_resource_source": "haner_2020",
            "logical_resource_reference": "haner_2020_p256_low_d",
            "input_logical_qubits": "2871",
            "input_measurement_depth": "1.88e7",
            "input_t_count": "5.76e9",
        },
    }

    return {
        "normalized": normalized,
        "observation": observation,
    }


def physical_level(_):
    return "physical"


def test_physical_selection():
    records = [
        make_record("b", 200),
        make_record("a", 100),
    ]

    result = select_physical_observations(
        records,
        physical_level,
    )

    assert [
        row["normalized"]["observation_id"]
        for row in result
    ] == ["a", "b"]


def test_logical_observations_excluded():
    assert select_physical_observations(
        [make_record("a", 100)],
        lambda _: "logical",
    ) == []


def test_unknown_resource_level_rejected():
    with pytest.raises(ValueError, match="Unsupported"):
        select_physical_observations(
            [make_record("a", 100)],
            lambda _: "unknown",
        )


def test_identity_mismatch_rejected():
    record = make_record("a", 100)
    record["observation"]["source_id"] = "different"

    with pytest.raises(ValueError, match="identity mismatch"):
        select_physical_observations(
            [record],
            physical_level,
        )


def test_duplicate_identifier_rejected():
    record = make_record("a", 100)

    with pytest.raises(ValueError, match="Duplicate"):
        select_physical_observations(
            [record, deepcopy(record)],
            physical_level,
        )


def test_missing_context_distinct_from_null():
    assert changed_fields({}, {"error": None}) == {
        "error": {
            "left_present": False,
            "right_present": True,
            "left_value": None,
            "right_value": None,
        },
    }


def test_profile_preserves_original_observations():
    record = make_record("a", 100)

    profile = build_physical_profiles([record])[0]

    assert profile["observations"] == [record]
    assert profile["scope_counts"] == {"single_execution": 1}
    assert profile["physical_assumption_ids"] == ["a"]


def test_matched_runtime_constraint_contrast():
    left = make_record("a", 100)

    right = make_record(
        "b",
        300,
        runtime="600",
        label="10 minutes",
    )

    result = assess_physical_pair(left, right)

    assert result["status"] == "controlled_source_contrast"
    assert result["comparison_dimension"] == (
        "maximum_runtime_constraint"
    )

    assert result["right_over_left_reported_ratio"] == {
        "numerator": "3",
        "denominator": "1",
    }


def test_matched_physical_error_contrast():
    left = make_record("a", 300)
    right = make_record("b", 100, error="1e-4")

    result = assess_physical_pair(left, right)

    assert result["comparison_dimension"] == "physical_error_rate"
    assert result["right_over_left_reported_ratio"] == {
        "numerator": "1",
        "denominator": "3",
    }


def test_multiple_changed_dimensions_contextual_only():
    left = make_record("a", 100)

    right = make_record(
        "b",
        300,
        runtime="600",
        label="10 minutes",
        error="1e-4",
    )

    result = assess_physical_pair(left, right)

    assert result["status"] == "contextual_only"
    assert result["right_over_left_reported_ratio"] is None


def test_cross_source_contextual_only():
    left = make_record("a", 100)
    right = make_record("b", 300)

    right["normalized"]["source_id"] = "other_source"
    right["observation"]["source_id"] = "other_source"

    result = assess_physical_pair(left, right)

    assert not result["numerical_comparison_performed"]


@pytest.mark.parametrize(
    "key,value",
    [
        ("curve_id", None),
        ("field_bits", 128),
        ("scope", "amortized_per_result"),
        ("definition_id", "different_definition"),
    ],
)
def test_incompatible_context_blocks_comparison(key, value):
    left = make_record("a", 100)
    right = make_record("b", 200, error="1e-4")

    right["observation"]["context"][key] = value

    result = assess_physical_pair(left, right)

    assert not result["numerical_comparison_performed"]


def test_exact_fraction_arithmetic():
    record = make_record("a", 100)

    record["normalized"]["values"][0]["denominator"] = "3"

    assert positive_point_value(
        record["normalized"]
    ) == Fraction(100, 3)


def test_inequality_never_converted_to_point():
    record = make_record("a", 100)
    record["normalized"]["relation"] = "lt"

    assert positive_point_value(
        record["normalized"]
    ) is None


def test_nonpositive_resource_value_rejected():
    record = make_record("a", 0)

    with pytest.raises(ValueError, match="positive"):
        positive_point_value(record["normalized"])


def test_pairwise_comparison_determinism():
    records = [
        make_record("c", 300, error="1e-4"),
        make_record("a", 100),
        make_record("b", 200),
    ]

    assert (
        build_physical_pairwise_analysis(records)
        == build_physical_pairwise_analysis(list(reversed(records)))
    )


def test_summary_coverage():
    records = [
        make_record("a", 100),
        make_record("b", 300, error="1e-4"),
    ]

    profiles = build_physical_profiles(records)
    pairs = build_physical_pairwise_analysis(records)

    summary = build_physical_summary(
        records,
        profiles,
        pairs,
    )

    assert summary["physical_observation_count"] == 2
    assert summary["physical_profile_count"] == 2
    assert summary["pairwise_assessment_count"] == 1
    assert summary["numerical_comparison_count"] == 1
    assert summary["cross_source_rankings_calculated"] == 0
    assert summary["production_scale_predictions_calculated"] == 0


def test_unknown_curve_with_pinned_input_reference():
    left = make_record("a", 100)
    right = make_record("b", 200, error="1e-4")

    for record in (left, right):
        record["observation"]["context"]["curve_id"] = None

    result = assess_physical_pair(left, right)

    assert result["numerical_comparison_performed"]
    assert result["comparison_dimension"] == "physical_error_rate"


def test_missing_logical_input_reference_blocks_comparison():
    left = make_record("a", 100)
    right = make_record("b", 200, error="1e-4")

    for record in (left, right):
        del record["observation"]["assumptions"][
            "logical_resource_reference"
        ]

    result = assess_physical_pair(left, right)

    assert not result["numerical_comparison_performed"]


def test_different_logical_resources_block_comparison():
    left = make_record("a", 100)
    right = make_record("b", 200, error="1e-4")

    right["observation"]["assumptions"][
        "input_t_count"
    ] = "6e9"

    result = assess_physical_pair(left, right)

    assert not result["numerical_comparison_performed"]


def test_approximate_reported_points_preserve_relation():
    left = make_record("a", 100)
    right = make_record("b", 200, error="1e-4")

    for record in (left, right):
        record["normalized"]["relation"] = "approx"

    result = assess_physical_pair(left, right)

    assert result["numerical_comparison_performed"]

    assert result["reported_value_relations"] == {
        "left": "approx",
        "right": "approx",
    }


def test_nonpoint_reported_bound_blocks_comparison():
    left = make_record("a", 100)
    right = make_record("b", 200, error="1e-4")

    right["normalized"]["relation"] = "lt"

    result = assess_physical_pair(left, right)

    assert not result["numerical_comparison_performed"]
    assert result["right_over_left_reported_ratio"] is None
