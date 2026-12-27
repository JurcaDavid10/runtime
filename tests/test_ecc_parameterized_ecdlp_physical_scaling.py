"""Validation of physical scaling and factory selection."""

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

from ecc_parameterized_ecdlp_physical_scaling import (
    METRICS,
    POLICY_FIELDS,
    FACTORY_OBJECTIVES,
    choose_factories,
    collect_scaling,
)


@pytest.fixture(scope="module")
def resources():

    directory = DEFAULT_OUTPUT_DIRECTORY

    verify_manifest(
        directory,
        {
            "source_sha256": {},
            "input_sha256": {},
        },
    )

    datasets = {
        name: json.loads(
            (directory / f"{name}.json").read_text()
        )
        for name in (
            "reference_recovery",
            "factory_recovery",
        )
    }

    return datasets, collect_scaling(datasets)


def test_scaling_coverage(resources):

    _, results = resources

    assert {
        name: len(rows)
        for name, rows in results.items()
    } == {
        "full_width_scaling": 432,
        "field_scaling_summary": 9,
        "adjacent_field_comparisons": 384,
        "factory_choices": 432,
        "factory_choice_summary": 7,
    }

    assert sum(
        row["same_field_width"]
        for row in results["adjacent_field_comparisons"]
    ) == 96


def test_scaling_source_provenance(resources):

    datasets, results = resources

    indexed = {
        row["job_id"]: row
        for row in datasets["reference_recovery"]
    }

    for row in results["full_width_scaling"]:

        source = indexed[row["source_job_id"]]

        assert source["scenario_id"] == "magic_1e-12"

        assert (
            source["k_bits"] == source["ell_bits"]
            == source["full_scalar_width"]
        )

        assert source["recovery_status"] == "CERTIFIED"

        for field in METRICS + POLICY_FIELDS:

            assert row[field] == source[field]


def test_independent_field_statistics(resources):

    _, results = resources

    grouped = defaultdict(list)

    for row in results["full_width_scaling"]:

        grouped[row["modulus"]].append(row)

    for summary in results["field_scaling_summary"]:

        rows = grouped[summary["modulus"]]

        assert len(rows) == 48

        assert summary["configuration_count"] == 48

        for metric in METRICS:

            values = [
                row[metric]
                for row in rows
            ]

            assert summary["resource_ranges"][metric] == {
                "minimum": min(values),
                "median": median(values),
                "maximum": max(values),
            }


def test_independent_adjacent_comparisons(resources):

    datasets, results = resources

    indexed = {
        row["job_id"]: row
        for row in datasets["reference_recovery"]
    }

    for comparison in results["adjacent_field_comparisons"]:

        source = indexed[
            comparison["source_job_id"]
        ]

        target = indexed[
            comparison["target_job_id"]
        ]

        assert source["modulus"] < target["modulus"]

        assert comparison["same_field_width"] == (
            source["field_bits"] == target["field_bits"]
        )

        for field in POLICY_FIELDS:

            assert source[field] == target[field]

            assert source[field] == comparison[field]

        for metric in METRICS:

            before = source[metric]
            after = target[metric]

            change = comparison[
                "metric_changes"
            ][metric]

            assert change["source_value"] == before
            assert change["target_value"] == after

            assert (
                change["absolute_change"]
                == after - before
            )

            if before > 0:

                assert math.isclose(
                    change["relative_change_percent"],
                    100 * (after - before) / before,
                    rel_tol=1e-12,
                    abs_tol=1e-15,
                )

            else:

                assert (
                    change["relative_change_percent"]
                    is None
                )


def test_factory_optima_and_ties(resources):

    datasets, results = resources

    grouped = defaultdict(list)

    for row in datasets["factory_recovery"]:

        grouped[row["logical_job_id"]].append(row)

    counts = Counter()

    for choice in results["factory_choices"]:

        candidates = grouped[
            choice["logical_job_id"]
        ]

        assert len(candidates) == 6

        for metric in FACTORY_OBJECTIVES:

            best = min(
                row[metric]
                for row in candidates
            )

            winners = [
                row
                for row in candidates
                if row[metric] == best
            ]

            selected = choice[
                "optimal_choices"
            ][metric]

            assert selected["minimum_value"] == best

            assert selected["factory_counts"] == sorted(
                row["factories"]
                for row in winners
            )

            assert set(selected["source_job_ids"]) == {
                row["job_id"]
                for row in winners
            }

            counts[
                (
                    metric,
                    tuple(selected["factory_counts"]),
                )
            ] += 1

    assert {
        (
            row["objective"],
            tuple(row["optimal_factory_counts"]),
        ): row["configuration_count"]
        for row in results["factory_choice_summary"]
    } == dict(counts)

    # Synthetic tie: all six factory counts have
    # identical physical qubit requirements.
    modified = [
        dict(row)
        for row in datasets["factory_recovery"]
    ]

    job_id = modified[0]["logical_job_id"]

    for row in modified:

        if row["logical_job_id"] == job_id:

            row["total_physical_qubits"] = 100

    selected = next(
        row
        for row in choose_factories(modified)
        if row["logical_job_id"] == job_id
    )

    assert selected["optimal_choices"][
        "total_physical_qubits"
    ]["factory_counts"] == [1, 2, 4, 8, 16, 32]


def test_determinism_and_invalid_coverage(resources):

    datasets, original = resources

    repeated = collect_scaling({
        name: list(reversed(rows))
        for name, rows in datasets.items()
    })

    assert repeated == original

    with pytest.raises(
        ValueError,
        match="Incomplete factory candidate coverage",
    ):

        choose_factories(
            datasets["factory_recovery"][1:]
        )
