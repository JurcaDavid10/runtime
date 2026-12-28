import json

import pytest

from qiskit import QuantumCircuit, qpy

from q8s.runtime.qarw import (
    SurfaceCodeAssumptions,
    ResourceEstimationRequest,
    WorkflowRequest,
    parse_profiling_request,
    parse_workflow_request,
    load_workflow_request,
    run_workflow_request,
)

from q8s.runtime.qarw import cli, workflow


def source_circuit():
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.ccx(0, 1, 2)
    circuit.t(2)

    return circuit


def resource_request(scenarios=None):
    resources = {
        "logical": {
            "max_decomposition_levels": 32,
        },
    }

    if scenarios is not None:
        resources["physical_scenarios"] = scenarios

    return {
        "schema_version": 1,
        "kind": "resources",
        "resources": resources,
    }


def combined_request(kind="profile"):
    resources = {
        "physical_scenarios": [
            {"factories": 4},
            {"factories": 0},
        ],
    }

    if kind == "profile":
        return {
            "schema_version": 1,
            "kind": "profile",
            "configuration": {
                "optimization_level": 0,
            },
            "resources": resources,
        }

    return {
        "schema_version": 1,
        "kind": "study",
        "matrix": {
            "optimization_levels": [0, 1],
            "basis_gate_sets": [["u", "cx"]],
            "seeds": [42],
        },
        "resources": resources,
    }


def write_inputs(tmp_path, request, circuit=None):
    if circuit is None:
        circuit = source_circuit()

    source = tmp_path / "source.qpy"
    config = tmp_path / "request.json"

    with source.open("wb") as handle:
        qpy.dump(circuit, handle)

    config.write_text(
        json.dumps(request),
        encoding="utf-8",
    )

    return source, config


def cli_arguments(
    command,
    source,
    config,
    output,
):
    return [
        command,
        "--circuit", str(source),
        "--config", str(config),
        "--output", str(output),
    ]


def test_empty_workflow_rejected():
    with pytest.raises(
        ValueError,
        match="at least one operation",
    ):
        WorkflowRequest()


def test_resource_only_request():
    request = parse_workflow_request(
        resource_request()
    )

    assert request.kind == "resources"
    assert request.profiling is None
    assert request.configurations == ()
    assert request.resources.physical_scenarios == ()


def test_physical_scenario_defaults():
    request = parse_workflow_request(
        resource_request([{}])
    )

    assert request.resources.physical_scenarios == (
        SurfaceCodeAssumptions(),
    )


@pytest.mark.parametrize(
    "kind",
    ["profile", "study"],
)
def test_preserve_legacy_request(kind):
    data = combined_request(kind)

    del data["resources"]

    legacy = parse_profiling_request(data)
    unified = parse_workflow_request(data)

    assert unified.resources is None
    assert unified.profiling == legacy
    assert unified.to_dict() == legacy.to_dict()


@pytest.mark.parametrize(
    "kind",
    ["profile", "study"],
)
def test_combined_request(kind):
    request = parse_workflow_request(
        combined_request(kind)
    )

    assert request.kind == kind
    assert request.profiling is not None
    assert request.resources is not None

    assert len(
        request.resources.physical_scenarios
    ) == 2


@pytest.mark.parametrize(
    "resources",
    [
        None,
        [],
        {"unknown": 1},
        {"logical": None},
        {"logical": {"unknown": 1}},
        {"logical": {"max_decomposition_levels": 0}},
        {"physical_scenarios": None},
        {"physical_scenarios": {}},
        {"physical_scenarios": [None]},
        {"physical_scenarios": [{"unknown": 1}]},
        {"physical_scenarios": [{"factories": -1}]},
        {"physical_scenarios": [{"factories": True}]},
        {"physical_scenarios": [{"physical_error_rate": 0.1}]},
        {"physical_scenarios": [{}, {}]},
        {
            "physical_scenarios": [
                {"cycle_time_us": 1},
                {"cycle_time_us": 1.0},
            ],
        },
        {
            "physical_scenarios": [
                {"factories": 1},
                {"factories": 4},
            ],
            "max_scenarios": 1,
        },
        {"max_scenarios": 0},
        {"max_scenarios": True},
    ],
)
def test_invalid_resource_configuration(resources):
    with pytest.raises((ValueError, TypeError)):
        parse_workflow_request({
            "schema_version": 1,
            "kind": "resources",
            "resources": resources,
        })


def test_missing_resource_configuration():
    with pytest.raises(ValueError):
        parse_workflow_request({
            "schema_version": 1,
            "kind": "resources",
        })


def test_standalone_request_rejects_compiler_configuration():
    request = resource_request()

    request["configuration"] = {}

    with pytest.raises(ValueError):
        parse_workflow_request(request)


@pytest.mark.parametrize(
    "schema_version",
    [None, False, 2, "1"],
)
def test_incompatible_schema_version(schema_version):
    data = resource_request()

    data["schema_version"] = schema_version

    with pytest.raises(ValueError):
        parse_workflow_request(data)


@pytest.mark.parametrize(
    "data",
    [
        resource_request(),
        resource_request([
            {"factories": 1},
            {"factories": 4},
        ]),
        combined_request("profile"),
        combined_request("study"),
    ],
)
def test_request_roundtrip(data):
    first = parse_workflow_request(data)

    second = parse_workflow_request(
        first.to_dict()
    )

    assert first == second


def test_duplicate_nested_json_rejected(tmp_path):
    path = tmp_path / "request.json"

    path.write_text(
        '{"schema_version":1,"kind":"resources",'
        '"resources":{"logical":{}, "logical":{}}}',
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Duplicate JSON field",
    ):
        load_workflow_request(path)


def test_nonfinite_json_rejected(tmp_path):
    path = tmp_path / "request.json"

    path.write_text(
        '{"schema_version":1,"kind":"resources",'
        '"resources":{"physical_scenarios":'
        '[{"cycle_time_us":NaN}]}}',
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Nonfinite JSON",
    ):
        load_workflow_request(path)


def test_logical_only_workflow():
    result = run_workflow_request(
        source_circuit(),
        parse_workflow_request(
            resource_request()
        ),
    )

    assert result.profiling is None
    assert result.resources.physical is None
    assert result.resources.logical.resources.t_count == 8

    assert json.loads(result.to_json()) == (
        result.to_dict()
    )


def test_physical_workflow():
    result = run_workflow_request(
        source_circuit(),
        parse_workflow_request(
            resource_request([
                {"factories": 4},
                {"factories": 0},
            ])
        ),
    )

    assert result.resources.physical.summary == {
        "scenario_count": 2,
        "feasible_count": 1,
        "infeasible_count": 1,
    }


def test_combined_profile_workflow():
    circuit = source_circuit()

    original = circuit.copy()

    result = run_workflow_request(
        circuit,
        parse_workflow_request(
            combined_request()
        ),
    )

    assert result.profiling is not None
    assert result.resources is not None
    assert result.resources.logical.resources.t_count == 8
    assert circuit == original


def test_study_estimates_logical_resources_once(monkeypatch):
    original_estimator = workflow.estimate_logical_resources

    calls = []

    def counted_estimator(*args, **kwargs):
        calls.append(True)

        return original_estimator(*args, **kwargs)

    monkeypatch.setattr(
        workflow,
        "estimate_logical_resources",
        counted_estimator,
    )

    result = run_workflow_request(
        source_circuit(),
        parse_workflow_request(
            combined_request("study")
        ),
    )

    assert len(calls) == 1

    assert (
        result.profiling.summary["completed_count"]
        == 2
    )

    assert result.resources.physical.summary == {
        "scenario_count": 2,
        "feasible_count": 1,
        "infeasible_count": 1,
    }


def test_invalid_logical_input_fails_before_compilation(
    monkeypatch,
):
    circuit = QuantumCircuit(1)

    circuit.rz(0.123, 0)

    def unexpected_compilation(*args, **kwargs):
        pytest.fail(
            "Compilation should not be invoked"
        )

    monkeypatch.setattr(
        workflow,
        "run_profiling_request",
        unexpected_compilation,
    )

    with pytest.raises(ValueError):
        run_workflow_request(
            circuit,
            parse_workflow_request(
                combined_request()
            ),
        )


def test_cli_resource_only(tmp_path):
    source, config = write_inputs(
        tmp_path,
        resource_request([
            {"factories": 4},
            {"factories": 0},
        ]),
    )

    output = tmp_path / "result.json"

    code = cli.main(
        cli_arguments(
            "resources",
            source,
            config,
            output,
        )
    )

    assert code == 0

    payload = json.loads(output.read_text())

    assert payload["command"] == "resources"
    assert payload["status"] == "completed"
    assert payload["analysis"] is None
    assert payload["execution_performed"] is False

    assert payload["result"]["logical"][
        "resources"
    ]["t_count"] == 8

    assert payload["result"]["physical"]["summary"] == {
        "scenario_count": 2,
        "feasible_count": 1,
        "infeasible_count": 1,
    }


def test_cli_all_scenarios_infeasible(tmp_path):
    source, config = write_inputs(
        tmp_path,
        resource_request([
            {"factories": 0},
        ]),
    )

    output = tmp_path / "result.json"

    assert cli.main(
        cli_arguments(
            "resources",
            source,
            config,
            output,
        )
    ) == 0

    payload = json.loads(output.read_text())

    assert payload["status"] == "completed"

    scenario = payload["result"]["physical"][
        "scenarios"
    ][0]

    assert scenario["status"] == "INFEASIBLE"

    assert scenario["reason_code"] == (
        "no_magic_factory"
    )


@pytest.mark.parametrize(
    "kind",
    ["profile", "study"],
)
def test_cli_combined_workflows(tmp_path, kind):
    source, config = write_inputs(
        tmp_path,
        combined_request(kind),
    )

    output = tmp_path / "result.json"

    assert cli.main(
        cli_arguments(
            kind,
            source,
            config,
            output,
        )
    ) == 0

    payload = json.loads(output.read_text())

    assert payload["status"] == "completed"
    assert payload["result"] is not None
    assert payload["resources"]["logical"][
        "resources"
    ]["t_count"] == 8

    if kind == "study":
        assert payload["analysis"] is not None
    else:
        assert payload["analysis"] is None


def test_cli_validate_without_resource_estimation(
    tmp_path,
    monkeypatch,
):
    source, config = write_inputs(
        tmp_path,
        resource_request([
            {"factories": 4},
        ]),
    )

    output = tmp_path / "validation.json"

    def unexpected_execution(*args, **kwargs):
        pytest.fail(
            "Validation must not perform estimation"
        )

    monkeypatch.setattr(
        cli,
        "run_workflow_request",
        unexpected_execution,
    )

    assert cli.main(
        cli_arguments(
            "validate",
            source,
            config,
            output,
        )
    ) == 0

    payload = json.loads(output.read_text())

    assert payload["status"] == "validated"

    validation = payload["result"]

    assert validation["compilation_performed"] is False

    assert (
        validation["resource_estimation_performed"]
        is False
    )

    assert (
        validation["logical_gate_compatibility_checked"]
        is False
    )

    assert validation["physical_scenario_count"] == 1


def test_cli_wrong_resource_request_kind(tmp_path):
    source, config = write_inputs(
        tmp_path,
        combined_request(),
    )

    output = tmp_path / "result.json"

    assert cli.main(
        cli_arguments(
            "resources",
            source,
            config,
            output,
        )
    ) == 1

    assert not output.exists()


def test_cli_unsupported_rotation_no_output(tmp_path):
    circuit = QuantumCircuit(1)

    circuit.rz(0.123, 0)

    source, config = write_inputs(
        tmp_path,
        resource_request(),
        circuit=circuit,
    )

    output = tmp_path / "result.json"

    assert cli.main(
        cli_arguments(
            "resources",
            source,
            config,
            output,
        )
    ) == 1

    assert not output.exists()


def test_cli_resource_overwrite_protection(tmp_path):
    source, config = write_inputs(
        tmp_path,
        resource_request(),
    )

    output = tmp_path / "result.json"

    output.write_text(
        "preserve this file",
        encoding="utf-8",
    )

    assert cli.main(
        cli_arguments(
            "resources",
            source,
            config,
            output,
        )
    ) == 1

    assert output.read_text() == (
        "preserve this file"
    )


def test_cli_openqasm_resource_estimation(tmp_path):
    source = tmp_path / "circuit.qasm"

    source.write_text(
        'OPENQASM 2.0;\n'
        'include "qelib1.inc";\n'
        'qreg q[2];\n'
        'h q[0];\n'
        't q[0];\n'
        'cx q[0],q[1];\n',
        encoding="utf-8",
    )

    config = tmp_path / "request.json"

    config.write_text(
        json.dumps(resource_request()),
        encoding="utf-8",
    )

    output = tmp_path / "result.json"

    assert cli.main(
        cli_arguments(
            "resources",
            source,
            config,
            output,
        )
    ) == 0

    payload = json.loads(output.read_text())

    assert payload["result"]["logical"][
        "resources"
    ]["t_count"] == 1
