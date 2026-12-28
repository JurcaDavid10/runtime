"""Tests for the unified QARW circuit profiling interface."""

import json

from dataclasses import FrozenInstanceError

import pytest

from qiskit import QuantumCircuit

from q8s.runtime.qarw import (
    CompilationConfig,
    ProfilingResult,
    profile_circuit,
)

from q8s.runtime.mlflow.qiskit.resource_profiler import (
    analyze_circuit,
)


def make_circuit():
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.cx(0, 1)
    circuit.cx(0, 1)
    circuit.ccx(0, 1, 2)
    circuit.swap(0, 2)

    return circuit


def test_default_configuration():
    configuration = CompilationConfig()

    assert configuration.optimization_level == 2
    assert configuration.basis_gates == ("u", "cx")
    assert configuration.seed_transpiler == 42
    assert configuration.top_n == 5


def test_configuration_is_immutable():
    configuration = CompilationConfig()

    with pytest.raises(FrozenInstanceError):
        configuration.optimization_level = 3


def test_configuration_normalizes_gate_list():
    gates = ["u", "cx"]

    configuration = CompilationConfig(
        basis_gates=gates
    )

    gates.append("cz")

    assert configuration.basis_gates == ("u", "cx")

    assert configuration.to_dict()["basis_gates"] == [
        "u",
        "cx",
    ]


@pytest.mark.parametrize(
    "level",
    [-1, 4, True, 1.5, "2"],
)
def test_invalid_optimization_level(level):
    with pytest.raises(
        ValueError,
        match="optimization_level",
    ):
        CompilationConfig(
            optimization_level=level
        )


@pytest.mark.parametrize(
    "basis",
    [
        (),
        "",
        None,
        ("u", "u"),
        ("", "cx"),
        ("u", 123),
        (" u", "cx"),
    ],
)
def test_invalid_basis_gates(basis):
    with pytest.raises(
        ValueError,
        match="basis_gates",
    ):
        CompilationConfig(
            basis_gates=basis
        )


@pytest.mark.parametrize(
    "seed",
    [-1, True, "42", 2**32],
)
def test_invalid_seed(seed):
    with pytest.raises(
        ValueError,
        match="seed_transpiler",
    ):
        CompilationConfig(
            seed_transpiler=seed
        )


@pytest.mark.parametrize(
    "top_n",
    [0, -1, True, 1.5],
)
def test_invalid_top_n(top_n):
    with pytest.raises(
        ValueError,
        match="top_n",
    ):
        CompilationConfig(top_n=top_n)


@pytest.mark.parametrize(
    "level",
    [0, 1, 2, 3],
)
def test_profile_optimization_levels(level):
    circuit = make_circuit()
    original = circuit.copy()

    configuration = CompilationConfig(
        optimization_level=level
    )

    result = profile_circuit(
        circuit,
        configuration,
    )

    assert isinstance(
        result, ProfilingResult
    )

    assert circuit == original

    assert result.input_metrics == (
        analyze_circuit(original)
    )

    assert result.output_metrics == (
        analyze_circuit(
            result.compiled_circuit
        )
    )

    compilation = result.provenance.compilation

    assert compilation.optimization_level == level
    assert compilation.seed_transpiler == 42

    assert compilation.input_depth == (
        result.input_metrics["depth"]
    )

    assert compilation.output_depth == (
        result.output_metrics["depth"]
    )

    assert compilation.duration_s >= 0
    assert compilation.passes

    assert result.compiler_summary["pass_count"] == (
        len(compilation.passes)
    )


def test_compiler_pass_metadata():
    result = profile_circuit(make_circuit())

    passes = result.provenance.compilation.passes

    assert any(
        item.pass_metadata["stage"] is not None
        for item in passes
    )

    for item in passes:
        assert item.pass_duration_s >= 0

        assert "resource_profile" in (
            item.pass_metadata
        )

        assert "delta_depth" in item.pass_metadata

        assert "delta_gate_counts" in (
            item.pass_metadata
        )


def test_pass_deltas():
    result = profile_circuit(make_circuit())

    passes = result.provenance.compilation.passes

    assert passes[0].pass_metadata[
        "delta_depth"
    ] is None

    assert passes[0].pass_metadata[
        "delta_gate_counts"
    ] is None

    for previous, current in zip(
        passes,
        passes[1:],
    ):
        before = previous.pass_metadata[
            "resource_profile"
        ]

        after = current.pass_metadata[
            "resource_profile"
        ]

        assert current.pass_metadata[
            "delta_depth"
        ] == after["depth"] - before["depth"]

        assert current.pass_metadata[
            "delta_size"
        ] == (
            after["operation_count"]
            - before["operation_count"]
        )

        assert current.pass_metadata[
            "delta_two_qubit_gate_count"
        ] == (
            after["two_qubit_gate_count"]
            - before["two_qubit_gate_count"]
        )

        assert current.pass_metadata[
            "delta_two_qubit_depth"
        ] == (
            after["two_qubit_depth"]
            - before["two_qubit_depth"]
        )

        expected_gates = {
            gate: (
                after["gate_counts"].get(gate, 0)
                - before["gate_counts"].get(gate, 0)
            )
            for gate in (
                set(before["gate_counts"])
                | set(after["gate_counts"])
            )
            if (
                after["gate_counts"].get(gate, 0)
                != before["gate_counts"].get(gate, 0)
            )
        }

        assert current.pass_metadata[
            "delta_gate_counts"
        ] == expected_gates


def test_provenance_scope():
    result = profile_circuit(make_circuit())

    record = result.provenance

    assert record.circuit is not None
    assert record.compilation is not None

    assert record.execution is None
    assert record.quantum_computer is None

    assert record.metadata[
        "execution_performed"
    ] is False

    assert record.compilation.metadata[
        "compilation_scope"
    ] == "basis_constrained"


def test_seeded_compilation_reproducibility():
    configuration = CompilationConfig(
        optimization_level=3,
        seed_transpiler=42,
    )

    circuit = make_circuit()

    first = profile_circuit(
        circuit, configuration
    )

    second = profile_circuit(
        circuit, configuration
    )

    assert first.input_metrics == (
        second.input_metrics
    )

    assert first.output_metrics == (
        second.output_metrics
    )

    assert first.compiled_circuit == (
        second.compiled_circuit
    )

    assert first.provenance.record_id != (
        second.provenance.record_id
    )


def test_json_serialization():
    result = profile_circuit(make_circuit())

    serialized = json.loads(
        result.to_json()
    )

    assert serialized == result.to_dict()

    assert serialized["schema_version"] == 1

    assert serialized["input_metrics"] == (
        result.input_metrics
    )

    assert serialized["output_metrics"] == (
        result.output_metrics
    )

    assert "compiled_circuit" not in serialized

    assert isinstance(
        serialized["provenance"]["created_at"],
        str,
    )


def test_serialized_metrics_are_independent():
    result = profile_circuit(make_circuit())

    serialized = result.to_dict()

    serialized["input_metrics"]["depth"] = -1

    assert result.input_metrics["depth"] >= 0


def test_invalid_circuit():
    with pytest.raises(
        TypeError,
        match="QuantumCircuit",
    ):
        profile_circuit(None)


def test_invalid_configuration():
    with pytest.raises(
        TypeError,
        match="CompilationConfig",
    ):
        profile_circuit(
            make_circuit(),
            {},
        )


def test_top_n_configuration():
    result = profile_circuit(
        make_circuit(),
        CompilationConfig(top_n=2),
    )

    assert len(
        result.compiler_summary["top_slowest_passes"]
    ) <= 2


def test_no_explicit_mlflow_publication(monkeypatch):
    import mlflow

    def unexpected_publication(*args, **kwargs):
        pytest.fail(
            "Offline profiling attempted MLflow publication"
        )

    monkeypatch.setattr(
        mlflow,
        "start_run",
        unexpected_publication,
    )

    result = profile_circuit(make_circuit())

    assert isinstance(
        result, ProfilingResult
    )
