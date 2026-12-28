import json

from copy import deepcopy

import pytest

from qiskit import QuantumCircuit, qpy

from mlflow.tracking import MlflowClient

from q8s.runtime.qarw import (
    load_workflow_snapshot,
    export_scientific_report,
    build_mlflow_publication_plan,
    publish_mlflow_plan,
    verify_published_mlflow_plan,
)

from q8s.runtime.qarw.cli import main


def make_report(directory):
    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.ccx(0, 1, 2)
    circuit.t(2)

    source = directory / "workload.qpy"

    with source.open("wb") as handle:
        qpy.dump(circuit, handle)

    request = {
        "schema_version": 1,
        "kind": "study",
        "configurations": [
            {
                "optimization_level": level,
                "basis_gates": ["u", "cx"],
                "seed_transpiler": 42,
            }
            for level in (0, 2)
        ],
        "resources": {
            "logical": {
                "max_decomposition_levels": 32,
            },
            "physical_scenarios": [
                {"factories": 1},
                {"factories": 0},
            ],
        },
    }

    config = directory / "request.json"

    config.write_text(
        json.dumps(request),
        encoding="utf-8",
    )

    result = directory / "result.json"

    assert main([
        "study",
        "--circuit", str(source),
        "--config", str(config),
        "--output", str(result),
    ]) == 0

    snapshot = load_workflow_snapshot(
        result,
        source_path=source,
    )

    report = export_scientific_report(
        snapshot,
        directory / "report",
    )

    return report.directory


@pytest.fixture
def isolated_publication(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv(
        "MLFLOW_ALLOW_FILE_STORE",
        "true",
    )

    tracking = tmp_path / "tracking"

    tracking.mkdir()

    uri = tracking.as_uri()

    client = MlflowClient(
        tracking_uri=uri
    )

    report = make_report(
        tmp_path / "research"
    )

    plan = build_mlflow_publication_plan(
        report,
        experiment_name="QARW-Isolated-Test",
    )

    return report, plan, uri, client


def publish(context):
    report, plan, uri, _ = context

    return publish_mlflow_plan(
        report,
        plan,
        tracking_uri=uri,
    )


def verify(context):
    report, plan, uri, _ = context

    return verify_published_mlflow_plan(
        report,
        plan,
        tracking_uri=uri,
    )


def test_initial_verified_publication(
    isolated_publication,
):
    receipt = publish(isolated_publication)

    assert receipt["created"] == 6
    assert receipt["skipped"] == 0

    assert receipt["verified_run_count"] == 6

    assert receipt[
        "verified_artifact_count"
    ] == 24

    _, _, _, client = isolated_publication

    runs = client.search_runs([
        receipt["experiment_id"]
    ])

    assert len(runs) == 6

    assert {
        run.info.status for run in runs
    } == {"FINISHED"}


def test_publication_idempotence(
    isolated_publication,
):
    first = publish(isolated_publication)

    second = publish(isolated_publication)

    assert second["created"] == 0
    assert second["skipped"] == 6

    assert second["summary_run_id"] == (
        first["summary_run_id"]
    )

    assert {
        row["run_id"] for row in first["runs"]
    } == {
        row["run_id"] for row in second["runs"]
    }


def test_read_only_verification(
    isolated_publication,
):
    first = publish(isolated_publication)

    _, _, _, client = isolated_publication

    before = {
        row["run_id"]: (
            client.get_run(
                row["run_id"]
            ).info.end_time
        )
        for row in first["runs"]
    }

    verified = verify(isolated_publication)

    assert verified["mode"] == "verify_only"

    assert verified["created"] == 0
    assert verified["skipped"] == 6

    assert verified["summary_run_id"] == (
        first["summary_run_id"]
    )

    after = {
        row["run_id"]: (
            client.get_run(
                row["run_id"]
            ).info.end_time
        )
        for row in verified["runs"]
    }

    assert before == after


def test_verify_missing_experiment(
    isolated_publication,
):
    _, plan, _, client = isolated_publication

    with pytest.raises(
        ValueError,
        match="experiment does not exist",
    ):
        verify(isolated_publication)

    assert client.get_experiment_by_name(
        plan["experiment_name"]
    ) is None


def test_invalid_plan_rejected_before_connection(
    isolated_publication,
    monkeypatch,
):
    import q8s.runtime.qarw.mlflow_publication as module

    report, plan, uri, _ = isolated_publication

    invalid = deepcopy(plan)

    invalid["plan_sha256"] = "0" * 64

    def unexpected_connection(*args, **kwargs):
        raise AssertionError(
            "Tracking connection before verification"
        )

    monkeypatch.setattr(
        module,
        "_client",
        unexpected_connection,
    )

    with pytest.raises(
        ValueError,
        match="does not match verified report",
    ):
        publish_mlflow_plan(
            report,
            invalid,
            tracking_uri=uri,
        )


def test_duplicate_identity_rejected(
    isolated_publication,
):
    receipt = publish(isolated_publication)

    _, plan, _, client = isolated_publication

    spec = plan["runs"][0]

    client.create_run(
        experiment_id=receipt["experiment_id"],
        tags=spec["tags"],
        run_name=spec["run_name"],
    )

    with pytest.raises(
        ValueError,
        match="Duplicate publication identity",
    ):
        publish(isolated_publication)

    assert len(client.search_runs([
        receipt["experiment_id"]
    ])) == 7


def test_artifact_tampering_rejected(
    isolated_publication,
    tmp_path,
):
    receipt = publish(isolated_publication)

    _, _, _, client = isolated_publication

    run_id = receipt["runs"][0]["run_id"]

    tampered = tmp_path / "observation.json"

    tampered.write_text(
        '{"modified": true}',
        encoding="utf-8",
    )

    client.log_artifact(
        run_id,
        str(tampered),
    )

    with pytest.raises(
        ValueError,
        match="Publication artifact mismatch",
    ):
        verify(isolated_publication)

    with pytest.raises(
        ValueError,
        match="Publication artifact mismatch",
    ):
        publish(isolated_publication)


def test_extra_artifact_rejected(
    isolated_publication,
    tmp_path,
):
    receipt = publish(isolated_publication)

    _, _, _, client = isolated_publication

    extra = tmp_path / "unexpected.json"

    extra.write_text(
        "{}",
        encoding="utf-8",
    )

    client.log_artifact(
        receipt["runs"][0]["run_id"],
        str(extra),
    )

    with pytest.raises(
        ValueError,
        match="Unexpected artifact file",
    ):
        verify(isolated_publication)


def test_metric_history_tampering_rejected(
    isolated_publication,
):
    receipt = publish(isolated_publication)

    _, plan, _, client = isolated_publication

    run_id = receipt["runs"][0]["run_id"]

    name, value = next(iter(
        plan["runs"][0]["metrics"].items()
    ))

    client.log_metric(
        run_id,
        name,
        float(value),
        step=1,
    )

    with pytest.raises(
        ValueError,
        match="metric history mismatch",
    ):
        verify(isolated_publication)


def test_tag_tampering_rejected(
    isolated_publication,
):
    receipt = publish(isolated_publication)

    _, _, _, client = isolated_publication

    client.set_tag(
        receipt["runs"][0]["run_id"],
        "qarw.result_status",
        "modified",
    )

    with pytest.raises(
        ValueError,
        match="Publication tag mismatch",
    ):
        verify(isolated_publication)


def test_deleted_observation_rejected(
    isolated_publication,
):
    receipt = publish(isolated_publication)

    _, _, _, client = isolated_publication

    client.delete_run(
        receipt["runs"][0]["run_id"]
    )

    with pytest.raises(
        ValueError,
        match="deleted run",
    ):
        publish(isolated_publication)


def test_resume_verified_partial_publication(
    isolated_publication,
    monkeypatch,
):
    original = MlflowClient.create_run

    call_count = 0

    def interrupted_creation(self, *args, **kwargs):
        nonlocal call_count

        call_count += 1

        if call_count == 2:
            raise RuntimeError(
                "Simulated creation interruption"
            )

        return original(
            self,
            *args,
            **kwargs,
        )

    with monkeypatch.context() as patch:
        patch.setattr(
            MlflowClient,
            "create_run",
            interrupted_creation,
        )

        with pytest.raises(
            RuntimeError,
            match="Simulated creation interruption",
        ):
            publish(isolated_publication)

    receipt = publish(isolated_publication)

    assert receipt["created"] == 5
    assert receipt["skipped"] == 1

    assert receipt["verified_run_count"] == 6


def test_failed_upload_blocks_silent_retry(
    isolated_publication,
    monkeypatch,
):
    def failed_upload(*args, **kwargs):
        raise RuntimeError(
            "Simulated artifact upload failure"
        )

    with monkeypatch.context() as patch:
        patch.setattr(
            MlflowClient,
            "log_artifacts",
            failed_upload,
        )

        with pytest.raises(
            RuntimeError,
            match="Simulated artifact upload failure",
        ):
            publish(isolated_publication)

    _, plan, _, client = isolated_publication

    experiment = client.get_experiment_by_name(
        plan["experiment_name"]
    )

    runs = client.search_runs([
        experiment.experiment_id
    ])

    assert len(runs) == 1

    assert runs[0].info.status == "FAILED"

    with pytest.raises(
        ValueError,
        match="Unexpected publication run status",
    ):
        publish(isolated_publication)


def test_independent_reports_same_experiment(
    isolated_publication,
    tmp_path,
):
    first = publish(isolated_publication)

    _, plan, uri, client = isolated_publication

    second_report = make_report(
        tmp_path / "another_research_study"
    )

    second_plan = build_mlflow_publication_plan(
        second_report,
        experiment_name=plan["experiment_name"],
    )

    assert second_plan["report_sha256"] != (
        plan["report_sha256"]
    )

    second = publish_mlflow_plan(
        second_report,
        second_plan,
        tracking_uri=uri,
    )

    assert second["created"] == 6

    assert second["experiment_id"] == (
        first["experiment_id"]
    )

    assert len(client.search_runs([
        first["experiment_id"]
    ])) == 12

    verified = verify(isolated_publication)

    assert verified["summary_run_id"] == (
        first["summary_run_id"]
    )


def test_infeasible_scenario_publication(
    isolated_publication,
):
    receipt = publish(isolated_publication)

    _, _, _, client = isolated_publication

    physical = [
        client.get_run(row["run_id"])
        for row in receipt["runs"]
        if row["run_kind"] == "physical_scenario"
    ]

    assert len(physical) == 2

    infeasible = next(
        run for run in physical
        if run.data.tags["qarw.result_status"]
        == "INFEASIBLE"
    )

    assert infeasible.info.status == "FINISHED"

    assert infeasible.data.metrics == {}
