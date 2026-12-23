import json

from collections import Counter
from pathlib import Path

import pytest

from consolidate_ecc_ecdlp_resources import (
    depth_bounds,
    index_rows,
    load_and_compose,
    read_verified,
    run_study,
    sha256_file,
    validate_histogram,
    validate_logical_metrics,
)


ROOT = Path(__file__).resolve().parents[1] / "benchmark_outputs"


@pytest.fixture(scope="module")
def composed():
    return load_and_compose(ROOT)


@pytest.mark.parametrize(
    "depths,expected",
    [
        ((10, 4), (10, 14)),
        ((0, 0), (0, 0)),
        ((3, 7, 2), (7, 12)),
    ],
)
def test_depth_bounds(depths, expected):
    assert depth_bounds(*depths) == expected


def test_invalid_depth_rejected():
    with pytest.raises(ValueError):
        depth_bounds(10, -1)


def test_histogram_mismatch_rejected():
    with pytest.raises(ValueError):
        validate_histogram({"h": 3, "t": 2}, 6)


def test_unknown_logical_gate_rejected():
    with pytest.raises(ValueError):
        validate_logical_metrics(
            {"unsupported": 1},
            0, 0, 1, 0,
        )


def test_duplicate_configuration_rejected():
    with pytest.raises(ValueError):
        index_rows(
            [{"id": 1}, {"id": 1}],
            lambda row: row["id"],
        )


def test_missing_configuration_rejected():
    with pytest.raises(ValueError):
        index_rows(
            [{"id": 1}],
            lambda row: row["id"],
            {1, 2},
        )


def test_modified_input_rejected(tmp_path):
    path = tmp_path / "input.json"

    path.write_text('{"value": 1}')

    digest = sha256_file(path)

    read_verified(path, digest)

    path.write_text('{"value": 2}')

    with pytest.raises(ValueError, match="Checksum mismatch"):
        read_verified(path, digest)


def test_configuration_coverage(composed):
    source, compiler, logical, hashes = composed

    assert len(source) == 10
    assert len(compiler) == 20
    assert len(logical) == 60
    assert hashes


def test_logical_coverage(composed):
    _, _, logical, _ = composed

    assert Counter(row["status"] for row in logical) == {
        "validated": 48,
        "unmet_precision": 12,
    }


def test_compiler_coverage(composed):
    _, compiler, _, _ = composed

    assert Counter(row["status"] for row in compiler) == {
        "composed_measured_components": 6,
        "composed_l0_extrapolation": 6,
        "unmeasured_no_prediction": 8,
    }


def test_logical_additive_counts(composed):
    _, _, logical, _ = composed

    for row in logical:
        if row["status"] != "validated":
            continue

        assert row["t_count"] == (
            row["oracle_t_count"] + row["qft_t_count"]
        )

        assert row["clifford_count"] == (
            row["oracle_clifford_count"]
            + row["qft_clifford_count"]
            + row["preparation_clifford_count"]
        )

        assert row["magic_states"] == row["t_count"]

        assert row["t_count"] + row["clifford_count"] == sum(
            row["gate_counts"].values()
        )


def test_logical_depth_bounds(composed):
    _, _, logical, _ = composed

    for row in logical:
        if row["status"] != "validated":
            continue

        assert row["t_depth_lower_bound"] == max(
            row["oracle_t_depth"],
            row["qft_t_depth"],
        )

        assert row["t_depth_upper_bound"] == (
            row["oracle_t_depth"] + row["qft_t_depth"]
        )


def test_incomplete_precision_not_undercounted(composed):
    _, _, logical, _ = composed

    for row in logical:
        if row["status"] != "unmet_precision":
            continue

        assert row["oracle_t_count"] > 0
        assert row["logical_qubits"] > 0

        for field in (
            "t_count",
            "clifford_count",
            "magic_states",
            "t_depth_lower_bound",
            "t_depth_upper_bound",
            "gate_counts",
        ):
            assert row[field] is None


def test_compiler_additive_counts(composed):
    _, compiler, _, _ = composed

    for row in compiler:
        if row["status"] == "unmeasured_no_prediction":
            continue

        assert row["compiled_operations"] == (
            row["oracle_compiled_operations"]
            + row["preparation_compiled_operations"]
            + row["fourier_compiled_operations"]
        )

        assert row["compiled_operations"] == (
            row["cx_count"] + row["u_count"]
        )

        assert row["measured_program_operations"] == (
            row["compiled_operations"]
            + row["measurement_operations"]
        )

        assert row["joint_compilation_performed"] is False


def test_no_missing_l2_extrapolation(composed):
    _, compiler, _, _ = composed

    for row in compiler:
        if (
            row["optimization_level"] == 2
            and row["oracle_status"] != "measured"
        ):
            assert row["status"] == "unmeasured_no_prediction"
            assert row["compiled_operations"] is None
            assert row["compiled_depth_lower_bound"] is None
            assert row["compiled_depth_upper_bound"] is None
            assert row["cx_count"] is None


def test_preserve_memory_abort(composed):
    _, compiler, _, _ = composed

    aborted = [
        row for row in compiler
        if row["oracle_status"] == "aborted_memory_guard"
    ]

    assert len(aborted) == 1

    assert aborted[0]["architecture"] == "baseline"
    assert aborted[0]["k_bits"] == 2
    assert aborted[0]["optimization_level"] == 2
    assert aborted[0]["compiled_operations"] is None


@pytest.mark.parametrize(
    "architecture,policy,epsilon,expected",
    [
        ("baseline", "ccx_chain", 1e-2, 18431478),
        ("baseline", "ccx_chain", 1e-3, 18510714),
        ("optimized_rccx", "rccx_chain", 1e-2, 12189558),
        ("optimized_rccx", "rccx_chain", 1e-3, 12268794),
    ],
)
def test_full_width_principal_comparison(
    composed, architecture, policy, epsilon, expected
):
    _, _, logical, _ = composed

    row = next(
        row for row in logical
        if row["architecture"] == architecture
        and row["mcx_policy"] == policy
        and row["k_bits"] == 5
        and row["epsilon_per_rotation"] == epsilon
    )

    assert row["t_count"] == expected


def test_output_manifest_integrity(tmp_path):
    output = tmp_path / "resources"

    manifest = run_study(ROOT, output)

    assert len(manifest["output_sha256"]) == 6

    for name, expected in manifest["output_sha256"].items():
        assert sha256_file(output / name) == expected

    for name, expected in manifest["input_sha256"].items():
        assert sha256_file(ROOT / name) == expected

    saved = json.loads(
        (output / "experiment_manifest.json").read_text()
    )

    assert saved == manifest


def test_existing_output_directory_rejected(tmp_path):
    with pytest.raises(FileExistsError):
        run_study(ROOT, tmp_path)


def test_csv_line_endings(tmp_path):
    from consolidate_ecc_ecdlp_resources import write_dataset

    write_dataset(
        tmp_path,
        "sample",
        [{"value": 1}, {"value": 2}],
    )

    raw = (tmp_path / "sample.csv").read_bytes()

    assert raw == b"value\n1\n2\n"
    assert b"\r\n" not in raw
