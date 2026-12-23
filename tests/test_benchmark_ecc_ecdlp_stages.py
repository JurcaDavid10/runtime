"""Validation of lightweight ECDLP resource profiling."""

import hashlib
import json

import qiskit
import pytest

from qiskit import QuantumCircuit

from ecc_ecdlp_circuit import ECDLPRegisterLayout

from benchmark_ecc_ecdlp_stages import (
    ARCHITECTURES,
    ARCHITECTURE_WIDTHS,
    WIDTHS,
    CONSTRUCTION_FILE,
    REPORT_MANIFEST,
    make_stages,
    source_metrics,
    compiler_metrics,
    compose_source_profile,
    read_verified_construction,
    run_study,
)


# ============================================================
# STAGE METRICS
# ============================================================

@pytest.mark.parametrize(
    "architecture",
    ARCHITECTURES,
)
def test_full_width_stage_resources(architecture):

    layout = ECDLPRegisterLayout(
        ARCHITECTURE_WIDTHS[architecture],
    )

    stages = make_stages(layout)

    assert stages["preparation"].size() == 11

    assert stages["fourier"].size() == 34

    assert stages["measurement"].size() == 10

    assert stages["measurement"].num_clbits == 10

    assert all(
        circuit.num_qubits == layout.total_qubits
        for circuit in stages.values()
    )


@pytest.mark.parametrize("level", [0, 2])
def test_compiler_stage_metrics(level):

    layout = ECDLPRegisterLayout(74)

    circuit = make_stages(layout)["fourier"]

    metrics = compiler_metrics(
        circuit,
        level,
    )

    assert metrics["compiled_qubits"] == 84

    assert set(metrics["compiled_gate_counts"]) <= {
        "u", "cx",
    }

    assert metrics["compiled_operations"] == (
        metrics["cx_count"] + metrics["u_count"]
    )

    assert metrics["transpilation_seconds"] >= 0


# ============================================================
# COMPOSITION AGAINST DIRECT COMPACT CIRCUITS
# ============================================================

@pytest.mark.parametrize(
    "k_bits, ell_bits",
    [(1, 1), (2, 3), (5, 5)],
)
def test_source_composition(k_bits, ell_bits):

    layout = ECDLPRegisterLayout(
        arithmetic_width=11,
        k_bits=k_bits,
        ell_bits=ell_bits,
    )

    stages = make_stages(layout)

    oracle = QuantumCircuit(layout.total_qubits)

    for q in layout.k_qubits + layout.ell_qubits:

        oracle.cx(q, 0)
        oracle.cx(q, 1)

    oracle_metrics = {
        **source_metrics(oracle),
        "k_bits": k_bits,
        "ell_bits": ell_bits,
    }

    result = compose_source_profile(
        oracle_metrics,
        {
            name: source_metrics(circuit)
            for name, circuit in stages.items()
        },
    )

    unitary = stages["preparation"].copy()

    unitary.compose(oracle, inplace=True)

    unitary.compose(
        stages["fourier"],
        inplace=True,
    )

    assert result["unitary_source_operations"] == (
        unitary.size()
    )

    assert result["unitary_source_gate_counts"] == (
        dict(unitary.count_ops())
    )

    assert (
        result["unitary_depth_lower_bound"]
        <= unitary.depth()
        <= result["unitary_depth_upper_bound"]
    )

    measured = QuantumCircuit(
        layout.total_qubits,
        k_bits + ell_bits,
    )

    measured.compose(unitary, inplace=True)

    measured.compose(
        stages["measurement"],
        inplace=True,
    )

    assert result["measured_source_operations"] == (
        measured.size()
    )

    assert result["measured_source_gate_counts"] == (
        dict(measured.count_ops())
    )

    assert (
        result["measured_depth_lower_bound"]
        <= measured.depth()
        <= result["measured_depth_upper_bound"]
    )


# ============================================================
# PROVENANCE AND DATASET VALIDATION
# ============================================================

def make_reference_rows():

    return [
        {
            "job_id": f"{arch}_k{width}_ell{width}",
            "architecture": arch,
            "k_bits": width,
            "ell_bits": width,
            "total_scalar_bits": 2 * width,
            "field_modulus": 17,
            "curve_order": 19,
            "base_g": [5, 1],
            "base_q": [0, 6],
            "point_bits": 11,
            "qiskit_version": qiskit.__version__,
            "source_qubits": (
                ARCHITECTURE_WIDTHS[arch]
                + 2 * width
            ),
            "source_depth": 10,
            "source_operations": 20,
            "source_gate_counts": {"x": 20},
        }
        for arch in ARCHITECTURES
        for width in WIDTHS
    ]


def write_reference(root, rows):

    path = root / CONSTRUCTION_FILE

    path.parent.mkdir(parents=True)

    raw = json.dumps(rows).encode()

    path.write_bytes(raw)

    manifest = root / REPORT_MANIFEST

    manifest.parent.mkdir(parents=True)

    manifest.write_text(json.dumps({
        "input_sha256": {
            CONSTRUCTION_FILE: hashlib.sha256(raw).hexdigest(),
        },
    }))


def test_verified_construction(tmp_path):

    write_reference(
        tmp_path,
        make_reference_rows(),
    )

    rows, hashes = read_verified_construction(
        tmp_path,
    )

    assert len(rows) == 10

    assert len(hashes) == 2


def test_modified_construction_rejected(tmp_path):

    write_reference(
        tmp_path,
        make_reference_rows(),
    )

    path = tmp_path / CONSTRUCTION_FILE

    path.write_text(
        path.read_text() + "\n"
    )

    with pytest.raises(ValueError):

        read_verified_construction(tmp_path)


def test_missing_configuration_rejected(tmp_path):

    write_reference(
        tmp_path,
        make_reference_rows()[:-1],
    )

    with pytest.raises(ValueError):

        read_verified_construction(tmp_path)


def test_existing_output_directory_rejected(tmp_path):

    with pytest.raises(FileExistsError):

        run_study(
            reference_root=tmp_path,
            output_dir=tmp_path,
        )
