"""Validation of local circuit input loading and provenance."""

import hashlib

import pytest

from qiskit import QuantumCircuit, qpy

from q8s.runtime.qarw import (
    CircuitInput,
    load_circuit,
)


QASM = (
    'OPENQASM 2.0;\n'
    'include "qelib1.inc";\n'
    'qreg q[2];\n'
    'h q[0];\n'
    'cx q[0],q[1];\n'
)


def make_circuit():
    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.cx(0, 1)
    return circuit


def test_openqasm2_loading(tmp_path):
    path = tmp_path / "circuit.qasm"

    path.write_text(
        QASM,
        encoding="utf-8",
    )

    result = load_circuit(path)

    assert isinstance(result, CircuitInput)

    assert result.format == "openqasm2"

    assert result.circuit.num_qubits == 2

    assert dict(result.circuit.count_ops()) == {
        "h": 1,
        "cx": 1,
    }


def test_input_file_provenance(tmp_path):
    path = tmp_path / "source.qasm"

    payload = QASM.encode("utf-8")

    path.write_bytes(payload)

    result = load_circuit(path)

    assert result.to_dict() == {
        "filename": "source.qasm",
        "format": "openqasm2",
        "sha256": hashlib.sha256(
            payload
        ).hexdigest(),
        "byte_count": len(payload),
    }


def test_qpy_loading(tmp_path):
    path = tmp_path / "circuit.qpy"

    original = make_circuit()

    with path.open("wb") as handle:
        qpy.dump(original, handle)

    result = load_circuit(path)

    assert result.format == "qpy"

    assert result.circuit == original

    assert result.sha256 == hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def test_qpy_rejects_multiple_circuits(tmp_path):
    path = tmp_path / "multiple.qpy"

    with path.open("wb") as handle:
        qpy.dump(
            [make_circuit(), make_circuit()],
            handle,
        )

    with pytest.raises(
        ValueError,
        match="exactly one circuit",
    ):
        load_circuit(path)


def test_unsupported_extension(tmp_path):
    path = tmp_path / "circuit.txt"

    path.write_text(QASM)

    with pytest.raises(
        ValueError,
        match="Unsupported circuit extension",
    ):
        load_circuit(path)


def test_missing_circuit_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_circuit(
            tmp_path / "missing.qasm"
        )


def test_empty_input_file(tmp_path):
    path = tmp_path / "empty.qasm"

    path.write_bytes(b"")

    with pytest.raises(
        ValueError,
        match="empty",
    ):
        load_circuit(path)


def test_invalid_qasm(tmp_path):
    path = tmp_path / "invalid.qasm"

    path.write_text("invalid circuit")

    with pytest.raises(
        ValueError,
        match="Unable to load",
    ):
        load_circuit(path)


def test_invalid_qpy(tmp_path):
    path = tmp_path / "invalid.qpy"

    path.write_bytes(b"invalid QPY")

    with pytest.raises(
        ValueError,
        match="Unable to load",
    ):
        load_circuit(path)


def test_external_include_not_enabled(tmp_path):
    library = tmp_path / "custom.inc"

    library.write_text(
        "gate custom_h a { h a; }"
    )

    path = tmp_path / "external.qasm"

    path.write_text(
        'OPENQASM 2.0;\n'
        'include "qelib1.inc";\n'
        'include "custom.inc";\n'
        'qreg q[1];\n'
        'custom_h q[0];\n'
    )

    with pytest.raises(
        ValueError,
        match="Unable to load",
    ):
        load_circuit(path)
