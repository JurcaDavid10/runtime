import json

from collections import Counter
from pathlib import Path

import pytest

from ecc_parameterized_ecdlp_logical_pareto import (
    PROBLEM_FIELDS,
    collect_pareto_analysis,
    dominates,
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
        (DIRECTORY / "logical_resources.json").read_text()
    )

    assert len(rows) == 4128

    return rows


@pytest.fixture(scope="module")
def analysis(logical):
    return collect_pareto_analysis(logical)


@pytest.mark.parametrize(
    "left, right, expected",
    [
        ((1, 2), (1, 3), True),
        ((1, 2), (2, 3), True),
        ((1, 2), (1, 2), False),
        ((1, 3), (2, 2), False),
    ],
)
def test_dominance(left, right, expected):
    assert dominates(left, right) == expected


def test_workload_coverage(analysis):
    summaries = analysis["pareto_group_summary"]

    assert len(summaries) == 172

    assert Counter(
        row["scope"]
        for row in summaries
    ) == {
        "single_execution": 86,
        "certified_recovery_99": 86,
    }

    single = [
        row for row in summaries
        if row["scope"] == "single_execution"
    ]

    recovery = [
        row for row in summaries
        if row["scope"] == "certified_recovery_99"
    ]

    assert sum(
        row["eligible_count"] for row in single
    ) == 4128

    assert sum(
        row["eligible_count"] for row in recovery
    ) == 3568

    assert sum(
        row["excluded_count"] for row in recovery
    ) == 560

    assert sum(
        row["frontier_vector_count"] == 0
        for row in recovery
    ) == 10


def independent_vector(row, scope):
    if scope == "single_execution":
        return (
            row["logical_qubits"],
            row["t_count"],
            row["t_depth_upper_bound"],
            -row["recovery_probability_lower_bound"],
        )

    if not row["finite_conservative_shot_bound"]:
        return None

    return (
        row["logical_qubits"],
        row["t_count_99_percent_upper_bound"],
        row["t_depth_upper_bound"]
        * row["minimum_shots_99_percent_upper_bound"],
    )


def test_independent_frontier_verification(
    logical,
    analysis,
):
    for summary in analysis["pareto_group_summary"]:
        scope = summary["scope"]

        candidates = [
            row for row in logical
            if all(
                row[field]
                == summary["problem_parameters"][field]
                for field in PROBLEM_FIELDS
            )
        ]

        vectors = {
            row["job_id"]: independent_vector(
                row,
                scope,
            )
            for row in candidates
        }

        eligible = {
            job_id: vector
            for job_id, vector in vectors.items()
            if vector is not None
        }

        expected = set()

        for job_id, vector in eligible.items():
            dominated = any(
                all(
                    a <= b
                    for a, b in zip(other, vector)
                )
                and any(
                    a < b
                    for a, b in zip(other, vector)
                )
                for other in eligible.values()
            )

            if not dominated:
                expected.add(job_id)

        frontier = [
            row for row in analysis["pareto_frontiers"]
            if row["group_id"] == summary["group_id"]
            and row["scope"] == scope
        ]

        actual = {
            job_id
            for row in frontier
            for job_id in row["equivalent_job_ids"]
        }

        assert actual == expected

        assert len(actual) == (
            summary["frontier_configuration_count"]
        )

        assert len(frontier) == (
            summary["frontier_vector_count"]
        )

        assert (
            summary["eligible_count"]
            == len(eligible)
        )

        assert (
            summary["dominated_configuration_count"]
            == len(eligible) - len(actual)
        )

        for row in frontier:
            tied = {
                eligible[job_id]
                for job_id in row["equivalent_job_ids"]
            }

            assert len(tied) == 1

            assert (
                row["equivalent_configuration_count"]
                == len(row["equivalent_job_ids"])
            )


def test_reject_incomplete_workload(logical):
    with pytest.raises(
        ValueError,
        match="Incomplete Pareto workload design",
    ):
        collect_pareto_analysis(logical[:1])


def test_deterministic_pareto_analysis(logical, analysis):
    repeated = collect_pareto_analysis(
        list(reversed(logical))
    )

    assert repeated == analysis
