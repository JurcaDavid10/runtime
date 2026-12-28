from collections import Counter

import pytest

from ecc_ecdlp_literature_reporting import (
    build_consolidated_analysis,
    load_verified_reporting_inputs,
    observation_index,
    render_scientific_report,
    validate_pair_coverage,
)


@pytest.fixture(scope="module")
def inputs():
    return load_verified_reporting_inputs()


@pytest.fixture(scope="module")
def analysis(inputs):
    return build_consolidated_analysis(inputs)


def test_parent_manifest_coverage(inputs):
    assert len(inputs["parent_manifests"]) == 5


def test_consolidated_observation_coverage(analysis):
    summary = analysis["summary"]

    assert summary["registered_literature_sources"] == 9
    assert summary["represented_literature_sources"] == 8
    assert summary["total_literature_observations"] == 195
    assert summary["logical_observations"] == 132
    assert summary["physical_observations"] == 63


def test_consolidated_profile_coverage(analysis):
    summary = analysis["summary"]

    assert summary["logical_profile_count"] == 51
    assert summary["physical_profile_count"] == 57
    assert summary["logical_pairwise_assessment_count"] == 1795
    assert summary["physical_pairwise_assessment_count"] == 1233


def test_unrepresented_source_retained(analysis):
    sources = analysis["datasets"][
        "scientific_source_coverage"
    ]

    unrepresented = [
        row for row in sources
        if row["observation_count"] == 0
    ]

    assert len(unrepresented) == 1


def test_field_domain_count_units_separated(analysis):
    rows = analysis["datasets"][
        "scientific_field_domain_coverage"
    ]

    counts = Counter()

    for row in rows:
        counts[row["count_unit"]] += row["count"]

    assert counts["observations"] == 195
    assert counts["reference_configurations"] == 432


def test_logical_variant_restrictions_preserved(analysis):
    rows = analysis["datasets"]["logical_variant_evidence"]

    assert len(rows) == 63

    assert all(
        row["status"] == "contextual_only"
        and not row["numerical_comparison_performed"]
        for row in rows
    )

    assert all(
        row["left"]["reported_value"]
        and row["right"]["reported_value"]
        for row in rows
    )


def test_physical_contrasts_preserve_source_semantics(analysis):
    rows = analysis["datasets"][
        "controlled_hardware_evidence"
    ]

    assert len(rows) == 4

    assert all(
        row["source_id"] == "webber_2022"
        for row in rows
    )

    assert all(
        row["left"]["relation"] == "approx"
        and row["right"]["relation"] == "approx"
        for row in rows
    )


def test_hardware_assumption_accounting(analysis):
    rows = analysis["datasets"][
        "hardware_assumption_coverage"
    ]

    assert rows

    for row in rows:
        assert (
            row["reported_count"]
            + row["missing_count"]
            + row["explicitly_unknown_count"]
            == row["observation_count"]
        )


def test_qarw_reference_counts_preserved(analysis):
    summary = analysis["summary"]

    assert summary["qarw_logical_configuration_count"] == 4128
    assert summary["qarw_logical_finite_bound_count"] == 3568
    assert summary["qarw_full_width_reference_count"] == 432
    assert summary["qarw_physical_finite_bound_count"] == 432


def test_duplicate_pair_rejected(inputs):
    index = observation_index(
        inputs["observations"]
    )

    pairs = inputs["logical_pairs"]

    with pytest.raises(ValueError, match="Duplicate pair"):
        validate_pair_coverage(
            pairs + [pairs[0]],
            index,
            inputs["logical_comparability_summary"][
                "status_counts"
            ],
            True,
        )


def test_deterministic_consolidation(inputs, analysis):
    assert build_consolidated_analysis(inputs) == analysis


def test_report_preserves_scientific_limitations(analysis):
    report = render_scientific_report(analysis)

    assert "No cross-source performance ranking" in report
    assert "No production-scale extrapolation" in report
    assert "contextual" in report
    assert "conditional on the adopted" in report
    assert "must not be summed" in report
