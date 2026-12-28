"""Offline Qiskit circuit profiling through existing QARW APIs."""

from __future__ import annotations

from copy import deepcopy
from importlib.metadata import version
from time import perf_counter
from typing import TYPE_CHECKING
from uuid import uuid4

from q8s.runtime.qprov.compiler_analysis import (
    summarize_compiler_passes,
)

from q8s.runtime.qprov.record import (
    CompilationProvenance,
    QuantumCircuitProvenance,
    QProvRecord,
)

from .config import CompilationConfig
from .results import ProfilingResult

if TYPE_CHECKING:
    from qiskit.circuit import QuantumCircuit


def _resource_deltas(current, previous):
    """Calculate changes relative to the preceding compiler pass."""

    metrics = {
        "delta_depth": "depth",
        "delta_size": "operation_count",
        "delta_two_qubit_gate_count": "two_qubit_gate_count",
        "delta_two_qubit_depth": "two_qubit_depth",
    }

    deltas = {}

    for output_key, input_key in metrics.items():
        before = (
            previous.get(input_key)
            if previous is not None
            else None
        )

        after = current.get(input_key)

        deltas[output_key] = (
            after - before
            if before is not None and after is not None
            else None
        )

    if previous is None:
        deltas["delta_gate_counts"] = None

    else:
        previous_gates = previous["gate_counts"]
        current_gates = current["gate_counts"]

        all_gates = (
            set(previous_gates) | set(current_gates)
        )

        deltas["delta_gate_counts"] = {
            gate: (
                current_gates.get(gate, 0)
                - previous_gates.get(gate, 0)
            )
            for gate in sorted(all_gates)
            if (
                current_gates.get(gate, 0)
                != previous_gates.get(gate, 0)
            )
        }

    return deltas


def profile_circuit(
    circuit: QuantumCircuit,
    configuration: CompilationConfig | None = None,
) -> ProfilingResult:
    """
    Compile and profile one Qiskit quantum circuit.

    This function does not execute the circuit, enable
    autologging or create an MLflow run.
    """

    from qiskit.circuit import QuantumCircuit
    from qiskit.transpiler import (
        generate_preset_pass_manager,
    )

    from q8s.runtime.mlflow.qiskit.resource_profiler import (
        analyze_circuit,
        analyze_dag,
    )

    from q8s.runtime.mlflow.qiskit.transpiler import (
        find_stage_by_id,
        process_staged_pass_manager,
    )

    if not isinstance(circuit, QuantumCircuit):
        raise TypeError(
            "Expected a Qiskit QuantumCircuit"
        )

    if configuration is None:
        configuration = CompilationConfig()

    if not isinstance(
        configuration, CompilationConfig
    ):
        raise TypeError(
            "Expected a CompilationConfig"
        )

    topology = configuration.topology

    if topology is not None:
        if circuit.num_qubits > topology.num_qubits:
            raise ValueError(
                "Circuit exceeds topology qubit capacity"
            )

    if configuration.initial_layout is not None:
        if len(configuration.initial_layout) != circuit.num_qubits:
            raise ValueError(
                "initial_layout must map every input qubit"
            )

    input_metrics = analyze_circuit(circuit)

    compilation = CompilationProvenance(
        compiler="qiskit",
        compiler_version=version("qiskit"),
        optimization_level=(
            configuration.optimization_level
        ),
        seed_transpiler=(
            configuration.seed_transpiler
        ),
        input_depth=input_metrics["depth"],
        input_gate_counts=dict(
            input_metrics["gate_counts"]
        ),
        metadata={
            "basis_gates": list(
                configuration.basis_gates
            ),
            "compilation_scope": (
                "topology_constrained"
                if topology is not None
                else "basis_constrained"
            ),
            "topology": (
                topology.to_dict()
                if topology is not None
                else None
            ),
            "requested_initial_layout": (
                list(configuration.initial_layout)
                if configuration.initial_layout is not None
                else None
            ),
            "duration_scope": (
                "pass_manager_run_with_profiling_callback"
            ),
            "pass_delta_baseline": (
                "previous_recorded_pass"
            ),
        },
    )

    circuit_provenance = QuantumCircuitProvenance(
        circuit_id=str(uuid4()),
        name=circuit.name,
        num_qubits=circuit.num_qubits,
        depth=input_metrics["depth"],
        width=circuit.width(),
        size=input_metrics["operation_count"],
        gate_counts=dict(
            input_metrics["gate_counts"]
        ),
        source="qarw_profile_circuit",
        metadata={
            "resource_profile": deepcopy(
                input_metrics
            ),
        },
    )

    record = QProvRecord(
        circuit=circuit_provenance,
        compilation=compilation,
        metadata={
            "workflow": "qarw_unified_profiling",
            "schema_version": 1,
            "execution_performed": False,
        },
    )

    manager_options = {
        "optimization_level": (
            configuration.optimization_level
        ),
        "basis_gates": list(
            configuration.basis_gates
        ),
        "seed_transpiler": (
            configuration.seed_transpiler
        ),
    }

    if topology is not None:
        from qiskit.transpiler import CouplingMap

        coupling = CouplingMap()

        for index in range(topology.num_qubits):
            coupling.add_physical_qubit(index)

        for source, target in topology.edges:
            coupling.add_edge(source, target)

        manager_options["coupling_map"] = coupling

    if configuration.initial_layout is not None:
        manager_options["initial_layout"] = list(
            configuration.initial_layout
        )

    manager = generate_preset_pass_manager(
        **manager_options
    )

    stage_pass_info = process_staged_pass_manager(
        manager
    )

    previous_profile = None

    def callback(**kwargs):
        nonlocal previous_profile

        dag = kwargs["dag"]
        compiler_pass = kwargs["pass_"]

        current_profile = analyze_dag(dag)

        metadata = {
            "depth": current_profile["depth"],
            "size": current_profile["operation_count"],
            "stage": find_stage_by_id(
                stage_pass_info,
                id(compiler_pass),
            ),
            "resource_profile": current_profile,
        }

        metadata.update(
            _resource_deltas(
                current_profile,
                previous_profile,
            )
        )

        compilation.add_pass(
            pass_name=type(compiler_pass).__name__,
            pass_index=int(kwargs["count"]),
            pass_duration_s=float(kwargs["time"]),
            pass_metadata=metadata,
        )

        previous_profile = current_profile

    start = perf_counter()

    compiled = manager.run(
        circuit.copy(),
        callback=callback,
    )

    compilation.duration_s = (
        perf_counter() - start
    )

    if topology is not None and compiled.layout is not None:
        compilation.initial_layout = list(
            compiled.layout.initial_index_layout(
                filter_ancillas=True
            )
        )

        compilation.final_layout = list(
            compiled.layout.final_index_layout(
                filter_ancillas=True
            )
        )

        compilation.metadata["layout_index_semantics"] = (
            "input_logical_qubit_index_to_physical_wire_index"
        )

    output_metrics = analyze_circuit(compiled)

    compilation.output_depth = (
        output_metrics["depth"]
    )

    compilation.output_gate_counts = dict(
        output_metrics["gate_counts"]
    )

    compilation.metadata["output_resource_profile"] = (
        deepcopy(output_metrics)
    )

    compiler_summary = summarize_compiler_passes(
        compilation.passes,
        top_n=configuration.top_n,
    )

    return ProfilingResult(
        configuration=configuration,
        input_metrics=input_metrics,
        output_metrics=output_metrics,
        compiler_summary=compiler_summary,
        provenance=record,
        compiled_circuit=compiled,
    )
