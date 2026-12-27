import csv
import json
import math

from collections import Counter

import pytest

from benchmark_ecc_parameterized_ecdlp_logical import (
    collect_resources,
    csv_value,
    derive_logical_resource,
    load_verified_inputs,
    precision_summary,
    recovery_bounds,
    required_shots,
    resource_key,
    row_sha256,
    sha256_file,
    write_resource_artifacts,
)


@pytest.fixture(scope="module")
def inputs():
    return load_verified_inputs()


@pytest.fixture(scope="module")
def datasets(inputs):
    pre, measured, candidates, _ = inputs

    return collect_resources(
        pre,
        measured,
        candidates,
    )


def test_configuration_coverage(datasets):
    logical = datasets["logical_resources"]

    assert len(logical) == 4128

    assert len(
        datasets["qft_width_resources"]
    ) == 30

    assert len({
        row["job_id"]
        for row in logical
    }) == 4128

    assert len({
        resource_key(row)
        for row in logical
    }) == 688

    assert set(
        Counter(
            resource_key(row)
            for row in logical
        ).values()
    ) == {6}


def test_source_provenance(inputs, datasets):
    pre, measured, _, _ = inputs

    pre_index = {
        row["job_id"]: row
        for row in pre
    }

    measured_index = {
        resource_key(row): row
        for row in measured
    }

    for row in datasets["logical_resources"]:
        previous = pre_index[
            row["pre_fourier_job_id"]
        ]

        source = measured_index[
            resource_key(row)
        ]

        assert row["pre_fourier_row_sha256"] == (
            row_sha256(previous)
        )

        assert row["measured_source_row_sha256"] == (
            row_sha256(source)
        )

        assert (
            row["logical_qubits"]
            == previous["logical_qubits"]
        )


def test_fourier_resource_accounting(datasets):
    qft = {
        row["job_id"]: row
        for row in datasets["qft_width_resources"]
    }

    for row in datasets["logical_resources"]:
        k = qft[row["k_qft_profile_id"]]

        ell = qft[row["ell_qft_profile_id"]]

        assert row["fourier_t_count"] == (
            k["inverse_qft_t_count"]
            + ell["inverse_qft_t_count"]
        )

        assert row["fourier_clifford_count"] == (
            k["inverse_qft_clifford_count"]
            + ell["inverse_qft_clifford_count"]
        )

        assert row["fourier_t_depth"] == max(
            k["inverse_qft_t_depth"],
            ell["inverse_qft_t_depth"],
        )

        assert row["rotation_error_bound"] == (
            k["rotation_error_bound"]
            + ell["rotation_error_bound"]
        )


def test_logical_resource_invariants(datasets):
    rows = datasets["logical_resources"]

    assert max(
        row["logical_qubits"] for row in rows
    ) == 279

    assert max(
        row["t_count"] for row in rows
    ) == 1483980246

    for row in rows:
        counts = row["gate_counts"]

        assert row["t_count"] == (
            row["pre_fourier_t_count"]
            + row["fourier_t_count"]
        )

        assert row["clifford_count"] == (
            row["pre_fourier_clifford_count"]
            + row["fourier_clifford_count"]
        )

        assert row["t_count"] == (
            counts.get("t", 0)
            + counts.get("tdg", 0)
        )

        assert sum(counts.values()) == (
            row["t_count"] + row["clifford_count"]
        )

        assert row["magic_states"] == row["t_count"]

        assert (
            math.ceil(
                row["t_count"] / row["logical_qubits"]
            )
            <= row["t_depth_lower_bound"]
            <= row["t_depth_upper_bound"]
            <= row["t_count"]
        )

        assert row["t_depth_upper_bound"] == (
            row["pre_fourier_t_depth_upper_bound"]
            + row["fourier_t_depth"]
        )

        assert row["measurement_count"] == (
            row["k_bits"] + row["ell_bits"]
        )


@pytest.mark.parametrize(
    "probability, confidence, expected",
    [
        (0.0, 0.95, None),
        (1.0, 0.95, 1),
        (0.5, 0.95, 5),
        (0.5, 0.99, 7),
        (0.9, 0.95, 2),
    ],
)
def test_required_shots(
    probability,
    confidence,
    expected,
):
    assert required_shots(
        probability,
        confidence,
    ) == expected


@pytest.mark.parametrize(
    "probability, error, expected",
    [
        (0.0, 0.1, (0.0, 0.0, 0.1)),
        (0.5, 0.2, (0.5, 0.3, 0.7)),
        (0.9, 0.2, (0.9, 0.7, 1.0)),
        (0.8, 0.0, (0.8, 0.8, 0.8)),
    ],
)
def test_recovery_bound_edges(
    probability,
    error,
    expected,
):
    assert recovery_bounds(
        probability,
        error,
    ) == pytest.approx(expected)


def test_integrated_recovery_bounds(datasets):
    for row in datasets["logical_resources"]:
        lower = row[
            "recovery_probability_lower_bound"
        ]

        ideal = row[
            "ideal_recovery_probability"
        ]

        upper = row[
            "recovery_probability_upper_bound"
        ]

        assert 0 <= lower <= ideal <= upper <= 1

        assert row[
            "finite_conservative_shot_bound"
        ] == (lower > 0)

        shots95 = row[
            "minimum_shots_95_percent_upper_bound"
        ]

        shots99 = row[
            "minimum_shots_99_percent_upper_bound"
        ]

        if lower == 0:
            assert shots95 is None
            assert shots99 is None

            assert row[
                "expected_t_count_upper_bound"
            ] is None

        else:
            assert 1 <= shots95 <= shots99

            assert row[
                "t_count_95_percent_upper_bound"
            ] == shots95 * row["t_count"]

            assert row[
                "t_count_99_percent_upper_bound"
            ] == shots99 * row["t_count"]


def test_precision_summary(datasets):
    summary = precision_summary(
        datasets["logical_resources"]
    )

    assert [
        row["configuration_count"]
        for row in summary
    ] == [1376, 1376, 1376]

    assert [
        row["positive_ideal_recovery_count"]
        for row in summary
    ] == [1216, 1216, 1216]

    assert [
        row["positive_recovery_lower_bound_count"]
        for row in summary
    ] == [1136, 1216, 1216]

    assert [
        row["unbounded_conservative_shot_count"]
        for row in summary
    ] == [240, 160, 160]


def test_reject_modified_source(inputs, datasets):
    pre, measured, _, _ = inputs

    source = next(
        row for row in measured
        if resource_key(row) == resource_key(pre[0])
    )

    modified = {
        **source,
        "pre_fourier_source_operations": (
            source["pre_fourier_source_operations"] + 1
        ),
    }

    profiles = {
        (
            row["width"],
            row["epsilon_per_rotation"],
        ): row
        for row in datasets["qft_width_resources"]
    }

    with pytest.raises(
        ValueError,
        match="source size mismatch",
    ):
        derive_logical_resource(
            pre[0],
            modified,
            profiles[(pre[0]["k_bits"], 0.01)],
            profiles[(pre[0]["ell_bits"], 0.01)],
        )


def test_artifact_integrity_and_reproducibility(
    inputs,
    datasets,
    tmp_path,
):
    _, _, _, provenance = inputs

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    assert len(manifest["output_sha256"]) == 4

    for filename, expected in manifest[
        "output_sha256"
    ].items():
        assert sha256_file(
            tmp_path / filename
        ) == expected

    for name, rows in datasets.items():
        assert json.loads(
            (tmp_path / f"{name}.json").read_text()
        ) == rows

        with (tmp_path / f"{name}.csv").open(
            newline=""
        ) as handle:
            csv_rows = list(csv.DictReader(handle))

        assert len(csv_rows) == len(rows)

        for original, serialized in zip(rows, csv_rows):
            assert serialized == {
                key: str(csv_value(value))
                for key, value in original.items()
            }

    repeated = write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    assert repeated == manifest
