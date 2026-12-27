"""Independent validation of integrated physical recovery costs."""

import csv
import hashlib
import json
import math

from collections import Counter

import pytest

from benchmark_ecc_parameterized_ecdlp_physical_recovery import (
    load_verified_inputs,
    collect_resources,
    derive_recovery,
    required_shots,
    physical_probability_bounds,
    write_resource_artifacts,
    sha256_file,
)


@pytest.fixture(scope="module")
def resources():

    logical, physical, provenance = (
        load_verified_inputs()
    )

    datasets = collect_resources(
        logical,
        physical,
    )

    return logical, physical, provenance, datasets


def close(actual, expected):

    assert math.isclose(
        actual,
        expected,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )


def test_configuration_coverage(resources):

    logical, physical, _, datasets = resources

    assert len(logical) == 4128

    expected = {
        "reference_recovery": 20640,
        "factory_recovery": 2592,
        "hardware_recovery": 11664,
    }

    assert set(datasets) == set(expected)

    combined = []

    for name, count in expected.items():

        rows = datasets[name]

        assert len(rows) == count

        assert {
            row["source_physical_job_id"]
            for row in rows
        } == {
            row["job_id"]
            for row in physical[name]
        }

        combined.extend(rows)

    assert len(combined) == 34896

    assert len({
        row["job_id"]
        for row in combined
    }) == 34896

    assert Counter(
        row["recovery_status"]
        for row in combined
    ) == {
        "CERTIFIED": 24004,
        "NO_LOGICAL_CERTIFICATE": 1910,
        "PHYSICALLY_INFEASIBLE": 8982,
    }

    assert sum(
        row["shot_bound_increased"] is True
        for row in combined
    ) == 6312


def test_source_provenance(resources):

    logical, physical, _, datasets = resources

    for name, rows in datasets.items():

        indexed = {
            row["job_id"]: row
            for row in physical[name]
        }

        for row in rows:

            source = indexed[
                row["source_physical_job_id"]
            ]

            logical_source = logical[
                row["logical_job_id"]
            ]

            expected_hash = hashlib.sha256(
                json.dumps(
                    source,
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                ).encode("utf-8")
            ).hexdigest()

            assert (
                row["physical_source_row_sha256"]
                == expected_hash
            )

            assert (
                row["logical_source_row_sha256"]
                == logical_source[
                    "logical_source_row_sha256"
                ]
            )

            assert (
                row["physical_status"]
                == source["status"]
            )

            for field in (
                "logical_qubits",
                "t_count",
                "clifford_count",
                "code_distance",
                "total_physical_qubits",
                "serial_runtime_s",
                "modeled_failure_union_bound",
            ):

                assert row[field] == source[field]


def test_probability_bounds_and_statuses(resources):

    _, _, _, datasets = resources

    cost_fields = (
        "physical_expected_shots_upper_bound",
        "physical_shots_99_percent_upper_bound",
        "physical_expected_t_count_upper_bound",
        "physical_t_count_99_percent_upper_bound",
        "physical_expected_runtime_s_upper_bound",
        "physical_runtime_s_99_percent_upper_bound",
        "physical_qubit_seconds_99_percent_upper_bound",
        "additional_shots_99_percent",
        "shot_bound_increased",
    )

    for rows in datasets.values():

        for row in rows:

            lower = row[
                "logical_recovery_probability_lower_bound"
            ]

            upper = row[
                "logical_recovery_probability_upper_bound"
            ]

            status = row["recovery_status"]

            if row["physical_status"] == "INFEASIBLE":

                assert status == "PHYSICALLY_INFEASIBLE"

                assert row[
                    "physical_recovery_probability_lower_bound"
                ] is None

                assert row[
                    "physical_recovery_probability_upper_bound"
                ] is None

            else:

                failure = row[
                    "modeled_failure_union_bound"
                ]

                physical_lower = row[
                    "physical_recovery_probability_lower_bound"
                ]

                physical_upper = row[
                    "physical_recovery_probability_upper_bound"
                ]

                close(
                    physical_lower,
                    max(0.0, lower - failure),
                )

                close(
                    physical_upper,
                    min(1.0, upper + failure),
                )

                assert (
                    0 <= physical_lower
                    <= physical_upper <= 1
                )

                assert physical_lower <= lower
                assert physical_upper >= upper

                if lower == 0:
                    assert status == "NO_LOGICAL_CERTIFICATE"

                elif physical_lower == 0:
                    assert status == "CERTIFICATE_LOST"

                else:
                    assert status == "CERTIFIED"

            if status != "CERTIFIED":

                for field in cost_fields:
                    assert row[field] is None


def test_independent_recovery_costs(resources):

    _, _, _, datasets = resources

    checked = 0

    for rows in datasets.values():

        for row in rows:

            if row["recovery_status"] != "CERTIFIED":
                continue

            probability = row[
                "physical_recovery_probability_lower_bound"
            ]

            shots = row[
                "physical_shots_99_percent_upper_bound"
            ]

            confidence = row["confidence"]

            assert 0 < probability <= 1
            assert shots >= 1
            assert confidence == 0.99

            if probability == 1:

                assert shots == 1

            else:

                log_failure = math.log1p(
                    -probability
                )

                target = math.log1p(
                    -confidence
                )

                # The reported budget must be sufficient.
                assert (
                    shots * log_failure
                    <= target + 1e-12
                )

                # The preceding integer budget must
                # not satisfy the requested confidence.
                assert (
                    (shots - 1) * log_failure
                    > target - 1e-12
                )

            logical_shots = row[
                "logical_shots_99_percent_upper_bound"
            ]

            assert shots >= logical_shots

            assert (
                row["additional_shots_99_percent"]
                == shots - logical_shots
            )

            assert (
                row["shot_bound_increased"]
                == (shots > logical_shots)
            )

            t_count = row["t_count"]
            runtime = row["serial_runtime_s"]
            qubits = row["total_physical_qubits"]

            close(
                row["physical_expected_shots_upper_bound"],
                1 / probability,
            )

            close(
                row["physical_expected_t_count_upper_bound"],
                t_count / probability,
            )

            close(
                row["physical_expected_runtime_s_upper_bound"],
                runtime / probability,
            )

            assert (
                row["physical_t_count_99_percent_upper_bound"]
                == t_count * shots
            )

            close(
                row["physical_runtime_s_99_percent_upper_bound"],
                runtime * shots,
            )

            close(
                row["physical_qubit_seconds_99_percent_upper_bound"],
                qubits * runtime * shots,
            )

            checked += 1

    assert checked == 24004


def test_required_shot_boundaries():

    assert required_shots(0) is None
    assert required_shots(1) == 1
    assert required_shots(0.5) == 7

    assert required_shots(
        0.5,
        confidence=0.75,
    ) == 2

    for value in (
        -0.1,
        1.1,
        float("nan"),
        float("inf"),
    ):

        with pytest.raises(ValueError):
            required_shots(value)

    for confidence in (
        0,
        1,
        -0.1,
        1.1,
        float("nan"),
    ):

        with pytest.raises(ValueError):

            required_shots(
                0.5,
                confidence=confidence,
            )


def test_probability_bound_boundaries():

    assert physical_probability_bounds(
        0,
        1,
        0,
    ) == (0, 1)

    lower, upper = physical_probability_bounds(
        0.6,
        0.8,
        0.01,
    )

    close(lower, 0.59)
    close(upper, 0.81)

    assert physical_probability_bounds(
        0.001,
        0.999,
        0.01,
    ) == (0, 1)

    for values in (
        (0.8, 0.6, 0.01),
        (-0.1, 0.8, 0.01),
        (0.5, 1.1, 0.01),
        (0.5, 0.8, -0.01),
        (0.5, 0.8, 1.1),
        (float("nan"), 0.8, 0.01),
    ):

        with pytest.raises(ValueError):

            physical_probability_bounds(*values)


def test_lost_certificate_branch(resources):

    logical, physical, _, _ = resources

    source = next(
        row
        for row in physical["factory_recovery"]
        if row["modeled_failure_union_bound"] > 0
    )

    modified = dict(
        logical[source["logical_job_id"]]
    )

    probability = (
        source["modeled_failure_union_bound"] / 2
    )

    modified[
        "recovery_probability_lower_bound"
    ] = probability

    modified[
        "minimum_shots_99_percent_upper_bound"
    ] = required_shots(probability)

    result = derive_recovery(
        modified,
        source,
        "synthetic_test",
    )

    assert result["recovery_status"] == (
        "CERTIFICATE_LOST"
    )

    assert result[
        "physical_recovery_probability_lower_bound"
    ] == 0

    assert result[
        "physical_shots_99_percent_upper_bound"
    ] is None


def test_reject_modified_sources(resources):

    logical, physical, _, _ = resources

    source = physical["factory_recovery"][0]

    original = logical[
        source["logical_job_id"]
    ]

    modified = dict(source)
    modified["t_count"] += 1

    with pytest.raises(
        ValueError,
        match="Logical resource mismatch",
    ):

        derive_recovery(
            original,
            modified,
            "synthetic_test",
        )

    modified = dict(source)

    modified[
        "logical_source_row_sha256"
    ] = "invalid"

    with pytest.raises(
        ValueError,
        match="Logical source hash mismatch",
    ):

        derive_recovery(
            original,
            modified,
            "synthetic_test",
        )

    modified = dict(original)

    modified[
        "minimum_shots_99_percent_upper_bound"
    ] += 1

    with pytest.raises(
        ValueError,
        match="Stored logical shot bound mismatch",
    ):

        derive_recovery(
            modified,
            source,
            "synthetic_test",
        )


def test_reference_anchor_consistency(resources):

    _, _, _, datasets = resources

    reference = {
        row["logical_job_id"]: row
        for row in datasets["reference_recovery"]
        if row["scenario_id"] == "magic_1e-12"
    }

    ignored = {
        "job_id",
        "source_dataset",
        "source_physical_job_id",
        "scenario_id",
        "physical_source_row_sha256",
    }

    for name, scenario in (
        ("factory_recovery", "factories_4"),
        (
            "hardware_recovery",
            "physical_1e-03_cycle_1_magic_1e-12",
        ),
    ):

        rows = [
            row
            for row in datasets[name]
            if row["scenario_id"] == scenario
        ]

        assert len(rows) == 432

        for row in rows:

            original = reference[
                row["logical_job_id"]
            ]

            for key, value in row.items():

                if key not in ignored:
                    assert value == original[key]


def test_artifact_integrity_and_reproducibility(
    resources,
    tmp_path,
):

    _, _, provenance, datasets = resources

    first = tmp_path / "first"
    second = tmp_path / "second"

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        first,
    )

    repeated = write_resource_artifacts(
        datasets,
        provenance,
        second,
    )

    assert manifest == repeated

    assert manifest["dataset_counts"] == {
        "reference_recovery": 20640,
        "factory_recovery": 2592,
        "hardware_recovery": 11664,
    }

    assert len(manifest["output_sha256"]) == 6

    assert manifest["overall_summary"][
        "increased_shot_bound_count"
    ] == 6312

    for filename, expected in manifest[
        "output_sha256"
    ].items():

        assert sha256_file(
            first / filename
        ) == expected

        assert sha256_file(
            second / filename
        ) == expected

    assert (
        first / "experiment_manifest.json"
    ).read_bytes() == (
        second / "experiment_manifest.json"
    ).read_bytes()

    for name, expected in datasets.items():

        actual = json.loads(
            (first / f"{name}.json").read_text()
        )

        assert actual == expected

        with (
            first / f"{name}.csv"
        ).open(newline="") as handle:

            csv_rows = list(csv.DictReader(handle))

        assert len(csv_rows) == len(expected)

        assert [
            row["job_id"]
            for row in csv_rows
        ] == [
            row["job_id"]
            for row in expected
        ]
