"""End-to-end parameterized ECDLP logical resource benchmark."""

import argparse
import csv
import hashlib
import json
import math

from collections import Counter
from pathlib import Path

import qiskit

from benchmark_ecc_parameterized_addition_logical import (
    verify_manifest,
)

from benchmark_ecc_parameterized_ecdlp_pre_fourier_logical import (
    resource_key,
)

from ecc_parameterized_ecdlp_rotation_synthesis import (
    EPSILONS,
    load_verified_rotation_library,
)

from ecc_parameterized_ecdlp_fourier_logical import (
    account_inverse_qft,
)


ROOT = Path(__file__).resolve().parent

OUTPUT_ROOT = (
    ROOT / "benchmark_outputs"
)

LOGICAL_ROOT = (
    OUTPUT_ROOT
    / "ecc_parameterized_ecdlp_logical"
)

PRE_DIRECTORY = (
    LOGICAL_ROOT / "pre_fourier_resources"
)

ROTATION_DIRECTORY = (
    LOGICAL_ROOT / "rotation_synthesis"
)

MEASURED_DIRECTORY = (
    OUTPUT_ROOT
    / "ecc_parameterized_ecdlp_fourier"
    / "source"
)

DEFAULT_OUTPUT_DIRECTORY = (
    LOGICAL_ROOT / "end_to_end_resources"
)

POLICIES = (
    "ccx_chain",
    "rccx_chain",
)

SOURCE_FILES = (
    "benchmark_ecc_parameterized_ecdlp_logical.py",
    "ecc_parameterized_ecdlp_fourier_logical.py",
    "benchmark_ecc_parameterized_addition_logical.py",
    "benchmark_ecc_parameterized_ecdlp_pre_fourier_logical.py",
    "ecc_parameterized_ecdlp_rotation_synthesis.py",
    "ecc_ecdlp_fourier.py",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_file(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def row_sha256(row):
    return hashlib.sha256(
        json.dumps(
            row,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()


def read_json(path):
    return json.loads(
        Path(path).read_text()
    )


def merge_counts(*histograms):
    counts = Counter()

    for histogram in histograms:
        counts.update(histogram)

    return dict(sorted(counts.items()))


def required_shots(probability, confidence):
    require(
        0 <= probability <= 1,
        "Invalid success probability.",
    )

    require(
        0 < confidence < 1,
        "Invalid confidence.",
    )

    if probability == 0:
        return None

    if probability == 1:
        return 1

    return max(
        1,
        math.ceil(
            math.log1p(-confidence)
            / math.log1p(-probability)
        ),
    )


def expected_shots(probability):
    require(
        0 <= probability <= 1,
        "Invalid success probability.",
    )

    return (
        1 / probability
        if probability > 0
        else None
    )


def scaled_cost(cost, repetitions):
    return (
        None
        if repetitions is None
        else cost * repetitions
    )


def recovery_bounds(probability, error_bound):
    require(
        math.isfinite(probability)
        and -1e-12 <= probability <= 1 + 1e-12,
        "Invalid ideal recovery probability.",
    )

    require(
        math.isfinite(error_bound)
        and error_bound >= 0,
        "Invalid rotation error bound.",
    )

    ideal = min(
        1.0,
        max(0.0, probability),
    )

    lower = max(
        0.0,
        ideal - error_bound,
    )

    upper = min(
        1.0,
        ideal + error_bound,
    )

    return ideal, lower, upper


def load_verified_inputs():
    provenance = {
        "source_sha256": {},
        "input_sha256": {},
    }

    for directory in (
        PRE_DIRECTORY,
        MEASURED_DIRECTORY,
        ROTATION_DIRECTORY,
    ):
        verify_manifest(
            directory,
            provenance,
        )

    for filename in SOURCE_FILES:
        digest = sha256_file(
            ROOT / filename
        )

        previous = provenance[
            "source_sha256"
        ].get(filename, digest)

        require(
            previous == digest,
            f"Conflicting source hash: {filename}",
        )

        provenance["source_sha256"][
            filename
        ] = digest

    pre = read_json(
        PRE_DIRECTORY / "logical_resources.json"
    )

    measured = read_json(
        MEASURED_DIRECTORY
        / "measured_circuit_resources.json"
    )

    candidates, _ = load_verified_rotation_library(
        ROTATION_DIRECTORY
    )

    require(
        len(pre) == 1376,
        "Unexpected pre-Fourier dataset size.",
    )

    require(
        len(measured) == 688,
        "Unexpected measured source dataset size.",
    )

    require(
        len(candidates) == 58,
        "Unexpected rotation library size.",
    )

    return pre, measured, candidates, provenance


def profile_id(width, epsilon):
    return (
        f"iqft_w{width}_eps_{epsilon:.0e}"
    )


def collect_qft_profiles(candidates):
    profiles = []

    for width in range(1, 11):
        for epsilon in EPSILONS:
            profile = account_inverse_qft(
                candidates,
                width,
                epsilon,
            )

            profiles.append({
                "job_id": profile_id(
                    width,
                    epsilon,
                ),
                **profile,
            })

    require(
        len(profiles) == 30,
        "Unexpected Fourier profile count.",
    )

    return profiles


def derive_logical_resource(
    previous,
    source,
    k_qft,
    ell_qft,
):
    require(
        resource_key(previous)
        == resource_key(source),
        "ECDLP configuration mismatch.",
    )

    k = previous["k_bits"]
    ell = previous["ell_bits"]

    epsilon = k_qft[
        "epsilon_per_rotation"
    ]

    require(
        epsilon
        == ell_qft["epsilon_per_rotation"],
        "Fourier precision mismatch.",
    )

    require(
        k_qft["width"] == k
        and ell_qft["width"] == ell,
        "Fourier register width mismatch.",
    )

    require(
        previous["source_qubits"]
        == source["num_qubits"],
        "Source qubit mismatch.",
    )

    require(
        previous["source_operation_counts"]
        == source["pre_fourier_operation_counts"],
        "Pre-Fourier source count mismatch.",
    )

    require(
        previous["source_operations"]
        == source["pre_fourier_source_operations"],
        "Pre-Fourier source size mismatch.",
    )

    require(
        merge_counts(
            k_qft["source_operation_counts"],
            ell_qft["source_operation_counts"],
        ) == source["fourier_operation_counts"],
        "Fourier source count mismatch.",
    )

    require(
        source["fourier_additional_qubits"] == 0
        and source["measurement_additional_qubits"] == 0
        and k_qft["additional_qubits"] == 0
        and ell_qft["additional_qubits"] == 0,
        "Unexpected additional qubits.",
    )

    require(
        source["measurement_source_operations"]
        == source["num_clbits"]
        == k + ell,
        "Measurement accounting mismatch.",
    )

    require(
        source["probability_scope"]
        == "ideal_noise_free_reference",
        "Unexpected recovery probability scope.",
    )

    require(
        math.isclose(
            source["probability_sum"],
            1.0,
            rel_tol=1e-9,
            abs_tol=1e-9,
        ),
        "Invalid source probability normalization.",
    )

    fourier_t = (
        k_qft["inverse_qft_t_count"]
        + ell_qft["inverse_qft_t_count"]
    )

    fourier_clifford = (
        k_qft["inverse_qft_clifford_count"]
        + ell_qft["inverse_qft_clifford_count"]
    )

    fourier_depth = max(
        k_qft["inverse_qft_t_depth"],
        ell_qft["inverse_qft_t_depth"],
    )

    total_t = (
        previous["t_count"]
        + fourier_t
    )

    total_clifford = (
        previous["clifford_count"]
        + fourier_clifford
    )

    qubits = previous["logical_qubits"]

    counts = merge_counts(
        previous["gate_counts"],
        k_qft["gate_counts"],
        ell_qft["gate_counts"],
    )

    require(
        counts.get("t", 0)
        + counts.get("tdg", 0)
        == total_t,
        "Integrated T-count mismatch.",
    )

    require(
        sum(counts.values())
        == total_t + total_clifford,
        "Integrated gate-count mismatch.",
    )

    depth_lower = max(
        previous["t_depth_lower_bound"],
        fourier_depth,
        (total_t + qubits - 1) // qubits,
    )

    depth_upper = (
        previous["t_depth_upper_bound"]
        + fourier_depth
    )

    require(
        0 <= depth_lower
        <= depth_upper
        <= total_t,
        "Integrated T-depth bounds invalid.",
    )

    error = (
        k_qft["rotation_error_bound"]
        + ell_qft["rotation_error_bound"]
    )

    ideal, lower, upper = recovery_bounds(
        source["verified_candidate_probability"],
        error,
    )

    shots_lower = expected_shots(upper)

    shots_upper = expected_shots(lower)

    shots95_lower = required_shots(
        upper, 0.95
    )

    shots95_upper = required_shots(
        lower, 0.95
    )

    shots99_lower = required_shots(
        upper, 0.99
    )

    shots99_upper = required_shots(
        lower, 0.99
    )

    identity_fields = (
        "case_id",
        "modulus",
        "curve_a",
        "curve_b",
        "field_bits",
        "group_order",
        "subgroup_order",
        "cofactor",
        "generator",
        "public_key",
        "reference_scalar",
        "architecture",
        "inversion_schedule",
        "composition",
        "stage_policy",
        "mcx_policy",
        "full_scalar_width",
        "k_bits",
        "ell_bits",
        "k_domain_size",
        "ell_domain_size",
        "active_stages",
        "skipped_identity_stages",
    )

    return {
        **{
            name: previous[name]
            for name in identity_fields
        },

        "job_id": (
            f'{previous["job_id"]}'
            f'_eps_{epsilon:.0e}'
        ),

        "operation": "ecdlp_end_to_end",

        "pre_fourier_job_id": previous["job_id"],

        "pre_fourier_arity_job_id": (
            previous["arity_job_id"]
        ),

        "pre_fourier_row_sha256": (
            row_sha256(previous)
        ),

        "measured_source_row_sha256": (
            row_sha256(source)
        ),

        "k_qft_profile_id": k_qft["job_id"],

        "ell_qft_profile_id": ell_qft["job_id"],

        "epsilon_per_rotation": epsilon,

        "source_qubits": previous["source_qubits"],

        "logical_qubits": qubits,

        "lowering_extra_qubits": (
            previous["lowering_extra_qubits"]
        ),

        "measurement_count": k + ell,

        "classical_bits": source["num_clbits"],

        "preparation_clifford_count": (
            previous["preparation_clifford_count"]
        ),

        "oracle_clifford_count": (
            previous["oracle_clifford_count"]
        ),

        "oracle_t_count": previous["oracle_t_count"],

        "pre_fourier_t_count": previous["t_count"],

        "pre_fourier_clifford_count": (
            previous["clifford_count"]
        ),

        "fourier_t_count": fourier_t,

        "fourier_clifford_count": fourier_clifford,

        "k_qft_t_count": k_qft["inverse_qft_t_count"],

        "ell_qft_t_count": (
            ell_qft["inverse_qft_t_count"]
        ),

        "k_qft_t_depth": k_qft["inverse_qft_t_depth"],

        "ell_qft_t_depth": (
            ell_qft["inverse_qft_t_depth"]
        ),

        "fourier_t_depth": fourier_depth,

        "gate_counts": counts,

        "t_count": total_t,

        "clifford_count": total_clifford,

        "magic_states": total_t,

        "t_depth": None,

        "pre_fourier_t_depth_lower_bound": (
            previous["t_depth_lower_bound"]
        ),

        "pre_fourier_t_depth_upper_bound": (
            previous["t_depth_upper_bound"]
        ),

        "t_depth_lower_bound": depth_lower,

        "t_depth_upper_bound": depth_upper,

        "source_operation_counts": (
            source["measured_operation_counts"]
        ),

        "source_operations": (
            source["measured_source_operations"]
        ),

        "source_depth_upper_bound": (
            source["measured_source_depth_upper_bound"]
        ),

        "k_qft_rotation_error_bound": (
            k_qft["rotation_error_bound"]
        ),

        "ell_qft_rotation_error_bound": (
            ell_qft["rotation_error_bound"]
        ),

        "rotation_error_bound": error,

        "ideal_recovery_probability": ideal,

        "recovery_probability_lower_bound": lower,

        "recovery_probability_upper_bound": upper,

        "ideal_expected_shots": (
            expected_shots(ideal)
        ),

        "expected_shots_lower_bound": shots_lower,

        "expected_shots_upper_bound": shots_upper,

        "minimum_shots_95_percent_lower_bound": (
            shots95_lower
        ),

        "minimum_shots_95_percent_upper_bound": (
            shots95_upper
        ),

        "minimum_shots_99_percent_lower_bound": (
            shots99_lower
        ),

        "minimum_shots_99_percent_upper_bound": (
            shots99_upper
        ),

        "expected_t_count_lower_bound": (
            scaled_cost(total_t, shots_lower)
        ),

        "expected_t_count_upper_bound": (
            scaled_cost(total_t, shots_upper)
        ),

        "t_count_95_percent_upper_bound": (
            scaled_cost(total_t, shots95_upper)
        ),

        "t_count_99_percent_upper_bound": (
            scaled_cost(total_t, shots99_upper)
        ),

        "finite_conservative_shot_bound": lower > 0,

        "recovery_policy": source["recovery_policy"],

        "probability_scope": (
            "ideal_oracle_with_synthesis_only_bounds"
        ),

        "depth_bound_method": (
            "oracle_bounds_and_parallel_fourier_composition"
        ),

        "resource_scope": (
            "end_to_end_unsimplified_logical_clifford_t"
        ),

        "status": "estimated",
    }


def collect_resources(pre, measured, candidates):
    profiles = collect_qft_profiles(
        candidates
    )

    qft = {
        (
            row["width"],
            row["epsilon_per_rotation"],
        ): row
        for row in profiles
    }

    measured_index = {
        resource_key(row): row
        for row in measured
    }

    require(
        len(measured_index) == len(measured),
        "Duplicate measured configurations.",
    )

    policy_coverage = {}

    for row in pre:
        key = resource_key(row)

        policies = policy_coverage.setdefault(
            key,
            set(),
        )

        policy = row["mcx_policy"]

        require(
            policy not in policies,
            "Duplicate pre-Fourier configuration.",
        )

        policies.add(policy)

    require(
        set(policy_coverage) == set(measured_index),
        "ECDLP source configuration coverage mismatch.",
    )

    require(
        all(
            policies == set(POLICIES)
            for policies in policy_coverage.values()
        ),
        "Incomplete lowering policy coverage.",
    )

    logical = []

    for previous in sorted(
        pre,
        key=lambda row: row["job_id"],
    ):
        source = measured_index[
            resource_key(previous)
        ]

        for epsilon in EPSILONS:
            logical.append(
                derive_logical_resource(
                    previous,
                    source,
                    qft[
                        previous["k_bits"],
                        epsilon,
                    ],
                    qft[
                        previous["ell_bits"],
                        epsilon,
                    ],
                )
            )

    require(
        len(logical)
        == len(measured) * len(POLICIES) * len(EPSILONS),
        "Unexpected integrated resource count.",
    )

    require(
        len({row["job_id"] for row in logical})
        == len(logical),
        "Duplicate integrated job IDs.",
    )

    return {
        "qft_width_resources": profiles,
        "logical_resources": logical,
    }


def csv_value(value):
    if value is None:
        return ""

    if isinstance(value, (dict, list, bool)):
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )

    return value


def write_dataset(directory, name, rows):
    require(
        bool(rows),
        f"Empty resource dataset: {name}",
    )

    json_path = directory / f"{name}.json"

    csv_path = directory / f"{name}.csv"

    json_path.write_text(
        json.dumps(
            rows,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
    )

    fields = sorted(rows[0])

    with csv_path.open(
        "w",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
            lineterminator="\n",
        )

        writer.writeheader()

        for row in rows:
            require(
                set(row) == set(fields),
                "Inconsistent dataset schema.",
            )

            writer.writerow({
                key: csv_value(row[key])
                for key in fields
            })

    return {
        json_path.name: sha256_file(json_path),
        csv_path.name: sha256_file(csv_path),
    }


def precision_summary(logical):
    summary = []

    for epsilon in EPSILONS:
        rows = [
            row for row in logical
            if row["epsilon_per_rotation"] == epsilon
        ]

        positive_ideal = sum(
            row["ideal_recovery_probability"] > 0
            for row in rows
        )

        positive_lower = sum(
            row["finite_conservative_shot_bound"]
            for row in rows
        )

        summary.append({
            "epsilon_per_rotation": epsilon,

            "configuration_count": len(rows),

            "positive_ideal_recovery_count": (
                positive_ideal
            ),

            "positive_recovery_lower_bound_count": (
                positive_lower
            ),

            "unbounded_conservative_shot_count": (
                len(rows) - positive_lower
            ),

            "maximum_t_count": max(
                row["t_count"] for row in rows
            ),

            "maximum_fourier_t_count": max(
                row["fourier_t_count"] for row in rows
            ),

            "maximum_rotation_error_bound": max(
                row["rotation_error_bound"]
                for row in rows
            ),
        })

    return summary


def write_resource_artifacts(
    datasets,
    provenance,
    directory,
):
    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_hashes = {}

    for name, rows in datasets.items():
        output_hashes.update(
            write_dataset(
                directory,
                name,
                rows,
            )
        )

    logical = datasets["logical_resources"]

    manifest = {
        "experiment": (
            "ecc_parameterized_ecdlp_end_to_end_logical"
        ),

        "qiskit_version": qiskit.__version__,

        "source_configuration_count": len({
            resource_key(row)
            for row in logical
        }),

        "dataset_counts": {
            name: len(rows)
            for name, rows in datasets.items()
        },

        "mcx_policies": list(POLICIES),

        "epsilons": list(EPSILONS),

        "maximum_logical_qubits": max(
            row["logical_qubits"]
            for row in logical
        ),

        "maximum_t_count": max(
            row["t_count"]
            for row in logical
        ),

        "precision_summary": (
            precision_summary(logical)
        ),

        "assumptions": [
            "Unsimplified calibrated logical gate counts.",
            "Both inverse QFT registers may execute in parallel.",
            "Pre-Fourier T-depth is represented by bounds.",
            "Recovery bounds assume ideal preparation and oracle.",
            "Rotation errors are combined conservatively.",
            "Shot bounds assume independent repetitions.",
            "Null shot upper bounds indicate no finite certified bound.",
            "Measurement and classical processing costs are separate.",
            "No physical hardware noise or factory costs are included.",
        ],

        "source_sha256": provenance["source_sha256"],

        "input_sha256": provenance["input_sha256"],

        "output_sha256": output_hashes,
    }

    (
        directory / "experiment_manifest.json"
    ).write_text(
        json.dumps(
            manifest,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
    )

    return manifest


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )

    args = parser.parse_args()

    print("Verifying previous benchmark resources.")

    pre, measured, candidates, provenance = (
        load_verified_inputs()
    )

    print("Collecting integrated logical resources.")

    datasets = collect_resources(
        pre,
        measured,
        candidates,
    )

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        args.output_dir,
    )

    print("\n=== END-TO-END LOGICAL RESOURCE SUMMARY ===")

    for name, count in manifest[
        "dataset_counts"
    ].items():
        print(f"{name}: {count:,}")

    print(
        "Maximum logical qubits:",
        manifest["maximum_logical_qubits"],
    )

    print(
        "Maximum T-count:",
        f'{manifest["maximum_t_count"]:,}',
    )

    print("\n=== PRECISION SUMMARY ===")

    for row in manifest["precision_summary"]:
        print(
            f'epsilon={row["epsilon_per_rotation"]:.0e} | '
            f'configurations={row["configuration_count"]:,} | '
            f'positive recovery bounds='
            f'{row["positive_recovery_lower_bound_count"]:,} | '
            f'no finite shot bound='
            f'{row["unbounded_conservative_shot_count"]:,}'
        )

    print(
        "\nVerified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print("Outputs:", args.output_dir)

    print(
        "PASS: Integrated ECDLP logical "
        "resources collected."
    )


if __name__ == "__main__":
    main()
