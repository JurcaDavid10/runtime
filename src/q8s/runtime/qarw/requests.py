"""Versioned JSON requests for the unified QARW workflow."""

import json

from dataclasses import dataclass
from pathlib import Path

from .config import CompilationConfig
from .profiling import profile_circuit
from .study import (
    DEFAULT_MAX_CONFIGURATIONS,
    _validate_configurations,
    build_compilation_matrix,
    profile_configurations,
)
from .topology import CouplingTopology


def _validate_object(
    value,
    *,
    name,
    allowed,
    required=(),
):
    if not isinstance(value, dict):
        raise ValueError(
            f"{name} must be a JSON object"
        )

    unknown = set(value) - set(allowed)

    if unknown:
        raise ValueError(
            f"Unknown {name} fields: "
            + ", ".join(sorted(map(str, unknown)))
        )

    missing = set(required) - set(value)

    if missing:
        raise ValueError(
            f"Missing {name} fields: "
            + ", ".join(sorted(missing))
        )


def _parse_topology(value):
    if value is None:
        return None

    _validate_object(
        value,
        name="topology",
        allowed=("num_qubits", "edges"),
        required=("num_qubits", "edges"),
    )

    return CouplingTopology(
        num_qubits=value["num_qubits"],
        edges=value["edges"],
    )


def parse_compilation_configuration(value):
    """Parse one configuration through existing validators."""

    _validate_object(
        value,
        name="compilation configuration",
        allowed=(
            "optimization_level",
            "basis_gates",
            "seed_transpiler",
            "top_n",
            "topology",
            "initial_layout",
        ),
    )

    arguments = dict(value)

    if "topology" in arguments:
        arguments["topology"] = _parse_topology(
            arguments["topology"]
        )

    return CompilationConfig(**arguments)


@dataclass(frozen=True)
class ProfilingRequest:
    """A validated single-profile or multi-profile request."""

    kind: str
    configurations: tuple[CompilationConfig, ...]
    max_configurations: int = DEFAULT_MAX_CONFIGURATIONS
    on_error: str = "raise"

    def __post_init__(self):
        if self.kind not in ("profile", "study"):
            raise ValueError(
                "kind must be 'profile' or 'study'"
            )

        if self.on_error not in ("raise", "record"):
            raise ValueError(
                "on_error must be 'raise' or 'record'"
            )

        configurations, _ = _validate_configurations(
            self.configurations,
            self.max_configurations,
        )

        object.__setattr__(
            self,
            "configurations",
            configurations,
        )

        if self.kind == "profile":
            if len(configurations) != 1:
                raise ValueError(
                    "A profile request requires exactly "
                    "one configuration"
                )

            if self.on_error != "raise":
                raise ValueError(
                    "A profile request must propagate errors"
                )

            if (
                self.max_configurations
                != DEFAULT_MAX_CONFIGURATIONS
            ):
                raise ValueError(
                    "max_configurations applies to studies"
                )

    def to_dict(self) -> dict:
        if self.kind == "profile":
            return {
                "schema_version": 1,
                "kind": "profile",
                "configuration": (
                    self.configurations[0].to_dict()
                ),
            }

        return {
            "schema_version": 1,
            "kind": "study",
            "max_configurations": self.max_configurations,
            "on_error": self.on_error,
            "configurations": [
                configuration.to_dict()
                for configuration in self.configurations
            ],
        }


def parse_profiling_request(value):
    """Parse and validate a versioned profiling request."""

    if not isinstance(value, dict):
        raise ValueError(
            "Profiling request must be a JSON object"
        )

    schema_version = value.get("schema_version")

    if (
        type(schema_version) is not int
        or schema_version != 1
    ):
        raise ValueError(
            "Unsupported or missing schema_version"
        )

    kind = value.get("kind")

    if kind == "profile":
        _validate_object(
            value,
            name="profile request",
            allowed=(
                "schema_version",
                "kind",
                "configuration",
            ),
            required=("configuration",),
        )

        configuration = parse_compilation_configuration(
            value["configuration"]
        )

        return ProfilingRequest(
            kind="profile",
            configurations=(configuration,),
        )

    if kind != "study":
        raise ValueError(
            "kind must be 'profile' or 'study'"
        )

    _validate_object(
        value,
        name="study request",
        allowed=(
            "schema_version",
            "kind",
            "matrix",
            "configurations",
            "max_configurations",
            "on_error",
        ),
    )

    has_matrix = "matrix" in value

    has_configurations = "configurations" in value

    if has_matrix == has_configurations:
        raise ValueError(
            "A study requires exactly one of "
            "'matrix' or 'configurations'"
        )

    limit = value.get(
        "max_configurations",
        DEFAULT_MAX_CONFIGURATIONS,
    )

    on_error = value.get("on_error", "raise")

    if on_error not in ("raise", "record"):
        raise ValueError(
            "on_error must be 'raise' or 'record'"
        )

    if has_matrix:
        matrix = value["matrix"]

        _validate_object(
            matrix,
            name="compilation matrix",
            allowed=(
                "optimization_levels",
                "basis_gate_sets",
                "topologies",
                "seeds",
                "top_n",
            ),
        )

        arguments = dict(matrix)

        if "topologies" in arguments:
            topologies = arguments["topologies"]

            if not isinstance(
                topologies, (list, tuple)
            ):
                raise ValueError(
                    "topologies must be a list"
                )

            arguments["topologies"] = tuple(
                _parse_topology(topology)
                for topology in topologies
            )

        configurations = build_compilation_matrix(
            **arguments,
            max_configurations=limit,
        )

    else:
        entries = value["configurations"]

        if not isinstance(entries, (list, tuple)):
            raise ValueError(
                "configurations must be a list"
            )

        configurations = tuple(
            parse_compilation_configuration(entry)
            for entry in entries
        )

    return ProfilingRequest(
        kind="study",
        configurations=configurations,
        max_configurations=limit,
        on_error=on_error,
    )


def _unique_json_object(pairs):
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValueError(
                f"Duplicate JSON field: {key}"
            )

        result[key] = value

    return result


def _reject_json_constant(value):
    raise ValueError(
        f"Nonfinite JSON value is not permitted: {value}"
    )


def load_profiling_request(path):
    """Load a strict JSON profiling request from a local file."""

    data = json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=_unique_json_object,
        parse_constant=_reject_json_constant,
    )

    return parse_profiling_request(data)


def run_profiling_request(circuit, request):
    """Run a validated request through the existing QARW API."""

    if not isinstance(request, ProfilingRequest):
        raise TypeError(
            "Expected a ProfilingRequest"
        )

    if request.kind == "profile":
        return profile_circuit(
            circuit,
            request.configurations[0],
        )

    return profile_configurations(
        circuit,
        request.configurations,
        max_configurations=request.max_configurations,
        on_error=request.on_error,
    )
