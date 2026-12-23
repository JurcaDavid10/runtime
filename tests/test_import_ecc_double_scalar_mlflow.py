import pytest

import import_ecc_double_scalar_mlflow as module


@pytest.fixture
def job():

    return {
        "job_id": "optimized_rccx_k2_ell2_L0_seed42",
        "architecture": "optimized_rccx",
        "k_bits": 2,
        "ell_bits": 2,
        "total_scalar_bits": 4,
        "optimization_level": 0,
        "seed": 42,
    }


def test_aborted_attempt_contains_no_circuit_metrics(job):

    attempt = {
        **job,
        "source_run": "compiler_width2_L0",
        "status": "aborted_memory_guard",
        "guard_status": "aborted_memory_guard",
        "peak_rss_bytes": 6 * 1024**3,
        "elapsed_seconds": 50,
        "memory_limit_bytes": 6 * 1024**3,
    }

    spec = module.attempt_spec(
        "compiler",
        attempt,
        None,
        {},
    )

    assert spec.record["resource"] is None

    assert spec.metrics["peak_rss_gib"] == 6

    assert "compiled_depth" not in spec.metrics
    assert "cx_count" not in spec.metrics

    assert spec.status == "aborted_memory_guard"


def test_retried_configuration_has_distinct_import_keys(job):

    aborted = {
        **job,
        "source_run": "compiler_first",
        "status": "aborted_memory_guard",
        "guard_status": "aborted_memory_guard",
        "memory_limit_bytes": 6 * 1024**3,
    }

    measured = {
        **job,
        "source_run": "compiler_retry",
        "status": "measured",
        "guard_status": "completed",
        "return_code": 0,
        "memory_limit_bytes": 7 * 1024**3,
    }

    first = module.attempt_spec(
        "compiler",
        aborted,
        None,
        {},
    )

    second = module.attempt_spec(
        "compiler",
        measured,
        {"compiled_depth": 100},
        {},
    )

    assert first.key != second.key

    assert "compiled_depth" not in first.metrics

    assert second.metrics["compiled_depth"] == 100

    assert first.params["guard_memory_limit_bytes"] == str(
        6 * 1024**3
    )

    assert second.params["guard_memory_limit_bytes"] == str(
        7 * 1024**3
    )


def test_deferred_configuration_has_no_metrics(job):

    spec = module.deferred_spec({
        **job,
        "status": "not_attempted_policy",
        "attempt_count": 0,
    })

    assert spec.metrics == {}

    assert spec.record["resource"] is None

    assert spec.status == "not_attempted_policy"


def prediction_rows(job, kind):

    return [
        {
            **job,
            "metric": metric,
            "model": "width1_linear_scaling",
            "calibration_job_id": "anchor",
            "prediction_kind": kind,
            "predicted_value": 100,
            "measured_value": (
                None
                if kind == "unmeasured_extrapolation"
                else 101
            ),
            "absolute_error": (
                None
                if kind == "unmeasured_extrapolation"
                else 1
            ),
            "relative_error_percent": (
                None
                if kind == "unmeasured_extrapolation"
                else 100 / 101
            ),
        }
        for metric in module.PREDICTION_METRICS
    ]


def test_unmeasured_prediction_is_separate(job):

    spec = module.prediction_spec(
        prediction_rows(
            job,
            "unmeasured_extrapolation",
        )
    )

    assert spec.stage == "compiler_prediction"

    assert spec.status == "unmeasured_extrapolation"

    assert len(spec.metrics) == 5

    assert all(
        key.startswith("predicted_")
        for key in spec.metrics
    )


def test_held_out_prediction_records_errors(job):

    spec = module.prediction_spec(
        prediction_rows(
            job,
            "held_out_validation",
        )
    )

    assert spec.metrics["predicted_cx_count"] == 100

    assert spec.metrics["reference_measured_cx_count"] == 101

    assert spec.metrics["absolute_error_cx_count"] == 1


def test_extrapolation_with_measurement_rejected(job):

    rows = prediction_rows(
        job,
        "unmeasured_extrapolation",
    )

    rows[0]["measured_value"] = 100

    with pytest.raises(ValueError):

        module.prediction_spec(rows)


def test_incomplete_prediction_rejected(job):

    rows = prediction_rows(
        job,
        "held_out_validation",
    )

    with pytest.raises(ValueError):

        module.prediction_spec(rows[:-1])


def test_non_l0_prediction_rejected(job):

    rows = prediction_rows(
        {**job, "optimization_level": 2},
        "unmeasured_extrapolation",
    )

    with pytest.raises(ValueError):

        module.prediction_spec(rows)


def test_snapshot_integrity(tmp_path, monkeypatch):

    root = tmp_path / "study"
    reports = root / "reports"

    reports.mkdir(parents=True)

    input_file = root / "source.json"

    input_file.write_text("{}")

    summary = {"validated": True}

    study = {
        "input_hashes": {
            "source.json": module.sha256(input_file)
        },
    }

    monkeypatch.setattr(
        module,
        "load_study",
        lambda root: study,
    )

    monkeypatch.setattr(
        module,
        "summarize",
        lambda study: summary,
    )

    for filename in module.FIGURES:

        (reports / filename).write_bytes(
            b"synthetic figure"
        )

    (reports / "summary_metrics.json").write_text(
        '{"validated": true}'
    )

    import json

    manifest = {
        "stage": "double_scalar_comparison_report",
        "operation": module.OPERATION,
        "status": "complete",
        "figure_count": len(module.FIGURES),
        "input_sha256": study["input_hashes"],
        "output_sha256": {
            filename: module.sha256(reports / filename)
            for filename in (
                *module.FIGURES,
                "summary_metrics.json",
            )
        },
    }

    (reports / "report_manifest.json").write_text(
        json.dumps(manifest)
    )

    first = module.load_snapshot(root, reports)
    second = module.load_snapshot(root, reports)

    assert first[2] == second[2]

    (reports / module.FIGURES[0]).write_bytes(
        b"modified figure"
    )

    with pytest.raises(
        ValueError,
        match="Report hash mismatch",
    ):

        module.load_snapshot(root, reports)
