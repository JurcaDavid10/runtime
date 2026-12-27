"""Independent validation of matched physical comparisons."""

import json
import math

from collections import Counter, defaultdict
from statistics import median

import pytest

from benchmark_ecc_parameterized_addition_logical import (
    verify_manifest,
)

from benchmark_ecc_parameterized_ecdlp_physical_recovery import (
    DEFAULT_OUTPUT_DIRECTORY,
)

from ecc_parameterized_ecdlp_physical_comparisons import (
    METRICS,
    COMPARISON_SPECS,
    metric_change,
    compare_dimension,
    collect_comparisons,
)


@pytest.fixture(scope="module")
def resources():

    directory = DEFAULT_OUTPUT_DIRECTORY

    provenance = {
        "source_sha256": {},
        "input_sha256": {},
    }

    verify_manifest(
        directory,
        provenance,
    )

    datasets = {
        name: json.loads(
            (directory / f"{name}.json").read_text()
        )
        for name in (
            "reference_recovery",
            "factory_recovery",
            "hardware_recovery",
        )
    }

    return datasets, collect_comparisons(datasets)


def test_comparison_coverage(resources):

    _, results = resources

    comparisons = results["matched_comparisons"]

    assert len(comparisons) == 28240

    assert len({
        row["comparison_id"]
        for row in comparisons
    }) == len(comparisons)

    assert Counter(
        row["dimension"]
        for row in comparisons
    ) == {
        "factories": 2160,
        "physical_error_rate": 7776,
        "cycle_time_us": 7776,
        "residual_magic_error": 7776,
        "epsilon_per_rotation": 2752,
    }

    assert len(
        results["comparison_summary"]
    ) == 117

    assert len(
        results["recovery_transitions"]
    ) == 13


def test_matched_source_identity(resources):

    datasets, results = resources

    indexed = {
        row["job_id"]: row
        for rows in datasets.values()
        for row in rows
    }

    for comparison in results["matched_comparisons"]:

        dimension = comparison["dimension"]

        source = indexed[
            comparison["source_job_id"]
        ]

        target = indexed[
            comparison["target_job_id"]
        ]

        assert source[dimension] == (
            comparison["source_level"]
        )

        assert target[dimension] == (
            comparison["target_level"]
        )

        assert source["source_dataset"] == (
            target["source_dataset"]
        )

        for field in COMPARISON_SPECS[
            dimension
        ]["group_fields"]:

            assert source[field] == target[field]

            assert (
                comparison["matched_identity"][field]
                == source[field]
            )

        for field in (
            "factories",
            "physical_error_rate",
            "cycle_time_us",
            "residual_magic_error",
            "failure_budget",
        ):

            if field != dimension:

                assert source[field] == target[field]

        if dimension != "epsilon_per_rotation":

            assert source["logical_job_id"] == (
                target["logical_job_id"]
            )

        else:

            assert source["scenario_id"] == (
                target["scenario_id"]
            ) == "magic_1e-12"


def test_independent_metric_accounting(resources):

    datasets, results = resources

    indexed = {
        row["job_id"]: row
        for rows in datasets.values()
        for row in rows
    }

    for comparison in results["matched_comparisons"]:

        source = indexed[
            comparison["source_job_id"]
        ]

        target = indexed[
            comparison["target_job_id"]
        ]

        assert set(
            comparison["metric_changes"]
        ) == set(METRICS)

        for metric in METRICS:

            before = source[metric]
            after = target[metric]

            change = comparison[
                "metric_changes"
            ][metric]

            assert change["source_value"] == before
            assert change["target_value"] == after

            if before is None or after is None:

                assert change["absolute_change"] is None

                assert (
                    change["relative_change_percent"]
                    is None
                )

                expected = (
                    "unavailable"
                    if before is None and after is None
                    else "newly_available"
                    if before is None
                    else "lost"
                )

            else:

                assert (
                    change["absolute_change"]
                    == after - before
                )

                if before == 0:

                    assert (
                        change["relative_change_percent"]
                        is None
                    )

                else:

                    assert math.isclose(
                        change["relative_change_percent"],
                        100 * (after - before) / before,
                        rel_tol=1e-12,
                        abs_tol=1e-15,
                    )

                expected = (
                    "lower"
                    if after < before
                    else "higher"
                    if after > before
                    else "equal"
                )

            assert change["direction"] == expected


def test_independent_summary_statistics(resources):

    _, results = resources

    grouped = defaultdict(list)

    for row in results["matched_comparisons"]:

        key = (
            row["dimension"],
            row["source_level"],
            row["target_level"],
        )

        grouped[key].append(row)

    for summary in results["comparison_summary"]:

        key = (
            summary["dimension"],
            summary["source_level"],
            summary["target_level"],
        )

        rows = grouped[key]

        changes = [
            row["metric_changes"][summary["metric"]]
            for row in rows
        ]

        relative = [
            change["relative_change_percent"]
            for change in changes
            if change["relative_change_percent"]
            is not None
        ]

        absolute = [
            change["absolute_change"]
            for change in changes
            if change["absolute_change"] is not None
        ]

        counts = Counter(
            change["direction"]
            for change in changes
        )

        assert summary["comparison_count"] == len(rows)

        assert (
            summary["relative_change_count"]
            == len(relative)
        )

        assert (
            summary["absolute_change_count"]
            == len(absolute)
        )

        assert Counter(
            summary["direction_counts"]
        ) == counts

        assert summary["median_change_percent"] == (
            median(relative) if relative else None
        )

        assert summary["minimum_change_percent"] == (
            min(relative) if relative else None
        )

        assert summary["maximum_change_percent"] == (
            max(relative) if relative else None
        )

        assert summary["median_absolute_change"] == (
            median(absolute) if absolute else None
        )


def test_recovery_transitions(resources):

    datasets, results = resources

    indexed = {
        row["job_id"]: row
        for rows in datasets.values()
        for row in rows
    }

    expected = defaultdict(Counter)

    for row in results["matched_comparisons"]:

        source = indexed[row["source_job_id"]]
        target = indexed[row["target_job_id"]]

        assert row["source_recovery_status"] == (
            source["recovery_status"]
        )

        assert row["target_recovery_status"] == (
            target["recovery_status"]
        )

        key = (
            row["dimension"],
            row["source_level"],
            row["target_level"],
        )

        transition = (
            source["recovery_status"]
            + "->"
            + target["recovery_status"]
        )

        expected[key][transition] += 1

    for row in results["recovery_transitions"]:

        key = (
            row["dimension"],
            row["source_level"],
            row["target_level"],
        )

        assert (
            row["recovery_transition_counts"]
            == dict(expected[key])
        )

        assert row["comparison_count"] == sum(
            expected[key].values()
        )

    assert expected[
        ("epsilon_per_rotation", 1e-2, 1e-3)
    ]["NO_LOGICAL_CERTIFICATE->CERTIFIED"] == 80

    assert expected[
        ("residual_magic_error", 1e-10, 1e-11)
    ]["PHYSICALLY_INFEASIBLE->CERTIFIED"] == 1134


def test_metric_change_boundaries():

    assert metric_change(
        None,
        None,
    )["direction"] == "unavailable"

    assert metric_change(
        None,
        5,
    )["direction"] == "newly_available"

    assert metric_change(
        5,
        None,
    )["direction"] == "lost"

    change = metric_change(0, 5)

    assert change["direction"] == "higher"
    assert change["absolute_change"] == 5
    assert change["relative_change_percent"] is None

    assert metric_change(
        0,
        0,
    )["direction"] == "equal"

    assert metric_change(
        100,
        50,
    )["relative_change_percent"] == -50

    assert metric_change(
        100,
        150,
    )["relative_change_percent"] == 50

    for invalid in (
        -1,
        float("nan"),
        float("inf"),
        "invalid",
    ):

        with pytest.raises(
            ValueError,
            match="Invalid comparison metric",
        ):

            metric_change(invalid, 1)


def test_reject_incomplete_and_duplicate_groups(resources):

    datasets, _ = resources

    rows = datasets["factory_recovery"]

    spec = COMPARISON_SPECS["factories"]

    arguments = {
        "dimension": "factories",
        "group_fields": spec["group_fields"],
        "levels": spec["levels"],
        "expected_groups": spec["expected_groups"],
    }

    with pytest.raises(
        ValueError,
        match="Duplicate comparison level",
    ):

        compare_dimension(
            rows + [rows[0]],
            **arguments,
        )

    with pytest.raises(
        ValueError,
        match="Incomplete comparison group",
    ):

        compare_dimension(
            rows[1:],
            **arguments,
        )


def test_deterministic_comparative_analysis(resources):

    datasets, original = resources

    reversed_datasets = {
        name: list(reversed(rows))
        for name, rows in datasets.items()
    }

    repeated = collect_comparisons(
        reversed_datasets
    )

    assert repeated == original
