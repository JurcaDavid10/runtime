import csv
import json

from collections import Counter

import pytest

from benchmark_ecc_parameterized_ecdlp_pre_fourier_logical import (
    DATASETS,
    POLICIES,
    collect_resources,
    resource_key,
    verify_pre_fourier_source,
    write_resource_artifacts,
    sha256_file,
)

from ecc_parameterized_gate_accounting import (
    counts_from_records,
    collapse_operation_counts,
)


@pytest.fixture(scope="module")
def small_study():
    return collect_resources(
        curve_keys={(5, 2, 1)},
        verify_small=True,
    )


def test_configuration_coverage(small_study):
    datasets, _ = small_study

    assert len(datasets["arity_resources"]) == 72
    assert len(datasets["logical_resources"]) == 144

    assert len({
        resource_key(row)
        for row in datasets["arity_resources"]
    }) == 72


def test_preparation_accounting(small_study):
    datasets, _ = small_study

    for row in datasets["arity_resources"]:
        assert row["preparation_direct_verified"]

        assert row["preparation_operation_counts"] == {
            "x": 1,
            "h": row["k_bits"] + row["ell_bits"],
        }

        assert row["preparation_depth"] == 1

        assert row["source_operations"] == (
            row["oracle_source_operations"]
            + row["preparation_source_operations"]
        )


def test_oracle_arity_accounting(small_study):
    datasets, _ = small_study

    for row in datasets["arity_resources"]:
        counts = counts_from_records(
            row["oracle_signature_counts"]
        )

        assert dict(
            collapse_operation_counts(counts)
        ) == row["oracle_operation_counts"]

        assert sum(counts.values()) == (
            row["oracle_source_operations"]
        )

        assert row["previous_source_counts_verified"]


def test_direct_oracle_coverage(small_study):
    datasets, _ = small_study

    direct = [
        row
        for row in datasets["arity_resources"]
        if row["direct_arity_verified"]
    ]

    assert len(direct) == 8

    assert all(
        row["k_bits"] == row["ell_bits"] == 1
        for row in direct
    )


def test_logical_policy_coverage(small_study):
    datasets, _ = small_study

    arity = {
        row["job_id"]: row
        for row in datasets["arity_resources"]
    }

    coverage = {}

    for row in datasets["logical_resources"]:
        assert row["arity_job_id"] in arity

        coverage.setdefault(
            row["arity_job_id"],
            set(),
        ).add(row["mcx_policy"])

    assert set(coverage) == set(arity)

    assert all(
        policies == set(POLICIES)
        for policies in coverage.values()
    )


def test_logical_resource_accounting(small_study):
    datasets, _ = small_study

    for row in datasets["logical_resources"]:
        gates = Counter(row["oracle_gate_counts"])

        gates.update(
            row["preparation_operation_counts"]
        )

        assert dict(gates) == row["gate_counts"]

        assert row["preparation_t_count"] == 0

        assert row["t_count"] == row["oracle_t_count"]

        assert row["magic_states"] == row["t_count"]

        assert row["clifford_count"] == (
            row["oracle_clifford_count"]
            + row["preparation_clifford_count"]
        )

        assert row["logical_qubits"] == (
            row["source_qubits"]
            + row["lowering_extra_qubits"]
        )

        assert (
            0
            <= row["t_depth_lower_bound"]
            <= row["t_depth_upper_bound"]
            <= row["t_count"]
        )

        assert row["t_depth"] is None
        assert not row["fourier_processing_attached"]
        assert not row["measurement_attached"]


def test_historical_counterpart_provenance(small_study):
    datasets, _ = small_study

    matched = 0

    for row in datasets["arity_resources"]:
        matches = row["historical_double_scalar_matches"]

        assert (
            row["historical_counterpart_verified"]
            == bool(matches)
        )

        matched += bool(matches)

        assert len(row["source_row_sha256"]) == 64

    assert matched > 0


def test_reject_modified_preparation(small_study):
    datasets, _ = small_study

    row = datasets["arity_resources"][0]

    preparation = dict(
        row["preparation_operation_counts"]
    )

    preparation["h"] += 1

    with pytest.raises(
        ValueError,
        match="Pre-Fourier source histogram mismatch",
    ):
        verify_pre_fourier_source(
            row,
            preparation,
        )


def test_artifact_integrity_and_reproducibility(
    tmp_path,
    small_study,
):
    datasets, provenance = small_study

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    assert manifest["configuration_counts"] == {
        "arity_resources": 72,
        "logical_resources": 144,
    }

    assert manifest["preparation_check_count"] == 72
    assert manifest["direct_oracle_check_count"] == 8

    assert len(manifest["output_sha256"]) == 4

    for name, expected in (
        manifest["output_sha256"].items()
    ):
        assert sha256_file(tmp_path / name) == expected

    for name in DATASETS:
        rows = json.loads(
            (tmp_path / f"{name}.json").read_text()
        )

        assert rows == datasets[name]

        with (tmp_path / f"{name}.csv").open(
            newline=""
        ) as handle:
            csv_rows = list(csv.DictReader(handle))

        assert len(csv_rows) == len(rows)

    repeated = write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    assert repeated == manifest
