import json

from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import pytest

from ecc_parameterized_ecdlp_logical_scaling import (
    POLICY_FIELDS,
    SCALING_METRICS,
    collect_full_width_scaling,
    collect_scaling,
    growth_metrics,
    is_full_width,
)


DIRECTORY = (
    Path(__file__).resolve().parents[1]
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_logical"
    / "end_to_end_resources"
)


MODULI = (
    5, 7, 11, 17, 31,
    61, 127, 251, 257,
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
def scaling(logical):
    return collect_scaling(logical)


def test_full_width_coverage(scaling):
    rows = scaling["full_width_scaling"]

    assert len(rows) == 432

    assert Counter(
        row["modulus"]
        for row in rows
    ) == {
        modulus: 48
        for modulus in MODULI
    }

    assert all(
        row["full_width"]
        for row in rows
    )


def test_full_width_series(scaling):
    groups = defaultdict(list)

    for row in scaling["full_width_scaling"]:
        groups[row["series_id"]].append(row)

    assert len(groups) == 48

    for rows in groups.values():
        assert [
            row["modulus"] for row in rows
        ] == list(MODULI)

        for field in POLICY_FIELDS:
            assert len({
                row[field]
                for row in rows
            }) == 1


def test_adjacent_scaling_coverage(scaling):
    rows = scaling["adjacent_field_scaling"]

    assert len(rows) == 384

    expected = {
        pair: 48
        for pair in zip(
            MODULI,
            MODULI[1:],
        )
    }

    assert Counter(
        (
            row["baseline_modulus"],
            row["alternative_modulus"],
        )
        for row in rows
    ) == expected


def test_same_width_comparisons(
    logical,
    scaling,
):
    rows = scaling["same_width_comparisons"]

    assert {
        (
            row["baseline_modulus"],
            row["alternative_modulus"],
        )
        for row in rows
    } == {
        (5, 7),
        (17, 31),
    }

    groups = defaultdict(set)

    for row in logical:
        key = (
            row["field_bits"],
            row["k_bits"],
            row["ell_bits"],
            *(
                row[field]
                for field in POLICY_FIELDS
            ),
        )

        groups[key].add(row["modulus"])

    expected_count = sum(
        len(list(combinations(
            group,
            2,
        )))
        for group in groups.values()
    )

    assert len(rows) == expected_count

    for pair in rows:
        baseline = pair["baseline"]

        alternative = pair["alternative"]

        for field in (
            "field_bits",
            "k_bits",
            "ell_bits",
            *POLICY_FIELDS,
        ):
            assert (
                baseline[field]
                == alternative[field]
            )


def test_resource_provenance(logical, scaling):
    index = {
        row["job_id"]: row
        for row in logical
    }

    for name in (
        "adjacent_field_scaling",
        "same_width_comparisons",
    ):
        for comparison in scaling[name]:
            baseline = index[
                comparison["baseline_job_id"]
            ]

            alternative = index[
                comparison["alternative_job_id"]
            ]

            for metric in SCALING_METRICS:
                result = comparison[
                    "metrics"
                ][metric]

                assert result["baseline"] == (
                    baseline[metric]
                )

                assert result["alternative"] == (
                    alternative[metric]
                )

                if (
                    baseline[metric] is not None
                    and alternative[metric] is not None
                ):
                    assert result["absolute_change"] == (
                        alternative[metric]
                        - baseline[metric]
                    )


@pytest.mark.parametrize(
    "baseline, alternative, ratio, percentage",
    [
        (100, 200, 2.0, 100.0),
        (100, 50, 0.5, -50.0),
        (0, 5, None, None),
        (10, None, None, None),
    ],
)
def test_growth_metrics(
    baseline,
    alternative,
    ratio,
    percentage,
):
    row = growth_metrics(
        baseline,
        alternative,
    )

    assert row["growth_ratio"] == ratio

    assert row["growth_percent"] == percentage


def test_reject_incomplete_scaling_series(logical):
    index = next(
        i
        for i, row in enumerate(logical)
        if is_full_width(row)
    )

    modified = (
        logical[:index]
        + logical[index + 1:]
    )

    with pytest.raises(
        ValueError,
        match="Incomplete full-width scaling series",
    ):
        collect_full_width_scaling(modified)


def test_deterministic_scaling(logical, scaling):
    repeated = collect_scaling(
        list(reversed(logical))
    )

    assert repeated == scaling
