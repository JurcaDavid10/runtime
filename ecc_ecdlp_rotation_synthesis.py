"""Precision-validated Clifford+T rotation synthesis for toy ECDLP."""

import argparse
import json
import math

from pathlib import Path
from time import perf_counter

import numpy as np
import qiskit

from qiskit import QuantumCircuit
from qiskit.circuit.library import PhaseGate
from qiskit.quantum_info import Operator
from qiskit.synthesis import SolovayKitaevDecomposition

from q8s.runtime.qprov.fault_tolerant_resources import (
    estimate_fault_tolerant_resources,
)


BASIS = ("h", "t", "tdg")

DENOMINATORS = (4, 8, 16, 32)

DEFAULT_EPSILONS = (
    1e-2,
    1e-3,
    1e-4,
)

FULL_WIDTH_MULTIPLICITIES = {
    4: 24,
    8: 18,
    16: 12,
    32: 6,
}

OUTPUT_PATH = Path(
    "benchmark_outputs/ecc_ecdlp/rotation_synthesis/"
    "rotation_calibration.json"
)


# ============================================================
# NUMERICAL PRECISION VALIDATION
# ============================================================

def phase_aligned_operator_error(
    target,
    actual,
) -> float:
    """Operator-norm error after an explicit global-phase alignment."""

    target = np.asarray(target, dtype=complex)
    actual = np.asarray(actual, dtype=complex)

    if target.shape != actual.shape:

        raise ValueError("Incompatible operator dimensions.")

    overlap = np.vdot(actual, target)

    phase = np.exp(
        1j * np.angle(overlap)
    )

    difference = target - phase * actual

    return float(
        np.linalg.norm(difference, ord=2)
    )


def circuit_from_sequence(sequence):

    circuit = QuantumCircuit(1)

    for name in sequence:

        if name not in BASIS:

            raise ValueError(
                f"Unsupported synthesis gate: {name}"
            )

        getattr(circuit, name)(0)

    return circuit


def validate_sequence(
    denominator,
    sequence,
):

    if denominator not in DENOMINATORS:

        raise ValueError("Unsupported phase denominator.")

    circuit = circuit_from_sequence(sequence)

    angle = math.pi / denominator

    positive_error = phase_aligned_operator_error(
        Operator(PhaseGate(angle)).data,
        Operator(circuit).data,
    )

    negative_error = phase_aligned_operator_error(
        Operator(PhaseGate(-angle)).data,
        Operator(circuit.inverse()).data,
    )

    resources = estimate_fault_tolerant_resources(
        circuit,
    )

    return {
        "denominator": denominator,
        "angle_radians": angle,
        "positive_operator_error": positive_error,
        "negative_operator_error": negative_error,
        "operator_error": max(
            positive_error,
            negative_error,
        ),
        "gate_sequence": list(sequence),
        "gate_count": circuit.size(),
        "gate_counts": dict(
            circuit.count_ops()
        ),
        "t_count": resources.t_count,
        "t_depth": resources.t_depth,
        "clifford_count": resources.clifford_count,
    }


# ============================================================
# PRECISION SELECTION
# ============================================================

def validate_epsilon(epsilon):

    epsilon = float(epsilon)

    if (
        not math.isfinite(epsilon)
        or not 0 < epsilon < 1
    ):

        raise ValueError(
            "Rotation precision must be between zero and one."
        )

    return epsilon


def select_synthesis(
    candidates,
    denominator,
    epsilon,
):

    epsilon = validate_epsilon(epsilon)

    eligible = [
        row
        for row in candidates
        if row["denominator"] == denominator
        and row["operator_error"] <= epsilon
    ]

    if not eligible:

        return None

    # Optimize T-state demand among the verified candidates.
    # This is not a claim of globally minimum T count.
    return min(
        eligible,
        key=lambda row: (
            row["t_count"],
            row["gate_count"],
            row["operator_error"],
        ),
    )


# ============================================================
# ROTATION CALIBRATION
# ============================================================

def calibrate_rotations(
    basic_depth=12,
    max_recursion_degree=4,
    epsilons=DEFAULT_EPSILONS,
):

    if type(basic_depth) is not int or not 1 <= basic_depth <= 14:

        raise ValueError("Basic approximation depth must be 1 to 14.")

    if (
        type(max_recursion_degree) is not int
        or not 0 <= max_recursion_degree <= 5
    ):

        raise ValueError("Recursion degree must be 0 to 5.")

    epsilons = tuple(
        validate_epsilon(value)
        for value in epsilons
    )

    if not epsilons:

        raise ValueError("At least one precision is required.")

    exact = validate_sequence(4, ["t"])

    exact.update({
        "method": "exact_t_gate",
        "recursion_degree": None,
        "synthesis_seconds": 0.0,
    })

    candidates = [exact]

    start = perf_counter()

    synthesis = SolovayKitaevDecomposition(
        basis_gates=list(BASIS),
        depth=basic_depth,
    )

    initialization_seconds = perf_counter() - start

    for denominator in (8, 16, 32):

        target = PhaseGate(
            math.pi / denominator,
        )

        for degree in range(max_recursion_degree + 1):

            start = perf_counter()

            circuit = synthesis.run(
                target,
                recursion_degree=degree,
            )

            elapsed = perf_counter() - start

            if (
                circuit.num_qubits != 1
                or circuit.num_clbits != 0
            ):

                raise ValueError(
                    "Unexpected synthesized circuit layout."
                )

            sequence = [
                instruction.operation.name
                for instruction in circuit.data
            ]

            row = validate_sequence(
                denominator,
                sequence,
            )

            # The stored primitive gate sequence is independently
            # reconstructed and checked, ignoring global phase.
            row.update({
                "method": "solovay_kitaev",
                "recursion_degree": degree,
                "synthesis_seconds": elapsed,
            })

            candidates.append(row)

    selections = []

    for epsilon in epsilons:

        selected = []

        for denominator in DENOMINATORS:

            candidate = select_synthesis(
                candidates,
                denominator,
                epsilon,
            )

            if candidate is None:

                selected.append({
                    "denominator": denominator,
                    "status": "unmet_precision",
                })

            else:

                selected.append({
                    "denominator": denominator,
                    "status": "precision_verified",
                    "recursion_degree":
                        candidate["recursion_degree"],
                    "operator_error":
                        candidate["operator_error"],
                    "gate_count":
                        candidate["gate_count"],
                    "t_count":
                        candidate["t_count"],
                    "clifford_count":
                        candidate["clifford_count"],
                })

        complete = all(
            row["status"] == "precision_verified"
            for row in selected
        )

        if complete:

            error_bound = sum(
                FULL_WIDTH_MULTIPLICITIES[
                    row["denominator"]
                ] * row["operator_error"]
                for row in selected
            )

            t_count = sum(
                FULL_WIDTH_MULTIPLICITIES[
                    row["denominator"]
                ] * row["t_count"]
                for row in selected
            )

        else:

            error_bound = None
            t_count = None

        selections.append({
            "epsilon_per_rotation": epsilon,
            "status": (
                "complete"
                if complete
                else "incomplete"
            ),
            "selected": selected,
            "full_width_qft_rotation_error_bound":
                error_bound,
            "full_width_qft_rotation_t_count":
                t_count,
        })

    return {
        "method": "precision_validated_solovay_kitaev",
        "error_metric": "phase_aligned_operator_norm",
        "qiskit_version": qiskit.__version__,
        "basis_gates": list(BASIS),
        "basic_depth": basic_depth,
        "max_recursion_degree": max_recursion_degree,
        "initialization_seconds": initialization_seconds,
        "full_width_rotation_multiplicities":
            FULL_WIDTH_MULTIPLICITIES,
        "candidates": candidates,
        "precision_selections": selections,
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--basic-depth",
        type=int,
        default=12,
    )

    parser.add_argument(
        "--max-recursion-degree",
        type=int,
        default=4,
    )

    parser.add_argument(
        "--epsilons",
        nargs="+",
        type=float,
        default=DEFAULT_EPSILONS,
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT_PATH,
    )

    args = parser.parse_args()

    if args.output.exists():

        raise FileExistsError(
            f"Output already exists: {args.output}"
        )

    report = calibrate_rotations(
        basic_depth=args.basic_depth,
        max_recursion_degree=args.max_recursion_degree,
        epsilons=args.epsilons,
    )

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with args.output.open("x") as file:

        json.dump(
            report,
            file,
            indent=2,
            allow_nan=False,
        )

        file.write("\n")

    print("Synthesis candidates:", len(report["candidates"]))

    for selection in report["precision_selections"]:

        print()
        print("Precision:", selection["epsilon_per_rotation"])
        print("Status:", selection["status"])

        for row in selection["selected"]:

            print(
                f"  pi/{row['denominator']}:",
                row["status"],
                "| degree:", row.get("recursion_degree"),
                "| error:", row.get("operator_error"),
                "| T count:", row.get("t_count"),
            )

        print(
            "Full-width rotation T count:",
            selection["full_width_qft_rotation_t_count"],
        )

        print(
            "Full-width rotation error bound:",
            selection["full_width_qft_rotation_error_bound"],
        )

    print()
    print("Output:", args.output)


if __name__ == "__main__":

    main()
