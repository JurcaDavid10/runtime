import shutil

from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from import_ecc_ecdlp_mlflow import (
    load_snapshot,
    make_specs,
    plan_summary,
    publish_verified,
)


ROOT = Path(__file__).resolve().parents[1] / "benchmark_outputs"

REPORTS = ROOT / "ecc_ecdlp/comparison_reports"


@pytest.fixture(scope="module")
def snapshot_data():

    return load_snapshot(ROOT, REPORTS)


@pytest.fixture(scope="module")
def specs(snapshot_data):

    return make_specs(*snapshot_data)


def test_import_plan_coverage(specs):

    assert len(specs) == 106

    assert Counter(spec.stage for spec in specs) == {
        "source": 10,
        "compiler": 20,
        "logical": 60,
        "sampling": 15,
        "summary": 1,
    }

    assert len({spec.key for spec in specs}) == 106


def test_snapshot_identity(snapshot_data):

    _, _, snapshot, artifacts = snapshot_data

    assert len(snapshot) == 64

    assert len(artifacts) == 34

    assert load_snapshot(ROOT, REPORTS)[2] == snapshot


def test_compiler_status_coverage(specs):

    compiler = [
        spec for spec in specs
        if spec.stage == "compiler"
    ]

    assert Counter(spec.status for spec in compiler) == {
        "composed_measured_components": 6,
        "composed_l0_extrapolation": 6,
        "unmeasured_no_prediction": 8,
    }


def test_extrapolation_has_distinct_metrics(specs):

    for spec in specs:

        if spec.status != "composed_l0_extrapolation":
            continue

        assert "predicted_cx_count" in spec.metrics

        assert "predicted_compiled_operations" in spec.metrics

        assert "cx_count" not in spec.metrics

        assert "compiled_operations" not in spec.metrics

        assert spec.params["optimization_level"] == "0"


def test_unavailable_compiler_totals_are_omitted(specs):

    for spec in specs:

        if spec.status != "unmeasured_no_prediction":
            continue

        assert "oracle_source_operations" in spec.metrics

        assert "compiled_operations" not in spec.metrics

        assert "compiled_depth_upper_bound" not in spec.metrics

        assert "cx_count" not in spec.metrics


def test_memory_abort_provenance(specs):

    aborted = [
        spec for spec in specs
        if spec.tags.get("qarw.oracle_status")
        == "aborted_memory_guard"
    ]

    assert len(aborted) == 1

    assert aborted[0].params["architecture"] == "baseline"

    assert aborted[0].params["k_bits"] == "2"

    assert aborted[0].params["optimization_level"] == "2"

    assert aborted[0].status == "unmeasured_no_prediction"


def test_logical_coverage(specs):

    logical = [
        spec for spec in specs
        if spec.stage == "logical"
    ]

    assert Counter(spec.status for spec in logical) == {
        "validated": 48,
        "unmet_precision": 12,
    }


def test_unmet_precision_has_no_total_metrics(specs):

    for spec in specs:

        if spec.status != "unmet_precision":
            continue

        assert "oracle_t_count" in spec.metrics

        assert "logical_qubits" in spec.metrics

        assert "t_count" not in spec.metrics

        assert "magic_states" not in spec.metrics

        assert "clifford_count" not in spec.metrics

        assert "t_depth_upper_bound" not in spec.metrics


def test_sampling_scope_and_recovery(specs):

    sampling = [
        spec for spec in specs
        if spec.stage == "sampling"
    ]

    assert len(sampling) == 15

    assert all(
        spec.status == "verified_recovery"
        for spec in sampling
    )

    assert sum(
        spec.metrics["shots"]
        for spec in sampling
    ) == 55500

    assert all(
        spec.tags["qarw.hardware_execution"] == "false"
        for spec in sampling
    )


def test_summary_artifacts_and_metrics(specs):

    summary = next(
        spec for spec in specs
        if spec.stage == "summary"
    )

    assert len(summary.artifacts) == 34

    assert summary.metrics["figure_count"] == 7

    assert summary.metrics["sampling_runs"] == 15

    assert summary.metrics["sampling_total_shots"] == 55500

    assert summary.metrics["logical_validated_count"] == 48

    assert summary.metrics["logical_unmet_precision_count"] == 12


def test_tampered_report_rejected(tmp_path):

    reports = tmp_path / "reports"

    shutil.copytree(REPORTS, reports)

    (reports / "logical_scaling.png").write_bytes(
        b"modified artifact"
    )

    with pytest.raises(ValueError):

        load_snapshot(ROOT, reports)


def test_plan_summary(snapshot_data, specs):

    _, _, snapshot, _ = snapshot_data

    plan = plan_summary(
        specs,
        snapshot,
        "test-experiment",
        "http://127.0.0.1:5002",
    )

    assert plan["planned_runs"] == 106

    assert sum(plan["stage_counts"].values()) == 106


def test_verified_import_and_repeat(
    tmp_path,
    monkeypatch,
    snapshot_data,
    specs,
):

    from mlflow.tracking import MlflowClient
    from mlflow.entities import Metric, Param, RunTag

    monkeypatch.setenv(
        "MLFLOW_ALLOW_FILE_STORE",
        "true",
    )

    client = MlflowClient(
        tracking_uri=(tmp_path / "mlruns").as_uri()
    )

    _, _, snapshot, _ = snapshot_data

    # Representative source run plus the real summary artifacts.
    subset = [
        next(
            spec for spec in specs
            if spec.stage == "source"
        ),
        next(
            spec for spec in specs
            if spec.stage == "summary"
        ),
    ]

    experiment = "ECDLP-IMPORT-TEST"

    entity_types = Metric, Param, RunTag

    first = publish_verified(
        client,
        entity_types,
        subset,
        snapshot,
        experiment,
    )

    assert first["created"] == 2

    assert first["skipped"] == 0

    assert first["verified_snapshot_artifacts"] == 34

    second = publish_verified(
        client,
        entity_types,
        subset,
        snapshot,
        experiment,
    )

    assert second["created"] == 0

    assert second["skipped"] == 2

    assert (
        first["summary_run_id"]
        == second["summary_run_id"]
    )

    # An inconsistent configuration must block re-import.
    modified = replace(
        subset[0],
        record={"modified": True},
    )

    with pytest.raises(
        ValueError,
        match="Downloaded configuration mismatch",
    ):

        publish_verified(
            client,
            entity_types,
            [modified, subset[1]],
            snapshot,
            experiment,
        )

    runs = client.search_runs(
        experiment_ids=[first["experiment_id"]]
    )

    assert len(runs) == 2
