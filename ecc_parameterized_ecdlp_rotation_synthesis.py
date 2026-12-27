"""Parameterized, precision-validated Clifford+T rotation synthesis."""

import argparse
import csv
import hashlib
import json
import math

from collections import Counter
from pathlib import Path

import qiskit

from qiskit import QuantumCircuit
from qiskit.circuit.library import PhaseGate
from qiskit.quantum_info import Operator

import ecc_ecdlp_rotation_synthesis as legacy

from benchmark_ecc_ecdlp_logical_stages import (
    validate_calibration as validate_historical_calibration,
)

ROOT = Path(__file__).resolve().parent

HISTORICAL_PATH = (
    ROOT
    / "benchmark_outputs"
    / "ecc_ecdlp"
    / "rotation_synthesis"
    / "rotation_calibration.json"
)

DEFAULT_OUTPUT_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_logical"
    / "rotation_synthesis"
)

DENOMINATORS = (
    4, 8, 16, 32, 64, 128, 256, 512, 1024
)

EPSILONS = (1e-2, 1e-3, 1e-4)

BASIS = ("h", "t", "tdg")

MAX_WIDTH = 10

BASIC_DEPTH = 12

MAX_RECURSION_DEGREE = 5

TOLERANCE = 1e-10


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_file(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def read_json(path):
    return json.loads(
        Path(path).read_text()
    )


def required_denominators(width):
    require(
        type(width) is int
        and 1 <= width <= MAX_WIDTH,
        "Unsupported scalar register width",
    )

    return tuple(
        2 ** (distance + 1)
        for distance in range(1, width)
    )


def rotation_multiplicities(width):
    return {
        denominator: 3 * (width - distance)
        for distance, denominator in enumerate(
            required_denominators(width),
            start=1,
        )
    }


def circuit_from_sequence(sequence):
    circuit = QuantumCircuit(1)

    for name in sequence:
        require(
            name in BASIS,
            f"Unsupported synthesis gate: {name}",
        )

        getattr(circuit, name)(0)

    return circuit


def candidate_id(denominator, method, degree):
    suffix = "none" if degree is None else str(degree)

    return f"d{denominator}_{method}_{suffix}"


def evaluate_candidate(
    denominator,
    sequence,
    method,
    degree,
    origin,
):
    require(
        denominator in DENOMINATORS,
        "Unsupported phase denominator",
    )

    sequence = list(sequence)

    circuit = circuit_from_sequence(sequence)

    angle = math.pi / denominator

    positive_error = (
        legacy.phase_aligned_operator_error(
            Operator(PhaseGate(angle)).data,
            Operator(circuit).data,
        )
    )

    negative_error = (
        legacy.phase_aligned_operator_error(
            Operator(PhaseGate(-angle)).data,
            Operator(circuit.inverse()).data,
        )
    )

    counts = Counter(sequence)

    t_count = counts["t"] + counts["tdg"]

    return {
        "candidate_id": candidate_id(
            denominator, method, degree
        ),
        "denominator": denominator,
        "angle_radians": angle,
        "method": method,
        "recursion_degree": degree,
        "origin": origin,
        "gate_sequence": sequence,
        "gate_count": len(sequence),
        "gate_counts": dict(sorted(counts.items())),
        "t_count": t_count,
        "t_depth": t_count,
        "clifford_count": counts["h"],
        "positive_operator_error": positive_error,
        "negative_operator_error": negative_error,
        "operator_error": max(
            positive_error,
            negative_error,
        ),
    }


def validate_candidate(row):
    actual = evaluate_candidate(
        row["denominator"],
        row["gate_sequence"],
        row["method"],
        row["recursion_degree"],
        row["origin"],
    )

    for field in (
        "candidate_id",
        "gate_count",
        "gate_counts",
        "t_count",
        "t_depth",
        "clifford_count",
    ):
        require(
            actual[field] == row[field],
            f"Rotation resource mismatch: {field}",
        )

    for field in (
        "angle_radians",
        "positive_operator_error",
        "negative_operator_error",
        "operator_error",
    ):
        require(
            math.isclose(
                actual[field],
                row[field],
                rel_tol=0,
                abs_tol=TOLERANCE,
            ),
            f"Rotation precision mismatch: {field}",
        )


def validate_library(candidates):
    expected = {
        (4, "exact_t_gate", None),
        *(
            (denominator, "identity_approximation", None)
            for denominator in DENOMINATORS
        ),
        *(
            (denominator, "solovay_kitaev", degree)
            for denominator in DENOMINATORS[1:]
            for degree in range(MAX_RECURSION_DEGREE + 1)
        ),
    }

    seen = set()

    for row in candidates:
        key = (
            row["denominator"],
            row["method"],
            row["recursion_degree"],
        )

        require(
            key in expected and key not in seen,
            "Unexpected or duplicate calibration candidate",
        )

        seen.add(key)

        if row["method"] == "exact_t_gate":
            require(
                row["gate_sequence"] == ["t"],
                "Incorrect exact T-gate candidate",
            )

        if row["method"] == "identity_approximation":
            require(
                row["gate_sequence"] == [],
                "Incorrect identity candidate",
            )

        validate_candidate(row)

    require(
        seen == expected and len(candidates) == 58,
        "Incomplete extended rotation candidate grid",
    )


def build_calibration(historical_path=HISTORICAL_PATH):
    report = read_json(historical_path)

    historical, _ = validate_historical_calibration(
        report
    )

    require(
        len(historical) == 16,
        "Unexpected historical calibration size",
    )

    require(
        report["basic_depth"] == BASIC_DEPTH,
        "Historical approximation depth mismatch",
    )

    candidates = []

    for row in historical:
        candidate = evaluate_candidate(
            row["denominator"],
            row["gate_sequence"],
            row["method"],
            row["recursion_degree"],
            "historical",
        )

        for field in (
            "gate_count",
            "gate_counts",
            "t_count",
            "t_depth",
            "clifford_count",
        ):
            require(
                candidate[field] == row[field],
                f"Historical resource mismatch: {field}",
            )

        require(
            math.isclose(
                candidate["operator_error"],
                row["operator_error"],
                rel_tol=0,
                abs_tol=TOLERANCE,
            ),
            "Historical rotation error mismatch",
        )

        candidates.append(candidate)

    for denominator in DENOMINATORS:
        candidates.append(
            evaluate_candidate(
                denominator,
                [],
                "identity_approximation",
                None,
                "identity",
            )
        )

    synthesis = legacy.SolovayKitaevDecomposition(
        basis_gates=list(BASIS),
        depth=BASIC_DEPTH,
    )

    for denominator in DENOMINATORS[1:]:
        degrees = (
            range(5, 6)
            if denominator <= 32
            else range(6)
        )

        target = PhaseGate(
            math.pi / denominator
        )

        for degree in degrees:
            circuit = synthesis.run(
                target,
                recursion_degree=degree,
            )

            require(
                circuit.num_qubits == 1
                and circuit.num_clbits == 0,
                "Unexpected synthesis circuit layout",
            )

            sequence = [
                instruction.operation.name
                for instruction in circuit.data
            ]

            row = evaluate_candidate(
                denominator,
                sequence,
                "solovay_kitaev",
                degree,
                "extended",
            )

            candidates.append(row)

            print(
                f"denominator={denominator:4d} | "
                f"degree={degree} | "
                f'T={row["t_count"]:7,d} | '
                f'error={row["operator_error"]:.8e}'
            )

    candidates.sort(
        key=lambda row: (
            row["denominator"],
            row["method"],
            -1 if row["recursion_degree"] is None
            else row["recursion_degree"],
        )
    )

    validate_library(candidates)

    return candidates


def select_candidate(candidates, denominator, epsilon):
    epsilon = legacy.validate_epsilon(epsilon)

    require(
        denominator in DENOMINATORS,
        "Unsupported phase denominator",
    )

    eligible = [
        row
        for row in candidates
        if row["denominator"] == denominator
        and row["operator_error"] <= epsilon
    ]

    if not eligible:
        return None

    return min(
        eligible,
        key=lambda row: (
            row["t_count"],
            row["gate_count"],
            row["operator_error"],
            row["method"] != "identity_approximation",
            row["candidate_id"],
        ),
    )


def precision_selections(candidates):
    rows = []

    for epsilon in EPSILONS:
        for denominator in DENOMINATORS:
            selected = select_candidate(
                candidates,
                denominator,
                epsilon,
            )

            result = {
                "epsilon_per_rotation": epsilon,
                "denominator": denominator,
                "status": (
                    "precision_verified"
                    if selected is not None
                    else "unmet_precision"
                ),
            }

            for field in (
                "candidate_id",
                "method",
                "recursion_degree",
                "operator_error",
                "gate_count",
                "t_count",
                "clifford_count",
            ):
                result[field] = (
                    selected[field]
                    if selected is not None
                    else None
                )

            rows.append(result)

    return rows


def qft_width_profile(candidates, width, epsilon):
    epsilon = legacy.validate_epsilon(epsilon)

    multiplicities = rotation_multiplicities(width)

    missing = []
    selected = []

    rotation_t_count = 0
    rotation_clifford_count = 0
    error_bound = 0.0

    for denominator, count in multiplicities.items():
        row = select_candidate(
            candidates,
            denominator,
            epsilon,
        )

        if row is None:
            missing.append(denominator)
            continue

        selected.append({
            "denominator": denominator,
            "multiplicity": count,
            "candidate_id": row["candidate_id"],
        })

        rotation_t_count += count * row["t_count"]

        rotation_clifford_count += (
            count * row["clifford_count"]
        )

        error_bound += count * row["operator_error"]

    complete = not missing

    controlled_phases = width * (width - 1) // 2

    swap_count = width // 2

    fixed_clifford_count = (
        width
        + 2 * controlled_phases
        + 3 * swap_count
    )

    return {
        "width": width,
        "epsilon_per_rotation": epsilon,
        "status": "complete" if complete else "incomplete",
        "rotation_count": sum(multiplicities.values()),
        "controlled_phase_count": controlled_phases,
        "swap_count": swap_count,
        "selected_candidates": selected,
        "missing_denominators": missing,
        "fixed_clifford_count": fixed_clifford_count,
        "rotation_t_count": (
            rotation_t_count if complete else None
        ),
        "rotation_clifford_count": (
            rotation_clifford_count if complete else None
        ),
        "inverse_qft_t_count": (
            rotation_t_count if complete else None
        ),
        "inverse_qft_clifford_count": (
            fixed_clifford_count + rotation_clifford_count
            if complete else None
        ),
        "rotation_error_bound": (
            error_bound if complete else None
        ),
        "additional_qubits": 0,
        "resource_scope": (
            "unsimplified_calibrated_inverse_qft"
        ),
    }


def width_profiles(candidates):
    return [
        qft_width_profile(
            candidates,
            width,
            epsilon,
        )
        for epsilon in EPSILONS
        for width in range(1, MAX_WIDTH + 1)
    ]


def write_json(path, data):
    Path(path).write_text(
        json.dumps(
            data,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
    )


def write_csv(path, rows):
    fields = sorted({
        key
        for row in rows
        for key in row
    })

    with Path(path).open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
            lineterminator="\n",
        )

        writer.writeheader()

        for row in rows:
            writer.writerow({
                key: (
                    json.dumps(
                        value,
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                    if isinstance(value, (dict, list))
                    else value
                )
                for key, value in row.items()
            })


def write_calibration_artifacts(
    candidates,
    directory=DEFAULT_OUTPUT_DIRECTORY,
    historical_path=HISTORICAL_PATH,
):
    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    validate_library(candidates)

    datasets = {
        "rotation_candidates": candidates,
        "precision_selections": precision_selections(candidates),
        "qft_width_resources": width_profiles(candidates),
    }

    output_hashes = {}

    for name, rows in datasets.items():
        json_path = directory / f"{name}.json"

        write_json(json_path, rows)

        csv_rows = [
            {
                key: value
                for key, value in row.items()
                if key != "gate_sequence"
            }
            for row in rows
        ]

        csv_path = directory / f"{name}.csv"

        write_csv(csv_path, csv_rows)

        for path in (json_path, csv_path):
            output_hashes[path.name] = sha256_file(path)

    source_files = (
        Path(__file__).name,
        "ecc_ecdlp_rotation_synthesis.py",
        "benchmark_ecc_ecdlp_logical_stages.py",
        "ecc_ecdlp_fourier.py",
        "src/q8s/runtime/qprov/fault_tolerant_resources.py",
    )

    historical_path = Path(historical_path).resolve()

    manifest = {
        "experiment": (
            "ecc_parameterized_ecdlp_rotation_synthesis"
        ),
        "qiskit_version": qiskit.__version__,
        "basis_gates": list(BASIS),
        "basic_depth": BASIC_DEPTH,
        "maximum_recursion_degree": MAX_RECURSION_DEGREE,
        "maximum_scalar_width": MAX_WIDTH,
        "denominators": list(DENOMINATORS),
        "epsilon_per_rotation": list(EPSILONS),
        "configuration_counts": {
            name: len(rows)
            for name, rows in datasets.items()
        },
        "precision_verified_count": sum(
            row["status"] == "precision_verified"
            for row in datasets["precision_selections"]
        ),
        "complete_width_profile_count": sum(
            row["status"] == "complete"
            for row in datasets["qft_width_resources"]
        ),
        "source_sha256": {
            name: sha256_file(ROOT / name)
            for name in source_files
        },
        "input_sha256": {
            historical_path.relative_to(ROOT).as_posix():
                sha256_file(historical_path)
        },
        "output_sha256": output_hashes,
        "error_metric": "phase_aligned_operator_norm",
        "limitations": [
            "Candidate selection minimizes T-count "
            "only within the calibrated library.",
            "Rotation errors are conservative "
            "compositional operator bounds.",
            "No hardware error model is included.",
            "Gate sequences are stored in JSON; "
            "CSV contains candidate summaries.",
        ],
    }

    write_json(
        directory / "experiment_manifest.json",
        manifest,
    )

    return manifest


def load_verified_rotation_library(
    directory=DEFAULT_OUTPUT_DIRECTORY,
):
    directory = Path(directory)

    manifest = read_json(
        directory / "experiment_manifest.json"
    )

    require(
        manifest["experiment"]
        == "ecc_parameterized_ecdlp_rotation_synthesis",
        "Unexpected rotation synthesis experiment",
    )

    require(
        manifest["qiskit_version"] == qiskit.__version__,
        "Rotation synthesis Qiskit version mismatch",
    )

    for section in (
        "source_sha256",
        "input_sha256",
        "output_sha256",
    ):
        for filename, expected in manifest[section].items():
            path = (
                directory / filename
                if section == "output_sha256"
                else ROOT / filename
            )

            require(
                sha256_file(path) == expected,
                f"Rotation artifact hash mismatch: {path}",
            )

    candidates = read_json(
        directory / "rotation_candidates.json"
    )

    validate_library(candidates)

    require(
        read_json(directory / "precision_selections.json")
        == precision_selections(candidates),
        "Precision selection reproducibility mismatch",
    )

    require(
        read_json(directory / "qft_width_resources.json")
        == width_profiles(candidates),
        "QFT profile reproducibility mismatch",
    )

    return candidates, manifest


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )

    args = parser.parse_args()

    candidates = build_calibration()

    manifest = write_calibration_artifacts(
        candidates,
        args.output_dir,
    )

    print("\n=== EXTENDED ROTATION CALIBRATION ===")

    for name, count in manifest[
        "configuration_counts"
    ].items():
        print(f"{name}: {count}")

    print(
        "Verified precision selections:",
        manifest["precision_verified_count"],
    )

    print(
        "Complete width profiles:",
        manifest["complete_width_profile_count"],
    )

    print("\n=== TWO FULL-WIDTH INVERSE QFTs ===")

    for epsilon in EPSILONS:
        profile = qft_width_profile(
            candidates,
            MAX_WIDTH,
            epsilon,
        )

        if profile["status"] == "complete":
            print(
                f"epsilon={epsilon:.0e} | "
                f'T={2 * profile["inverse_qft_t_count"]:,} | '
                f'error bound={2 * profile["rotation_error_bound"]:.10f}'
            )

    print(
        "\nVerified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print("Outputs:", args.output_dir)

    print(
        "PASS: Parameterized rotation synthesis "
        "calibration completed."
    )


if __name__ == "__main__":
    main()
