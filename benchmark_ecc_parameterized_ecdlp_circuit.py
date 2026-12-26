"""Verified source resources for parameterized pre-Fourier ECDLP circuits."""

import argparse
import json
import platform

from pathlib import Path

import qiskit

from ecc_parameterized_curve_selection import (
    select_curve_cases,
)

from ecc_parameterized_point_encoding import PointEncoding

from ecc_parameterized_complete_addition import COMPOSITIONS

from ecc_parameterized_scalar_multiplication import STAGE_POLICIES

from ecc_parameterized_double_scalar_multiplication import (
    DoubleScalarMultiplicationLayout,
)

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPProblem,
    ParameterizedECDLPRegisterLayout,
    build_parameterized_ecdlp_preparation,
)

from parameterized_modular_arithmetic import ARCHITECTURES

from benchmark_ecc_parameterized_complete_addition import (
    SOURCE_LEAF_GATES,
)

from benchmark_ecc_parameterized_scalar_multiplication import (
    curve_key,
    row_curve_key,
    merge_counts,
    reduction_percent,
    require,
    relative_path,
    sha256_file,
    verify_hash,
    write_csv,
    write_json,
)

from benchmark_ecc_parameterized_double_scalar_multiplication import (
    DEFAULT_OUTPUT_DIRECTORY as DOUBLE_SCALAR_DIRECTORY,
    load_verified_translation_resources,
    derive_double_scalar,
)


ROOT = Path(__file__).resolve().parent

DEFAULT_OUTPUT_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp"
    / "source"
)

PRE_FOURIER_LEAF_GATES = frozenset(
    set(SOURCE_LEAF_GATES) | {"h"}
)

NEW_SOURCE_FILES = (
    "ecc_parameterized_ecdlp_circuit.py",
    "benchmark_ecc_parameterized_ecdlp_circuit.py",
)

COMPARISON_DATASETS = (
    "composition_comparisons",
    "stage_policy_comparisons",
    "extended_width_comparisons",
)


def load_verified_components(
    directory=DOUBLE_SCALAR_DIRECTORY,
):
    """Verify double-scalar provenance and translation components."""

    directory = Path(directory).resolve()

    manifest_path = directory / "experiment_manifest.json"

    manifest = json.loads(
        manifest_path.read_text()
    )

    require(
        manifest["schema_version"] == 1,
        "Unsupported double-scalar manifest schema",
    )

    require(
        manifest["experiment"]
        == "ecc_parameterized_double_scalar_multiplication",
        "Unexpected double-scalar experiment",
    )

    require(
        manifest["qiskit_version"] == qiskit.__version__,
        "Qiskit version mismatch",
    )

    require(
        manifest["configuration_count"] == 896,
        "Unexpected double-scalar configuration count",
    )

    require(
        set(manifest["source_leaf_gates"])
        == set(SOURCE_LEAF_GATES),
        "Source leaf gate policy mismatch",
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

    # Reuse the previously verified controlled-translation
    # components. Double-scalar costs will be recalculated
    # for the exact reference generator and public point.

    translations, _ = (
        load_verified_translation_resources()
    )

    inputs = dict(
        manifest["input_sha256"]
    )

    inputs[
        relative_path(manifest_path)
    ] = sha256_file(manifest_path)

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

    return translations, provenance


def benchmark_width_pairs(problem):
    """Select fixed, asymmetric, full and extended binary domains."""

    width = problem.scalar_bits

    return tuple(sorted({
        (1, 1),
        (2, 2),
        (4, 4),
        (8, 8),
        (2, 4),
        (4, 2),
        (width, width),
        (width, width + 1),
        (width + 1, width),
        (width + 1, width + 1),
    }))


def derive_pre_fourier(
    problem,
    translation,
    k_bits,
    ell_bits,
    stage_policy,
    *,
    case_id,
    reference_scalar,
):
    """Measure preparation and derive exact oracle source counts."""

    curve = problem.curve

    architecture = translation["architecture"]

    schedule = translation["inversion_schedule"]

    composition = translation["composition"]

    oracle = derive_double_scalar(
        curve,
        translation,
        problem.generator,
        problem.public_key,
        k_bits,
        ell_bits,
        "ecdlp_reference",
        stage_policy,
        reference_scalar,
    )

    double_layout = DoubleScalarMultiplicationLayout(
        PointEncoding(curve),
        k_bits,
        ell_bits,
        architecture,
        schedule,
        composition,
    )

    layout = (
        ParameterizedECDLPRegisterLayout
        .from_double_scalar_layout(double_layout)
    )

    preparation = (
        build_parameterized_ecdlp_preparation(layout)
    )

    preparation_counts = dict(
        preparation.count_ops()
    )

    require(
        preparation_counts == {
            "x": 1,
            "h": k_bits + ell_bits,
        },
        "Unexpected ECDLP preparation operations",
    )

    require(
        preparation.num_qubits == oracle["num_qubits"],
        "ECDLP preparation and oracle width mismatch",
    )

    require(
        preparation.depth() == 1,
        "Unexpected ECDLP preparation depth",
    )

    counts = merge_counts(
        (preparation_counts, 1),
        (oracle["operation_counts"], 1),
    )

    require(
        set(counts).issubset(PRE_FOURIER_LEAF_GATES),
        "Unexpected pre-Fourier source gate",
    )

    total_operations = (
        oracle["expanded_source_operations"]
        + preparation.size()
    )

    require(
        sum(counts.values()) == total_operations,
        "Pre-Fourier operation count mismatch",
    )

    expanded_depth = (
        preparation.depth()
        + oracle["expanded_source_depth_upper_bound"]
    )

    # The compact pre-Fourier circuit contains all
    # preparation instructions and one hierarchical
    # arithmetic oracle gate.

    compact_size = preparation.size() + 1

    compact_depth_bound = preparation.depth() + 1

    k_domain = layout.k_domain_size

    ell_domain = layout.ell_domain_size

    subgroup_order = problem.subgroup_order

    return {
        **oracle,

        "operation": "ecdlp_pre_fourier",

        "case_id": case_id,

        "generator": list(problem.generator),

        "public_key": (
            None
            if problem.public_key is None
            else list(problem.public_key)
        ),

        "reference_scalar": reference_scalar,

        "subgroup_order": subgroup_order,

        "group_order": problem.group_order,

        "cofactor": problem.cofactor,

        "public_key_order": problem.public_key_order,

        "full_scalar_width": problem.scalar_bits,

        "k_domain_size": k_domain,

        "ell_domain_size": ell_domain,

        "binary_domain_size": k_domain * ell_domain,

        "subgroup_domain_size": subgroup_order**2,

        "binary_to_subgroup_domain_ratio": (
            k_domain * ell_domain
            / subgroup_order**2
        ),

        "k_domain_covers_subgroup": (
            k_domain >= subgroup_order
        ),

        "ell_domain_covers_subgroup": (
            ell_domain >= subgroup_order
        ),

        "scalar_domain": "uniform_binary_domain",

        "point_qubits": list(layout.point_qubits),

        "workspace_qubits": len(
            layout.workspace_qubits
        ),

        "infinity_qubit": layout.infinity_qubit,

        "preparation_operation_counts": preparation_counts,

        "preparation_source_operations": preparation.size(),

        "preparation_depth": preparation.depth(),

        "oracle_operation_counts": oracle["operation_counts"],

        "oracle_source_operations": (
            oracle["expanded_source_operations"]
        ),

        "oracle_hierarchical_size": (
            oracle["hierarchical_size"]
        ),

        "oracle_expanded_source_depth_upper_bound": (
            oracle["expanded_source_depth_upper_bound"]
        ),

        "oracle_calls": 1,

        "hierarchical_size": compact_size,

        "hierarchical_depth": None,

        "hierarchical_depth_upper_bound": (
            compact_depth_bound
        ),

        "expanded_source_operations": total_operations,

        "expanded_source_depth_upper_bound": (
            expanded_depth
        ),

        "operation_counts": counts,

        "resource_scope": (
            "measured_preparation_verified_oracle"
        ),

        "depth_bound_method": (
            "conservative_serial_composition"
        ),

        "fourier_processing_attached": False,
    }


def comparison_identity(row):
    return {
        key: row[key]
        for key in (
            "case_id",
            "modulus",
            "curve_a",
            "curve_b",
            "field_bits",
            "subgroup_order",
            "architecture",
            "inversion_schedule",
            "generator",
            "public_key",
            "reference_scalar",
            "k_bits",
            "ell_bits",
            "full_scalar_width",
        )
    }


def comparison_groups(
    rows,
    fixed_field,
    comparison_field,
):
    grouped = {}

    for row in rows:
        key = (
            *row_curve_key(row),
            row["architecture"],
            row["inversion_schedule"],
            row["k_bits"],
            row["ell_bits"],
            row[fixed_field],
        )

        group = grouped.setdefault(
            key,
            {},
        )

        value = row[comparison_field]

        require(
            value not in group,
            f"Duplicate comparison configuration: {key}",
        )

        group[value] = row

    return grouped


def composition_comparisons(rows):
    grouped = comparison_groups(
        rows,
        "stage_policy",
        "composition",
    )

    comparisons = []

    for group in grouped.values():
        require(
            set(group) == set(COMPOSITIONS),
            "Incomplete composition comparison",
        )

        candidate = group["candidate_copy"]

        controlled = group["controlled_copy"]

        before = candidate["expanded_source_operations"]

        after = controlled["expanded_source_operations"]

        comparisons.append({
            **comparison_identity(candidate),

            "stage_policy": candidate["stage_policy"],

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


def stage_policy_comparisons(rows):
    grouped = comparison_groups(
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

            "dense_source_operations": before,

            "skip_identity_source_operations": after,

            "source_operations_saved": before - after,

            "source_operation_reduction_percent": (
                reduction_percent(before, after)
            ),

            "stages_saved": (
                dense["active_stages"]
                - compact["active_stages"]
            ),
        })

    return comparisons


def extended_width_comparisons(rows):
    """Compare default widths against extending both by one bit."""

    grouped = {}

    for row in rows:
        full_width = row["full_scalar_width"]

        if (
            row["k_bits"] != row["ell_bits"]
            or row["k_bits"] not in (
                full_width,
                full_width + 1,
            )
        ):
            continue

        key = (
            *row_curve_key(row),
            row["architecture"],
            row["inversion_schedule"],
            row["composition"],
            row["stage_policy"],
        )

        group = grouped.setdefault(
            key,
            {},
        )

        width = row["k_bits"]

        require(
            width not in group,
            f"Duplicate extension configuration: {key}",
        )

        group[width] = row

    comparisons = []

    for group in grouped.values():
        require(
            len(group) == 2,
            "Incomplete scalar extension comparison",
        )

        lower, upper = sorted(group)

        require(
            upper == lower + 1,
            "Unexpected scalar extension width",
        )

        full = group[lower]

        extended = group[upper]

        comparisons.append({
            **comparison_identity(full),

            "composition": full["composition"],

            "stage_policy": full["stage_policy"],

            "full_register_width": lower,

            "extended_register_width": upper,

            "full_binary_domain_size": (
                full["binary_domain_size"]
            ),

            "extended_binary_domain_size": (
                extended["binary_domain_size"]
            ),

            "binary_domain_growth_factor": (
                extended["binary_domain_size"]
                // full["binary_domain_size"]
            ),

            "full_qubits": full["num_qubits"],

            "extended_qubits": extended["num_qubits"],

            "additional_qubits": (
                extended["num_qubits"]
                - full["num_qubits"]
            ),

            "full_source_operations": (
                full["expanded_source_operations"]
            ),

            "extended_source_operations": (
                extended["expanded_source_operations"]
            ),

            "additional_source_operations": (
                extended["expanded_source_operations"]
                - full["expanded_source_operations"]
            ),
        })

    return comparisons


def collect_source_resources(
    cases=None,
    *,
    double_scalar_directory=DOUBLE_SCALAR_DIRECTORY,
):
    translations, provenance = load_verified_components(
        double_scalar_directory
    )

    if cases is None:
        cases = select_curve_cases()

    cases = tuple(cases)

    require(
        bool(cases),
        "At least one ECDLP benchmark case is required",
    )

    require(
        len({case.case_id for case in cases})
        == len(cases),
        "Duplicate ECDLP benchmark cases",
    )

    rows = []

    for case in cases:
        problem = ParameterizedECDLPProblem(
            case.curve,
            case.generator,
            case.public_key,
        )

        require(
            problem.subgroup_order == case.subgroup_order,
            "Reference subgroup order mismatch",
        )

        for architecture in ARCHITECTURES:
            for composition in COMPOSITIONS:
                key = (
                    *curve_key(case.curve),
                    architecture,
                    "factorized",
                    composition,
                )

                translation = translations[key]

                for k_bits, ell_bits in benchmark_width_pairs(
                    problem
                ):
                    for policy in STAGE_POLICIES:
                        rows.append(
                            derive_pre_fourier(
                                problem,
                                translation,
                                k_bits,
                                ell_bits,
                                policy,
                                case_id=case.case_id,
                                reference_scalar=case.reference_scalar,
                            )
                        )

    datasets = {
        "pre_fourier_resources": rows,

        "composition_comparisons": (
            composition_comparisons(rows)
        ),

        "stage_policy_comparisons": (
            stage_policy_comparisons(rows)
        ),

        "extended_width_comparisons": (
            extended_width_comparisons(rows)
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
            output_hashes[path.name] = sha256_file(path)

    comparison_counts = {
        name: len(datasets[name])
        for name in COMPARISON_DATASETS
    }

    manifest = {
        "schema_version": 1,

        "experiment": "ecc_parameterized_ecdlp_pre_fourier",

        "resource_scope": (
            "measured_preparation_verified_oracle"
        ),

        "python_version": platform.python_version(),

        "qiskit_version": qiskit.__version__,

        "source_leaf_gates": sorted(
            PRE_FOURIER_LEAF_GATES
        ),

        "configuration_count": len(
            datasets["pre_fourier_resources"]
        ),

        "comparison_count": sum(
            comparison_counts.values()
        ),

        "comparison_counts": comparison_counts,

        "source_sha256": source_hashes,

        "input_sha256": provenance["input_sha256"],

        "output_sha256": output_hashes,

        "limitations": [
            "Toy prime-field reference ECDLP problems only",

            "Synthetic public points with known "
            "reference discrete logarithms",

            "Binary-domain uniform preparation rather "
            "than exact subgroup-domain preparation",

            "Source operation counts only",

            "Preparation resources directly measured",

            "Arithmetic oracle resources derived from "
            "integrity-verified component resources",

            "Expanded source depths are upper bounds",

            "No Fourier processing attached",

            "No discrete logarithm recovery probability "
            "estimated in this experiment",

            "No Clifford-T synthesis",

            "No hardware transpilation or routing",

            "No physical fault-tolerant overhead",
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
        "Verifying double-scalar and translation resources."
    )

    datasets, provenance = collect_source_resources()

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        args.output_dir,
    )

    rows = datasets["pre_fourier_resources"]

    print("\n=== PRE-FOURIER ECDLP CONFIGURATIONS ===")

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
        "Maximum source operations:",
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

    composition_max = max(
        row["source_operation_reduction_percent"]
        for row in datasets["composition_comparisons"]
    )

    policy_max = max(
        row["source_operation_reduction_percent"]
        for row in datasets["stage_policy_comparisons"]
    )

    print("\n=== OPTIMIZATION SUMMARY ===")

    print(
        f"Maximum composition reduction: {composition_max:.6f}%"
    )

    print(
        f"Maximum identity-stage reduction: {policy_max:.6f}%"
    )

    print(
        "Verified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print(f"\nOutputs: {args.output_dir}")

    print(
        "PASS: Parameterized pre-Fourier ECDLP resources collected."
    )


if __name__ == "__main__":
    main()