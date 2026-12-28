"""Local quantum circuit input loading with file provenance."""

from __future__ import annotations

import hashlib

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from qiskit.circuit import QuantumCircuit


@dataclass(frozen=True)
class CircuitInput:
    """One loaded circuit and its source file metadata."""

    filename: str
    format: str
    sha256: str
    byte_count: int
    circuit: QuantumCircuit

    def to_dict(self) -> dict:
        return {
            "filename": self.filename,
            "format": self.format,
            "sha256": self.sha256,
            "byte_count": self.byte_count,
        }


def load_circuit(path) -> CircuitInput:
    """Load exactly one circuit from an OpenQASM 2 or QPY file."""

    from qiskit import qasm2, qpy
    from qiskit.circuit import QuantumCircuit

    path = Path(path)

    suffix = path.suffix.lower()

    formats = {
        ".qasm": "openqasm2",
        ".qpy": "qpy",
    }

    if suffix not in formats:
        raise ValueError(
            f"Unsupported circuit extension: {suffix}"
        )

    if not path.is_file():
        raise FileNotFoundError(
            f"Circuit file does not exist: {path}"
        )

    payload = path.read_bytes()

    if not payload:
        raise ValueError(
            "Circuit input file is empty"
        )

    try:
        if suffix == ".qasm":
            circuit = qasm2.loads(
                payload.decode("utf-8"),
                include_path=(),
            )

        else:
            circuits = qpy.load(
                BytesIO(payload)
            )

            if len(circuits) != 1:
                raise ValueError(
                    "QPY input must contain exactly one circuit"
                )

            circuit = circuits[0]

    except MemoryError:
        raise

    except Exception as error:
        raise ValueError(
            f"Unable to load {formats[suffix]} circuit: "
            f"{error}"
        ) from error

    if not isinstance(circuit, QuantumCircuit):
        raise ValueError(
            "Loaded object is not a QuantumCircuit"
        )

    return CircuitInput(
        filename=path.name,
        format=formats[suffix],
        sha256=hashlib.sha256(payload).hexdigest(),
        byte_count=len(payload),
        circuit=circuit,
    )
