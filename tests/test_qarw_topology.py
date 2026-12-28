"""Validation of topology-constrained QARW profiling."""

import json

import pytest

from qiskit import QuantumCircuit

from q8s.runtime.qarw import (
    CompilationConfig,
    CouplingTopology,
    profile_circuit,
)


def line_topology(width=3):
    return CouplingTopology(
        num_qubits=width,
        edges=tuple(
            (source, target)
            for index in range(width - 1)
            for source, target in (
                (index, index + 1),
                (index + 1, index),
            )
        ),
    )


def assert_allowed_cx_edges(circuit, topology):
    allowed = set(topology.edges)

    for instruction in circuit.data:
        if instruction.operation.name != "cx":
            continue

        edge = tuple(
            circuit.find_bit(qubit).index
            for qubit in instruction.qubits
        )

        assert edge in allowed


def make_nonlocal_circuit():
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.cx(0, 2)
    circuit.cx(2, 1)

    return circuit


def test_topology_normalization():
    edges = [[0, 1], [1, 0]]

    topology = CouplingTopology(
        num_qubits=3,
        edges=edges,
    )

    edges.append([1, 2])

    assert topology.edges == (
        (0, 1),
        (1, 0),
    )

    assert topology.num_qubits == 3


@pytest.mark.parametrize(
    "width",
    [0, -1, True, 2.5],
)
def test_invalid_topology_width(width):
    with pytest.raises(
        ValueError,
        match="num_qubits",
    ):
        CouplingTopology(width, ())


@pytest.mark.parametrize(
    "edges",
    [
        None,
        "0,1",
        ((0,),),
        ((0, 1, 2),),
        ((0, 0),),
        ((0, 3),),
        ((-1, 0),),
        ((True, 1),),
        ((0, 1), (0, 1)),
    ],
)
def test_invalid_topology_edges(edges):
    with pytest.raises(ValueError):
        CouplingTopology(3, edges)


def test_empty_topology_preserves_width():
    topology = CouplingTopology(1, ())

    assert topology.num_qubits == 1
    assert topology.edges == ()


def test_directed_edges_are_not_symmetrized():
    topology = CouplingTopology(
        2,
        ((0, 1),),
    )

    assert (1, 0) not in topology.edges


def test_invalid_topology_type():
    with pytest.raises(
        ValueError,
        match="topology",
    ):
        CompilationConfig(
            topology={"num_qubits": 3}
        )


def test_layout_requires_topology():
    with pytest.raises(
        ValueError,
        match="requires a topology",
    ):
        CompilationConfig(
            initial_layout=(0, 1, 2)
        )


@pytest.mark.parametrize(
    "layout",
    [
        (),
        (0, 0),
        (0, 3),
        (-1, 0),
        (True, 1),
        "0,1",
    ],
)
def test_invalid_initial_layout(layout):
    with pytest.raises(
        ValueError,
        match="initial_layout",
    ):
        CompilationConfig(
            topology=line_topology(),
            initial_layout=layout,
        )


def test_topology_configuration_serialization():
    configuration = CompilationConfig(
        topology=line_topology(),
        initial_layout=[0, 1, 2],
    )

    serialized = configuration.to_dict()

    assert configuration.initial_layout == (
        0, 1, 2
    )

    assert serialized["topology"] == {
        "num_qubits": 3,
        "edges": [
            [0, 1],
            [1, 0],
            [1, 2],
            [2, 1],
        ],
    }

    assert serialized["initial_layout"] == [
        0, 1, 2
    ]


def test_topology_constrained_compilation():
    topology = line_topology()

    configuration = CompilationConfig(
        optimization_level=0,
        topology=topology,
        initial_layout=(0, 1, 2),
    )

    circuit = make_nonlocal_circuit()

    result = profile_circuit(
        circuit,
        configuration,
    )

    assert_allowed_cx_edges(
        result.compiled_circuit,
        topology,
    )

    compilation = result.provenance.compilation

    assert compilation.metadata[
        "compilation_scope"
    ] == "topology_constrained"

    assert compilation.initial_layout == [
        0, 1, 2
    ]

    assert sorted(compilation.final_layout) == [
        0, 1, 2
    ]

    assert result.provenance.quantum_computer is None

    assert result.provenance.execution is None


def test_topology_larger_than_input_circuit():
    topology = line_topology(4)

    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.cx(0, 1)

    result = profile_circuit(
        circuit,
        CompilationConfig(
            optimization_level=0,
            topology=topology,
            initial_layout=(0, 3),
        ),
    )

    assert result.input_metrics[
        "num_qubits"
    ] == 2

    assert 2 <= result.output_metrics[
        "num_qubits"
    ] <= 4

    assert len(
        result.provenance.compilation.final_layout
    ) == 2

    assert_allowed_cx_edges(
        result.compiled_circuit,
        topology,
    )


def test_directed_topology_compilation():
    topology = CouplingTopology(
        num_qubits=2,
        edges=((0, 1),),
    )

    circuit = QuantumCircuit(2)
    circuit.cx(1, 0)

    result = profile_circuit(
        circuit,
        CompilationConfig(
            optimization_level=0,
            topology=topology,
            initial_layout=(0, 1),
        ),
    )

    assert_allowed_cx_edges(
        result.compiled_circuit,
        topology,
    )


def test_circuit_exceeds_topology_capacity():
    with pytest.raises(
        ValueError,
        match="exceeds topology",
    ):
        profile_circuit(
            QuantumCircuit(4),
            CompilationConfig(
                topology=line_topology(3)
            ),
        )


def test_initial_layout_must_map_every_input_qubit():
    with pytest.raises(
        ValueError,
        match="map every input qubit",
    ):
        profile_circuit(
            QuantumCircuit(3),
            CompilationConfig(
                topology=line_topology(),
                initial_layout=(0, 1),
            ),
        )


def test_seeded_topology_reproducibility():
    configuration = CompilationConfig(
        optimization_level=2,
        topology=line_topology(),
        seed_transpiler=42,
    )

    circuit = make_nonlocal_circuit()

    first = profile_circuit(
        circuit, configuration
    )

    second = profile_circuit(
        circuit, configuration
    )

    assert first.output_metrics == (
        second.output_metrics
    )

    assert first.compiled_circuit == (
        second.compiled_circuit
    )


def test_topology_result_serialization():
    result = profile_circuit(
        make_nonlocal_circuit(),
        CompilationConfig(
            topology=line_topology(),
            initial_layout=(0, 1, 2),
        ),
    )

    data = json.loads(result.to_json())

    assert data == result.to_dict()

    assert data["configuration"][
        "topology"
    ] == line_topology().to_dict()

    assert data["provenance"]["compilation"][
        "initial_layout"
    ] == [0, 1, 2]
