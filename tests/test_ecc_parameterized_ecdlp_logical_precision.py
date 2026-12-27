import json

from collections import Counter
from pathlib import Path

import pytest

from ecc_parameterized_ecdlp_logical_precision import (
    collect_precision_analysis,
    group_precision_resources,
    precision_change,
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
def analysis(logical):
    return collect_precision_analysis(
        logical
    )


def test_precision_group_coverage(logical):
    groups = group_precision_resources(
        logical
    )

    assert len(groups) == 1376

    assert all(
        len(group) == 3
        for group in groups.values()
    )


def test_tradeoff_coverage(analysis):
    rows = analysis["precision_tradeoffs"]

    assert len(rows) == 4128

    assert Counter(
        (
            row["baseline_precision"],
            row["alternative_precision"],
        )
        for row in rows
    ) == {
        (0.01, 0.001): 1376,
        (0.01, 0.0001): 1376,
        (0.001, 0.0001): 1376,
    }


def test_certification_transitions(analysis):
    rows = analysis["precision_tradeoffs"]

    for coarse, fine in (
        (0.01, 0.001),
        (0.01, 0.0001),
        (0.001, 0.0001),
    ):
        selected = [
            row for row in rows
            if row["baseline_precision"] == coarse
            and row["alternative_precision"] == fine
        ]

        transitions = Counter(
            row["certification_transition"]
            for row in selected
        )

        expected_new = (
            80 if coarse == 0.01 else 0
        )

        assert transitions["newly_certified"] == (
            expected_new
        )

        assert (
            transitions["still_uncertified"]
            == 160
        )


def test_cost_minimization(analysis):
    choices = analysis["precision_choices"]

    assert len(choices) == 1376

    for row in choices:
        for name, metric in (
            (
                "best_certified_single_run",
                "t_count",
            ),
            (
                "best_expected_t_cost",
                "expected_t_count_upper_bound",
            ),
            (
                "best_99_percent_t_cost",
                "t_count_99_percent_upper_bound",
            ),
        ):
            eligible = [
                option
                for option in row["options"]
                if option[
                    "finite_conservative_shot_bound"
                ]
                and option[metric] is not None
            ]

            result = row[name]

            if not eligible:
                assert result["minimum_cost"] is None
                assert result["best_precisions"] == []

                continue

            minimum = min(
                option[metric]
                for option in eligible
            )

            assert result["minimum_cost"] == minimum

            assert set(
                result["best_precisions"]
            ) == {
                option["epsilon_per_rotation"]
                for option in eligible
                if option[metric] == minimum
            }


def test_no_certified_precision(analysis):
    rows = analysis["precision_choices"]

    unavailable = [
        row for row in rows
        if row["best_99_percent_t_cost"][
            "minimum_cost"
        ] is None
    ]

    assert len(unavailable) == 160


@pytest.mark.parametrize(
    "baseline, alternative, direction",
    [
        (100, 50, "lower"),
        (100, 200, "higher"),
        (100, 100, "equal"),
        (None, 100, "newly_available"),
        (None, None, "unavailable"),
    ],
)
def test_precision_change(
    baseline,
    alternative,
    direction,
):
    result = precision_change(
        baseline,
        alternative,
    )

    assert result["direction"] == direction


def test_reject_incomplete_precision_group(logical):
    with pytest.raises(
        ValueError,
        match="Incomplete precision comparison group",
    ):
        group_precision_resources(
            logical[:1]
        )


def test_reject_modified_ideal_probability(logical):
    groups = group_precision_resources(
        logical
    )

    group = next(iter(groups.values()))

    rows = [
        dict(row)
        for row in group.values()
    ]

    rows[1][
        "ideal_recovery_probability"
    ] += 0.01

    with pytest.raises(
        ValueError,
        match="Precision invariant changed",
    ):
        group_precision_resources(rows)


def test_deterministic_precision_analysis(
    logical,
    analysis,
):
    repeated = collect_precision_analysis(
        list(reversed(logical))
    )

    assert repeated == analysis
