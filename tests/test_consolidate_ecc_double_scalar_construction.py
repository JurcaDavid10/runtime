"""Tests for ECC double-scalar construction consolidation."""

import json

import pytest

from benchmark_memory_guard import GIB

from benchmark_ecc_scalar_multiplication import write_json

from benchmark_ecc_double_scalar_multiplication import (
    ARITHMETIC_WIDTHS,
    make_plan,
    save_progress,
)

from consolidate_ecc_double_scalar_construction import (
    consolidate,
    constant_loading_gates,
    validate_composition,
    sha256_file,
)


def make_result(job):

    architecture = job["architecture"]

    translations = job["total_scalar_bits"]

    translator_counts = (
        {"x": 3, "cx": 17, "cswap": 11}
        if architecture == "baseline"
        else {"x": 5, "rccx": 13, "cswap": 11}
    )

    counts = {
        name: count * translations
        for name, count in translator_counts.items()
    }

    counts["x"] += constant_loading_gates(
        job["k_bits"],
        job["ell_bits"],
    )

    return {
        **job,
        "field_modulus": 17,
        "curve_order": 19,
        "base_g": [5, 1],
        "base_q": [0, 6],
        "point_bits": 11,
        "qiskit_version": "test-version",
        "source_qubits": (
            ARITHMETIC_WIDTHS[architecture]
            + translations
        ),
        "source_depth": 10,
        "source_operations": sum(counts.values()),
        "source_gate_counts": counts,
        "construction_seconds": 0.1,
        "metric_extraction_seconds": 0.1,
    }


def create_source(
    directory,
    jobs,
    *,
    aborted=(),
    memory_limit_gib=6,
):

    directory.mkdir()

    resources = []
    attempts = []

    for job in jobs:

        job_id = job["job_id"]

        result_file = f"jobs/{job_id}/result.json"

        log_file = f"jobs/{job_id}/worker.log"

        worker_directory = directory / "jobs" / job_id

        worker_directory.mkdir(parents=True)

        completed = job_id not in aborted

        attempts.append({
            **job,
            "status": (
                "measured"
                if completed
                else "aborted_memory_guard"
            ),
            "guard_status": (
                "completed"
                if completed
                else "aborted_memory_guard"
            ),
            "return_code": 0 if completed else -9,
            "elapsed_seconds": 0.2,
            "peak_rss_bytes": 1024,
            "minimum_available_bytes": 3 * GIB,
            "effective_timeout_seconds": 60,
            "reason": (
                "" if completed else "Memory limit exceeded."
            ),
            "result_file": result_file,
            "log_file": log_file,
        })

        (directory / log_file).write_text(
            "Test worker log\n"
        )

        if completed:

            result = make_result(job)

            resources.append(result)

            write_json(
                directory / result_file,
                result,
            )

    manifest = {
        "operation": "ec_double_scalar_multiplication",
        "status": (
            "finished_with_unmeasured_configurations"
            if aborted
            else "measurements_complete"
        ),
        "guard_limits": {
            "memory_limit_bytes": memory_limit_gib * GIB,
            "reserve_bytes": 2 * GIB,
        },
        "jobs": attempts,
    }

    save_progress(
        directory,
        manifest,
        resources,
    )

    return directory


def test_constant_loading_overhead():

    assert [
        constant_loading_gates(width, width)
        for width in range(1, 6)
    ] == [10, 24, 40, 58, 78]


def test_consolidation_preserves_retry_history(tmp_path):

    jobs = make_plan("construction")

    retry_jobs = make_plan(
        "full_width",
        architectures=("optimized_rccx",),
    )

    retry_id = retry_jobs[0]["job_id"]

    initial = create_source(
        tmp_path / "initial",
        jobs,
        aborted=(retry_id,),
    )

    retry = create_source(
        tmp_path / "retry",
        retry_jobs,
        memory_limit_gib=7,
    )

    output = tmp_path / "consolidated"

    consolidate(
        [initial, retry],
        output,
    )

    manifest = json.loads(
        (output / "consolidation_manifest.json").read_text()
    )

    attempts = json.loads(
        (output / "construction_attempts.json").read_text()
    )

    resources = json.loads(
        (output / "construction_resources.json").read_text()
    )

    predictions = json.loads(
        (output / "construction_predictions.json").read_text()
    )

    assert manifest["unique_configurations"] == 10

    assert manifest["total_attempts"] == 11

    assert manifest["validated_gate_histograms"] == 10

    assert manifest["calibration_configurations"] == 2

    assert len(attempts) == 11

    assert len(resources) == 10

    assert all(
        row["gate_histogram_match"]
        for row in predictions
    )

    retry_measurement = next(
        row
        for row in resources
        if row["job_id"] == retry_id
    )

    assert retry_measurement["memory_limit_bytes"] == 7 * GIB

    assert any(
        job["job_id"] == retry_id
        and job["status"] == "aborted_memory_guard"
        and job["memory_limit_bytes"] == 6 * GIB
        for job in attempts
    )

    assert (
        manifest["sources"][0]["file_sha256"]
        ["experiment_manifest.json"]
        == sha256_file(
            initial / "experiment_manifest.json"
        )
    )

    with pytest.raises(FileExistsError):

        consolidate(
            [initial, retry],
            output,
        )


def test_missing_measurement_rejected(tmp_path):

    source = create_source(
        tmp_path / "initial",
        make_plan("construction"),
        aborted=("optimized_rccx_k5_ell5",),
    )

    with pytest.raises(
        ValueError,
        match="Missing measurements",
    ):

        consolidate(
            [source],
            tmp_path / "consolidated",
        )


def test_duplicate_measurement_rejected(tmp_path):

    initial = create_source(
        tmp_path / "initial",
        make_plan("construction"),
    )

    duplicate = create_source(
        tmp_path / "duplicate",
        make_plan(
            "full_width",
            architectures=("optimized_rccx",),
        ),
    )

    with pytest.raises(
        ValueError,
        match="Duplicate successful measurement",
    ):

        consolidate(
            [initial, duplicate],
            tmp_path / "consolidated",
        )


def test_corrupted_worker_result_rejected(tmp_path):

    source = create_source(
        tmp_path / "initial",
        make_plan("construction"),
    )

    result_path = (
        source
        / "jobs"
        / "baseline_k1_ell1"
        / "result.json"
    )

    result = json.loads(
        result_path.read_text()
    )

    result["construction_seconds"] = 999

    write_json(result_path, result)

    with pytest.raises(
        ValueError,
        match="Worker result mismatch",
    ):

        consolidate(
            [source],
            tmp_path / "consolidated",
        )


def test_invalid_gate_histogram_rejected():

    rows = [
        make_result(job)
        for job in make_plan("construction")
    ]

    target = next(
        row
        for row in rows
        if row["job_id"] == "baseline_k5_ell5"
    )

    # Alter the gate histogram without changing total gates.
    target["source_gate_counts"]["x"] -= 1
    target["source_gate_counts"]["cx"] += 1

    with pytest.raises(
        ValueError,
        match="Composition mismatch",
    ):

        validate_composition(rows)
