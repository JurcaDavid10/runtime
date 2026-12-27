import json

from collections import Counter
from pathlib import Path

import pytest

from ecc_parameterized_ecdlp_logical_comparisons import (
    IDENTITY_FIELDS,
    INVARIANT_FIELDS,
    PAIR_SPECS,
    RESOURCE_METRICS,
    build_matched_pairs,
    collect_comparisons,
    metric_change,
    summarize_comparisons,
)


DIRECTORY = (
    Path(__file__).resolve().parents[1]
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_logical"
    / "end_to_end_resources"
)


@pytest.fixture(scope="module")
def logical():
    rows = json.loads(
        (
            DIRECTORY / "logical_resources.json"
        ).read_text()
    )

    assert len(rows) == 4128

    return rows


@pytest.fixture(scope="module")
def comparisons(logical):
    return collect_comparisons(logical)


def test_comparison_coverage(comparisons):
    assert len(comparisons) == 8256

    assert Counter(
        row["dimension"]
        for row in comparisons
    ) == {
        dimension: 2064
        for dimension in PAIR_SPECS
    }

    assert len({
        row["comparison_id"]
        for row in comparisons
    }) == 8256


def test_matched_source_parameters(
    logical,
    comparisons,
):
    index = {
        row["job_id"]: row
        for row in logical
    }

    for pair in comparisons:
        baseline = index[
            pair["baseline_job_id"]
        ]

        alternative = index[
            pair["alternative_job_id"]
        ]

        dimension = pair["dimension"]

        for field in IDENTITY_FIELDS:
            if field == dimension:
                assert (
                    baseline[field]
                    != alternative[field]
                )

            else:
                assert (
                    baseline[field]
                    == alternative[field]
                )

        for field in INVARIANT_FIELDS:
            assert (
                baseline[field]
                == alternative[field]
            )

        for metric in RESOURCE_METRICS:
            change = pair["metrics"][metric]

            assert change["baseline"] == (
                baseline[metric]
            )

            assert change["alternative"] == (
                alternative[metric]
            )

            if baseline[metric] is not None:
                assert change["reduction"] == (
                    baseline[metric]
                    - alternative[metric]
                )


def test_full_width_coverage(comparisons):
    full_width = [
        row for row in comparisons
        if row["full_width"]
    ]

    assert len(full_width) == 864

    assert Counter(
        row["dimension"]
        for row in full_width
    ) == {
        dimension: 216
        for dimension in PAIR_SPECS
    }


@pytest.mark.parametrize(
    "baseline, alternative, reduction, percentage, direction",
    [
        (100, 75, 25, 25, "lower"),
        (100, 100, 0, 0, "equal"),
        (0, 5, -5, None, "higher"),
        (None, None, None, None, "unavailable"),
    ],
)
def test_metric_change(
    baseline,
    alternative,
    reduction,
    percentage,
    direction,
):
    result = metric_change(
        baseline,
        alternative,
    )

    assert result["reduction"] == reduction

    assert (
        result["reduction_percent"]
        == percentage
    )

    assert result["direction"] == direction


def test_reject_incomplete_comparison(logical):
    with pytest.raises(
        ValueError,
        match="Incomplete matched comparison",
    ):
        build_matched_pairs(
            logical[:1],
            "architecture",
        )


def test_reject_modified_recovery_probability(
    logical,
    comparisons,
):
    index = {
        row["job_id"]: row
        for row in logical
    }

    pair = next(
        row for row in comparisons
        if row["dimension"] == "architecture"
    )

    baseline = index[
        pair["baseline_job_id"]
    ]

    alternative = {
        **index[pair["alternative_job_id"]]
    }

    alternative[
        "ideal_recovery_probability"
    ] += 0.001

    with pytest.raises(
        ValueError,
        match="Comparison invariant changed",
    ):
        build_matched_pairs(
            [baseline, alternative],
            "architecture",
        )


def test_summary_consistency(comparisons):
    summaries = summarize_comparisons(
        comparisons
    )

    assert len(summaries) == 8

    for row in summaries:
        expected = (
            216
            if row["scope"] == "full_width"
            else 2064
        )

        assert row["comparison_count"] == expected

        for summary in row["metrics"].values():
            assert (
                summary["lower_count"]
                + summary["equal_count"]
                + summary["higher_count"]
                + summary["unavailable_count"]
                == expected
            )


def test_fixed_inversion_schedule(logical):
    assert {
        row["inversion_schedule"]
        for row in logical
    } == {"factorized"}

    with pytest.raises(
        ValueError,
        match="Unsupported comparison dimension",
    ):
        build_matched_pairs(
            logical,
            "inversion_schedule",
        )
