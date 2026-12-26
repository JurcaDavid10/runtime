"""Integrated source resources and ideal recovery benchmarks."""

import argparse
import csv
import hashlib
import json
import platform

from collections import Counter
from pathlib import Path

import numpy as np
import qiskit

from ecc_parameterized_reference import (
    PrimeFieldCurve,
)

from ecc_parameterized_curve_selection import (
    SUPPORTED_MODULI,
    select_curve_case,
)

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPProblem,
)

from ecc_parameterized_ecdlp_fourier import (
    expected_fourier_gate_counts,
    build_parameterized_scalar_fourier_stage,
)

from ecc_parameterized_ecdlp_reference import (
    factorized_fourier_distribution,
)

from ecc_parameterized_ecdlp_recovery import (
    recovery_statistics,
)

from ecc_parameterized_ecdlp_sampling import (
    DEFAULT_SHOT_COUNTS,
    DEFAULT_SEEDS,
    sample_fourier_counts,
    analyze_counts,
    independent_shot_success_probability,
    minimum_shots_for_target,
)


ROOT = Path(__file__).resolve().parent

PRE_FOURIER_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp"
    / "source"
)

DEFAULT_OUTPUT_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_fourier"
    / "source"
)

DATASETS = (
    "fourier_recovery_resources",
    "measured_circuit_resources",
    "extended_width_tradeoffs",
    "sampling_runs",
    "sampling_summary",
    "composite_policy_resources",
)

ADDITIONAL_SOURCE_FILES = (
    "ecc_ecdlp_circuit.py",
    "ecc_ecdlp_fourier.py",
    "ecc_parameterized_ecdlp_fourier.py",
    "ecc_parameterized_ecdlp_reference.py",
    "ecc_parameterized_ecdlp_recovery.py",
    "ecc_parameterized_ecdlp_sampling.py",
    "benchmark_ecc_parameterized_ecdlp_fourier.py",
)


# ============================================================
# REPRODUCIBILITY AND INTEGRITY
# ============================================================

def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_file(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def relative_path(path):
    path = Path(path).resolve()

    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def read_json(path):
    return json.loads(
        Path(path).read_text(
            encoding="utf-8"
        )
    )


def write_json(path, data):
    Path(path).write_text(
        json.dumps(
            data,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )


def write_csv(path, rows):
    fields = sorted({
        key
        for row in rows
        for key in row
    })

    with Path(path).open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:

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
                    if isinstance(
                        value,
                        (dict, list, tuple),
                    )
                    else value
                )
                for key, value in row.items()
            })


def verify_hash(path, expected):
    path = Path(path)

    require(
        path.is_file(),
        f"Missing file: {path}",
    )

    require(
        sha256_file(path) == expected,
        f"SHA-256 mismatch: {path}",
    )


def resource_key(row):
    return (
        row["case_id"],
        row["architecture"],
        row["inversion_schedule"],
        row["composition"],
        row["stage_policy"],
        row["k_bits"],
        row["ell_bits"],
    )


def load_verified_pre_fourier_resources(
    directory=PRE_FOURIER_DIRECTORY,
):
    directory = Path(directory)

    manifest_path = (
        directory / "experiment_manifest.json"
    )

    manifest = read_json(
        manifest_path
    )

    require(
        manifest["experiment"]
        == "ecc_parameterized_ecdlp_pre_fourier",
        "Unexpected pre-Fourier source experiment",
    )

    for section in (
        "source_sha256",
        "input_sha256",
    ):
        for filename, expected in manifest[
            section
        ].items():
            verify_hash(
                ROOT / filename,
                expected,
            )

    for filename, expected in manifest[
        "output_sha256"
    ].items():
        verify_hash(
            directory / filename,
            expected,
        )

    rows = read_json(
        directory / "pre_fourier_resources.json"
    )

    require(
        len(rows) == 688,
        "Unexpected pre-Fourier configuration count",
    )

    require(
        len({
            resource_key(row)
            for row in rows
        }) == len(rows),
        "Duplicate pre-Fourier configuration",
    )

    for row in rows:

        require(
            row["fourier_processing_attached"] is False,
            "Unexpected Fourier processing in input",
        )

        require(
            sum(row["operation_counts"].values())
            == row["expanded_source_operations"],
            "Invalid input source-operation histogram",
        )

    source_hashes = dict(
        manifest["source_sha256"]
    )

    for filename in ADDITIONAL_SOURCE_FILES:
        source_hashes[filename] = (
            sha256_file(ROOT / filename)
        )

    input_hashes = dict(
        manifest["input_sha256"]
    )

    input_hashes[
        relative_path(manifest_path)
    ] = sha256_file(manifest_path)

    for filename, expected in manifest[
        "output_sha256"
    ].items():
        input_hashes[
            relative_path(directory / filename)
        ] = expected

    provenance = {
        "source_sha256": source_hashes,
        "input_sha256": input_hashes,
        "source_experiment": manifest[
            "experiment"
        ],
    }

    return rows, provenance


# ============================================================
# REFERENCE CASE METADATA
# ============================================================

def case_fields(problem, case_id, reference_scalar):
    return {
        "case_id": case_id,
        "modulus": problem.curve.p,
        "curve_a": problem.curve.a,
        "curve_b": problem.curve.b,
        "field_bits": problem.curve.field_bits,
        "group_order": problem.group_order,
        "subgroup_order": problem.subgroup_order,
        "cofactor": problem.cofactor,
        "generator": list(problem.generator),
        "public_key": (
            None
            if problem.public_key is None
            else list(problem.public_key)
        ),
        "reference_scalar": reference_scalar,
        "full_scalar_width": problem.scalar_bits,
    }


# ============================================================
# IDEAL RECOVERY PROBABILITIES
# ============================================================

def recovery_record(
    problem,
    distribution,
    *,
    case_id,
    reference_scalar,
    domain_kind,
    k_bits=None,
    ell_bits=None,
    policy="solve_congruence",
):
    statistics = recovery_statistics(
        problem,
        distribution,
        policy=policy,
    )

    probability = statistics[
        "verified_candidate_probability"
    ]

    return {
        **case_fields(
            problem,
            case_id,
            reference_scalar,
        ),
        **statistics,
        "domain_kind": domain_kind,
        "k_bits": k_bits,
        "ell_bits": ell_bits,
        "scalar_pair_count": distribution.size,
        "expected_shots_until_verified": (
            1.0 / probability
            if probability > 0.0
            else None
        ),
        "minimum_shots_95_percent": (
            minimum_shots_for_target(
                probability,
                0.95,
            )
        ),
        "minimum_shots_99_percent": (
            minimum_shots_for_target(
                probability,
                0.99,
            )
        ),
        "probability_scope": "ideal_noise_free_reference",
        "probability_method": (
            "factorized_subgroup_character_reference"
        ),
    }


# ============================================================
# MEASURED CIRCUIT RESOURCE ACCOUNTING
# ============================================================

def fourier_resource_metrics(
    k_bits,
    ell_bits,
):
    circuit = (
        build_parameterized_scalar_fourier_stage(
            k_bits,
            ell_bits,
        )
    )

    expected = expected_fourier_gate_counts(
        k_bits,
        ell_bits,
    )

    measured = dict(
        circuit.count_ops()
    )

    require(
        measured == expected,
        "Unexpected Fourier source-gate histogram",
    )

    return {
        "fourier_operation_counts": expected,
        "fourier_source_operations": sum(
            expected.values()
        ),
        "fourier_depth": circuit.depth(),
        "fourier_additional_qubits": 0,
    }


def derive_measured_resources(
    pre,
    recovery,
    fourier,
):
    require(
        pre["case_id"] == recovery["case_id"],
        "Recovery case mismatch",
    )

    require(
        (
            pre["k_bits"],
            pre["ell_bits"],
        ) == (
            recovery["k_bits"],
            recovery["ell_bits"],
        ),
        "Recovery scalar-width mismatch",
    )

    k = pre["k_bits"]

    ell = pre["ell_bits"]

    measurement_count = k + ell

    unitary_counts = Counter(
        pre["operation_counts"]
    )

    unitary_counts.update(
        fourier["fourier_operation_counts"]
    )

    measured_counts = unitary_counts.copy()

    measured_counts["measure"] += (
        measurement_count
    )

    unitary_operations = sum(
        unitary_counts.values()
    )

    measured_operations = sum(
        measured_counts.values()
    )

    unitary_depth_bound = (
        pre["expanded_source_depth_upper_bound"]
        + fourier["fourier_depth"]
    )

    probability = recovery[
        "verified_candidate_probability"
    ]

    shots95 = recovery[
        "minimum_shots_95_percent"
    ]

    shots99 = recovery[
        "minimum_shots_99_percent"
    ]

    return {
        **recovery,
        **fourier,
        "operation": "parameterized_ecdlp_measured",
        "architecture": pre["architecture"],
        "inversion_schedule": pre["inversion_schedule"],
        "composition": pre["composition"],
        "stage_policy": pre["stage_policy"],
        "num_qubits": pre["num_qubits"],
        "num_clbits": measurement_count,
        "pre_fourier_source_operations": (
            pre["expanded_source_operations"]
        ),
        "pre_fourier_operation_counts": (
            pre["operation_counts"]
        ),
        "pre_fourier_depth_upper_bound": (
            pre["expanded_source_depth_upper_bound"]
        ),
        "measurement_source_operations": (
            measurement_count
        ),
        "measurement_depth": 1,
        "measurement_additional_qubits": 0,
        "unitary_operation_counts": dict(
            unitary_counts
        ),
        "unitary_source_operations": (
            unitary_operations
        ),
        "unitary_source_depth_upper_bound": (
            unitary_depth_bound
        ),
        "measured_operation_counts": dict(
            measured_counts
        ),
        "measured_source_operations": (
            measured_operations
        ),
        "measured_source_depth_upper_bound": (
            unitary_depth_bound + 1
        ),
        "compact_measured_size": (
            pre["hierarchical_size"]
            + fourier["fourier_source_operations"]
            + measurement_count
        ),
        "fourier_processing_attached": True,
        "measurement_attached": True,
        "expected_source_operations_until_verified": (
            measured_operations / probability
            if probability > 0.0
            else None
        ),
        "source_operations_for_95_percent": (
            measured_operations * shots95
            if shots95 is not None
            else None
        ),
        "source_operations_for_99_percent": (
            measured_operations * shots99
            if shots99 is not None
            else None
        ),
        "resource_scope": (
            "verified_pre_fourier_measured_fourier_"
            "and_measurement_source_accounting"
        ),
    }


# ============================================================
# EXTENDED REGISTER WIDTH TRADE-OFFS
# ============================================================

def percent_change(original, updated):
    if (
        original is None
        or updated is None
        or original == 0
    ):
        return None

    return (
        100.0
        * (updated - original)
        / original
    )


def extended_width_tradeoffs(rows):
    indexed = {
        resource_key(row): row
        for row in rows
    }

    result = []

    for row in rows:

        width = row["full_scalar_width"]

        if (
            row["k_bits"] != width
            or row["ell_bits"] != width
        ):
            continue

        key = list(
            resource_key(row)
        )

        key[5] += 1
        key[6] += 1

        extended = indexed[
            tuple(key)
        ]

        original_probability = row[
            "verified_candidate_probability"
        ]

        extended_probability = extended[
            "verified_candidate_probability"
        ]

        qubits_added = (
            extended["num_qubits"]
            - row["num_qubits"]
        )

        require(
            qubits_added == 2,
            "Unexpected extended width qubit cost",
        )

        original_expected = row[
            "expected_source_operations_until_verified"
        ]

        extended_expected = extended[
            "expected_source_operations_until_verified"
        ]

        result.append({
            "case_id": row["case_id"],
            "modulus": row["modulus"],
            "architecture": row["architecture"],
            "inversion_schedule": row["inversion_schedule"],
            "composition": row["composition"],
            "stage_policy": row["stage_policy"],
            "full_k_bits": width,
            "full_ell_bits": width,
            "extended_k_bits": width + 1,
            "extended_ell_bits": width + 1,
            "full_qubits": row["num_qubits"],
            "extended_qubits": extended["num_qubits"],
            "qubits_added": qubits_added,
            "full_verified_probability": (
                original_probability
            ),
            "extended_verified_probability": (
                extended_probability
            ),
            "verified_probability_improvement_pp": (
                100.0
                * (
                    extended_probability
                    - original_probability
                )
            ),
            "full_source_operations": (
                row["measured_source_operations"]
            ),
            "extended_source_operations": (
                extended["measured_source_operations"]
            ),
            "source_operation_increase_percent": (
                percent_change(
                    row["measured_source_operations"],
                    extended["measured_source_operations"],
                )
            ),
            "full_expected_source_operations": (
                original_expected
            ),
            "extended_expected_source_operations": (
                extended_expected
            ),
            "expected_source_operation_change_percent": (
                percent_change(
                    original_expected,
                    extended_expected,
                )
            ),
            "full_minimum_shots_95_percent": (
                row["minimum_shots_95_percent"]
            ),
            "extended_minimum_shots_95_percent": (
                extended["minimum_shots_95_percent"]
            ),
            "full_minimum_shots_99_percent": (
                row["minimum_shots_99_percent"]
            ),
            "extended_minimum_shots_99_percent": (
                extended["minimum_shots_99_percent"]
            ),
            "full_source_operations_for_95_percent": (
                row["source_operations_for_95_percent"]
            ),
            "extended_source_operations_for_95_percent": (
                extended["source_operations_for_95_percent"]
            ),
            "source_operation_change_95_percent": (
                percent_change(
                    row["source_operations_for_95_percent"],
                    extended[
                        "source_operations_for_95_percent"
                    ],
                )
            ),
            "full_source_operations_for_99_percent": (
                row["source_operations_for_99_percent"]
            ),
            "extended_source_operations_for_99_percent": (
                extended["source_operations_for_99_percent"]
            ),
            "source_operation_change_99_percent": (
                percent_change(
                    row["source_operations_for_99_percent"],
                    extended[
                        "source_operations_for_99_percent"
                    ],
                )
            ),
        })

    return result


# ============================================================
# REPRODUCIBLE FINITE-SHOT EXPERIMENTS
# ============================================================

def sampling_records(
    problem,
    distribution,
    recovery,
    width_profile,
):
    k_bits = recovery["k_bits"]

    ell_bits = recovery["ell_bits"]

    theoretical = recovery[
        "verified_candidate_probability"
    ]

    runs = []

    for shots in DEFAULT_SHOT_COUNTS:
        for seed in DEFAULT_SEEDS:

            counts = sample_fourier_counts(
                problem,
                distribution,
                shots,
                seed,
            )

            result = analyze_counts(
                problem,
                counts,
                k_bits,
                ell_bits,
            )

            if result["recovered"]:
                require(
                    result["recovered_scalar"]
                    == recovery["reference_scalar"],
                    "Recovered scalar disagrees with reference",
                )

            result["verified_candidates"] = {
                str(key): value
                for key, value in result[
                    "verified_candidates"
                ].items()
            }

            runs.append({
                **result,
                "case_id": recovery["case_id"],
                "modulus": recovery["modulus"],
                "subgroup_order": recovery["subgroup_order"],
                "reference_scalar": recovery["reference_scalar"],
                "width_profile": width_profile,
                "seed": seed,
                "theoretical_single_sample_probability": (
                    theoretical
                ),
                "theoretical_multi_shot_probability": (
                    independent_shot_success_probability(
                        theoretical,
                        shots,
                    )
                ),
                "sampling_method": (
                    "factorized_reference_multinomial"
                ),
            })

    return runs


def summarize_sampling(rows):
    groups = {}

    for row in rows:
        key = (
            row["case_id"],
            row["width_profile"],
            row["shots"],
            row["recovery_policy"],
        )

        groups.setdefault(
            key,
            [],
        ).append(row)

    result = []

    for _, selected in sorted(
        groups.items()
    ):
        first = selected[0]

        successful = sum(
            row["recovered"]
            for row in selected
        )

        verified = sum(
            row["verified_count"]
            for row in selected
        )

        total_shots = sum(
            row["shots"]
            for row in selected
        )

        theoretical = first[
            "theoretical_single_sample_probability"
        ]

        observed = (
            verified / total_shots
        )

        result.append({
            "case_id": first["case_id"],
            "modulus": first["modulus"],
            "subgroup_order": first["subgroup_order"],
            "width_profile": first["width_profile"],
            "k_bits": first["k_bits"],
            "ell_bits": first["ell_bits"],
            "shots": first["shots"],
            "recovery_policy": first["recovery_policy"],
            "seed_count": len(selected),
            "successful_runs": successful,
            "total_shots": total_shots,
            "total_verified_count": verified,
            "observed_run_recovery_probability": (
                successful / len(selected)
            ),
            "observed_single_sample_probability": (
                observed
            ),
            "theoretical_single_sample_probability": (
                theoretical
            ),
            "theoretical_multi_shot_probability": (
                first[
                    "theoretical_multi_shot_probability"
                ]
            ),
            "absolute_single_sample_probability_error": (
                abs(observed - theoretical)
            ),
        })

    return result


# ============================================================
# SUPPLEMENTARY COMPOSITE SUBGROUP STUDY
# ============================================================

def composite_policy_resources():
    curve = PrimeFieldCurve(
        7,
        1,
        0,
    )

    generator = max(
        curve.enumerate_points(),
        key=curve.point_order,
    )

    reference_scalar = 2

    problem = ParameterizedECDLPProblem(
        curve=curve,
        generator=generator,
        public_key=curve.scalar_mul(
            reference_scalar,
            generator,
        ),
    )

    require(
        problem.subgroup_order == 8,
        "Unexpected composite subgroup order",
    )

    result = []

    configurations = (
        ("exact_subgroup_binary", 3, 3),
        ("binary_short_first", 2, 3),
        ("binary_extended", 4, 4),
    )

    for kind, k_bits, ell_bits in configurations:

        distribution = (
            factorized_fourier_distribution(
                problem,
                1 << k_bits,
                1 << ell_bits,
            )
        )

        for policy in (
            "unit_only",
            "solve_congruence",
        ):
            result.append(
                recovery_record(
                    problem,
                    distribution,
                    case_id="toy_composite_p7_a1_b0",
                    reference_scalar=reference_scalar,
                    domain_kind=kind,
                    k_bits=k_bits,
                    ell_bits=ell_bits,
                    policy=policy,
                )
            )

    return result


# ============================================================
# COMPLETE CROSS-FIELD BENCHMARK
# ============================================================

def collect_resources(
    moduli=None,
    *,
    source_directory=PRE_FOURIER_DIRECTORY,
):
    previous, provenance = (
        load_verified_pre_fourier_resources(
            source_directory
        )
    )

    if moduli is None:
        moduli = tuple(
            SUPPORTED_MODULI
        )

    moduli = tuple(moduli)

    require(
        bool(moduli)
        and len(set(moduli)) == len(moduli)
        and set(moduli).issubset(
            SUPPORTED_MODULI
        ),
        "Invalid benchmark modulus selection",
    )

    recovery_rows = []

    measured_rows = []

    sampling_rows = []

    recovery_index = {}

    fourier_cache = {}

    for p in sorted(moduli):

        case = select_curve_case(p)

        problem = ParameterizedECDLPProblem(
            curve=case.curve,
            generator=case.generator,
            public_key=case.public_key,
        )

        selected = [
            row for row in previous
            if row["modulus"] == p
        ]

        require(
            bool(selected),
            "Missing pre-Fourier curve configuration",
        )

        for row in selected:

            require(
                row["case_id"] == case.case_id,
                "Reference case mismatch",
            )

            require(
                row["reference_scalar"]
                == case.reference_scalar,
                "Reference scalar mismatch",
            )

        order = problem.subgroup_order

        ideal = factorized_fourier_distribution(
            problem,
            order,
            order,
        )

        recovery_rows.append(
            recovery_record(
                problem,
                ideal,
                case_id=case.case_id,
                reference_scalar=case.reference_scalar,
                domain_kind="ideal_subgroup_reference",
            )
        )

        widths = sorted({
            (
                row["k_bits"],
                row["ell_bits"],
            )
            for row in selected
        })

        full_width = problem.scalar_bits

        for k_bits, ell_bits in widths:

            distribution = (
                factorized_fourier_distribution(
                    problem,
                    1 << k_bits,
                    1 << ell_bits,
                )
            )

            recovery = recovery_record(
                problem,
                distribution,
                case_id=case.case_id,
                reference_scalar=case.reference_scalar,
                domain_kind="binary",
                k_bits=k_bits,
                ell_bits=ell_bits,
            )

            recovery_rows.append(
                recovery
            )

            recovery_index[
                (
                    case.case_id,
                    k_bits,
                    ell_bits,
                )
            ] = recovery

            if (
                k_bits == ell_bits == full_width
            ):
                width_profile = "full"

            elif (
                k_bits == ell_bits == full_width + 1
            ):
                width_profile = "extended"

            else:
                width_profile = None

            if width_profile is not None:
                sampling_rows.extend(
                    sampling_records(
                        problem,
                        distribution,
                        recovery,
                        width_profile,
                    )
                )

        for row in selected:

            widths = (
                row["k_bits"],
                row["ell_bits"],
            )

            if widths not in fourier_cache:
                fourier_cache[widths] = (
                    fourier_resource_metrics(
                        *widths
                    )
                )

            recovery = recovery_index[
                (
                    case.case_id,
                    *widths,
                )
            ]

            measured_rows.append(
                derive_measured_resources(
                    row,
                    recovery,
                    fourier_cache[widths],
                )
            )

    datasets = {
        "fourier_recovery_resources": recovery_rows,
        "measured_circuit_resources": measured_rows,
        "extended_width_tradeoffs": (
            extended_width_tradeoffs(
                measured_rows
            )
        ),
        "sampling_runs": sampling_rows,
        "sampling_summary": summarize_sampling(
            sampling_rows
        ),
        "composite_policy_resources": (
            composite_policy_resources()
        ),
    }

    return datasets, provenance


# ============================================================
# DETERMINISTIC RESOURCE ARTIFACTS
# ============================================================

def write_resource_artifacts(
    datasets,
    provenance,
    directory=DEFAULT_OUTPUT_DIRECTORY,
):
    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    require(
        set(datasets) == set(DATASETS),
        "Unexpected resource dataset collection",
    )

    output_hashes = {}

    for name in DATASETS:

        rows = datasets[name]

        json_path = directory / f"{name}.json"

        csv_path = directory / f"{name}.csv"

        write_json(
            json_path,
            rows,
        )

        write_csv(
            csv_path,
            rows,
        )

        output_hashes[json_path.name] = (
            sha256_file(json_path)
        )

        output_hashes[csv_path.name] = (
            sha256_file(csv_path)
        )

    manifest = {
        "schema_version": 1,
        "experiment": (
            "ecc_parameterized_ecdlp_fourier_recovery"
        ),
        "source_experiment": (
            provenance["source_experiment"]
        ),
        "python_version": platform.python_version(),
        "qiskit_version": qiskit.__version__,
        "numpy_version": np.__version__,
        "dataset_counts": {
            name: len(datasets[name])
            for name in DATASETS
        },
        "shot_counts": list(DEFAULT_SHOT_COUNTS),
        "seeds": list(DEFAULT_SEEDS),
        "source_sha256": provenance["source_sha256"],
        "input_sha256": provenance["input_sha256"],
        "output_sha256": output_hashes,
        "limitations": [
            "Toy prime-field elliptic curves only",
            "Ideal noise-free Fourier probabilities",
            "Nearest-frequency recovery heuristic",
            "Multinomial reference sampling, not hardware execution",
            "Inherited conservative arithmetic depth upper bounds",
            "No Clifford-T rotation synthesis",
            "No hardware transpilation or routing",
            "No physical fault-tolerant resource overhead",
            "Cumulative operation estimates assume independent runs",
            "Classical recovery workload accounted separately",
            "Five seeds per sampling configuration",
        ],
    }

    write_json(
        directory / "experiment_manifest.json",
        manifest,
    )

    return manifest


def main():
    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--source-dir",
        type=Path,
        default=PRE_FOURIER_DIRECTORY,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )

    args = parser.parse_args()

    print(
        "Verifying pre-Fourier resource dataset."
    )

    datasets, provenance = collect_resources(
        source_directory=args.source_dir,
    )

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        args.output_dir,
    )

    print(
        "\n=== FOURIER RECOVERY RESOURCE DATASETS ==="
    )

    for name, count in manifest[
        "dataset_counts"
    ].items():
        print(f"{name}: {count}")

    rows = datasets[
        "measured_circuit_resources"
    ]

    print("\n=== GLOBAL MEASURED RESOURCES ===")

    print(
        "Minimum qubits:",
        min(row["num_qubits"] for row in rows),
    )

    print(
        "Maximum qubits:",
        max(row["num_qubits"] for row in rows),
    )

    print(
        "Maximum source operations:",
        max(
            row["measured_source_operations"]
            for row in rows
        ),
    )

    print(
        "Maximum source depth upper bound:",
        max(
            row["measured_source_depth_upper_bound"]
            for row in rows
        ),
    )

    print(
        "\nVerified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print("Outputs:", args.output_dir)

    print(
        "PASS: Integrated ECDLP Fourier recovery resources."
    )


if __name__ == "__main__":
    main()