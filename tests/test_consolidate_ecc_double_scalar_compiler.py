"""Tests for partial compiler experiment consolidation and predictions."""

import json

import pytest

from benchmark_memory_guard import GIB

from benchmark_ecc_scalar_multiplication import write_json

from benchmark_ecc_double_scalar_multiplication import (
    ARCHITECTURES,
    ARITHMETIC_WIDTHS,
    make_job as make_construction_job,
)

from benchmark_ecc_double_scalar_compiler import (
    OPERATION,
    EXPECTED_BASIS,
    make_plan,
    reference_key,
    save_progress,
)

from consolidate_ecc_double_scalar_construction import (
    sha256_file,
)

from consolidate_ecc_double_scalar_compiler import (
    consolidate,
    build_l0_predictions,
    PREDICTION_METRICS,
)


def make_reference(job):

    total_bits = job["total_scalar_bits"]

    counts = {
        "cswap": total_bits * 11,
        "x": 10,
    }

    return {
        **make_construction_job(
            job["architecture"],
            job["k_bits"],
            job["ell_bits"],
        ),
        "field_modulus": 17,
        "curve_order": 19,
        "base_g": [5, 1],
        "base_q": [0, 6],
        "point_bits": 11,
        "qiskit_version": "test-version",
        "source_qubits": (
            ARITHMETIC_WIDTHS[job["architecture"]]
            + total_bits
        ),
        "source_depth": 10,
        "source_operations": sum(counts.values()),
        "source_gate_counts": counts,
        "construction_seconds": 0.1,
        "metric_extraction_seconds": 0.1,
    }


def make_result(job, reference):

    width = job["k_bits"]

    # A small deviation at larger widths makes the
    # held-out prediction validation nontrivial.
    cx_count = 40 * width + (width - 1)

    u_count = 60 * width

    return {
        **reference,
        **job,
        "operation": OPERATION,
        "basis_gates": list(EXPECTED_BASIS),
        "compiled_qubits": reference["source_qubits"],
        "compiled_depth": 50 * width,
        "compiled_operations": cx_count + u_count,
        "cx_count": cx_count,
        "u_count": u_count,
        "two_qubit_depth": 30 * width,
        "transpilation_seconds": 0.1,
    }


def create_reference(tmp_path):

    references = {}

    for job in make_plan("scaling"):

        key = reference_key(job)

        references[key] = make_reference(job)

    path = tmp_path / "reference.json"

    write_json(
        path,
        list(references.values()),
    )

    return path, references


def create_source(
    directory,
    jobs,
    reference_path,
    references,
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

        (directory / "jobs" / job_id).mkdir(
            parents=True,
        )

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
                "" if completed else "Memory guard."
            ),
            "result_file": result_file,
            "log_file": log_file,
        })

        result = make_result(
            job,
            references[reference_key(job)],
        )

        # Even aborted workers may leave raw result files.
        write_json(
            directory / result_file,
            result,
        )

        (directory / log_file).write_text(
            "Test compiler worker log\n"
        )

        if completed:

            resources.append(result)

    manifest = {
        "operation": OPERATION,
        "stage": "compiler",
        "basis_gates": list(EXPECTED_BASIS),
        "construction_reference_sha256": sha256_file(
            reference_path
        ),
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


def test_partial_consolidation(tmp_path):

    reference_path, references = create_reference(
        tmp_path
    )

    plan = make_plan("scaling")

    retry_id = "optimized_rccx_k2_ell2_L0_seed42"

    aborted_id = "baseline_k2_ell2_L2_seed42"

    initial_jobs = [
        job
        for job in plan
        if (
            job["k_bits"] == 1
            or (
                job["k_bits"] == 2
                and job["optimization_level"] == 0
            )
            or job["job_id"] == aborted_id
        )
    ]

    initial = create_source(
        tmp_path / "initial",
        initial_jobs,
        reference_path,
        references,
        aborted=(retry_id, aborted_id),
    )

    retry = create_source(
        tmp_path / "retry",
        [
            job
            for job in plan
            if job["job_id"] == retry_id
        ],
        reference_path,
        references,
        memory_limit_gib=7,
    )

    output = tmp_path / "consolidated"

    consolidate(
        [initial, retry],
        output,
        reference_path,
    )

    manifest = json.loads(
        (output / "consolidation_manifest.json").read_text()
    )

    summary = json.loads(
        (output / "configuration_summary.json").read_text()
    )

    measurements = json.loads(
        (output / "compiler_resources.json").read_text()
    )

    predictions = json.loads(
        (output / "compiler_l0_predictions.json").read_text()
    )

    assert manifest["planned_configurations"] == 20

    assert manifest["measured_configurations"] == 6

    assert manifest["total_attempts"] == 8

    assert manifest["memory_aborted_attempts"] == 2

    assert manifest["deferred_configurations"] == 13

    assert len(measurements) == 6

    assert len(summary) == 20

    assert len(predictions) == 50

    assert all(
        row["optimization_level"] == 0
        for row in predictions
    )

    extrapolations = [
        row
        for row in predictions
        if row["prediction_kind"] == (
            "unmeasured_extrapolation"
        )
    ]

    assert len(extrapolations) == 30

    assert all(
        row["measured_value"] is None
        and row["absolute_error"] is None
        and row["relative_error_percent"] is None
        for row in extrapolations
    )

    summary_by_id = {
        row["job_id"]: row
        for row in summary
    }

    assert summary_by_id[retry_id]["status"] == "measured"

    assert summary_by_id[retry_id]["attempt_count"] == 2

    assert summary_by_id[retry_id]["memory_limit_bytes"] == 7 * GIB

    assert summary_by_id[aborted_id]["status"] == (
        "aborted_memory_guard"
    )

    with pytest.raises(FileExistsError):

        consolidate(
            [initial, retry],
            output,
            reference_path,
        )


def test_reference_hash_mismatch(tmp_path):

    reference_path, references = create_reference(
        tmp_path
    )

    source = create_source(
        tmp_path / "initial",
        make_plan("smoke"),
        reference_path,
        references,
    )

    path = source / "experiment_manifest.json"

    manifest = json.loads(path.read_text())

    manifest["construction_reference_sha256"] = "0" * 64

    write_json(path, manifest)

    output = tmp_path / "consolidated"

    with pytest.raises(
        ValueError,
        match="Construction reference hash mismatch",
    ):

        consolidate(
            [source],
            output,
            reference_path,
        )

    assert not output.exists()


def test_duplicate_measurement_rejected(tmp_path):

    reference_path, references = create_reference(
        tmp_path
    )

    source = create_source(
        tmp_path / "initial",
        make_plan("smoke"),
        reference_path,
        references,
    )

    with pytest.raises(
        ValueError,
        match="Duplicate successful measurement",
    ):

        consolidate(
            [source, source],
            tmp_path / "consolidated",
            reference_path,
        )


def test_worker_result_mismatch(tmp_path):

    reference_path, references = create_reference(
        tmp_path
    )

    source = create_source(
        tmp_path / "initial",
        make_plan("smoke"),
        reference_path,
        references,
    )

    path = (
        source
        / "jobs"
        / "baseline_k1_ell1_L0_seed42"
        / "result.json"
    )

    row = json.loads(path.read_text())

    row["transpilation_seconds"] = 999

    write_json(path, row)

    with pytest.raises(
        ValueError,
        match="Worker result mismatch",
    ):

        consolidate(
            [source],
            tmp_path / "consolidated",
            reference_path,
        )


def test_missing_calibration_rejected():

    with pytest.raises(
        ValueError,
        match="Missing measured L0 calibration",
    ):

        build_l0_predictions(
            [],
            make_plan("scaling"),
        )


def test_calibration_only_dataset(tmp_path):

    reference_path, references = create_reference(
        tmp_path
    )

    source = create_source(
        tmp_path / "calibration",
        make_plan("smoke"),
        reference_path,
        references,
    )

    output = tmp_path / "consolidated"

    consolidate(
        [source],
        output,
        reference_path,
    )

    manifest = json.loads(
        (output / "consolidation_manifest.json").read_text()
    )

    model = manifest["l0_prediction_model"]

    assert model["held_out_metric_checks"] == 0

    assert (
        model["maximum_observed_relative_error_percent"]
        is None
    )


def test_held_out_prediction_uses_calibration_only():

    plan = make_plan("scaling")

    measured_jobs = [
        job
        for job in plan
        if (
            job["optimization_level"] == 0
            and job["k_bits"] <= 2
        )
    ]

    rows = [
        make_result(job, make_reference(job))
        for job in measured_jobs
    ]

    predictions = build_l0_predictions(
        rows,
        plan,
    )

    target = next(
        row
        for row in predictions
        if (
            row["job_id"]
            == "baseline_k2_ell2_L0_seed42"
            and row["metric"] == "cx_count"
        )
    )

    assert target["prediction_kind"] == (
        "held_out_validation"
    )

    assert target["predicted_value"] == 80
    assert target["measured_value"] == 81
    assert target["absolute_error"] == 1
