import json

from copy import deepcopy

import pytest

from qiskit import QuantumCircuit, qpy

from q8s.runtime.qarw import (
    VerifiedWorkflowSnapshot,
    verify_workflow_snapshot,
    load_workflow_snapshot,
)

from q8s.runtime.qarw import cli


def create_result(
    root,
    kind="study",
    include_resources=True,
):
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.ccx(0, 1, 2)
    circuit.t(2)

    source = root / "circuit.qpy"
    config = root / "request.json"
    output = root / "result.json"

    with source.open("wb") as handle:
        qpy.dump(circuit, handle)

    request = {
        "schema_version": 1,
        "kind": kind,
    }

    if kind == "profile":
        request["configuration"] = {
            "optimization_level": 0,
        }

    elif kind == "study":
        request["matrix"] = {
            "optimization_levels": [0, 2],
            "basis_gate_sets": [["u", "cx"]],
            "seeds": [42],
        }

    if kind == "resources" or include_resources:
        request["resources"] = {
            "physical_scenarios": [
                {"factories": 1},
                {"factories": 4},
                {"factories": 0},
            ],
        }

    config.write_text(
        json.dumps(request),
        encoding="utf-8",
    )

    assert cli.main([
        kind,
        "--circuit", str(source),
        "--config", str(config),
        "--output", str(output),
    ]) == 0

    return (
        source,
        output,
        json.loads(output.read_text()),
    )


@pytest.fixture(scope="module")
def saved_study(tmp_path_factory):
    return create_result(
        tmp_path_factory.mktemp("snapshot_study")
    )


def test_study_snapshot_admission(saved_study):
    source, output, payload = saved_study

    snapshot = load_workflow_snapshot(
        output,
        source_path=source,
    )

    assert isinstance(
        snapshot,
        VerifiedWorkflowSnapshot,
    )

    assert snapshot.source_file_verified is True
    assert len(snapshot.snapshot_sha256) == 64
    assert snapshot.payload == payload

    assert snapshot.analysis[
        "compiler_analysis"
    ]["summary"]["completed_count"] == 2

    assert snapshot.analysis[
        "physical_analysis"
    ]["summary"]["scenario_count"] == 3


@pytest.mark.parametrize(
    "kind",
    ["profile", "resources"],
)
def test_other_workflow_kinds(tmp_path, kind):
    source, output, payload = create_result(
        tmp_path,
        kind,
    )

    snapshot = load_workflow_snapshot(
        output,
        source_path=source,
    )

    assert snapshot.payload == payload
    assert snapshot.analysis["kind"] == kind

    if kind == "profile":
        assert snapshot.analysis[
            "compiler_analysis"
        ]["analysis_kind"] == "single_compiler_profile"

        assert len(
            snapshot.analysis[
                "compiler_analysis"
            ]["run_metrics"]
        ) == 1

    else:
        assert snapshot.analysis[
            "compiler_analysis"
        ] is None


@pytest.mark.parametrize(
    "kind",
    ["profile", "study"],
)
def test_legacy_compiler_only_snapshot(
    tmp_path,
    kind,
):
    _, output, _ = create_result(
        tmp_path,
        kind,
        include_resources=False,
    )

    snapshot = load_workflow_snapshot(
        output
    )

    assert snapshot.analysis[
        "logical_resource_report"
    ] is None

    assert snapshot.analysis[
        "physical_analysis"
    ] is None


def test_snapshot_identity_stable(saved_study):
    source, output, payload = saved_study

    first = load_workflow_snapshot(
        output
    )

    second = verify_workflow_snapshot(
        payload,
        source_path=source,
    )

    assert first.snapshot_sha256 == (
        second.snapshot_sha256
    )

    assert first.analysis == second.analysis


def test_json_formatting_does_not_change_identity(
    saved_study,
    tmp_path,
):
    _, output, payload = saved_study

    reformatted = tmp_path / "reformatted.json"

    reformatted.write_text(
        json.dumps(
            payload,
            indent=4,
            sort_keys=True,
        ),
        encoding="utf-8",
    )

    assert load_workflow_snapshot(
        reformatted
    ).snapshot_sha256 == load_workflow_snapshot(
        output
    ).snapshot_sha256


def test_source_verification_scope(saved_study):
    source, output, _ = saved_study

    recorded = load_workflow_snapshot(output)

    verified = load_workflow_snapshot(
        output,
        source_path=source,
    )

    assert recorded.source_file_verified is False

    assert recorded.verification[
        "source_verification_scope"
    ] == "recorded_source_metadata_only"

    assert verified.verification[
        "source_verification_scope"
    ] == "provided_file_bytes_verified"


def test_modified_source_rejected(
    saved_study,
    tmp_path,
):
    source, output, _ = saved_study

    modified = tmp_path / "modified.qpy"

    modified.write_bytes(
        source.read_bytes() + b"modified"
    )

    with pytest.raises(
        ValueError,
        match="provenance mismatch",
    ):
        load_workflow_snapshot(
            output,
            source_path=modified,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("sha256", "bad"),
        ("byte_count", 0),
        ("byte_count", True),
        ("filename", "../circuit.qpy"),
        ("format", "openqasm3"),
    ],
)
def test_invalid_source_metadata(
    saved_study,
    field,
    value,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["circuit_input"][field] = value

    with pytest.raises(ValueError):
        verify_workflow_snapshot(payload)


def test_modified_compiler_analysis_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["analysis"]["summary"][
        "numerical_comparison_count"
    ] = 100

    with pytest.raises(
        ValueError,
        match="Embedded compiler analysis mismatch",
    ):
        verify_workflow_snapshot(payload)


def test_modified_compiler_output_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["result"]["runs"][0][
        "profile"
    ]["output_metrics"]["depth"] += 1

    with pytest.raises(
        ValueError,
        match="provenance metrics mismatch",
    ):
        verify_workflow_snapshot(payload)


def test_modified_compiler_configuration_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["result"]["runs"][0][
        "configuration"
    ]["optimization_level"] = 3

    with pytest.raises(
        ValueError,
        match="configuration mismatch",
    ):
        verify_workflow_snapshot(payload)


def test_modified_compiler_plan_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["result"][
        "configuration_plan_sha256"
    ] = "0" * 64

    with pytest.raises(
        ValueError,
        match="plan identity mismatch",
    ):
        verify_workflow_snapshot(payload)


def test_modified_compiler_summary_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["result"]["summary"][
        "completed_count"
    ] = 100

    with pytest.raises(
        ValueError,
        match="summary mismatch",
    ):
        verify_workflow_snapshot(payload)


def test_modified_compiler_order_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["result"]["runs"].reverse()

    with pytest.raises(
        ValueError,
        match="ordering mismatch",
    ):
        verify_workflow_snapshot(payload)


def test_modified_physical_result_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["resources"]["physical"][
        "scenarios"
    ][0]["model_result"][
        "total_physical_qubits"
    ] += 1

    with pytest.raises(
        ValueError,
        match="model or identity mismatch",
    ):
        verify_workflow_snapshot(payload)


def test_physical_assumptions_mismatch(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["request"]["resources"][
        "physical_scenarios"
    ][0]["factories"] = 2

    with pytest.raises(
        ValueError,
        match="assumptions mismatch",
    ):
        verify_workflow_snapshot(payload)


def test_modified_logical_resource_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["resources"]["logical"][
        "resources"
    ]["magic_states"] = 100

    with pytest.raises(
        ValueError,
        match="magic-state",
    ):
        verify_workflow_snapshot(payload)


def test_missing_resource_result_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    del payload["resources"]

    with pytest.raises(
        ValueError,
        match="Missing combined resource",
    ):
        verify_workflow_snapshot(payload)


def test_unexpected_resource_result_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    del payload["request"]["resources"]

    with pytest.raises(
        ValueError,
        match="Unexpected combined resource",
    ):
        verify_workflow_snapshot(payload)


def test_modified_status_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["status"] = "failed"

    with pytest.raises(
        ValueError,
        match="status mismatch",
    ):
        verify_workflow_snapshot(payload)


def test_execution_claim_rejected(saved_study):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["execution_performed"] = True

    with pytest.raises(ValueError):
        verify_workflow_snapshot(payload)


def test_validation_only_result_rejected(
    saved_study,
):
    _, _, original = saved_study

    payload = deepcopy(original)

    payload["command"] = "validate"
    payload["status"] = "validated"

    with pytest.raises(
        ValueError,
        match="command mismatch",
    ):
        verify_workflow_snapshot(payload)


def test_duplicate_json_rejected(tmp_path):
    path = tmp_path / "duplicate.json"

    path.write_text(
        '{"schema_version":1,"schema_version":1}',
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Duplicate JSON field",
    ):
        load_workflow_snapshot(path)


def test_nonfinite_json_rejected(tmp_path):
    path = tmp_path / "nonfinite.json"

    path.write_text(
        '{"value":NaN}',
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Nonfinite JSON",
    ):
        load_workflow_snapshot(path)


def test_snapshot_export_is_detached(saved_study):
    _, _, payload = saved_study

    snapshot = verify_workflow_snapshot(
        payload
    )

    exported = snapshot.payload

    exported["status"] = "changed"

    analysis = snapshot.analysis

    analysis["compiler_analysis"]["summary"][
        "completed_count"
    ] = -1

    assert snapshot.payload["status"] == "completed"

    assert snapshot.analysis[
        "compiler_analysis"
    ]["summary"]["completed_count"] == 2


def test_verification_does_not_repeat_compilation(
    saved_study,
    monkeypatch,
):
    _, output, _ = saved_study

    def unexpected_execution(*args, **kwargs):
        pytest.fail(
            "Snapshot admission repeated compilation"
        )

    monkeypatch.setattr(
        cli,
        "run_profiling_request",
        unexpected_execution,
    )

    monkeypatch.setattr(
        cli,
        "run_workflow_request",
        unexpected_execution,
    )

    snapshot = load_workflow_snapshot(output)

    assert snapshot.verification[
        "compiler_execution_repeated"
    ] is False

    assert snapshot.verification[
        "quantum_execution_performed"
    ] is False
