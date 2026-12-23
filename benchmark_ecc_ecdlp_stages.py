"""Lightweight stage profiling and source composition for toy ECDLP."""

import argparse
import hashlib
import json

from collections import Counter
from pathlib import Path
from time import perf_counter

import qiskit

from qiskit import transpile

from benchmark_cryptographic_arithmetic import BASIS_GATES

from benchmark_ecc_scalar_multiplication import (
    write_json,
    write_csv,
)

from ecc_ecdlp_circuit import (
    ARCHITECTURES,
    ECDLPRegisterLayout,
    build_ecdlp_preparation,
)

from ecc_ecdlp_fourier import build_ecdlp_fourier_stage

from ecc_ecdlp_sampling import build_ecdlp_measurement_stage


WIDTHS = (1, 2, 3, 4, 5)
LEVELS = (0, 2)
SEED = 42

ARCHITECTURE_WIDTHS = {
    "baseline": 74,
    "optimized_rccx": 77,
}

REFERENCE_ROOT = Path(
    "benchmark_outputs/ecc_double_scalar_multiplication"
)

CONSTRUCTION_FILE = (
    "consolidated_construction/construction_resources.json"
)

REPORT_MANIFEST = (
    "comparison_reports/report_manifest.json"
)

OUTPUT_ROOT = Path(
    "benchmark_outputs/ecc_ecdlp/stage_resources"
)


def sha256_file(path):

    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


# ============================================================
# VALIDATED ARITHMETIC RESOURCE INPUT
# ============================================================

def validate_histogram(counts, operations):

    if (
        not isinstance(counts, dict)
        or type(operations) is not int
        or operations < 0
        or any(
            type(value) is not int or value < 0
            for value in counts.values()
        )
        or sum(counts.values()) != operations
    ):

        raise ValueError("Invalid source-operation histogram.")


def validate_construction_rows(rows):

    if not isinstance(rows, list):

        raise ValueError("Expected construction resource rows.")

    indexed = {}

    expected = {
        (architecture, width, width)
        for architecture in ARCHITECTURES
        for width in WIDTHS
    }

    for row in rows:

        architecture = row["architecture"]

        k_bits = row["k_bits"]
        ell_bits = row["ell_bits"]

        key = (architecture, k_bits, ell_bits)

        if key not in expected or key in indexed:

            raise ValueError(
                f"Unexpected or duplicate configuration: {key}"
            )

        if row["job_id"] != (
            f"{architecture}_k{k_bits}_ell{ell_bits}"
        ):

            raise ValueError("Construction job identifier mismatch.")

        if (
            row["field_modulus"] != 17
            or row["curve_order"] != 19
            or row["base_g"] != [5, 1]
            or row["base_q"] != [0, 6]
            or row["point_bits"] != 11
            or row["total_scalar_bits"] != k_bits + ell_bits
        ):

            raise ValueError("Incompatible ECC configuration.")

        expected_qubits = (
            ARCHITECTURE_WIDTHS[architecture]
            + k_bits
            + ell_bits
        )

        if row["source_qubits"] != expected_qubits:

            raise ValueError("Arithmetic qubit count mismatch.")

        if row["qiskit_version"] != qiskit.__version__:

            raise ValueError("Qiskit version mismatch.")

        if (
            type(row["source_depth"]) is not int
            or not 1 <= row["source_depth"] <= row["source_operations"]
        ):

            raise ValueError("Invalid arithmetic source depth.")

        validate_histogram(
            row["source_gate_counts"],
            row["source_operations"],
        )

        indexed[key] = row

    if set(indexed) != expected:

        raise ValueError("Incomplete construction configuration matrix.")

    return indexed


def read_verified_construction(root):

    root = Path(root)

    manifest_path = root / REPORT_MANIFEST

    manifest_raw = manifest_path.read_bytes()
    manifest = json.loads(manifest_raw)

    construction_path = root / CONSTRUCTION_FILE

    raw = construction_path.read_bytes()

    actual = hashlib.sha256(raw).hexdigest()

    expected = manifest["input_sha256"].get(
        CONSTRUCTION_FILE,
    )

    if actual != expected:

        raise ValueError(
            "Construction dataset disagrees with report manifest."
        )

    rows = json.loads(raw)

    hashes = {
        CONSTRUCTION_FILE: actual,
        REPORT_MANIFEST: hashlib.sha256(
            manifest_raw
        ).hexdigest(),
    }

    return validate_construction_rows(rows), hashes


# ============================================================
# LIGHTWEIGHT STAGE PROFILING
# ============================================================

def make_stages(layout):

    return {
        "preparation": build_ecdlp_preparation(layout),
        "fourier": build_ecdlp_fourier_stage(layout),
        "measurement": build_ecdlp_measurement_stage(layout),
    }


def source_metrics(circuit):

    return {
        "source_qubits": circuit.num_qubits,
        "source_clbits": circuit.num_clbits,
        "source_depth": circuit.depth(),
        "source_operations": circuit.size(),
        "source_gate_counts": dict(
            sorted(circuit.count_ops().items())
        ),
    }


def compiler_metrics(
    circuit,
    level,
    seed=SEED,
):

    if circuit.num_clbits:

        raise ValueError(
            "Compiler stage profiling expects unitary circuits."
        )

    start = perf_counter()

    compiled = transpile(
        circuit,
        basis_gates=BASIS_GATES,
        optimization_level=level,
        seed_transpiler=seed,
    )

    elapsed = perf_counter() - start

    counts = dict(
        sorted(compiled.count_ops().items())
    )

    if set(counts) - set(BASIS_GATES):

        raise ValueError("Unexpected compiled basis operation.")

    validate_histogram(
        counts,
        compiled.size(),
    )

    if compiled.num_qubits != circuit.num_qubits:

        raise ValueError("Unexpected compiled circuit width.")

    return {
        "compiled_qubits": compiled.num_qubits,
        "compiled_depth": compiled.depth(),
        "compiled_operations": compiled.size(),
        "compiled_gate_counts": counts,
        "cx_count": counts.get("cx", 0),
        "u_count": counts.get("u", 0),
        "transpilation_seconds": elapsed,
    }


# ============================================================
# SOURCE RESOURCE COMPOSITION
# ============================================================

def compose_source_profile(
    oracle,
    stages,
):
    """Exact source counts and rigorous depth bounds.

    The arithmetic oracle is represented by its measured resource
    metadata. No complete ECDLP circuit is constructed.
    """

    if set(stages) != {
        "preparation",
        "fourier",
        "measurement",
    }:

        raise ValueError("Incomplete ECDLP stage set.")

    width = oracle["source_qubits"]

    for stage in stages.values():

        if stage["source_qubits"] != width:

            raise ValueError("Incompatible stage qubit count.")

        validate_histogram(
            stage["source_gate_counts"],
            stage["source_operations"],
        )

    validate_histogram(
        oracle["source_gate_counts"],
        oracle["source_operations"],
    )

    preparation = stages["preparation"]
    fourier = stages["fourier"]
    measurement = stages["measurement"]

    if preparation["source_clbits"] or fourier["source_clbits"]:

        raise ValueError("Unexpected classical bits in unitary stages.")

    scalar_bits = oracle["k_bits"] + oracle["ell_bits"]

    if (
        measurement["source_clbits"] != scalar_bits
        or measurement["source_gate_counts"] != {
            "measure": scalar_bits,
        }
    ):

        raise ValueError("Invalid scalar measurement stage.")

    unitary_counts = Counter(
        oracle["source_gate_counts"]
    )

    unitary_counts.update(
        preparation["source_gate_counts"]
    )

    unitary_counts.update(
        fourier["source_gate_counts"]
    )

    measured_counts = unitary_counts.copy()

    measured_counts.update(
        measurement["source_gate_counts"]
    )

    depths = [
        oracle["source_depth"],
        preparation["source_depth"],
        fourier["source_depth"],
    ]

    unitary_operations = sum(unitary_counts.values())

    measured_operations = sum(measured_counts.values())

    overhead = (
        preparation["source_operations"]
        + fourier["source_operations"]
    )

    return {
        "oracle_source_operations": oracle["source_operations"],
        "preparation_operations": preparation["source_operations"],
        "fourier_operations": fourier["source_operations"],
        "measurement_operations": measurement["source_operations"],
        "source_qubits": width,
        "source_clbits": measurement["source_clbits"],
        "unitary_source_operations": unitary_operations,
        "measured_source_operations": measured_operations,
        "unitary_source_gate_counts": dict(
            sorted(unitary_counts.items())
        ),
        "measured_source_gate_counts": dict(
            sorted(measured_counts.items())
        ),
        "unitary_depth_lower_bound": max(depths),
        "unitary_depth_upper_bound": sum(depths),
        "measured_depth_lower_bound": max(
            depths + [measurement["source_depth"]]
        ),
        "measured_depth_upper_bound": (
            sum(depths) + measurement["source_depth"]
        ),
        "unitary_overhead_operations": overhead,
        "unitary_overhead_percent": (
            100 * overhead / oracle["source_operations"]
        ),
        "count_method": "exact_additive_composition",
        "depth_method": "lower_and_upper_bounds",
        "full_circuit_constructed": False,
    }


# ============================================================
# BENCHMARK DRIVER
# ============================================================

def profile_study(references):

    source_rows = []
    compiler_rows = []
    composition_rows = []

    for architecture in ARCHITECTURES:

        for width in WIDTHS:

            oracle = references[
                (architecture, width, width)
            ]

            layout = ECDLPRegisterLayout(
                oracle["source_qubits"] - 2 * width,
                width,
                width,
            )

            identifier = {
                "architecture": architecture,
                "k_bits": width,
                "ell_bits": width,
                "total_scalar_bits": 2 * width,
                "qiskit_version": qiskit.__version__,
            }

            stage_profiles = {}

            for name, circuit in make_stages(layout).items():

                metrics = source_metrics(circuit)

                stage_profiles[name] = metrics

                stage_id = (
                    f"{architecture}_k{width}_ell{width}_{name}"
                )

                source_rows.append({
                    "job_id": stage_id,
                    **identifier,
                    "stage": name,
                    "measurement_status": "measured",
                    **metrics,
                })

                if name == "measurement":

                    continue

                for level in LEVELS:

                    compiler_rows.append({
                        "job_id": f"{stage_id}_L{level}_seed{SEED}",
                        **identifier,
                        "stage": name,
                        "optimization_level": level,
                        "seed": SEED,
                        "basis_gates": list(BASIS_GATES),
                        "measurement_status": "measured",
                        "compiler_scope": "standalone_stage",
                        **metrics,
                        **compiler_metrics(
                            circuit,
                            level,
                        ),
                    })

            composition_rows.append({
                "job_id": f"{architecture}_k{width}_ell{width}",
                **identifier,
                "oracle_job_id": oracle["job_id"],
                "measurement_status": "composed_prediction",
                **compose_source_profile(
                    oracle,
                    stage_profiles,
                ),
            })

    return source_rows, compiler_rows, composition_rows


def run_study(
    reference_root=REFERENCE_ROOT,
    output_dir=OUTPUT_ROOT,
):

    output_dir = Path(output_dir)

    if output_dir.exists():

        raise FileExistsError(
            f"Output directory already exists: {output_dir}"
        )

    references, hashes = read_verified_construction(
        reference_root,
    )

    source, compiler, composition = profile_study(
        references,
    )

    output_dir.mkdir(parents=True, exist_ok=False)

    datasets = {
        "source_stage_resources": source,
        "compiler_stage_resources": compiler,
        "source_composition": composition,
    }

    output_hashes = {}

    for name, rows in datasets.items():

        json_path = output_dir / f"{name}.json"
        csv_path = output_dir / f"{name}.csv"

        write_json(json_path, rows)

        write_csv(
            csv_path,
            rows,
            list(rows[0]),
        )

        for path in (json_path, csv_path):

            output_hashes[path.name] = sha256_file(path)

    manifest = {
        "operation": "ecdlp_mod17",
        "stage": "stage_resource_profiling",
        "status": "complete",
        "qiskit_version": qiskit.__version__,
        "basis_gates": list(BASIS_GATES),
        "widths": list(WIDTHS),
        "architectures": list(ARCHITECTURES),
        "optimization_levels": list(LEVELS),
        "seed": SEED,
        "source_stage_count": len(source),
        "compiler_stage_count": len(compiler),
        "source_composition_count": len(composition),
        "full_circuit_constructed": False,
        "cross_stage_compiler_optimization": False,
        "reference_root": str(reference_root),
        "input_sha256": hashes,
        "output_sha256": output_hashes,
    }

    write_json(
        output_dir / "experiment_manifest.json",
        manifest,
    )

    print("Source stages measured:", len(source))
    print("Compiler stages measured:", len(compiler))
    print("Source compositions:", len(composition))
    print("Output directory:", output_dir)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--reference-root",
        type=Path,
        default=REFERENCE_ROOT,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_ROOT,
    )

    args = parser.parse_args()

    run_study(
        args.reference_root,
        args.output_dir,
    )


if __name__ == "__main__":

    main()
