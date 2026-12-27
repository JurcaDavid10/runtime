"""Verified logical resource estimates for parameterized ECC scalars."""

import argparse
import csv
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

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_point_negation import (
    build_ec_point_negator,
)

from ecc_parameterized_point_translation import (
    build_ec_point_translator,
    build_controlled_ec_point_translator,
)

from ecc_parameterized_scalar_multiplication import (
    build_ec_scalar_multiplier,
)

from ecc_parameterized_double_scalar_multiplication import (
    build_ec_double_scalar_multiplier,
)

from ecc_parameterized_gate_accounting import (
    analyze_arity_hierarchy,
    collapse_operation_counts,
    counts_from_records,
    counts_to_records,
)

from ecc_parameterized_logical_resources import (
    load_verified_calibration,
    estimate_histogram_logical_resources,
)

from ecc_parameterized_scalar_logical_accounting import (
    derive_translation_counts,
    derive_scalar_counts,
    derive_double_scalar_counts,
    validate_stage_accounting,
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

ADDITION_DIRECTORY = BASE / "addition_resources"

CALIBRATION_DIRECTORY = BASE / "gate_calibration"

SCALAR_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_scalar_multiplication"
    / "source"
)

DOUBLE_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_double_scalar_multiplication"
    / "source"
)

DEFAULT_OUTPUT_DIRECTORY = BASE / "scalar_resources"

POLICIES = ("ccx_chain", "rccx_chain")

DATASETS = ("arity_resources", "logical_resources")

EXPECTED_COUNTS = {
    "negation": 40,
    "translation": 80,
    "scalar": 472,
    "double_scalar": 896,
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_rows(directory, name, expected):
    rows = json.loads(
        (directory / f"{name}.json").read_text()
    )

    require(
        len(rows) == expected,
        f"Unexpected configuration count: {name}",
    )

    return rows


def canonical_json(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def curve_key(row):
    return (
        row["modulus"],
        row["curve_a"],
        row["curve_b"],
    )


def base_key(row):
    return curve_key(row) + (row["architecture"],)


def complete_key(row):
    return base_key(row) + (
        row["inversion_schedule"],
        row["composition"],
    )


def translation_key(row, controlled):
    return complete_key(row) + (controlled,)


def make_curve(row):
    return PrimeFieldCurve(*curve_key(row))


def decode_point(value):
    return INFINITY if value is None else tuple(value)


def make_job_id(row):
    fields = (
        "operation",
        "modulus",
        "curve_a",
        "curve_b",
        "architecture",
        "inversion_schedule",
        "composition",
        "controlled",
        "stage_policy",
        "base_case",
        "base_point",
        "base_g",
        "base_q",
        "scalar_bits",
        "k_bits",
        "ell_bits",
        "known_multiplier",
    )

    identity = {
        key: row[key]
        for key in fields
        if key in row
    }

    digest = hashlib.sha256(
        canonical_json(identity).encode()
    ).hexdigest()[:20]

    return (
        f'p{row["modulus"]}_'
        f'{row["operation"]}_'
        f'{row["architecture"]}_{digest}'
    )


def load_verified_inputs():
    provenance = {
        "source_sha256": {},
        "input_sha256": {},
    }

    for directory in (
        ADDITION_DIRECTORY,
        CALIBRATION_DIRECTORY,
        SCALAR_DIRECTORY,
        DOUBLE_DIRECTORY,
    ):
        verify_manifest(directory, provenance)

    for name in (
        Path(__file__).name,
        "ecc_parameterized_scalar_logical_accounting.py",
    ):
        provenance["source_sha256"][name] = (
            sha256_file(ROOT / name)
        )

    calibrations, _ = load_verified_calibration(
        CALIBRATION_DIRECTORY
    )

    require(
        len(calibrations) == 54,
        "Unexpected calibration count",
    )

    datasets = {
        "addition": read_rows(
            ADDITION_DIRECTORY,
            "arity_resources",
            80,
        ),
        "negation": read_rows(
            SCALAR_DIRECTORY,
            "negation_resources",
            40,
        ),
        "translation": read_rows(
            SCALAR_DIRECTORY,
            "translation_resources",
            80,
        ),
        "scalar": read_rows(
            SCALAR_DIRECTORY,
            "scalar_resources",
            472,
        ),
        "double_scalar": read_rows(
            DOUBLE_DIRECTORY,
            "double_scalar_resources",
            896,
        ),
    }

    return datasets, calibrations, provenance


def verify_source_counts(counts, row):
    actual = dict(
        collapse_operation_counts(counts)
    )

    require(
        actual == row["operation_counts"],
        f"Source histogram mismatch: {make_job_id(row)}",
    )

    require(
        sum(counts.values())
        == row["expanded_source_operations"],
        "Source operation total mismatch",
    )


def verify_direct_circuit(circuit, counts, row):
    require(
        circuit.num_qubits == row["num_qubits"],
        "Direct circuit width mismatch",
    )

    actual = Counter(
        analyze_arity_hierarchy(
            circuit
        ).signature_counts
    )

    require(
        actual == counts,
        f"Direct arity mismatch: {make_job_id(row)}",
    )


def verify_stage_fields(row, result):
    for name, value in result.items():
        require(
            row[name] == value,
            f"Stage accounting mismatch: {name}",
        )


def verify_double_stage_fields(row, identity_encoding):
    results = []

    for prefix, encoded_name in (
        ("k", "encoded_g_addends"),
        ("ell", "encoded_q_addends"),
    ):
        result = validate_stage_accounting(
            row[encoded_name],
            row[f"{prefix}_active_stage_indices"],
            row["stage_policy"],
            identity_encoding,
            row[f"{prefix}_constant_load_x_count"],
        )

        require(
            result["active_stages"]
            == row[f"{prefix}_active_stages"],
            "Register active-stage mismatch",
        )

        require(
            len(row[encoded_name])
            == row[f"{prefix}_bits"],
            "Encoded addend width mismatch",
        )

        results.append(result)

    combined = {
        name: sum(result[name] for result in results)
        for name in results[0]
    }

    verify_stage_fields(row, combined)

    combined_indices = (
        list(row["k_active_stage_indices"])
        + [
            row["k_bits"] + index
            for index in row["ell_active_stage_indices"]
        ]
    )

    require(
        combined_indices == row["active_stage_indices"],
        "Combined scalar stage-index mismatch",
    )


def make_arity_row(row, counts, direct, method):
    verify_source_counts(counts, row)

    excluded = {
        "num_qubits",
        "operation_counts",
        "expanded_source_operations",
        "expanded_source_depth_upper_bound",
        "resource_scope",
        "depth_bound_method",
    }

    metadata = {
        key: value
        for key, value in row.items()
        if key not in excluded
    }

    return {
        **metadata,
        "job_id": make_job_id(row),
        "source_qubits": row["num_qubits"],
        "source_operations": sum(counts.values()),
        "source_operation_counts": dict(
            collapse_operation_counts(counts)
        ),
        "source_depth_upper_bound": (
            row["expanded_source_depth_upper_bound"]
        ),
        "source_resource_scope": row["resource_scope"],
        "source_depth_bound_method": row["depth_bound_method"],
        "source_row_sha256": hashlib.sha256(
            canonical_json(row).encode()
        ).hexdigest(),
        "signature_counts": counts_to_records(counts),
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
        "count_method": method,
        "direct_arity_verified": direct,
        "previous_source_counts_verified": True,
    }


def make_logical_row(arity, calibrations, policy):
    counts = counts_from_records(
        arity["signature_counts"]
    )

    resources = dict(
        estimate_histogram_logical_resources(
            counts,
            calibrations,
            policy,
            arity["source_qubits"],
        )
    )

    metadata = {
        key: value
        for key, value in arity.items()
        if key != "signature_counts"
    }

    return {
        **metadata,
        **resources,
        "job_id": f'{arity["job_id"]}_{policy}',
        "arity_job_id": arity["job_id"],
        "mcx_policy": policy,
        "source_count_method": arity["count_method"],
        "t_depth": None,
        "status": "estimated",
    }


def collect_resources(curve_keys=None, *, verify_small=True):
    datasets, calibrations, provenance = (
        load_verified_inputs()
    )

    def selected(row):
        return (
            curve_keys is None
            or curve_key(row) in curve_keys
        )

    complete_index = {}

    for row in datasets["addition"]:
        if (
            row["operation"] == "complete_addition"
            and selected(row)
        ):
            key = complete_key(row)

            require(
                key not in complete_index,
                "Duplicate complete-addition key",
            )

            complete_index[key] = row

    arity_rows = []
    negation_index = {}
    translation_index = {}

    print("Collecting point-negation resources.")

    for row in datasets["negation"]:
        if not selected(row):
            continue

        circuit = build_ec_point_negator(
            make_curve(row),
            row["architecture"],
            controlled=row["controlled"],
        )

        counts = Counter(
            analyze_arity_hierarchy(
                circuit
            ).signature_counts
        )

        require(
            circuit.num_qubits == row["num_qubits"],
            "Negation width mismatch",
        )

        result = make_arity_row(
            row,
            counts,
            True,
            "direct_hierarchical_arity_analysis",
        )

        key = base_key(row) + (row["controlled"],)

        require(
            key not in negation_index,
            "Duplicate negation key",
        )

        negation_index[key] = counts
        arity_rows.append(result)

        del circuit

    print("Collecting point-translation resources.")

    for row in datasets["translation"]:
        if not selected(row):
            continue

        controlled = row["controlled"]

        complete = complete_index[
            complete_key(row)
        ]

        negation = negation_index[
            base_key(row) + (controlled,)
        ]

        counts = derive_translation_counts(
            counts_from_records(
                complete["signature_counts"]
            ),
            negation,
            row["point_bits"],
            controlled,
        )

        require(
            row["num_qubits"]
            == complete["source_qubits"] + int(controlled),
            "Translation source width mismatch",
        )

        direct = (
            verify_small
            and curve_key(row) == (5, 2, 1)
        )

        if direct:
            builder = (
                build_controlled_ec_point_translator
                if controlled
                else build_ec_point_translator
            )

            circuit = builder(
                make_curve(row),
                row["architecture"],
                row["inversion_schedule"],
                row["composition"],
            )

            verify_direct_circuit(
                circuit,
                counts,
                row,
            )

            del circuit
            gc.collect()

        result = make_arity_row(
            row,
            counts,
            direct,
            "verified_forward_translation_composition",
        )

        key = translation_key(row, controlled)

        require(
            key not in translation_index,
            "Duplicate translation key",
        )

        translation_index[key] = (counts, row)
        arity_rows.append(result)

    for category in ("scalar", "double_scalar"):
        print(f"Collecting {category} resources.")

        for row in datasets[category]:
            if not selected(row):
                continue

            curve = make_curve(row)

            identity = PointEncoding(curve).encode(
                INFINITY
            )

            translator, translation_row = (
                translation_index[
                    translation_key(row, True)
                ]
            )

            arithmetic_width = (
                translation_row["num_qubits"] - 1
            )

            if category == "scalar":
                stage_result = validate_stage_accounting(
                    row["encoded_addends"],
                    row["active_stage_indices"],
                    row["stage_policy"],
                    identity,
                    row["constant_load_x_count"],
                )

                verify_stage_fields(row, stage_result)

                require(
                    len(row["encoded_addends"])
                    == row["scalar_bits"],
                    "Scalar encoded width mismatch",
                )

                width = row["scalar_bits"]

                counts = derive_scalar_counts(
                    translator,
                    row["active_stages"],
                    row["constant_load_x_count"],
                )

                direct = (
                    verify_small
                    and curve_key(row) == (5, 2, 1)
                    and width == 1
                    and row["base_case"] == "max_order"
                )

                if direct:
                    circuit = build_ec_scalar_multiplier(
                        curve,
                        decode_point(row["base_point"]),
                        width,
                        row["architecture"],
                        row["inversion_schedule"],
                        row["composition"],
                        stage_policy=row["stage_policy"],
                    )

            else:
                verify_double_stage_fields(
                    row,
                    identity,
                )

                width = (
                    row["k_bits"] + row["ell_bits"]
                )

                require(
                    width == row["total_scalar_bits"],
                    "Double-scalar register width mismatch",
                )

                require(
                    arithmetic_width == row["arithmetic_width"],
                    "Double-scalar arithmetic width mismatch",
                )

                for prefix in ("k", "ell"):
                    expected_operations = (
                        row[f"{prefix}_active_stages"]
                        * sum(translator.values())
                        + row[f"{prefix}_constant_load_x_count"]
                    )

                    require(
                        row[f"{prefix}_source_operations"]
                        == expected_operations,
                        "Register source-operation mismatch",
                    )

                counts = derive_double_scalar_counts(
                    translator,
                    row["k_active_stages"],
                    row["ell_active_stages"],
                    row["k_constant_load_x_count"],
                    row["ell_constant_load_x_count"],
                )

                direct = (
                    verify_small
                    and curve_key(row) == (5, 2, 1)
                    and row["k_bits"] == 1
                    and row["ell_bits"] == 1
                    and row["base_case"] == "same_subgroup"
                )

                if direct:
                    circuit = (
                        build_ec_double_scalar_multiplier(
                            curve,
                            decode_point(row["base_g"]),
                            decode_point(row["base_q"]),
                            row["k_bits"],
                            row["ell_bits"],
                            row["architecture"],
                            row["inversion_schedule"],
                            row["composition"],
                            stage_policy=row["stage_policy"],
                        )
                    )

            require(
                row["num_qubits"]
                == arithmetic_width + width,
                "Shared workspace width mismatch",
            )

            if direct:
                verify_direct_circuit(
                    circuit,
                    counts,
                    row,
                )

                del circuit
                gc.collect()

            arity_rows.append(
                make_arity_row(
                    row,
                    counts,
                    direct,
                    "verified_shared_workspace_composition",
                )
            )

    logical_rows = [
        make_logical_row(
            arity,
            calibrations,
            policy,
        )
        for arity in arity_rows
        for policy in POLICIES
    ]

    result = {
        "arity_resources": arity_rows,
        "logical_resources": logical_rows,
    }

    for name, rows in result.items():
        require(
            len({row["job_id"] for row in rows})
            == len(rows),
            f"Duplicate job IDs: {name}",
        )

    if curve_keys is None:
        require(
            len(arity_rows)
            == sum(EXPECTED_COUNTS.values()),
            "Incomplete arity configuration coverage",
        )

        require(
            len(logical_rows) == 2976,
            "Incomplete logical configuration coverage",
        )

    return result, provenance


def write_json(path, value):
    path.write_text(
        json.dumps(
            value,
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

    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
            lineterminator="\n",
        )

        writer.writeheader()

        for row in rows:
            writer.writerow({
                key: (
                    canonical_json(value)
                    if isinstance(value, (list, dict))
                    else value
                )
                for key, value in row.items()
            })


def write_resource_artifacts(
    datasets,
    provenance,
    output_directory=DEFAULT_OUTPUT_DIRECTORY,
):
    directory = Path(output_directory)
    directory.mkdir(parents=True, exist_ok=True)

    output_hashes = {}

    for name in DATASETS:
        rows = datasets[name]

        for suffix, writer in (
            ("json", write_json),
            ("csv", write_csv),
        ):
            path = directory / f"{name}.{suffix}"

            writer(path, rows)

            output_hashes[path.name] = sha256_file(path)

    arity = datasets["arity_resources"]
    logical = datasets["logical_resources"]

    direct_counts = Counter(
        row["operation"]
        for row in arity
        if row["direct_arity_verified"]
    )

    manifest = {
        "experiment": (
            "ecc_parameterized_scalar_logical_resources"
        ),
        "qiskit_version": qiskit.__version__,
        "configuration_counts": {
            name: len(datasets[name])
            for name in DATASETS
        },
        "arity_operation_counts": dict(
            Counter(row["operation"] for row in arity)
        ),
        "logical_operation_counts": dict(
            Counter(row["operation"] for row in logical)
        ),
        "direct_arity_check_counts": dict(direct_counts),
        "direct_arity_check_count": sum(
            direct_counts.values()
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
        "output_sha256": output_hashes,
        "limitations": [
            "Calibrated unsimplified Clifford+T composition.",
            "T-depth reported as compositional bounds.",
            "Clean lowering workspace reused between gates.",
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

    print("Verifying previous benchmark resources.")

    datasets, provenance = collect_resources()

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        args.output_dir,
    )

    print("\n=== SCALAR LOGICAL RESOURCE SUMMARY ===")

    for name, count in (
        manifest["configuration_counts"].items()
    ):
        print(f"{name}: {count:,}")

    print("\n=== DIRECT ARITY CHECKS ===")

    for name, count in (
        manifest["direct_arity_check_counts"].items()
    ):
        print(f"{name}: {count}")

    print(
        "\nMaximum controls:",
        manifest["maximum_observed_controls"],
    )

    print(
        "Maximum logical qubits:",
        manifest["maximum_logical_qubits"],
    )

    print(
        "Maximum T-count:",
        f'{manifest["maximum_t_count"]:,}',
    )

    print("\nVerified output artifacts:",
          len(manifest["output_sha256"]))

    print("Outputs:", args.output_dir)

    print(
        "PASS: Parameterized scalar logical "
        "resources collected."
    )


if __name__ == "__main__":
    main()
