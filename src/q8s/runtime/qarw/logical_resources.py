"""Unified logical fault-tolerant resource estimation."""

from __future__ import annotations

import json

from copy import deepcopy
from dataclasses import asdict, dataclass

import qiskit

from qiskit.circuit import Barrier, QuantumCircuit

from qiskit.circuit.library import (
    IGate,
    XGate,
    YGate,
    ZGate,
    HGate,
    SGate,
    SdgGate,
    SXGate,
    SXdgGate,
    CXGate,
    CYGate,
    CZGate,
    SwapGate,
    ECRGate,
    DCXGate,
    TGate,
    TdgGate,
)

from q8s.runtime.qprov.fault_tolerant_resources import (
    CLIFFORD_GATES,
    T_GATES,
    UNSUPPORTED_ROTATIONS,
    FaultTolerantResources,
    estimate_fault_tolerant_resources,
)


_PRIMITIVE_TYPES = {
    "id": IGate,
    "x": XGate,
    "y": YGate,
    "z": ZGate,
    "h": HGate,
    "s": SGate,
    "sdg": SdgGate,
    "sx": SXGate,
    "sxdg": SXdgGate,
    "cx": CXGate,
    "cy": CYGate,
    "cz": CZGate,
    "swap": SwapGate,
    "ecr": ECRGate,
    "dcx": DCXGate,
    "t": TGate,
    "tdg": TdgGate,
}


@dataclass(frozen=True)
class LogicalResourceConfig:
    """Configuration for exact logical resource estimation."""

    max_decomposition_levels: int = 32

    def __post_init__(self):
        if (
            type(self.max_decomposition_levels) is not int
            or not 1 <= self.max_decomposition_levels <= 128
        ):
            raise ValueError(
                "max_decomposition_levels must be "
                "an integer between 1 and 128"
            )

    def to_dict(self) -> dict:
        return {
            "max_decomposition_levels": (
                self.max_decomposition_levels
            ),
        }


@dataclass(frozen=True)
class LogicalResourceResult:
    """Logical resource estimate for the provided circuit."""

    configuration: LogicalResourceConfig
    input_metrics: dict
    resources: FaultTolerantResources

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "analysis_kind": (
                "logical_fault_tolerant_resource_estimate"
            ),
            "resource_level": "logical",
            "circuit_scope": "provided_circuit",
            "configuration": self.configuration.to_dict(),
            "input_metrics": deepcopy(self.input_metrics),
            "resources": asdict(self.resources),
            "methodology": {
                "model_id": (
                    "exact_recursive_clifford_t_v1"
                ),
                "qiskit_version": qiskit.__version__,
                "decomposition_method": (
                    self.resources.decomposition_method
                ),
                "t_depth_definition": (
                    "dependency_aware_ordered_t_layers"
                ),
                "magic_state_policy": "one_state_per_t_gate",
                "logical_qubit_policy": (
                    "all_allocated_circuit_qubits"
                ),
                "transpilation_performed": False,
                "approximation_performed": False,
                "execution_performed": False,
                "physical_estimation_performed": False,
            },
            "limitations": [
                (
                    "Only supported exact Clifford+T primitives "
                    "and recursively expandable definitions "
                    "are admitted."
                ),
                (
                    "T-depth is dependency-aware and is not "
                    "globally optimized."
                ),
                (
                    "Logical qubit counts include all allocated "
                    "circuit qubits."
                ),
                (
                    "Magic states represent logical demand, "
                    "not physical factory requirements."
                ),
                (
                    "No arbitrary rotation synthesis or "
                    "approximation is performed."
                ),
                (
                    "Supplied composite gate definitions are "
                    "treated as their declared implementations."
                ),
                (
                    "The estimate contains no physical hardware "
                    "or runtime prediction."
                ),
            ],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(
            self.to_dict(),
            indent=indent,
            sort_keys=True,
            allow_nan=False,
        )


def _validate_exact_circuit(
    circuit: QuantumCircuit,
    configuration: LogicalResourceConfig,
) -> None:
    """
    Validate operation semantics before invoking the existing
    name-based logical resource estimator.
    """

    primitive_names = CLIFFORD_GATES | T_GATES

    def visit(operation, level: int) -> None:
        name = operation.name

        if (
            getattr(operation, "condition", None) is not None
            or operation.num_clbits != 0
        ):
            raise ValueError(
                f"Classically dependent operation '{name}' "
                "is not supported"
            )

        if name == "barrier":
            if operation.base_class is not Barrier:
                raise ValueError(
                    "Operation named 'barrier' is not "
                    "a standard Qiskit barrier"
                )
            return

        if name in primitive_names:
            expected_type = _PRIMITIVE_TYPES.get(name)

            if (
                expected_type is None
                or operation.base_class is not expected_type
            ):
                raise ValueError(
                    f"Operation '{name}' is not the expected "
                    "standard Qiskit primitive"
                )

            return

        if name in UNSUPPORTED_ROTATIONS:
            raise ValueError(
                f"Gate '{name}' is not an exact supported "
                "Clifford+T primitive. "
                "Explicit external synthesis is required."
            )

        if name in {
            "measure",
            "reset",
            "initialize",
            "delay",
        }:
            raise ValueError(
                f"Operation '{name}' is not supported "
                "by static logical resource estimation"
            )

        if level >= configuration.max_decomposition_levels:
            raise ValueError(
                f"Decomposition limit reached at gate '{name}'"
            )

        definition = operation.definition

        if (
            not isinstance(definition, QuantumCircuit)
            or not definition.data
        ):
            raise ValueError(
                f"Gate '{name}' has no usable exact "
                "Clifford+T definition"
            )

        if definition.num_qubits != operation.num_qubits:
            raise ValueError(
                f"Qubit mapping mismatch for gate '{name}'"
            )

        if definition.num_parameters:
            raise ValueError(
                f"Gate '{name}' contains unbound parameters"
            )

        for instruction in definition.data:
            if instruction.clbits:
                raise ValueError(
                    f"Gate '{name}' uses classical bits"
                )

            visit(
                instruction.operation,
                level + 1,
            )

    if circuit.num_parameters:
        raise ValueError(
            "Circuit contains unbound parameters"
        )

    for instruction in circuit.data:
        if instruction.clbits:
            raise ValueError(
                "Classical-bit instructions are not supported"
            )

        visit(
            instruction.operation,
            level=0,
        )


def estimate_logical_resources(
    circuit: QuantumCircuit,
    configuration: LogicalResourceConfig | None = None,
) -> LogicalResourceResult:
    """
    Estimate logical resources of a provided quantum circuit.

    The circuit is not transpiled or executed. Supported
    operations are validated before the existing exact
    Clifford+T estimator is invoked.
    """

    if not isinstance(circuit, QuantumCircuit):
        raise TypeError(
            "circuit must be a qiskit.QuantumCircuit"
        )

    if configuration is None:
        configuration = LogicalResourceConfig()

    if not isinstance(
        configuration,
        LogicalResourceConfig,
    ):
        raise TypeError(
            "configuration must be a LogicalResourceConfig"
        )

    if circuit.num_qubits < 1:
        raise ValueError(
            "Circuit must contain at least one qubit"
        )

    source = circuit.copy()

    _validate_exact_circuit(
        source,
        configuration,
    )

    resources = estimate_fault_tolerant_resources(
        source,
        max_decomposition_levels=(
            configuration.max_decomposition_levels
        ),
    )

    input_metrics = {
        "num_qubits": source.num_qubits,
        "num_clbits": source.num_clbits,
        "operation_count": len(source.data),
        "operation_counts": dict(
            sorted(source.count_ops().items())
        ),
    }

    return LogicalResourceResult(
        configuration=configuration,
        input_metrics=input_metrics,
        resources=resources,
    )
