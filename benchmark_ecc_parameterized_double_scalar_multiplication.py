"""Verified source resources for parameterized ECC double-scalar multiplication."""

import argparse
import json
import platform

from math import gcd
from pathlib import Path

import qiskit

from ecc_parameterized_reference import INFINITY

from ecc_parameterized_point_encoding import PointEncoding

from ecc_parameterized_complete_addition import COMPOSITIONS

from ecc_parameterized_scalar_multiplication import (
    STAGE_POLICIES,
    resolve_scalar_width,
)

from ecc_parameterized_double_scalar_multiplication import (
    DoubleScalarMultiplicationLayout,
)

from parameterized_modular_arithmetic import ARCHITECTURES

from benchmark_ecc_parameterized_complete_addition import (
    SOURCE_LEAF_GATES,
    benchmark_curves,
)

from benchmark_ecc_parameterized_scalar_multiplication import (
    DEFAULT_OUTPUT_DIRECTORY as SCALAR_DIRECTORY,
    benchmark_base_points,
    curve_fields,
    curve_key,
    row_curve_key,
    derive_scalar,
    merge_counts,
    resource_metrics,
    reduction_percent,
    require,
    relative_path,
    sha256_file,
    validate_operation_counts,
    verify_hash,
    write_csv,
    write_json,
)


ROOT = Path(__file__).resolve().parent

DEFAULT_OUTPUT_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_double_scalar_multiplication"
    / "source"
)

NEW_SOURCE_FILES = (
    "ecc_parameterized_double_scalar_multiplication.py",
    "benchmark_ecc_parameterized_double_scalar_multiplication.py",
)

COMPARISON_DATASETS = (
    "stage_policy_comparisons",
    "double_scalar_composition_comparisons",
    "workspace_comparisons",
)


def translation_key(row):
    return (
        *row_curve_key(row),
        row["architecture"],
        row["inversion_schedule"],
        row["composition"],
    )


def load_verified_translation_resources(
    directory=SCALAR_DIRECTORY,
):
    """Load verified controlled-translation component resources."""

    directory = Path(directory).resolve()

    manifest_path = directory / "experiment_manifest.json"

    manifest = json.loads(
        manifest_path.read_text()
    )

    require(
        manifest["schema_version"] == 1,
        "Unsupported scalar resource manifest schema",
    )

    require(
        manifest["experiment"]
        == "ecc_parameterized_scalar_multiplication",
        "Unexpected scalar input experiment",
    )

    require(
        manifest["qiskit_version"] == qiskit.__version__,
        "Qiskit version differs from input experiment",
    )

    require(
        set(manifest["source_leaf_gates"])
        == set(SOURCE_LEAF_GATES),
        "Source leaf gate policy mismatch",
    )

    require(
        manifest["configuration_count"] == 592,
        "Unexpected scalar resource dataset size",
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

            verify_hash(path, expected)

    rows = json.loads(
        (directory / "translation_resources.json").read_text()
    )

    require(
        len(rows) == 80,
        "Unexpected translation dataset size",
    )

    indexed = {}

    for row in rows:
        if not row["controlled"]:
            continue

        key = translation_key(row)

        require(
            key not in indexed,
            f"Duplicate controlled translation: {key}",
        )

        require(
            row["operation"] == "point_translation",
            "Unexpected translation operation",
        )

        require(
            row["resource_scope"]
            == "verified_hierarchical_composition",
            "Unexpected translation resource scope",
        )

        validate_operation_counts(
            row["operation_counts"],
            row["expanded_source_operations"],
        )

        indexed[key] = row

    expected_keys = {
        (
            *curve_key(curve),
            architecture,
            "factorized",
            composition,
        )
        for curve in benchmark_curves()
        for architecture in ARCHITECTURES
        for composition in COMPOSITIONS
    }

    require(
        len(expected_keys) == 40,
        "Unexpected controlled translation grid size",
    )

    require(
        set(indexed) == expected_keys,
        "Controlled translation configuration mismatch",
    )

    inputs = dict(
        manifest["input_sha256"]
    )

    inputs[relative_path(manifest_path)] = sha256_file(
        manifest_path
    )

    for filename, digest in manifest["output_sha256"].items():
        inputs[
            relative_path(directory / filename)
        ] = digest

    provenance = {
        "input_sha256": inputs,
        "previous_source_sha256": dict(
            manifest["source_sha256"]
        ),
    }

    return indexed, provenance


def benchmark_base_pairs(curve):
    """Select deterministic synthetic double-scalar workloads."""

    label, base_g = benchmark_base_points(curve)[0]

    require(
        label == "max_order",
        "Unexpected primary base-point selection",
    )

    order = curve.point_order(base_g)

    # Select a nontrivial coprime multiplier whenever one
    # exists, so Q belongs to the same subgroup and has
    # the same order as G.

    multiplier = next(
        (
            value
            for value in range(2, order)
            if gcd(value, order) == 1
        ),
        1,
    )

    base_q = curve.scalar_mul(
        multiplier,
        base_g,
    )

    require(
        curve.point_order(base_q) == order,
        "Same-subgroup base order mismatch",
    )

    cases = [
        {
            "base_case": "same_subgroup",
            "base_g": base_g,
            "base_q": base_q,
            "known_multiplier": multiplier,
        },
    ]

    # Include deliberately selected exceptional workloads
    # to quantify identity-stage elimination.

    if curve_key(curve) == (7, 1, 0):
        low_order = (0, 0)

        require(
            curve.point_order(low_order) == 2,
            "Unexpected order-two point",
        )

        cases.extend([
            {
                "base_case": "mixed_order",
                "base_g": base_g,
                "base_q": low_order,
                "known_multiplier": None,
            },
            {
                "base_case": "order_two_infinity",
                "base_g": low_order,
                "base_q": INFINITY,
                "known_multiplier": None,
            },
        ])

    return tuple(cases)


def benchmark_width_pairs(
    curve,
    base_g,
    base_q,
):
    """Select fixed, asymmetric and subgroup-width configurations."""

    full_k = resolve_scalar_width(
        curve,
        base_g,
    )

    full_ell = resolve_scalar_width(
        curve,
        base_q,
    )

    return tuple(sorted({
        (1, 1),
        (2, 2),
        (4, 4),
        (8, 8),
        (2, 4),
        (4, 2),
        (full_k, full_ell),
        (full_k + 1, full_ell),
        (full_k, full_ell + 1),
        (full_k + 1, full_ell + 1),
    }))


def derive_double_scalar(
    curve,
    translation,
    base_g,
    base_q,
    k_bits,
    ell_bits,
    base_case,
    stage_policy,
    known_multiplier=None,
):
    """Derive exact source counts using two scalar components."""

    require(
        translation["controlled"] is True,
        "Controlled translation resources are required",
    )

    require(
        row_curve_key(translation) == curve_key(curve),
        "Double-scalar curve mismatch",
    )

    architecture = translation["architecture"]

    schedule = translation["inversion_schedule"]

    composition = translation["composition"]

    encoding = PointEncoding(curve)

    layout = DoubleScalarMultiplicationLayout(
        encoding,
        k_bits,
        ell_bits,
        architecture,
        schedule,
        composition,
    )

    # Reuse the independently validated scalar accounting
    # methodology for each block.

    k_resource = derive_scalar(
        curve,
        translation,
        base_g,
        k_bits,
        "base_g",
        stage_policy,
    )

    ell_resource = derive_scalar(
        curve,
        translation,
        base_q,
        ell_bits,
        "base_q",
        stage_policy,
    )

    counts = merge_counts(
        (k_resource["operation_counts"], 1),
        (ell_resource["operation_counts"], 1),
    )

    k_active = k_resource["active_stages"]

    ell_active = ell_resource["active_stages"]

    active_stages = k_active + ell_active

    load_operations = (
        k_resource["constant_load_x_count"]
        + ell_resource["constant_load_x_count"]
    )

    expected_operations = (
        active_stages
        * translation["expanded_source_operations"]
        + load_operations
    )

    require(
        sum(counts.values()) == expected_operations,
        "Double-scalar component accounting mismatch",
    )

    hierarchical_size = (
        k_resource["hierarchical_size"]
        + ell_resource["hierarchical_size"]
    )

    require(
        hierarchical_size
        == active_stages + load_operations,
        "Double-scalar hierarchical size mismatch",
    )

    expanded_depth = (
        k_resource["expanded_source_depth_upper_bound"]
        + ell_resource["expanded_source_depth_upper_bound"]
    )

    shared_width = layout.num_qubits

    require(
        shared_width
        == layout.arithmetic_width + k_bits + ell_bits,
        "Shared double-scalar register width mismatch",
    )

    # Model two scalar accumulators that share their point
    # accumulator and scalar controls but retain separate
    # temporary arithmetic workspaces.

    separate_width = (
        k_resource["num_qubits"]
        + ell_resource["num_qubits"]
        - layout.point_bits
    )

    qubits_saved = separate_width - shared_width

    require(
        qubits_saved
        == layout.arithmetic_width - layout.point_bits,
        "Workspace sharing calculation mismatch",
    )

    active_indices = (
        list(k_resource["active_stage_indices"])
        + [
            k_bits + index
            for index in ell_resource[
                "active_stage_indices"
            ]
        ]
    )

    return {
        **curve_fields(curve),

        "group_order": translation["group_order"],

        "operation": "double_scalar_multiplication",

        "architecture": architecture,

        "inversion_schedule": schedule,

        "composition": composition,

        "stage_policy": stage_policy,

        "base_case": base_case,

        "known_multiplier": known_multiplier,

        "base_g": k_resource["base_point"],

        "base_q": ell_resource["base_point"],

        "base_g_order": k_resource["base_order"],

        "base_q_order": ell_resource["base_order"],

        "full_k_width": k_resource["full_scalar_width"],

        "full_ell_width": ell_resource["full_scalar_width"],

        "k_bits": k_bits,

        "ell_bits": ell_bits,

        "total_scalar_bits": k_bits + ell_bits,

        "point_bits": layout.point_bits,

        "arithmetic_width": layout.arithmetic_width,

        "k_offset": layout.k_offset,

        "ell_offset": layout.ell_offset,

        "encoded_g_addends": k_resource["encoded_addends"],

        "encoded_q_addends": ell_resource["encoded_addends"],

        "k_active_stage_indices": (
            k_resource["active_stage_indices"]
        ),

        "ell_active_stage_indices": (
            ell_resource["active_stage_indices"]
        ),

        "active_stage_indices": active_indices,

        "k_active_stages": k_active,

        "ell_active_stages": ell_active,

        "active_stages": active_stages,

        "identity_stages": (
            k_resource["identity_stages"]
            + ell_resource["identity_stages"]
        ),

        "skipped_identity_stages": (
            k_bits + ell_bits - active_stages
        ),

        "k_constant_load_x_count": (
            k_resource["constant_load_x_count"]
        ),

        "ell_constant_load_x_count": (
            ell_resource["constant_load_x_count"]
        ),

        "constant_load_x_count": load_operations,

        "k_source_operations": (
            k_resource["expanded_source_operations"]
        ),

        "ell_source_operations": (
            ell_resource["expanded_source_operations"]
        ),

        "shared_arithmetic_workspace": True,

        "separate_workspace_num_qubits": separate_width,

        "workspace_qubits_saved": qubits_saved,

        "workspace_qubit_reduction_percent": (
            reduction_percent(
                separate_width,
                shared_width,
            )
        ),

        **resource_metrics(
            counts=counts,
            num_qubits=shared_width,
            hierarchical_size=hierarchical_size,
            hierarchical_depth=None,
            hierarchical_depth_upper_bound=hierarchical_size,
            expanded_depth_upper_bound=expanded_depth,
            resource_scope="verified_hierarchical_composition",
            depth_bound_method="conservative_serial_composition",
        ),
    }


def comparison_identity(row):
    return {
        key: row[key]
        for key in (
            "modulus",
            "curve_a",
            "curve_b",
            "field_bits",
            "architecture",
            "inversion_schedule",
            "base_case",
            "known_multiplier",
            "base_g",
            "base_q",
            "base_g_order",
            "base_q_order",
            "full_k_width",
            "full_ell_width",
            "k_bits",
            "ell_bits",
            "total_scalar_bits",
        )
    }


def comparison_key(row):
    return (
        *row_curve_key(row),
        row["architecture"],
        row["inversion_schedule"],
        row["base_case"],
        row["k_bits"],
        row["ell_bits"],
    )


def group_comparisons(
    rows,
    fixed_field,
    comparison_field,
):
    grouped = {}

    for row in rows:
        key = (
            *comparison_key(row),
            row[fixed_field],
        )

        group = grouped.setdefault(key, {})

        value = row[comparison_field]

        require(
            value not in group,
            f"Duplicate comparison configuration: {key}",
        )

        group[value] = row

    return grouped


def stage_policy_comparisons(rows):
    grouped = group_comparisons(
        rows,
        "composition",
        "stage_policy",
    )

    comparisons = []

    for group in grouped.values():
        require(
            set(group) == set(STAGE_POLICIES),
            "Incomplete stage policy comparison",
        )

        dense = group["dense"]

        compact = group["skip_identity"]

        before = dense["expanded_source_operations"]

        after = compact["expanded_source_operations"]

        require(
            before >= after,
            "Identity-stage elimination increased source cost",
        )

        require(
            dense["num_qubits"] == compact["num_qubits"],
            "Stage policy changed the register layout",
        )

        comparisons.append({
            **comparison_identity(dense),

            "composition": dense["composition"],

            "num_qubits": dense["num_qubits"],

            "dense_active_stages": dense["active_stages"],

            "skip_identity_active_stages": (
                compact["active_stages"]
            ),

            "stages_saved": (
                dense["active_stages"]
                - compact["active_stages"]
            ),

            "dense_source_operations": before,

            "skip_identity_source_operations": after,

            "source_operations_saved": before - after,

            "source_operation_reduction_percent": (
                reduction_percent(before, after)
            ),

            "dense_expanded_depth_upper_bound": (
                dense["expanded_source_depth_upper_bound"]
            ),

            "skip_identity_expanded_depth_upper_bound": (
                compact["expanded_source_depth_upper_bound"]
            ),
        })

    return comparisons


def double_scalar_composition_comparisons(rows):
    grouped = group_comparisons(
        rows,
        "stage_policy",
        "composition",
    )

    comparisons = []

    for group in grouped.values():
        require(
            set(group) == set(COMPOSITIONS),
            "Incomplete double-scalar composition comparison",
        )

        candidate = group["candidate_copy"]

        controlled = group["controlled_copy"]

        before = candidate["expanded_source_operations"]

        after = controlled["expanded_source_operations"]

        comparisons.append({
            **comparison_identity(candidate),

            "stage_policy": candidate["stage_policy"],

            "active_stages": candidate["active_stages"],

            "candidate_copy_qubits": candidate["num_qubits"],

            "controlled_copy_qubits": controlled["num_qubits"],

            "qubits_saved": (
                candidate["num_qubits"]
                - controlled["num_qubits"]
            ),

            "candidate_copy_source_operations": before,

            "controlled_copy_source_operations": after,

            "source_operations_saved": before - after,

            "source_operation_reduction_percent": (
                reduction_percent(before, after)
            ),

            "candidate_copy_expanded_depth_upper_bound": (
                candidate["expanded_source_depth_upper_bound"]
            ),

            "controlled_copy_expanded_depth_upper_bound": (
                controlled["expanded_source_depth_upper_bound"]
            ),
        })

    return comparisons


def workspace_comparisons(rows):
    return [
        {
            **comparison_identity(row),

            "composition": row["composition"],

            "stage_policy": row["stage_policy"],

            "shared_accumulator_qubits": row["point_bits"],

            "shared_workspace_num_qubits": row["num_qubits"],

            "separate_workspace_num_qubits": (
                row["separate_workspace_num_qubits"]
            ),

            "qubits_saved": row["workspace_qubits_saved"],

            "qubit_reduction_percent": (
                row["workspace_qubit_reduction_percent"]
            ),

            "shared_workspace_source_operations": (
                row["expanded_source_operations"]
            ),

            "separate_workspace_source_operations": (
                row["expanded_source_operations"]
            ),

            "comparison_scope": (
                "same_accumulator_separate_temporary_workspace"
            ),
        }
        for row in rows
    ]


def collect_source_resources(
    curves=None,
    *,
    scalar_directory=SCALAR_DIRECTORY,
):
    translations, provenance = (
        load_verified_translation_resources(
            scalar_directory
        )
    )

    if curves is None:
        curves = benchmark_curves()

    curves = tuple(curves)

    require(
        bool(curves),
        "At least one curve is required",
    )

    require(
        len({curve_key(curve) for curve in curves})
        == len(curves),
        "Duplicate benchmark curves",
    )

    rows = []

    for curve in curves:
        base_cases = benchmark_base_pairs(curve)

        for architecture in ARCHITECTURES:
            for composition in COMPOSITIONS:
                key = (
                    *curve_key(curve),
                    architecture,
                    "factorized",
                    composition,
                )

                translation = translations[key]

                for case in base_cases:
                    widths = benchmark_width_pairs(
                        curve,
                        case["base_g"],
                        case["base_q"],
                    )

                    for k_bits, ell_bits in widths:
                        for policy in STAGE_POLICIES:
                            rows.append(
                                derive_double_scalar(
                                    curve,
                                    translation,
                                    case["base_g"],
                                    case["base_q"],
                                    k_bits,
                                    ell_bits,
                                    case["base_case"],
                                    policy,
                                    case["known_multiplier"],
                                )
                            )

    datasets = {
        "double_scalar_resources": rows,

        "stage_policy_comparisons": (
            stage_policy_comparisons(rows)
        ),

        "double_scalar_composition_comparisons": (
            double_scalar_composition_comparisons(rows)
        ),

        "workspace_comparisons": (
            workspace_comparisons(rows)
        ),
    }

    return datasets, provenance


def write_resource_artifacts(
    datasets,
    provenance,
    output_directory=DEFAULT_OUTPUT_DIRECTORY,
):
    output_directory = Path(output_directory)

    output_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    source_hashes = dict(
        provenance["previous_source_sha256"]
    )

    for filename, expected in source_hashes.items():
        verify_hash(
            ROOT / filename,
            expected,
        )

    for filename in NEW_SOURCE_FILES:
        source_hashes[filename] = sha256_file(
            ROOT / filename
        )

    for filename, expected in (
        provenance["input_sha256"].items()
    ):
        verify_hash(
            ROOT / filename,
            expected,
        )

    output_hashes = {}

    for name, rows in datasets.items():
        json_path = output_directory / f"{name}.json"

        csv_path = output_directory / f"{name}.csv"

        write_json(json_path, rows)

        write_csv(csv_path, rows)

        for path in (json_path, csv_path):
            output_hashes[path.name] = sha256_file(
                path
            )

    comparison_counts = {
        name: len(datasets[name])
        for name in COMPARISON_DATASETS
    }

    manifest = {
        "schema_version": 1,

        "experiment": (
            "ecc_parameterized_double_scalar_multiplication"
        ),

        "resource_scope": (
            "verified_hierarchical_composition"
        ),

        "python_version": platform.python_version(),

        "qiskit_version": qiskit.__version__,

        "source_leaf_gates": sorted(SOURCE_LEAF_GATES),

        "configuration_count": len(
            datasets["double_scalar_resources"]
        ),

        "comparison_count": sum(
            comparison_counts.values()
        ),

        "comparison_counts": comparison_counts,

        "source_sha256": source_hashes,

        "input_sha256": provenance["input_sha256"],

        "output_sha256": output_hashes,

        "limitations": [
            "Toy prime-field curves only",

            "Fixed classical base points",

            "Synthetic same-subgroup base point pairs "
            "with known multipliers",

            "Factorized inversion schedule only",

            "Source operation counts only",

            "Expanded source depths are upper bounds",

            "No Clifford-T decomposition",

            "No hardware transpilation or routing",

            "No physical fault-tolerant overhead",

            "Double-scalar resources derived from "
            "integrity-verified component resources",

            "Separate-workspace baseline shares the "
            "point accumulator but duplicates temporary "
            "arithmetic workspace",

            "Explicit accounting validation limited "
            "to selected small-field configurations",

            "Identity-stage optimization is based on "
            "known classical addends",
        ],
    }

    write_json(
        output_directory / "experiment_manifest.json",
        manifest,
    )

    return manifest


def main():
    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )

    args = parser.parse_args()

    print(
        "Verifying controlled translation input resources."
    )

    datasets, provenance = collect_source_resources()

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        args.output_dir,
    )

    rows = datasets["double_scalar_resources"]

    print("\n=== DOUBLE-SCALAR SOURCE CONFIGURATIONS ===")

    print(
        "Configurations:",
        manifest["configuration_count"],
    )

    print(
        "Minimum qubits:",
        min(row["num_qubits"] for row in rows),
    )

    print(
        "Maximum qubits:",
        max(row["num_qubits"] for row in rows),
    )

    print(
        "Maximum expanded source operations:",
        max(
            row["expanded_source_operations"]
            for row in rows
        ),
    )

    print("\n=== COMPARISONS ===")

    for name, count in (
        manifest["comparison_counts"].items()
    ):
        print(f"{name}: {count}")

    print(
        "Total:",
        manifest["comparison_count"],
    )

    print("\n=== OPTIMIZATION SUMMARY ===")

    print(
        "Maximum identity-stage reduction: "
        f"{max(row['source_operation_reduction_percent'] for row in datasets['stage_policy_comparisons']):.6f}%"
    )

    print(
        "Maximum composition reduction: "
        f"{max(row['source_operation_reduction_percent'] for row in datasets['double_scalar_composition_comparisons']):.6f}%"
    )

    print(
        "Maximum workspace qubits saved:",
        max(
            row["qubits_saved"]
            for row in datasets["workspace_comparisons"]
        ),
    )

    print(
        "Maximum workspace qubit reduction: "
        f"{max(row['qubit_reduction_percent'] for row in datasets['workspace_comparisons']):.6f}%"
    )

    print(
        "Verified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print(f"\nOutputs: {args.output_dir}")

    print(
        "PASS: Parameterized double-scalar source resources collected."
    )


if __name__ == "__main__":
    main()