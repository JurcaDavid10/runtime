"""Validation of unified multi-configuration profiling studies."""

import json

import pytest

from qiskit import QuantumCircuit

from q8s.runtime.qarw import (
    CompilationConfig,
    CouplingTopology,
    ProfileStudyResult,
    build_compilation_matrix,
    compilation_configuration_id,
    profile_configurations,
)


def make_circuit():
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.cx(0, 2)
    circuit.cx(0, 2)
    circuit.cx(2, 1)

    return circuit


def make_topology():
    return CouplingTopology(
        num_qubits=3,
        edges=(
            (0, 1),
            (1, 0),
            (1, 2),
            (2, 1),
        ),
    )


def test_matrix_coverage():
    configurations = build_compilation_matrix(
        optimization_levels=(0, 3),
        basis_gate_sets=(
            ("u", "cx"),
            ("rz", "sx", "x", "cx"),
        ),
        topologies=(
            None,
            make_topology(),
        ),
        seeds=(42, 101),
    )

    assert len(configurations) == 16

    assert len({
        compilation_configuration_id(configuration)
        for configuration in configurations
    }) == 16


def test_matrix_ordering():
    configurations = build_compilation_matrix(
        optimization_levels=(0, 3),
        seeds=(42, 101),
    )

    assert [
        (
            configuration.optimization_level,
            configuration.seed_transpiler,
        )
        for configuration in configurations
    ] == [
        (0, 42),
        (0, 101),
        (3, 42),
        (3, 101),
    ]


def test_configuration_identity():
    first = CompilationConfig(
        basis_gates=("u", "cx"),
        seed_transpiler=42,
    )

    second = CompilationConfig(
        basis_gates=["u", "cx"],
        seed_transpiler=42,
    )

    third = CompilationConfig(
        basis_gates=("u", "cx"),
        seed_transpiler=101,
    )

    assert compilation_configuration_id(first) == (
        compilation_configuration_id(second)
    )

    assert compilation_configuration_id(first) != (
        compilation_configuration_id(third)
    )


def test_topology_affects_configuration_identity():
    first = CompilationConfig()

    second = CompilationConfig(
        topology=make_topology()
    )

    assert compilation_configuration_id(first) != (
        compilation_configuration_id(second)
    )


@pytest.mark.parametrize(
    "axis",
    [
        "optimization_levels",
        "basis_gate_sets",
        "topologies",
        "seeds",
    ],
)
def test_empty_matrix_axis(axis):
    with pytest.raises(
        ValueError,
        match=axis,
    ):
        build_compilation_matrix(
            **{axis: ()}
        )


def test_duplicate_matrix_configurations():
    with pytest.raises(
        ValueError,
        match="Duplicate",
    ):
        build_compilation_matrix(
            seeds=(42, 42)
        )


def test_matrix_size_limit():
    with pytest.raises(
        ValueError,
        match="max_configurations",
    ):
        build_compilation_matrix(
            optimization_levels=(0, 1, 2, 3),
            seeds=(42, 101),
            max_configurations=4,
        )


@pytest.mark.parametrize(
    "limit",
    [0, -1, True, 1.5],
)
def test_invalid_study_limit(limit):
    with pytest.raises(
        ValueError,
        match="max_configurations",
    ):
        build_compilation_matrix(
            max_configurations=limit
        )


def test_duplicate_rejection_before_execution(
    monkeypatch,
):
    def unexpected_profile(*args, **kwargs):
        pytest.fail(
            "Profiling was started before validation"
        )

    monkeypatch.setattr(
        "q8s.runtime.qarw.study.profile_circuit",
        unexpected_profile,
    )

    with pytest.raises(
        ValueError,
        match="Duplicate",
    ):
        profile_configurations(
            make_circuit(),
            [
                CompilationConfig(),
                CompilationConfig(),
            ],
        )


def test_empty_study():
    with pytest.raises(
        ValueError,
        match="At least one",
    ):
        profile_configurations(
            make_circuit(),
            [],
        )


def test_invalid_configuration_type():
    with pytest.raises(
        TypeError,
        match="CompilationConfig",
    ):
        profile_configurations(
            make_circuit(),
            [{}],
        )


def test_study_size_limit():
    with pytest.raises(
        ValueError,
        match="max_configurations",
    ):
        profile_configurations(
            make_circuit(),
            build_compilation_matrix(
                optimization_levels=(0, 3)
            ),
            max_configurations=1,
        )


def test_successful_study():
    circuit = make_circuit()
    original = circuit.copy()

    configurations = build_compilation_matrix(
        optimization_levels=(0, 3),
        seeds=(42, 101),
    )

    study = profile_configurations(
        circuit,
        configurations,
    )

    assert isinstance(
        study,
        ProfileStudyResult,
    )

    assert study.summary == {
        "configuration_count": 4,
        "completed_count": 4,
        "failed_count": 0,
    }

    assert circuit == original

    assert [
        run["configuration_index"]
        for run in study.runs
    ] == [0, 1, 2, 3]

    for run, configuration in zip(
        study.runs,
        configurations,
    ):
        assert run["status"] == "completed"

        assert run["configuration_id"] == (
            compilation_configuration_id(
                configuration
            )
        )

        assert run["profile"]["input_metrics"] == (
            study.input_metrics
        )

        assert "compiled_circuit" not in (
            run["profile"]
        )

        assert run["error"] is None


def test_study_plan_reproducibility():
    configurations = build_compilation_matrix(
        optimization_levels=(0, 3),
    )

    first = profile_configurations(
        make_circuit(),
        configurations,
    )

    second = profile_configurations(
        make_circuit(),
        configurations,
    )

    reversed_study = profile_configurations(
        make_circuit(),
        tuple(reversed(configurations)),
    )

    assert first.configuration_plan_sha256 == (
        second.configuration_plan_sha256
    )

    assert first.configuration_plan_sha256 != (
        reversed_study.configuration_plan_sha256
    )

    assert first.study_id != second.study_id


def test_study_serialization():
    study = profile_configurations(
        make_circuit(),
        [CompilationConfig()],
    )

    serialized = json.loads(
        study.to_json()
    )

    assert serialized == study.to_dict()

    assert len(
        serialized["configuration_plan_sha256"]
    ) == 64


def test_serialized_study_is_independent():
    study = profile_configurations(
        make_circuit(),
        [CompilationConfig()],
    )

    serialized = study.to_dict()

    serialized["runs"][0]["status"] = "modified"

    assert study.runs[0]["status"] == "completed"


def test_invalid_error_policy():
    with pytest.raises(
        ValueError,
        match="on_error",
    ):
        profile_configurations(
            make_circuit(),
            [CompilationConfig()],
            on_error="ignore",
        )


def test_default_failure_propagation():
    invalid = CompilationConfig(
        topology=CouplingTopology(
            num_qubits=2,
            edges=((0, 1),),
        )
    )

    with pytest.raises(
        ValueError,
        match="exceeds topology",
    ):
        profile_configurations(
            make_circuit(),
            [invalid],
        )


def test_recorded_failure_has_no_profile():
    invalid = CompilationConfig(
        topology=CouplingTopology(
            num_qubits=2,
            edges=((0, 1),),
        )
    )

    study = profile_configurations(
        make_circuit(),
        [
            invalid,
            CompilationConfig(),
        ],
        on_error="record",
    )

    assert study.summary == {
        "configuration_count": 2,
        "completed_count": 1,
        "failed_count": 1,
    }

    failed = study.runs[0]

    assert failed["status"] == "failed"
    assert failed["profile"] is None

    assert failed["error"]["type"] == (
        "ValueError"
    )

    assert study.runs[1]["status"] == (
        "completed"
    )


def test_memory_error_is_never_suppressed(
    monkeypatch,
):
    def fail_with_memory_error(*args, **kwargs):
        raise MemoryError("test memory failure")

    monkeypatch.setattr(
        "q8s.runtime.qarw.study.profile_circuit",
        fail_with_memory_error,
    )

    with pytest.raises(MemoryError):
        profile_configurations(
            make_circuit(),
            [CompilationConfig()],
            on_error="record",
        )


def test_mixed_topology_study():
    configurations = build_compilation_matrix(
        optimization_levels=(0,),
        topologies=(None, make_topology()),
    )

    study = profile_configurations(
        make_circuit(),
        configurations,
    )

    assert study.summary["completed_count"] == 2

    scopes = [
        run["profile"]["provenance"]["compilation"][
            "metadata"
        ]["compilation_scope"]
        for run in study.runs
    ]

    assert scopes == [
        "basis_constrained",
        "topology_constrained",
    ]
