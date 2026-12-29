"""Regression tests for QARW and Qiskit MLflow interoperability."""

import json
from pathlib import Path

import mlflow
import pytest

from mlflow.tracking import MlflowClient
from qiskit import QuantumCircuit

from q8s.runtime.mlflow.qiskit import autolog
from q8s.runtime.qarw.profiling import profile_circuit


@pytest.fixture
def enabled_autologging(tmp_path, monkeypatch):
    monkeypatch.setenv("MLFLOW_ALLOW_FILE_STORE", "true")

    previous_uri = mlflow.get_tracking_uri()

    try:
        mlflow.set_tracking_uri(
            (tmp_path / "mlruns").as_uri()
        )

        client = MlflowClient()

        experiment_id = client.create_experiment(
            "qarw-autolog-interoperability"
        )

        autolog()

        yield client, experiment_id

    finally:
        try:
            autolog(disable=True)
        finally:
            mlflow.set_tracking_uri(previous_uri)


def make_circuit():
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.cx(0, 1)
    circuit.ccx(0, 1, 2)

    return circuit


def test_offline_profiling_with_autologging_enabled(
    enabled_autologging,
):
    client, experiment_id = enabled_autologging

    circuit = make_circuit()
    original = circuit.copy()

    assert mlflow.active_run() is None

    result = profile_circuit(circuit)

    assert result.provenance.compilation.passes
    assert circuit == original

    assert mlflow.active_run() is None

    assert len(
        client.search_runs([experiment_id])
    ) == 0


def test_profiling_inside_active_mlflow_run(
    enabled_autologging,
):
    client, experiment_id = enabled_autologging

    with mlflow.start_run(
        experiment_id=experiment_id
    ) as run:
        result = profile_circuit(make_circuit())

        assert result.provenance.compilation.passes

        run_id = run.info.run_id

    record_path = Path(
        client.download_artifacts(
            run_id, "qprov_record.json"
        )
    )

    record = json.loads(record_path.read_text())

    mlflow_passes = record["compilation"]["passes"]

    qarw_passes = result.provenance.compilation.passes

    assert len(mlflow_passes) == len(qarw_passes)

    assert [
        (entry["pass_name"], entry["pass_index"])
        for entry in mlflow_passes
    ] == [
        (entry.pass_name, entry.pass_index)
        for entry in qarw_passes
    ]

    saved_run = client.get_run(run_id)

    assert saved_run.info.status == "FINISHED"

    assert int(
        saved_run.data.metrics["passes_count"]
    ) == len(qarw_passes)


@pytest.mark.parametrize(
    "positional_callback",
    [False, True],
)
def test_explicit_caller_callback_preserved(
    enabled_autologging,
    positional_callback,
):
    client, experiment_id = enabled_autologging

    from qiskit.transpiler import (
        generate_preset_pass_manager,
    )

    observed_passes = []

    def caller_callback(**kwargs):
        observed_passes.append(
            (
                type(kwargs["pass_"]).__name__,
                int(kwargs["count"]),
            )
        )

    with mlflow.start_run(
        experiment_id=experiment_id
    ) as run:
        manager = generate_preset_pass_manager(
            optimization_level=1,
            basis_gates=["u", "cx"],
            seed_transpiler=42,
        )

        if positional_callback:
            manager.run(
                make_circuit(),
                None,
                caller_callback,
            )
        else:
            manager.run(
                make_circuit(),
                callback=caller_callback,
            )

        run_id = run.info.run_id

    assert observed_passes

    record_path = Path(
        client.download_artifacts(
            run_id, "qprov_record.json"
        )
    )

    record = json.loads(record_path.read_text())

    recorded_passes = record["compilation"]["passes"]

    assert observed_passes == [
        (entry["pass_name"], entry["pass_index"])
        for entry in recorded_passes
    ]

    assert int(
        client.get_run(run_id).data.metrics["passes_count"]
    ) == len(observed_passes)
