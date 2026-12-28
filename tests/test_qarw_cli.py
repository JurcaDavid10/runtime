"""Tests for the packaged QARW command-line interface."""

import hashlib
import json
import subprocess
import sys

import pytest

from q8s.runtime.qarw.cli import (
    _write_json,
    main,
)


QASM = (
    'OPENQASM 2.0;\n'
    'include "qelib1.inc";\n'
    'qreg q[2];\n'
    'h q[0];\n'
    'cx q[0],q[1];\n'
)


def make_inputs(tmp_path, request=None):
    if request is None:
        request = {
            "schema_version": 1,
            "kind": "profile",
            "configuration": {},
        }

    circuit = tmp_path / "example.qasm"

    circuit.write_text(
        QASM,
        encoding="utf-8",
    )

    configuration = tmp_path / "request.json"

    configuration.write_text(
        json.dumps(request),
        encoding="utf-8",
    )

    return circuit, configuration


def command_args(
    command,
    circuit,
    configuration,
    output="-",
):
    return [
        command,
        "--circuit",
        str(circuit),
        "--config",
        str(configuration),
        "--output",
        str(output),
    ]


def test_cli_help(capsys):
    with pytest.raises(SystemExit) as result:
        main(["--help"])

    assert result.value.code == 0
    assert "validate" in capsys.readouterr().out


def test_cli_version(capsys):
    with pytest.raises(SystemExit) as result:
        main(["--version"])

    assert result.value.code == 0

    assert "qarw" in capsys.readouterr().out


def test_profile_json_stdout(tmp_path, capsys):
    circuit, configuration = make_inputs(
        tmp_path
    )

    code = main(command_args(
        "profile",
        circuit,
        configuration,
    ))

    assert code == 0

    response = json.loads(
        capsys.readouterr().out
    )

    assert response["status"] == "completed"

    assert response["command"] == "profile"

    assert response["execution_performed"] is False

    assert response["analysis"] is None

    assert response["circuit_input"]["sha256"] == (
        hashlib.sha256(
            circuit.read_bytes()
        ).hexdigest()
    )

    assert response["result"]["input_metrics"][
        "num_qubits"
    ] == 2


def test_profile_json_file(tmp_path):
    circuit, configuration = make_inputs(
        tmp_path
    )

    output = tmp_path / "profile.json"

    code = main(command_args(
        "profile",
        circuit,
        configuration,
        output,
    ))

    assert code == 0

    response = json.loads(
        output.read_text()
    )

    assert response["status"] == "completed"

    assert response["result"]["provenance"][
        "execution"
    ] is None


def test_study_generates_analysis(tmp_path):
    circuit, configuration = make_inputs(
        tmp_path,
        {
            "schema_version": 1,
            "kind": "study",
            "matrix": {
                "optimization_levels": [0, 3],
                "seeds": [42, 101],
            },
        },
    )

    output = tmp_path / "study.json"

    code = main(command_args(
        "study",
        circuit,
        configuration,
        output,
    ))

    assert code == 0

    response = json.loads(
        output.read_text()
    )

    assert response["result"]["summary"][
        "completed_count"
    ] == 4

    assert response["analysis"]["summary"][
        "matched_comparison_count"
    ] == 2


def test_validate_without_compilation(
    tmp_path,
    capsys,
    monkeypatch,
):
    circuit, configuration = make_inputs(
        tmp_path
    )

    def unexpected_execution(*args, **kwargs):
        pytest.fail(
            "Validation attempted compiler profiling"
        )

    monkeypatch.setattr(
        "q8s.runtime.qarw.cli.run_profiling_request",
        unexpected_execution,
    )

    code = main(command_args(
        "validate",
        circuit,
        configuration,
    ))

    assert code == 0

    response = json.loads(
        capsys.readouterr().out
    )

    assert response["status"] == "validated"

    assert response["result"][
        "compilation_performed"
    ] is False

    assert response["result"][
        "compatibility_issues"
    ] == []


def test_invalid_topology_validation(
    tmp_path,
    capsys,
):
    circuit, configuration = make_inputs(
        tmp_path,
        {
            "schema_version": 1,
            "kind": "profile",
            "configuration": {
                "topology": {
                    "num_qubits": 1,
                    "edges": [],
                },
            },
        },
    )

    code = main(command_args(
        "validate",
        circuit,
        configuration,
    ))

    assert code == 1

    response = json.loads(
        capsys.readouterr().out
    )

    assert response["status"] == "invalid"

    assert response["result"][
        "compatibility_issues"
    ][0]["reason"] == (
        "topology_capacity_exceeded"
    )


def test_invalid_layout_validation(
    tmp_path,
    capsys,
):
    circuit, configuration = make_inputs(
        tmp_path,
        {
            "schema_version": 1,
            "kind": "profile",
            "configuration": {
                "topology": {
                    "num_qubits": 2,
                    "edges": [[0, 1], [1, 0]],
                },
                "initial_layout": [0],
            },
        },
    )

    code = main(command_args(
        "validate",
        circuit,
        configuration,
    ))

    assert code == 1

    response = json.loads(
        capsys.readouterr().out
    )

    assert response["result"][
        "compatibility_issues"
    ][0]["reason"] == (
        "initial_layout_length_mismatch"
    )


def test_existing_output_preserved(
    tmp_path,
    monkeypatch,
):
    circuit, configuration = make_inputs(
        tmp_path
    )

    output = tmp_path / "existing.json"

    output.write_text("original")

    def unexpected_load(*args, **kwargs):
        pytest.fail(
            "Inputs loaded despite output collision"
        )

    monkeypatch.setattr(
        "q8s.runtime.qarw.cli.load_circuit",
        unexpected_load,
    )

    code = main(command_args(
        "profile",
        circuit,
        configuration,
        output,
    ))

    assert code == 1

    assert output.read_text() == "original"


def test_output_directory_must_exist(tmp_path):
    circuit, configuration = make_inputs(
        tmp_path
    )

    output = (
        tmp_path / "missing" / "results.json"
    )

    code = main(command_args(
        "profile",
        circuit,
        configuration,
        output,
    ))

    assert code == 1

    assert not output.exists()


def test_input_file_is_not_overwritten(tmp_path):
    circuit, configuration = make_inputs(
        tmp_path
    )

    original = circuit.read_bytes()

    code = main(command_args(
        "profile",
        circuit,
        configuration,
        circuit,
    ))

    assert code == 1

    assert circuit.read_bytes() == original


def test_wrong_request_kind(tmp_path):
    circuit, configuration = make_inputs(
        tmp_path
    )

    output = tmp_path / "study.json"

    code = main(command_args(
        "study",
        circuit,
        configuration,
        output,
    ))

    assert code == 1

    assert not output.exists()


def test_invalid_configuration_creates_no_output(
    tmp_path,
):
    circuit, configuration = make_inputs(
        tmp_path
    )

    configuration.write_text(
        '{"schema_version":999}'
    )

    output = tmp_path / "results.json"

    code = main(command_args(
        "profile",
        circuit,
        configuration,
        output,
    ))

    assert code == 1

    assert not output.exists()


def test_recorded_study_failure_returns_three(
    tmp_path,
):
    circuit, configuration = make_inputs(
        tmp_path,
        {
            "schema_version": 1,
            "kind": "study",
            "on_error": "record",
            "configurations": [
                {
                    "topology": {
                        "num_qubits": 1,
                        "edges": [],
                    },
                },
                {},
            ],
        },
    )

    output = tmp_path / "partial.json"

    code = main(command_args(
        "study",
        circuit,
        configuration,
        output,
    ))

    assert code == 3

    response = json.loads(
        output.read_text()
    )

    assert response["status"] == (
        "completed_with_failures"
    )

    assert response["result"]["summary"][
        "failed_count"
    ] == 1

    assert response["result"]["runs"][0][
        "profile"
    ] is None


def test_fail_fast_study_creates_no_output(
    tmp_path,
):
    circuit, configuration = make_inputs(
        tmp_path,
        {
            "schema_version": 1,
            "kind": "study",
            "on_error": "raise",
            "configurations": [
                {
                    "topology": {
                        "num_qubits": 1,
                        "edges": [],
                    },
                },
            ],
        },
    )

    output = tmp_path / "failed.json"

    code = main(command_args(
        "study",
        circuit,
        configuration,
        output,
    ))

    assert code == 1

    assert not output.exists()


def test_atomic_output_cleanup(
    tmp_path,
    monkeypatch,
):
    output = tmp_path / "result.json"

    def fail_link(*args, **kwargs):
        raise OSError("test publication failure")

    monkeypatch.setattr(
        "q8s.runtime.qarw.cli.os.link",
        fail_link,
    )

    with pytest.raises(OSError):
        _write_json(
            {"result": 1},
            str(output),
        )

    assert not output.exists()

    assert list(tmp_path.iterdir()) == []


def test_module_entry_point():
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "q8s.runtime.qarw",
            "--help",
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    assert "profile" in result.stdout
    assert "study" in result.stdout
