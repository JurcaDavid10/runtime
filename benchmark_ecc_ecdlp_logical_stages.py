"""Precision-aware logical resource profiling of ECDLP Fourier stages."""

import argparse
import json
import math

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import numpy as np
import qiskit

from qiskit import QuantumCircuit
from qiskit.circuit.library import PhaseGate
from qiskit.quantum_info import Operator

from q8s.runtime.qprov.fault_tolerant_resources import (
    estimate_fault_tolerant_resources,
)

from benchmark_ecc_scalar_multiplication import (
    write_json,
    write_csv,
)

from benchmark_ecc_ecdlp_stages import (
    WIDTHS,
    sha256_file,
)

from ecc_ecdlp_fourier import build_inverse_qft

from ecc_ecdlp_rotation_synthesis import (
    BASIS,
    DENOMINATORS,
    OUTPUT_PATH,
    circuit_from_sequence,
    validate_sequence,
    validate_epsilon,
    select_synthesis,
)


OUTPUT_ROOT = Path(
    "benchmark_outputs/ecc_ecdlp/logical_stages"
)

TOLERANCE = 1e-10


# ============================================================
# CALIBRATION DATA VALIDATION
# ============================================================

def validate_calibration(report):

    if (
        report["qiskit_version"] != qiskit.__version__
        or report["basis_gates"] != list(BASIS)
        or report["method"] != "precision_validated_solovay_kitaev"
    ):

        raise ValueError("Incompatible rotation calibration.")

    expected = {
        (4, None),
        *(
            (denominator, degree)
            for denominator in (8, 16, 32)
            for degree in range(
                report["max_recursion_degree"] + 1
            )
        ),
    }

    seen = set()
    verified = []

    for row in report["candidates"]:

        key = (
            row["denominator"],
            row["recursion_degree"],
        )

        if key not in expected or key in seen:

            raise ValueError(
                "Unexpected or duplicate rotation calibration."
            )

        seen.add(key)

        actual = validate_sequence(
            row["denominator"],
            row["gate_sequence"],
        )

        for field in (
            "gate_count",
            "gate_counts",
            "t_count",
            "t_depth",
            "clifford_count",
        ):

            if actual[field] != row[field]:

                raise ValueError(
                    f"Rotation resource mismatch: {field}"
                )

        for field in (
            "operator_error",
            "positive_operator_error",
            "negative_operator_error",
        ):

            if not math.isclose(
                actual[field],
                row[field],
                rel_tol=0,
                abs_tol=TOLERANCE,
            ):

                raise ValueError(
                    f"Rotation precision mismatch: {field}"
                )

        verified.append({
            **row,
            **actual,
        })

    if seen != expected:

        raise ValueError("Incomplete rotation calibration matrix.")

    epsilons = [
        validate_epsilon(
            selection["epsilon_per_rotation"]
        )
        for selection in report["precision_selections"]
    ]

    if not epsilons or len(set(epsilons)) != len(epsilons):

        raise ValueError("Invalid precision selection matrix.")

    return verified, epsilons


# ============================================================
# PRECISION-AWARE CIRCUIT CONSTRUCTION
# ============================================================

def required_denominators(width):

    if type(width) is not int or width not in WIDTHS:

        raise ValueError("Unsupported scalar register width.")

    return tuple(
        2 ** (distance + 1)
        for distance in range(1, width)
    )


def select_rotations(
    width,
    candidates,
    epsilon,
):

    selected = {}
    missing = []

    for denominator in required_denominators(width):

        candidate = select_synthesis(
            candidates,
            denominator,
            epsilon,
        )

        if candidate is None:

            missing.append(denominator)

        else:

            selected[denominator] = candidate

    return selected, missing


@dataclass
class SynthesizedQFT:

    expanded: QuantumCircuit
    compact: QuantumCircuit
    phase_alignment: float
    rotation_error_bound: float
    expected_t_count: int
    rotation_counts: dict


def synthesize_inverse_qft(
    width,
    selected,
):
    """Expand controlled phases into explicitly synthesized rotations."""

    source = build_inverse_qft(width)

    required = set(
        required_denominators(width)
    )

    if set(selected) != required:

        raise ValueError("Incomplete selected rotation set.")

    expanded = QuantumCircuit(width)
    compact = QuantumCircuit(width)

    rotation_counts = Counter()
    cache = {}

    phase_alignment = 0.0
    rotation_error_bound = 0.0
    expected_t_count = 0

    for denominator, candidate in selected.items():

        positive = circuit_from_sequence(
            candidate["gate_sequence"],
        )

        for sign in (-1, 1):

            circuit = (
                positive
                if sign == 1
                else positive.inverse()
            )

            actual = Operator(circuit).data

            target = Operator(
                PhaseGate(
                    sign * math.pi / denominator
                )
            ).data

            phase = float(
                np.angle(
                    np.vdot(actual, target)
                )
            )

            error = float(
                np.linalg.norm(
                    target - np.exp(1j * phase) * actual,
                    ord=2,
                )
            )

            cache[(denominator, sign)] = (
                circuit,
                actual,
                phase,
                error,
                candidate["t_count"],
            )

    def apply_rotation(denominator, sign, wire):

        nonlocal phase_alignment
        nonlocal rotation_error_bound
        nonlocal expected_t_count

        circuit, matrix, phase, error, t_count = (
            cache[(denominator, sign)]
        )

        expanded.compose(
            circuit,
            qubits=[wire],
            inplace=True,
        )

        # Equivalent matrix representation used only for
        # validation of the synthesized circuit.
        compact.unitary(
            matrix,
            [wire],
        )

        phase_alignment += phase

        rotation_error_bound += error

        expected_t_count += t_count

        rotation_counts[denominator] += 1

    for instruction in source.data:

        operation = instruction.operation

        wires = [
            source.find_bit(qubit).index
            for qubit in instruction.qubits
        ]

        if operation.name in ("h", "swap"):

            expanded.append(operation, wires)
            compact.append(operation, wires)

        elif operation.name == "cp":

            theta = float(operation.params[0])

            denominator = round(
                2 * math.pi / abs(theta)
            )

            if (
                denominator not in required
                or not math.isclose(
                    abs(theta),
                    2 * math.pi / denominator,
                    abs_tol=TOLERANCE,
                    rel_tol=0,
                )
            ):

                raise ValueError(
                    "Unexpected controlled-phase angle."
                )

            sign = 1 if theta > 0 else -1

            control, target = wires

            apply_rotation(
                denominator,
                sign,
                control,
            )

            expanded.cx(control, target)
            compact.cx(control, target)

            apply_rotation(
                denominator,
                -sign,
                target,
            )

            expanded.cx(control, target)
            compact.cx(control, target)

            apply_rotation(
                denominator,
                sign,
                target,
            )

        else:

            raise ValueError(
                f"Unsupported QFT operation: {operation.name}"
            )

    return SynthesizedQFT(
        expanded=expanded,
        compact=compact,
        phase_alignment=phase_alignment,
        rotation_error_bound=rotation_error_bound,
        expected_t_count=expected_t_count,
        rotation_counts=dict(sorted(rotation_counts.items())),
    )


# ============================================================
# COMPLETE FOURIER TRANSFORM VALIDATION
# ============================================================

def validate_synthesized_qft(
    width,
    synthesized,
):
    """Validate the complete single-register Fourier transformation."""

    ideal = Operator(
        build_inverse_qft(width)
    ).data

    actual = Operator(
        synthesized.compact
    ).data

    actual_error = float(
        np.linalg.norm(
            ideal
            - np.exp(1j * synthesized.phase_alignment)
            * actual,
            ord=2,
        )
    )

    if actual_error > (
        synthesized.rotation_error_bound + TOLERANCE
    ):

        raise ValueError(
            "Synthesized QFT exceeds accumulated rotation error."
        )

    resources = estimate_fault_tolerant_resources(
        synthesized.expanded,
    )

    if resources.t_count != synthesized.expected_t_count:

        raise ValueError(
            "Synthesized QFT T count disagrees with rotation model."
        )

    return resources, actual_error


# ============================================================
# LOGICAL STAGE PROFILING
# ============================================================

def profile_width(
    width,
    epsilon,
    candidates,
):

    selected, missing = select_rotations(
        width,
        candidates,
        epsilon,
    )

    row = {
        "job_id": f"qft_width{width}_eps{epsilon:g}",
        "k_bits": width,
        "ell_bits": width,
        "total_scalar_bits": 2 * width,
        "epsilon_per_rotation": epsilon,
        "required_denominators": list(
            required_denominators(width)
        ),
        "missing_denominators": missing,
        "qft_logical_qubits": 2 * width,
        "preparation_clifford_count": 2 * width + 1,
        "measurement_operations": 2 * width,
        "status": "unmet_precision",
        "qft_t_count": None,
        "qft_t_depth": None,
        "qft_clifford_count": None,
        "qft_magic_states": None,
        "qft_gate_counts": None,
        "single_register_operator_error": None,
        "rotation_error_bound": None,
        "two_register_operator_error_bound": None,
        "rotation_counts": None,
        "profiling_seconds": None,
        "count_method": "independent_scalar_qft_composition",
        "error_method": "phase_aligned_operator_norm",
    }

    if missing:

        return row

    start = perf_counter()

    synthesized = synthesize_inverse_qft(
        width,
        selected,
    )

    resources, actual_error = validate_synthesized_qft(
        width,
        synthesized,
    )

    elapsed = perf_counter() - start

    row.update({
        "status": "validated",
        "qft_t_count": 2 * resources.t_count,
        "qft_t_depth": resources.t_depth,
        "qft_clifford_count": 2 * resources.clifford_count,
        "qft_magic_states": 2 * resources.magic_states,
        "qft_gate_counts": {
            name: 2 * count
            for name, count in resources.gate_counts.items()
        },
        "single_register_operator_error": actual_error,
        "rotation_error_bound": (
            2 * synthesized.rotation_error_bound
        ),
        "two_register_operator_error_bound": (
            2 * actual_error
        ),
        "rotation_counts": {
            str(denominator): 2 * count
            for denominator, count
            in synthesized.rotation_counts.items()
        },
        "profiling_seconds": elapsed,
    })

    return row


# ============================================================
# BENCHMARK DRIVER
# ============================================================

def run_study(
    calibration_path=OUTPUT_PATH,
    output_dir=OUTPUT_ROOT,
):

    calibration_path = Path(calibration_path)
    output_dir = Path(output_dir)

    if output_dir.exists():

        raise FileExistsError(
            f"Output directory already exists: {output_dir}"
        )

    raw = calibration_path.read_bytes()

    candidates, epsilons = validate_calibration(
        json.loads(raw),
    )

    rows = []

    for epsilon in epsilons:

        for width in WIDTHS:

            row = profile_width(
                width,
                epsilon,
                candidates,
            )

            rows.append(row)

            print(
                row["job_id"],
                row["status"],
                "| T count:", row["qft_t_count"],
                "| T-depth:", row["qft_t_depth"],
                flush=True,
            )

    output_dir.mkdir(parents=True, exist_ok=False)

    json_path = output_dir / "logical_stage_resources.json"

    csv_path = output_dir / "logical_stage_resources.csv"

    write_json(json_path, rows)

    write_csv(
        csv_path,
        rows,
        list(rows[0]),
    )

    import hashlib

    manifest = {
        "operation": "ecdlp_mod17",
        "stage": "logical_stage_profiling",
        "qiskit_version": qiskit.__version__,
        "precision_levels": epsilons,
        "widths": list(WIDTHS),
        "expected_configurations": len(rows),
        "validated_configurations": sum(
            row["status"] == "validated"
            for row in rows
        ),
        "unmet_precision_configurations": sum(
            row["status"] == "unmet_precision"
            for row in rows
        ),
        "full_arithmetic_circuit_constructed": False,
        "calibration_path": str(calibration_path),
        "calibration_sha256": hashlib.sha256(raw).hexdigest(),
        "output_sha256": {
            json_path.name: sha256_file(json_path),
            csv_path.name: sha256_file(csv_path),
        },
    }

    write_json(
        output_dir / "experiment_manifest.json",
        manifest,
    )

    print()
    print("Validated:", manifest["validated_configurations"])
    print("Unmet precision:", manifest["unmet_precision_configurations"])
    print("Output:", output_dir)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--calibration",
        type=Path,
        default=OUTPUT_PATH,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_ROOT,
    )

    args = parser.parse_args()

    run_study(
        args.calibration,
        args.output_dir,
    )


if __name__ == "__main__":

    main()
