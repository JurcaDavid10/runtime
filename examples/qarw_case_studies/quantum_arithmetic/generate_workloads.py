"""Generate verified modular arithmetic case study circuits."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from qiskit import qpy

from arithmetic_validation import simulate_monomial
from parameterized_modular_arithmetic import build_modular_adder

from .exact_mcx_synthesis import prepare_exact_mcx_circuit


MODULUS = 17


def build_workloads():
    """Construct comparable exact reversible arithmetic workloads."""

    source = build_modular_adder(
        MODULUS,
        architecture="exact_mcx",
    )

    source.name = "modular_adder_17_exact_mcx"

    exact_chain = prepare_exact_mcx_circuit(source)

    clean_rccx = build_modular_adder(
        MODULUS,
        architecture="clean_rccx",
    )

    clean_rccx.name = "modular_adder_17_clean_rccx"

    return {
        "exact_ccx_chain": (source, exact_chain),
        "clean_rccx": (clean_rccx, clean_rccx),
    }


def verify_preparation(source, prepared):
    """Exhaustively check basis-state and phase preservation."""

    if source.num_qubits > 16:
        raise ValueError(
            "Exhaustive verification limited to 16 source qubits"
        )

    inputs = np.arange(
        1 << source.num_qubits,
        dtype=np.int64,
    ).astype(object)

    expected_outputs, expected_phases = simulate_monomial(
        source,
        inputs,
    )

    actual_outputs, actual_phases = simulate_monomial(
        prepared,
        inputs,
    )

    np.testing.assert_array_equal(
        actual_outputs,
        expected_outputs,
    )

    np.testing.assert_allclose(
        actual_phases,
        expected_phases,
        atol=1e-10,
        rtol=0,
    )

    return len(inputs)


def save_qpy(circuit, path):
    with path.open("xb") as handle:
        qpy.dump(circuit, handle)

    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_workloads(output_dir):
    output_dir = Path(output_dir)
    workloads = build_workloads()

    for architecture, (source, prepared) in workloads.items():
        directory = output_dir / architecture
        directory.mkdir(parents=True, exist_ok=True)

        transformed = source is not prepared

        verified_inputs = (
            verify_preparation(source, prepared)
            if transformed
            else None
        )

        source_path = directory / "source_workload.qpy"

        source_sha256 = save_qpy(
            source,
            source_path,
        )

        workload_path = directory / "workload.qpy"

        if transformed:
            workload_sha256 = save_qpy(
                prepared,
                workload_path,
            )

        else:
            with workload_path.open("xb") as handle:
                handle.write(source_path.read_bytes())

            workload_sha256 = source_sha256

        metadata = {
            "modulus": MODULUS,
            "architecture": architecture,
            "source_qubits": source.num_qubits,
            "prepared_qubits": prepared.num_qubits,
            "additional_clean_ancillas": (
                prepared.num_qubits - source.num_qubits
            ),
            "source_operations": dict(source.count_ops()),
            "prepared_operations": dict(prepared.count_ops()),
            "source_sha256": source_sha256,
            "workload_sha256": workload_sha256,
            "external_exact_preparation_performed": transformed,
            "verified_basis_inputs": verified_inputs,
            "approximation_performed": False,
        }

        with (directory / "preparation.json").open(
            "x",
            encoding="utf-8",
        ) as handle:
            json.dump(metadata, handle, indent=2)
            handle.write("\n")

        print(json.dumps(metadata, indent=2))

        if transformed:
            print(
                f"PASS: {verified_inputs} basis inputs "
                "and phases verified."
            )

    return workloads


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
    )

    args = parser.parse_args()
    generate_workloads(args.output_dir)


if __name__ == "__main__":
    main()
