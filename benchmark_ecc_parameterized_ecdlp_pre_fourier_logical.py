"""Parameterized ECDLP preparation and oracle logical resources."""

import argparse
import gc
import hashlib
import json

from collections import Counter
from pathlib import Path

import qiskit

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import PointEncoding

from ecc_parameterized_double_scalar_multiplication import (
    DoubleScalarMultiplicationLayout,
    build_ec_double_scalar_multiplier,
)

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPRegisterLayout,
    build_parameterized_ecdlp_preparation,
)

from ecc_parameterized_gate_accounting import (
    collapse_operation_counts,
    counts_from_records,
    counts_to_records,
)

from ecc_parameterized_logical_resources import (
    load_verified_calibration,
    estimate_histogram_logical_resources,
)

from ecc_parameterized_scalar_logical_accounting import (
    derive_double_scalar_counts,
)

from benchmark_ecc_parameterized_scalar_logical import (
    POLICIES,
    require,
    read_rows,
    canonical_json,
    translation_key,
    verify_double_stage_fields,
    verify_direct_circuit,
    write_json,
    write_csv,
)

from benchmark_ecc_parameterized_addition_logical import (
    verify_manifest,
    sha256_file,
)

ROOT = Path(__file__).resolve().parent

BASE = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_logical"
)

SCALAR_DIRECTORY = BASE / "scalar_resources"

CALIBRATION_DIRECTORY = BASE / "gate_calibration"

SOURCE_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp"
    / "source"
)

DEFAULT_OUTPUT_DIRECTORY = BASE / "pre_fourier_resources"

DATASETS = ("arity_resources", "logical_resources")


def curve_key(row):
    return (
        row["modulus"],
        row["curve_a"],
        row["curve_b"],
    )


def resource_key(row):
    return (
        *curve_key(row),
        row["case_id"],
        row["reference_scalar"],
        canonical_json(row["generator"]),
        canonical_json(row["public_key"]),
        row["architecture"],
        row["inversion_schedule"],
        row["composition"],
        row["stage_policy"],
        row["k_bits"],
        row["ell_bits"],
    )


def pair_key(row):
    return (
        *curve_key(row),
        row["architecture"],
        row["inversion_schedule"],
        row["composition"],
        row["stage_policy"],
        row["k_bits"],
        row["ell_bits"],
        canonical_json(row["base_g"]),
        canonical_json(row["base_q"]),
    )


def job_id(row):
    digest = hashlib.sha256(
        canonical_json(resource_key(row)).encode()
    ).hexdigest()[:20]

    return (
        f'p{row["modulus"]}_'
        f'ecdlp_pre_fourier_{digest}'
    )


def load_verified_inputs():
    provenance = {
        "source_sha256": {},
        "input_sha256": {},
    }

    for directory in (
        SCALAR_DIRECTORY,
        CALIBRATION_DIRECTORY,
        SOURCE_DIRECTORY,
    ):
        verify_manifest(directory, provenance)

    provenance["source_sha256"][
        Path(__file__).name
    ] = sha256_file(Path(__file__))

    arity = read_rows(
        SCALAR_DIRECTORY,
        "arity_resources",
        1488,
    )

    logical = read_rows(
        SCALAR_DIRECTORY,
        "logical_resources",
        2976,
    )

    source = read_rows(
        SOURCE_DIRECTORY,
        "pre_fourier_resources",
        688,
    )

    calibrations, _ = load_verified_calibration(
        CALIBRATION_DIRECTORY
    )

    require(
        len(calibrations) == 54,
        "Unexpected calibration count",
    )

    return arity, logical, source, calibrations, provenance


def build_preparation(row, curve):
    double_layout = DoubleScalarMultiplicationLayout(
        PointEncoding(curve),
        row["k_bits"],
        row["ell_bits"],
        row["architecture"],
        row["inversion_schedule"],
        row["composition"],
    )

    layout = (
        ParameterizedECDLPRegisterLayout
        .from_double_scalar_layout(double_layout)
    )

    preparation = (
        build_parameterized_ecdlp_preparation(layout)
    )

    counts = dict(preparation.count_ops())

    expected = {
        "x": 1,
        "h": row["k_bits"] + row["ell_bits"],
    }

    require(
        counts == expected
        == row["preparation_operation_counts"],
        "Preparation operation mismatch",
    )

    require(
        preparation.num_qubits == row["num_qubits"],
        "Preparation register width mismatch",
    )

    require(
        preparation.depth()
        == row["preparation_depth"]
        == 1,
        "Preparation depth mismatch",
    )

    require(
        preparation.size()
        == row["preparation_source_operations"],
        "Preparation size mismatch",
    )

    require(
        layout.infinity_qubit == row["infinity_qubit"],
        "Infinity register mismatch",
    )

    require(
        list(layout.point_qubits) == row["point_qubits"],
        "Point register mismatch",
    )

    require(
        len(layout.workspace_qubits)
        == row["workspace_qubits"],
        "Workspace register mismatch",
    )

    return counts


def derive_oracle(row, translator, curve):
    require(
        row["generator"] == row["base_g"]
        and row["public_key"] == row["base_q"],
        "ECDLP point identity mismatch",
    )

    require(
        row["oracle_calls"] == 1,
        "Unexpected oracle invocation count",
    )

    verify_double_stage_fields(
        row,
        PointEncoding(curve).encode(INFINITY),
    )

    translator_counts = counts_from_records(
        translator["signature_counts"]
    )

    counts = derive_double_scalar_counts(
        translator_counts,
        row["k_active_stages"],
        row["ell_active_stages"],
        row["k_constant_load_x_count"],
        row["ell_constant_load_x_count"],
    )

    require(
        dict(collapse_operation_counts(counts))
        == row["oracle_operation_counts"],
        "Oracle source histogram mismatch",
    )

    require(
        sum(counts.values())
        == row["oracle_source_operations"],
        "Oracle source operation mismatch",
    )

    width = row["k_bits"] + row["ell_bits"]

    require(
        row["num_qubits"]
        == translator["source_qubits"] - 1 + width,
        "Oracle shared workspace mismatch",
    )

    for prefix in ("k", "ell"):
        expected = (
            row[f"{prefix}_active_stages"]
            * sum(translator_counts.values())
            + row[f"{prefix}_constant_load_x_count"]
        )

        require(
            expected == row[f"{prefix}_source_operations"],
            "Oracle register operation mismatch",
        )

    return counts


def verify_pre_fourier_source(row, preparation):
    counts = Counter(row["oracle_operation_counts"])

    counts.update(preparation)

    require(
        dict(counts) == row["operation_counts"],
        "Pre-Fourier source histogram mismatch",
    )

    require(
        sum(counts.values())
        == row["expanded_source_operations"],
        "Pre-Fourier source operation mismatch",
    )

    require(
        row["expanded_source_depth_upper_bound"]
        == (
            row["oracle_expanded_source_depth_upper_bound"]
            + row["preparation_depth"]
        ),
        "Pre-Fourier source depth mismatch",
    )


def make_arity_row(
    row,
    translator,
    counts,
    matching,
    direct,
):
    return {
        **row,
        "job_id": job_id(row),
        "source_qubits": row["num_qubits"],
        "source_operations": row["expanded_source_operations"],
        "source_operation_counts": row["operation_counts"],
        "source_depth_upper_bound": (
            row["expanded_source_depth_upper_bound"]
        ),
        "source_row_sha256": hashlib.sha256(
            canonical_json(row).encode()
        ).hexdigest(),
        "oracle_signature_counts": counts_to_records(counts),
        "translation_arity_job_id": translator["job_id"],
        "historical_double_scalar_matches": sorted(
            item["job_id"] for item in matching
        ),
        "historical_counterpart_verified": bool(matching),
        "preparation_direct_verified": True,
        "direct_arity_verified": direct,
        "previous_source_counts_verified": True,
        "maximum_controls": max(
            (signature.num_controls for signature in counts),
            default=0,
        ),
        "maximum_mcx_controls": max(
            (
                signature.num_controls
                for signature in counts
                if signature.name == "mcx"
            ),
            default=0,
        ),
        "count_method": (
            "verified_oracle_composition_and_direct_preparation"
        ),
    }


def make_logical_row(arity, calibrations, policy):
    counts = counts_from_records(
        arity["oracle_signature_counts"]
    )

    oracle = dict(
        estimate_histogram_logical_resources(
            counts,
            calibrations,
            policy,
            arity["source_qubits"],
        )
    )

    preparation = arity["preparation_operation_counts"]

    gates = Counter(oracle["gate_counts"])
    gates.update(preparation)

    metadata = {
        key: value
        for key, value in arity.items()
        if key != "oracle_signature_counts"
    }

    result = {
        **metadata,
        **oracle,
        "job_id": f'{arity["job_id"]}_{policy}',
        "arity_job_id": arity["job_id"],
        "source_operations": arity["source_operations"],
        "source_qubits": arity["source_qubits"],
        "mcx_policy": policy,
        "oracle_gate_counts": oracle["gate_counts"],
        "oracle_t_count": oracle["t_count"],
        "oracle_clifford_count": oracle["clifford_count"],
        "preparation_clifford_count": sum(
            preparation.values()
        ),
        "preparation_t_count": 0,
        "gate_counts": dict(sorted(gates.items())),
        "clifford_count": (
            oracle["clifford_count"]
            + sum(preparation.values())
        ),
        "source_count_method": arity["count_method"],
        "resource_scope": (
            "calibrated_pre_fourier_clifford_t_resources"
        ),
        "count_method": (
            "calibrated_oracle_and_exact_clifford_preparation"
        ),
        "t_depth": None,
        "fourier_processing_attached": False,
        "measurement_attached": False,
        "status": "estimated",
    }

    require(
        result["t_count"]
        == gates["t"] + gates["tdg"],
        "Pre-Fourier T-count mismatch",
    )

    require(
        result["clifford_count"] + result["t_count"]
        == sum(gates.values()),
        "Pre-Fourier logical gate total mismatch",
    )

    return result


def collect_resources(curve_keys=None, *, verify_small=True):
    arity, logical, source, calibrations, provenance = (
        load_verified_inputs()
    )

    translation_index = {}
    double_index = {}

    for row in arity:
        if (
            row["operation"] == "point_translation"
            and row["controlled"]
        ):
            key = translation_key(row, True)

            require(
                key not in translation_index,
                "Duplicate translation key",
            )

            translation_index[key] = row

        elif row["operation"] == "double_scalar_multiplication":
            double_index.setdefault(
                pair_key(row),
                [],
            ).append(row)

    require(
        len(translation_index) == 40,
        "Incomplete controlled translation library",
    )

    logical_index = {
        (row["arity_job_id"], row["mcx_policy"]): row
        for row in logical
    }

    require(
        len(logical_index) == len(logical),
        "Duplicate historical logical configuration",
    )

    arity_rows = []
    logical_rows = []

    for row in source:
        if (
            curve_keys is not None
            and curve_key(row) not in curve_keys
        ):
            continue

        curve = PrimeFieldCurve(*curve_key(row))

        translator = translation_index[
            translation_key(row, True)
        ]

        counts = derive_oracle(
            row,
            translator,
            curve,
        )

        preparation = build_preparation(row, curve)

        verify_pre_fourier_source(row, preparation)

        matching = double_index.get(
            pair_key(row),
            [],
        )

        for previous in matching:
            require(
                counts_from_records(
                    previous["signature_counts"]
                ) == counts,
                "Historical oracle arity mismatch",
            )

            require(
                previous["source_qubits"] == row["num_qubits"],
                "Historical oracle width mismatch",
            )

        direct = (
            verify_small
            and curve_key(row) == (5, 2, 1)
            and row["k_bits"] == 1
            and row["ell_bits"] == 1
        )

        if direct:
            circuit = build_ec_double_scalar_multiplier(
                curve,
                tuple(row["generator"]),
                (
                    INFINITY
                    if row["public_key"] is None
                    else tuple(row["public_key"])
                ),
                row["k_bits"],
                row["ell_bits"],
                row["architecture"],
                row["inversion_schedule"],
                row["composition"],
                stage_policy=row["stage_policy"],
            )

            verify_direct_circuit(
                circuit,
                counts,
                row,
            )

            del circuit
            gc.collect()

        arity_row = make_arity_row(
            row,
            translator,
            counts,
            matching,
            direct,
        )

        arity_rows.append(arity_row)

        for policy in POLICIES:
            result = make_logical_row(
                arity_row,
                calibrations,
                policy,
            )

            for previous in matching:
                old = logical_index[
                    (previous["job_id"], policy)
                ]

                for field in (
                    "logical_qubits",
                    "t_count",
                    "t_depth_lower_bound",
                    "t_depth_upper_bound",
                ):
                    require(
                        result[field] == old[field],
                        f"Historical logical mismatch: {field}",
                    )

                require(
                    result["oracle_gate_counts"]
                    == old["gate_counts"],
                    "Historical logical histogram mismatch",
                )

                require(
                    result["oracle_clifford_count"]
                    == old["clifford_count"],
                    "Historical oracle Clifford mismatch",
                )

            logical_rows.append(result)

    datasets = {
        "arity_resources": arity_rows,
        "logical_resources": logical_rows,
    }

    for name, rows in datasets.items():
        require(
            len({row["job_id"] for row in rows})
            == len(rows),
            f"Duplicate job IDs: {name}",
        )

    require(
        len(logical_rows) == 2 * len(arity_rows),
        "Incomplete logical policy coverage",
    )

    if curve_keys is None:
        require(
            len(arity_rows) == 688,
            "Incomplete pre-Fourier configuration grid",
        )

        require(
            len(logical_rows) == 1376,
            "Incomplete pre-Fourier logical grid",
        )

    return datasets, provenance


def write_resource_artifacts(
    datasets,
    provenance,
    directory=DEFAULT_OUTPUT_DIRECTORY,
):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)

    hashes = {}

    for name in DATASETS:
        for suffix, writer in (
            ("json", write_json),
            ("csv", write_csv),
        ):
            path = directory / f"{name}.{suffix}"

            writer(path, datasets[name])

            hashes[path.name] = sha256_file(path)

    arity = datasets["arity_resources"]
    logical = datasets["logical_resources"]

    matching = sum(
        row["historical_counterpart_verified"]
        for row in arity
    )

    manifest = {
        "experiment": (
            "ecc_parameterized_pre_fourier_logical_resources"
        ),
        "qiskit_version": qiskit.__version__,
        "configuration_counts": {
            name: len(datasets[name])
            for name in DATASETS
        },
        "preparation_check_count": sum(
            row["preparation_direct_verified"]
            for row in arity
        ),
        "direct_oracle_check_count": sum(
            row["direct_arity_verified"]
            for row in arity
        ),
        "historical_counterpart_count": matching,
        "derived_without_counterpart_count": (
            len(arity) - matching
        ),
        "maximum_observed_controls": max(
            row["maximum_controls"] for row in arity
        ),
        "maximum_logical_qubits": max(
            row["logical_qubits"] for row in logical
        ),
        "maximum_t_count": max(
            row["t_count"] for row in logical
        ),
        "mcx_policies": list(POLICIES),
        "source_sha256": provenance["source_sha256"],
        "input_sha256": provenance["input_sha256"],
        "output_sha256": hashes,
        "limitations": [
            "Pre-Fourier preparation and oracle only.",
            "Calibrated unsimplified Clifford+T composition.",
            "T-depth reported as compositional bounds.",
            "No Fourier rotation synthesis included.",
            "No physical hardware execution implied.",
        ],
    }

    write_json(
        directory / "experiment_manifest.json",
        manifest,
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

    print("Collecting verified pre-Fourier logical resources.")

    datasets, provenance = collect_resources()

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        args.output_dir,
    )

    print("\n=== PRE-FOURIER LOGICAL SUMMARY ===")

    for name, count in manifest[
        "configuration_counts"
    ].items():
        print(f"{name}: {count:,}")

    for name in (
        "preparation_check_count",
        "direct_oracle_check_count",
        "historical_counterpart_count",
        "derived_without_counterpart_count",
        "maximum_observed_controls",
        "maximum_logical_qubits",
        "maximum_t_count",
    ):
        print(f"{name}: {manifest[name]:,}")

    print(
        "\nVerified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print("Outputs:", args.output_dir)

    print(
        "PASS: Parameterized pre-Fourier "
        "logical resources collected."
    )


if __name__ == "__main__":
    main()
