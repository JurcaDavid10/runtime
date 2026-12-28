"""Validation of versioned QARW profiling requests."""

import json

import pytest

from qiskit import QuantumCircuit

from q8s.runtime.qarw import (
    CompilationConfig,
    ProfilingRequest,
    ProfilingResult,
    ProfileStudyResult,
    load_profiling_request,
    parse_profiling_request,
    run_profiling_request,
)


def test_single_profile_request():
    request = parse_profiling_request({
        "schema_version": 1,
        "kind": "profile",
        "configuration": {
            "optimization_level": 3,
            "basis_gates": ["u", "cx"],
        },
    })

    assert request.kind == "profile"
    assert len(request.configurations) == 1

    assert request.configurations[0] == (
        CompilationConfig(
            optimization_level=3,
            basis_gates=("u", "cx"),
        )
    )


def test_default_profile_configuration():
    request = parse_profiling_request({
        "schema_version": 1,
        "kind": "profile",
        "configuration": {},
    })

    assert request.configurations == (
        CompilationConfig(),
    )


def test_matrix_request():
    request = parse_profiling_request({
        "schema_version": 1,
        "kind": "study",
        "matrix": {
            "optimization_levels": [0, 3],
            "seeds": [42, 101],
            "topologies": [
                None,
                {
                    "num_qubits": 2,
                    "edges": [
                        [0, 1],
                        [1, 0],
                    ],
                },
            ],
        },
    })

    assert request.kind == "study"
    assert len(request.configurations) == 8

    assert sum(
        item.topology is not None
        for item in request.configurations
    ) == 4


def test_explicit_configurations_with_layout():
    request = parse_profiling_request({
        "schema_version": 1,
        "kind": "study",
        "configurations": [
            {
                "topology": {
                    "num_qubits": 3,
                    "edges": [
                        [0, 1],
                        [1, 0],
                        [1, 2],
                        [2, 1],
                    ],
                },
                "initial_layout": [0, 2],
            },
        ],
    })

    assert request.configurations[0].initial_layout == (
        0, 2
    )


@pytest.mark.parametrize(
    "data",
    [
        [],
        {},
        {
            "schema_version": True,
            "kind": "profile",
            "configuration": {},
        },
        {
            "schema_version": 2,
            "kind": "profile",
            "configuration": {},
        },
        {
            "schema_version": 1,
            "kind": "unknown",
        },
        {
            "schema_version": 1,
            "kind": "profile",
        },
        {
            "schema_version": 1,
            "kind": "profile",
            "configuration": {},
            "unknown": 1,
        },
        {
            "schema_version": 1,
            "kind": "study",
        },
        {
            "schema_version": 1,
            "kind": "study",
            "matrix": {},
            "configurations": [{}],
        },
        {
            "schema_version": 1,
            "kind": "profile",
            "configuration": {
                "unrecognized": True,
            },
        },
        {
            "schema_version": 1,
            "kind": "study",
            "matrix": {
                "invalid_axis": [1],
            },
        },
        {
            "schema_version": 1,
            "kind": "study",
            "matrix": {
                "seeds": [42, 42],
            },
        },
        {
            "schema_version": 1,
            "kind": "study",
            "matrix": {},
            "max_configurations": 1,
        },
        {
            "schema_version": 1,
            "kind": "study",
            "matrix": {},
            "on_error": "ignore",
        },
        {
            "schema_version": 1,
            "kind": "profile",
            "configuration": {
                "topology": {
                    "num_qubits": 3,
                },
            },
        },
    ],
)
def test_invalid_requests(data):
    with pytest.raises(ValueError):
        parse_profiling_request(data)


def test_profile_requires_one_configuration():
    with pytest.raises(
        ValueError,
        match="exactly one",
    ):
        ProfilingRequest(
            kind="profile",
            configurations=(
                CompilationConfig(
                    optimization_level=0
                ),
                CompilationConfig(
                    optimization_level=3
                ),
            ),
        )


def test_request_roundtrip():
    request = parse_profiling_request({
        "schema_version": 1,
        "kind": "study",
        "matrix": {
            "optimization_levels": [0, 3],
            "seeds": [42, 101],
        },
    })

    serialized = json.loads(
        json.dumps(request.to_dict())
    )

    assert parse_profiling_request(
        serialized
    ) == request


def test_load_request_file(tmp_path):
    path = tmp_path / "request.json"

    path.write_text(
        json.dumps({
            "schema_version": 1,
            "kind": "profile",
            "configuration": {},
        }),
        encoding="utf-8",
    )

    request = load_profiling_request(path)

    assert request.kind == "profile"


def test_duplicate_json_field_rejected(tmp_path):
    path = tmp_path / "duplicate.json"

    path.write_text(
        '{"schema_version":1,"kind":"profile",'
        '"configuration":{"top_n":2,"top_n":3}}',
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Duplicate JSON field",
    ):
        load_profiling_request(path)


def test_nonfinite_json_rejected(tmp_path):
    path = tmp_path / "nonfinite.json"

    path.write_text(
        '{"schema_version":1,"kind":"profile",'
        '"configuration":{"top_n":NaN}}',
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Nonfinite JSON",
    ):
        load_profiling_request(path)


def test_single_profile_request_execution():
    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.cx(0, 1)

    request = parse_profiling_request({
        "schema_version": 1,
        "kind": "profile",
        "configuration": {},
    })

    result = run_profiling_request(
        circuit,
        request,
    )

    assert isinstance(
        result,
        ProfilingResult,
    )

    assert result.provenance.execution is None


def test_study_request_execution():
    circuit = QuantumCircuit(2)
    circuit.cx(0, 1)

    request = parse_profiling_request({
        "schema_version": 1,
        "kind": "study",
        "matrix": {
            "optimization_levels": [0, 3],
        },
    })

    result = run_profiling_request(
        circuit,
        request,
    )

    assert isinstance(
        result,
        ProfileStudyResult,
    )

    assert result.summary["completed_count"] == 2


def test_record_error_policy_preserved():
    circuit = QuantumCircuit(3)

    request = parse_profiling_request({
        "schema_version": 1,
        "kind": "study",
        "on_error": "record",
        "configurations": [
            {
                "topology": {
                    "num_qubits": 2,
                    "edges": [[0, 1]],
                },
            },
            {},
        ],
    })

    result = run_profiling_request(
        circuit,
        request,
    )

    assert result.summary["failed_count"] == 1
    assert result.summary["completed_count"] == 1

    assert result.runs[0]["profile"] is None
