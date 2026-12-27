"""Independent validation of physical Pareto optimization."""

import json

from collections import Counter, defaultdict

import pytest

from benchmark_ecc_parameterized_addition_logical import (
    verify_manifest,
)

from benchmark_ecc_parameterized_ecdlp_physical_recovery import (
    DEFAULT_OUTPUT_DIRECTORY,
)

from ecc_parameterized_ecdlp_physical_pareto import (
    OBJECTIVES,
    SCOPE_SPECS,
    dominates,
    objective_vector,
    find_pareto_vectors,
    collect_pareto,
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
            "hardware_recovery",
        )
    }

    return datasets, collect_pareto(datasets)


def test_pareto_coverage(resources):

    _, results = resources

    fronts = results["physical_pareto_fronts"]
    groups = results["physical_pareto_groups"]

    assert len(fronts) == 3542
    assert len(groups) == 1114

    assert len(
        results["physical_pareto_summary"]
    ) == 4

    assert len({
        row["pareto_id"]
        for row in fronts
    }) == 3542

    assert len({
        row["pareto_vector_id"]
        for row in fronts
    }) == 2905

    assert sum(
        row["empty_front"]
        for row in groups
    ) == 202

    assert Counter(
        row["scope"]
        for row in fronts
    ) == {
        "reference_hardware": 610,
        "matched_factories": 2380,
        "joint_circuit_factory": 102,
        "hardware_sensitivity": 450,
    }


def test_independent_front_reconstruction(resources):

    datasets, results = resources

    group_index = {
        row["pareto_group_id"]: row
        for row in results["physical_pareto_groups"]
    }

    reported = defaultdict(set)

    for row in results["physical_pareto_fronts"]:

        group = group_index[
            row["pareto_group_id"]
        ]

        key = tuple(
            group["group_identity"][field]
            for field in SCOPE_SPECS[
                row["scope"]
            ]["group_fields"]
        )

        reported[
            (row["scope"], key)
        ].add(row["source_job_id"])

    for scope, spec in SCOPE_SPECS.items():

        grouped = defaultdict(list)

        for row in datasets[spec["dataset"]]:

            key = tuple(
                row[field]
                for field in spec["group_fields"]
            )

            grouped[key].append(row)

        for key, candidates in grouped.items():

            vectors = defaultdict(set)

            for candidate in candidates:

                if candidate["recovery_status"] != (
                    "CERTIFIED"
                ):

                    continue

                vector = tuple(
                    candidate[field]
                    for field in OBJECTIVES
                )

                vectors[vector].add(
                    candidate["job_id"]
                )

            # Independent algorithm:
            # in lexicographic order, a later distinct
            # vector cannot dominate an earlier vector.
            retained = []

            for vector in sorted(vectors):

                if not any(
                    all(
                        a <= b
                        for a, b in zip(previous, vector)
                    )
                    for previous in retained
                ):

                    retained.append(vector)

            expected = {
                job_id
                for vector in retained
                for job_id in vectors[vector]
            }

            assert expected == reported[
                (scope, key)
            ]


def test_source_provenance_and_equivalence(resources):

    datasets, results = resources

    indexed = {
        row["job_id"]: row
        for rows in datasets.values()
        for row in rows
    }

    fronts = results["physical_pareto_fronts"]

    counts = Counter(
        row["pareto_vector_id"]
        for row in fronts
    )

    vectors = defaultdict(set)

    for row in fronts:

        source = indexed[
            row["source_job_id"]
        ]

        assert source["recovery_status"] == "CERTIFIED"

        for field in OBJECTIVES:

            assert row[field] == source[field]

        assert (
            row["equivalent_configuration_count"]
            == counts[row["pareto_vector_id"]]
        )

        vectors[row["pareto_vector_id"]].add(
            tuple(
                row[field]
                for field in OBJECTIVES
            )
        )

    assert all(
        len(values) == 1
        for values in vectors.values()
    )


def test_scope_summary_accounting(resources):

    _, results = resources

    grouped = defaultdict(list)

    for row in results["physical_pareto_groups"]:

        grouped[row["scope"]].append(row)

        assert (
            row["certified_count"]
            + row["excluded_count"]
            == row["source_count"]
        )

        assert (
            row["nondominated_count"]
            + row["dominated_count"]
            == row["certified_count"]
        )

        assert row["empty_front"] == (
            row["certified_count"] == 0
        )

    for summary in results["physical_pareto_summary"]:

        rows = grouped[summary["scope"]]

        assert summary["comparison_group_count"] == len(rows)

        assert summary["empty_group_count"] == sum(
            row["empty_front"]
            for row in rows
        )

        for field in (
            "source_count",
            "certified_count",
            "excluded_count",
            "dominated_count",
            "nondominated_count",
            "unique_nondominated_vectors",
        ):

            assert summary[field] == sum(
                row[field]
                for row in rows
            )


def test_dominance_boundaries():

    assert dominates(
        (1, 2, 3),
        (1, 2, 4),
    )

    assert not dominates(
        (1, 2, 3),
        (1, 2, 3),
    )

    assert not dominates(
        (1, 4, 2),
        (2, 3, 2),
    )

    with pytest.raises(ValueError):

        dominates(
            (1, 2),
            (1, 2, 3),
        )


def test_equivalent_and_uncertified_candidates():

    def candidate(job_id, vector, status="CERTIFIED"):

        return {
            "job_id": job_id,
            "recovery_status": status,
            **dict(zip(OBJECTIVES, vector)),
        }

    rows = [
        candidate("a", (1, 3, 2)),
        candidate("b", (1, 3, 2)),
        candidate("c", (2, 2, 2)),
        candidate("d", (3, 3, 3)),
        candidate(
            "e",
            (1, 1, 1),
            "NO_LOGICAL_CERTIFICATE",
        ),
    ]

    front = find_pareto_vectors(rows)

    assert set(front) == {
        (1, 3, 2),
        (2, 2, 2),
    }

    assert [
        row["job_id"]
        for row in front[(1, 3, 2)]
    ] == ["a", "b"]

    assert find_pareto_vectors(
        [rows[-1]]
    ) == {}

    with pytest.raises(ValueError):

        objective_vector(
            candidate(
                "invalid",
                (1, float("nan"), 2),
            )
        )


def test_deterministic_pareto_analysis(resources):

    datasets, original = resources

    repeated = collect_pareto({
        name: list(reversed(rows))
        for name, rows in datasets.items()
    })

    assert repeated == original
