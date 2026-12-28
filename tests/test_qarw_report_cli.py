import json

import pytest

from qiskit import QuantumCircuit, qpy

from q8s.runtime.qarw import cli

from q8s.runtime.qarw import (
    verify_scientific_report,
)


@pytest.fixture
def workflow(tmp_path):
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.ccx(0, 1, 2)
    circuit.t(2)

    source = tmp_path / "workload.qpy"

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
                {"factories": 4},
                {
                    "factories": 4,
                    "physical_error_rate": 0.0001,
                },
                {"factories": 0},
            ],
        },
    }

    config = tmp_path / "request.json"

    config.write_text(
        json.dumps(request),
        encoding="utf-8",
    )

    result = tmp_path / "result.json"

    assert cli.main([
        "study",
        "--circuit", str(source),
        "--config", str(config),
        "--output", str(result),
    ]) == 0

    return source, result


def make_report(tmp_path, workflow, figures=False):
    source, result = workflow

    report = tmp_path / "report"

    output = tmp_path / "report_result.json"

    args = [
        "report",
        "--result", str(result),
        "--report-dir", str(report),
        "--source", str(source),
        "--output", str(output),
    ]

    if figures:
        args.append("--figures")

    assert cli.main(args) == 0

    payload = json.loads(output.read_text())

    return report, payload


@pytest.fixture
def report_dir(tmp_path, workflow):
    report, _ = make_report(
        tmp_path,
        workflow,
    )

    return report


@pytest.mark.parametrize(
    "command",
    ["report", "verify-report", "mlflow"],
)
def test_reporting_command_help(command, capsys):
    with pytest.raises(SystemExit) as error:
        cli.main([
            command,
            "--help",
        ])

    assert error.value.code == 0

    assert "--report-dir" in (
        capsys.readouterr().out
    )


def test_report_generation(tmp_path, workflow):
    report, payload = make_report(
        tmp_path,
        workflow,
    )

    assert payload["command"] == "report"

    assert payload["status"] == "completed"

    assert payload["execution_performed"] is False

    assert payload["result"]["artifact_count"] == 11

    assert payload["result"][
        "source_file_reverified"
    ] is True

    bundle = verify_scientific_report(report)

    assert payload["result"]["report_sha256"] == (
        bundle.report_sha256
    )


def test_report_generation_with_figures(
    tmp_path,
    workflow,
):
    report, payload = make_report(
        tmp_path,
        workflow,
        figures=True,
    )

    assert payload["result"]["include_figures"] is True

    assert payload["result"]["artifact_count"] == 18

    assert len(list(report.glob("*.png"))) == 6


def test_report_without_source(tmp_path, workflow):
    _, result = workflow

    report = tmp_path / "report"

    output = tmp_path / "report_result.json"

    assert cli.main([
        "report",
        "--result", str(result),
        "--report-dir", str(report),
        "--output", str(output),
    ]) == 0

    payload = json.loads(output.read_text())

    assert payload["result"][
        "source_file_reverified"
    ] is False


def test_invalid_source_rejected(tmp_path, workflow):
    source, result = workflow

    source.write_bytes(
        source.read_bytes() + b"modified"
    )

    report = tmp_path / "report"

    assert cli.main([
        "report",
        "--result", str(result),
        "--report-dir", str(report),
        "--source", str(source),
    ]) == 1

    assert not report.exists()


def test_existing_report_preserved(
    workflow,
    report_dir,
):
    source, result = workflow

    original = {
        path.name: path.read_bytes()
        for path in report_dir.iterdir()
    }

    assert cli.main([
        "report",
        "--result", str(result),
        "--report-dir", str(report_dir),
        "--source", str(source),
    ]) == 1

    current = {
        path.name: path.read_bytes()
        for path in report_dir.iterdir()
    }

    assert current == original


def test_report_verification(
    tmp_path,
    workflow,
    report_dir,
):
    source, _ = workflow

    output = tmp_path / "verification.json"

    assert cli.main([
        "verify-report",
        "--report-dir", str(report_dir),
        "--source", str(source),
        "--output", str(output),
    ]) == 0

    payload = json.loads(output.read_text())

    assert payload["status"] == "verified"

    assert payload["result"][
        "source_file_reverified"
    ] is True


def test_report_tampering_rejected(
    tmp_path,
    report_dir,
):
    path = report_dir / "summary.json"

    path.write_bytes(
        path.read_bytes() + b"\n"
    )

    output = tmp_path / "verification.json"

    assert cli.main([
        "verify-report",
        "--report-dir", str(report_dir),
        "--output", str(output),
    ]) == 1

    assert not output.exists()


@pytest.mark.parametrize(
    "arguments",
    [
        ["verify-report"],
        ["mlflow", "--plan-only"],
    ],
)
def test_cli_output_cannot_modify_report(
    report_dir,
    arguments,
):
    output = report_dir / "unexpected.json"

    assert cli.main([
        *arguments,
        "--report-dir", str(report_dir),
        "--output", str(output),
    ]) == 1

    assert not output.exists()


def test_reporting_does_not_repeat_compilation(
    tmp_path,
    workflow,
    monkeypatch,
):
    def unexpected_execution(*args, **kwargs):
        raise AssertionError(
            "Workflow execution repeated"
        )

    monkeypatch.setattr(
        cli,
        "run_workflow_request",
        unexpected_execution,
    )

    monkeypatch.setattr(
        cli,
        "run_profiling_request",
        unexpected_execution,
    )

    _, payload = make_report(
        tmp_path,
        workflow,
    )

    assert payload[
        "compiler_execution_repeated"
    ] is False


def test_offline_mlflow_plan(
    tmp_path,
    report_dir,
    monkeypatch,
):
    import q8s.runtime.qarw.mlflow_publication as publication

    def unexpected_connection(*args, **kwargs):
        raise AssertionError(
            "Offline planning contacted MLflow"
        )

    monkeypatch.setattr(
        publication,
        "_client",
        unexpected_connection,
    )

    output = tmp_path / "plan.json"

    assert cli.main([
        "mlflow",
        "--report-dir", str(report_dir),
        "--plan-only",
        "--output", str(output),
    ]) == 0

    payload = json.loads(output.read_text())

    assert payload["status"] == "planned"

    assert payload["tracking_accessed"] is False

    assert payload["publication_requested"] is False

    assert payload["result"]["run_count"] == 8

    assert payload["result"][
        "total_run_artifact_count"
    ] == 28


@pytest.mark.parametrize(
    "modes",
    [
        [],
        ["--publish", "--verify-only"],
    ],
)
def test_explicit_mlflow_mode_required(
    report_dir,
    modes,
):
    with pytest.raises(SystemExit) as error:
        cli.main([
            "mlflow",
            "--report-dir", str(report_dir),
            *modes,
        ])

    assert error.value.code == 2


@pytest.mark.parametrize(
    "mode",
    ["--publish", "--verify-only"],
)
def test_tracking_uri_required(
    report_dir,
    mode,
):
    assert cli.main([
        "mlflow",
        "--report-dir", str(report_dir),
        mode,
    ]) == 1


def test_plan_only_rejects_tracking_uri(report_dir):
    assert cli.main([
        "mlflow",
        "--report-dir", str(report_dir),
        "--plan-only",
        "--tracking-uri",
        "http://127.0.0.1:5002",
    ]) == 1


def test_expected_plan_mismatch_blocks_publication(
    report_dir,
    monkeypatch,
):
    import q8s.runtime.qarw.mlflow_publication as publication

    def unexpected_connection(*args, **kwargs):
        raise AssertionError(
            "Mismatched plan contacted MLflow"
        )

    monkeypatch.setattr(
        publication,
        "_client",
        unexpected_connection,
    )

    assert cli.main([
        "mlflow",
        "--report-dir", str(report_dir),
        "--publish",
        "--tracking-uri",
        "http://127.0.0.1:5002",
        "--expected-plan-sha256",
        "0" * 64,
    ]) == 1


def test_existing_receipt_prevents_publication(
    tmp_path,
    report_dir,
    monkeypatch,
):
    import q8s.runtime.qarw.mlflow_publication as publication

    def unexpected_connection(*args, **kwargs):
        raise AssertionError(
            "Publication occurred despite existing output"
        )

    monkeypatch.setattr(
        publication,
        "_client",
        unexpected_connection,
    )

    output = tmp_path / "receipt.json"

    output.write_text(
        "original",
        encoding="utf-8",
    )

    assert cli.main([
        "mlflow",
        "--report-dir", str(report_dir),
        "--publish",
        "--tracking-uri",
        "http://127.0.0.1:5002",
        "--output", str(output),
    ]) == 1

    assert output.read_text() == "original"


def test_cli_publication_and_verification(
    tmp_path,
    report_dir,
    monkeypatch,
):
    monkeypatch.setenv(
        "MLFLOW_ALLOW_FILE_STORE",
        "true",
    )

    tracking = tmp_path / "tracking"

    tracking.mkdir()

    common = [
        "mlflow",
        "--report-dir", str(report_dir),
        "--experiment-name", "QARW-CLI-Isolated-Test",
    ]

    plan_path = tmp_path / "plan.json"

    assert cli.main([
        *common,
        "--plan-only",
        "--output", str(plan_path),
    ]) == 0

    plan = json.loads(
        plan_path.read_text()
    )["result"]

    identity = plan["plan_sha256"]

    receipts = []

    for mode, name in (
        ("--publish", "initial.json"),
        ("--publish", "repeat.json"),
        ("--verify-only", "verified.json"),
    ):
        output = tmp_path / name

        assert cli.main([
            *common,
            mode,
            "--tracking-uri",
            tracking.as_uri(),
            "--expected-plan-sha256",
            identity,
            "--output", str(output),
        ]) == 0

        receipts.append(
            json.loads(
                output.read_text()
            )["result"]
        )

    first, repeat, verified = receipts

    assert first["created"] == 8

    assert repeat["created"] == 0
    assert repeat["skipped"] == 8

    assert verified["created"] == 0
    assert verified["skipped"] == 8

    assert verified["verified_artifact_count"] == 28

    assert first["summary_run_id"] == (
        repeat["summary_run_id"]
    )

    assert first["summary_run_id"] == (
        verified["summary_run_id"]
    )
