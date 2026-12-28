"""Bounded multi-configuration QARW compiler profiling studies."""

from __future__ import annotations

import hashlib
import json

from copy import deepcopy
from dataclasses import dataclass
from itertools import product
from math import prod
from uuid import uuid4

from .config import CompilationConfig
from .profiling import profile_circuit


DEFAULT_MAX_CONFIGURATIONS = 64


def _digest(value) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")

    return hashlib.sha256(payload).hexdigest()


def compilation_configuration_id(
    configuration: CompilationConfig,
) -> str:
    """Return a deterministic configuration identity."""

    if not isinstance(
        configuration, CompilationConfig
    ):
        raise TypeError(
            "Expected a CompilationConfig"
        )

    return _digest({
        "schema_version": 1,
        "configuration": configuration.to_dict(),
    })


def _validate_limit(max_configurations):
    if (
        type(max_configurations) is not int
        or max_configurations < 1
    ):
        raise ValueError(
            "max_configurations must be a positive integer"
        )


def _validate_configurations(
    configurations,
    max_configurations,
):
    _validate_limit(max_configurations)

    if not isinstance(
        configurations, (tuple, list)
    ):
        raise TypeError(
            "configurations must be a list or tuple"
        )

    if not configurations:
        raise ValueError(
            "At least one configuration is required"
        )

    if len(configurations) > max_configurations:
        raise ValueError(
            "Study exceeds max_configurations"
        )

    configurations = tuple(configurations)

    identifiers = [
        compilation_configuration_id(configuration)
        for configuration in configurations
    ]

    if len(set(identifiers)) != len(identifiers):
        raise ValueError(
            "Duplicate compiler configurations are not permitted"
        )

    return configurations, identifiers


def _axis(name, values):
    if (
        not isinstance(values, (tuple, list))
        or not values
    ):
        raise ValueError(
            f"{name} must be a nonempty list or tuple"
        )

    return tuple(values)


def build_compilation_matrix(
    *,
    optimization_levels=(0, 1, 2, 3),
    basis_gate_sets=(("u", "cx"),),
    topologies=(None,),
    seeds=(42,),
    top_n=5,
    max_configurations=DEFAULT_MAX_CONFIGURATIONS,
):
    """
    Build a validated Cartesian product of compiler settings.

    Ordering is optimization level, basis, topology and seed.
    """

    _validate_limit(max_configurations)

    axes = (
        _axis(
            "optimization_levels",
            optimization_levels,
        ),
        _axis(
            "basis_gate_sets",
            basis_gate_sets,
        ),
        _axis("topologies", topologies),
        _axis("seeds", seeds),
    )

    configuration_count = prod(
        len(axis)
        for axis in axes
    )

    if configuration_count > max_configurations:
        raise ValueError(
            "Configuration matrix exceeds max_configurations"
        )

    configurations = tuple(
        CompilationConfig(
            optimization_level=level,
            basis_gates=basis,
            topology=topology,
            seed_transpiler=seed,
            top_n=top_n,
        )
        for level, basis, topology, seed
        in product(*axes)
    )

    validated, _ = _validate_configurations(
        configurations,
        max_configurations,
    )

    return validated


@dataclass(frozen=True)
class ProfileStudyResult:
    """Structured results from one compiler profiling study."""

    study_id: str
    configuration_plan_sha256: str
    input_metrics: dict
    runs: tuple[dict, ...]

    @property
    def summary(self) -> dict:
        return {
            "configuration_count": len(self.runs),
            "completed_count": sum(
                run["status"] == "completed"
                for run in self.runs
            ),
            "failed_count": sum(
                run["status"] == "failed"
                for run in self.runs
            ),
        }

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "analysis_kind": "compilation_profile_study",
            "study_id": self.study_id,
            "configuration_plan_sha256": (
                self.configuration_plan_sha256
            ),
            "input_metrics": deepcopy(
                self.input_metrics
            ),
            "summary": self.summary,
            "runs": deepcopy(list(self.runs)),
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(
            self.to_dict(),
            indent=indent,
            sort_keys=True,
            allow_nan=False,
        )


def profile_configurations(
    circuit,
    configurations,
    *,
    max_configurations=DEFAULT_MAX_CONFIGURATIONS,
    on_error="raise",
) -> ProfileStudyResult:
    """
    Profile a circuit under multiple compiler configurations.

    Studies execute sequentially.

    on_error="raise": stop at the first profiling error.
    on_error="record": retain ordinary failures explicitly.

    MemoryError is always propagated.

    The configuration plan identity describes the ordered
    configuration list, not the input circuit or measured results.
    """

    from qiskit.circuit import QuantumCircuit

    from q8s.runtime.mlflow.qiskit.resource_profiler import (
        analyze_circuit,
    )

    if not isinstance(circuit, QuantumCircuit):
        raise TypeError(
            "Expected a Qiskit QuantumCircuit"
        )

    if on_error not in ("raise", "record"):
        raise ValueError(
            "on_error must be 'raise' or 'record'"
        )

    configurations, identifiers = (
        _validate_configurations(
            configurations,
            max_configurations,
        )
    )

    plan_id = _digest({
        "schema_version": 1,
        "configuration_ids": identifiers,
    })

    input_metrics = analyze_circuit(circuit)

    runs = []

    for index, (configuration, identifier) in enumerate(
        zip(configurations, identifiers)
    ):
        row = {
            "configuration_index": index,
            "configuration_id": identifier,
            "configuration": configuration.to_dict(),
            "status": None,
            "profile": None,
            "error": None,
        }

        try:
            result = profile_circuit(
                circuit,
                configuration,
            )

        except MemoryError:
            raise

        except Exception as error:
            if on_error == "raise":
                raise

            row["status"] = "failed"

            row["error"] = {
                "type": type(error).__name__,
                "message": str(error),
            }

        else:
            if result.input_metrics != input_metrics:
                raise RuntimeError(
                    "Input metrics changed during profiling study"
                )

            row["status"] = "completed"
            row["profile"] = result.to_dict()

            del result

        runs.append(row)

    return ProfileStudyResult(
        study_id=str(uuid4()),
        configuration_plan_sha256=plan_id,
        input_metrics=input_metrics,
        runs=tuple(runs),
    )
