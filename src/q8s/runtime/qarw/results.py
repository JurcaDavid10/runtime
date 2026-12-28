"""Structured results for the QARW profiling workflow."""

from __future__ import annotations

import json

from copy import deepcopy
from dataclasses import dataclass
from typing import TYPE_CHECKING

from q8s.runtime.qprov.record import QProvRecord

from .config import CompilationConfig

if TYPE_CHECKING:
    from qiskit.circuit import QuantumCircuit


@dataclass(frozen=True)
class ProfilingResult:
    """A completed circuit compilation and profiling result."""

    configuration: CompilationConfig
    input_metrics: dict
    output_metrics: dict
    compiler_summary: dict
    provenance: QProvRecord
    compiled_circuit: QuantumCircuit

    def to_dict(self) -> dict:
        """
        Return a JSON-compatible representation.

        The live compiled circuit is intentionally excluded.
        """

        record = self.provenance.to_dict()

        record["created_at"] = (
            self.provenance.created_at.isoformat()
        )

        return {
            "schema_version": 1,
            "analysis_kind": "circuit_compilation_profile",
            "configuration": self.configuration.to_dict(),
            "input_metrics": deepcopy(
                self.input_metrics
            ),
            "output_metrics": deepcopy(
                self.output_metrics
            ),
            "compiler_summary": deepcopy(
                self.compiler_summary
            ),
            "provenance": record,
        }

    def to_json(self, indent: int = 2) -> str:
        """Serialize the profiling result as JSON."""

        return json.dumps(
            self.to_dict(),
            indent=indent,
            sort_keys=True,
            allow_nan=False,
        )
