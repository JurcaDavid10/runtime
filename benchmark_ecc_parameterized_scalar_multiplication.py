"""Verified source resources for parameterized ECC scalar multiplication.

Point negation is measured directly. Translation and scalar
multiplication are derived from integrity-verified component
resources without materializing large composite circuits.
"""

import argparse
import csv
import hashlib
import json
import platform

from collections import Counter
from pathlib import Path

import qiskit

from benchmark_ecc_parameterized_complete_addition import (
    SOURCE_LEAF_GATES,
    analyze_hierarchical_source,
    benchmark_curves,
)

from ecc_parameterized_complete_addition import COMPOSITIONS

from ecc_parameterized_point_encoding import (
    INFINITY,
    PointEncoding,
)

from ecc_parameterized_point_negation import (
    build_ec_point_negator,
)

from ecc_parameterized_point_translation import (
    PointTranslationLayout,
)

from ecc_parameterized_scalar_multiplication import (
    STAGE_POLICIES,
    ScalarMultiplicationLayout,
    active_stage_indices,
    precompute_addends,
    resolve_scalar_width,
)

from parameterized_modular_arithmetic import ARCHITECTURES


ROOT = Path(__file__).resolve().parent

ADDITION_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_complete_addition"
    / "source"
)

DEFAULT_OUTPUT_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_scalar_multiplication"
    / "source"
)

NEW_SOURCE_FILES = (
    "benchmark_ecc_parameterized_scalar_multiplication.py",
    "ecc_parameterized_point_negation.py",
    "ecc_parameterized_point_translation.py",
    "ecc_parameterized_scalar_multiplication.py",
    "ecc_parameterized_hierarchical_validation.py",
)

PRIMARY_DATASETS = (
    "negation_resources",
    "translation_resources",
    "scalar_resources",
)

COMPARISON_DATASETS = (
    "stage_policy_comparisons",
    "scalar_composition_comparisons",
)


def sha256_file(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def curve_key(curve):
    return curve.p, curve.a, curve.b


def row_curve_key(row):
    return (
        row["modulus"],
        row["curve_a"],
        row["curve_b"],
    )


def curve_fields(curve):
    return {
        "modulus": curve.p,
        "curve_a": curve.a,
        "curve_b": curve.b,
        "field_bits": curve.field_bits,
    }


def relative_path(path):
    path = Path(path).resolve()

    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def verify_hash(path, expected):
    require(
        Path(path).is_file(),
        f"Missing required file: {path}",
    )

    actual = sha256_file(path)

    require(
        actual == expected,
        f"SHA-256 mismatch: {path}",
    )


def validate_operation_counts(counts, total):
    require(
        isinstance(counts, dict),
        "Operation counts must be a dictionary",
    )

    for gate, count in counts.items():
        require(
            gate in SOURCE_LEAF_GATES,
            f"Unsupported source gate: {gate}",
        )

        require(
            type(count) is int and count > 0,
            f"Invalid operation count: {gate}={count}",
        )

    require(
        sum(counts.values()) == total,
        "Expanded source operation count mismatch",
    )


def addition_key(row):
    return (
        *row_curve_key(row),
        row["architecture"],
        row["inversion_schedule"],
        row["composition"],
    )


def load_verified_addition_resources(
    directory=ADDITION_DIRECTORY,
):
    """Load complete-addition resources and verify provenance."""

    directory = Path(directory).resolve()

    manifest_path = directory / "experiment_manifest.json"

    manifest = json.loads(
        manifest_path.read_text()
    )

    require(
        manifest["schema_version"] == 2,
        "Unsupported complete-addition manifest schema",
    )

    require(
        manifest["experiment"]
        == "ecc_parameterized_complete_addition",
        "Unexpected input experiment",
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
        (directory / "source_resources.json").read_text()
    )

    require(
        len(rows) == manifest["configuration_count"] == 60,
        "Unexpected complete-addition dataset size",
    )

    indexed = {}

    for row in rows:
        if row["operation"] != "complete_addition":
            continue

        key = addition_key(row)

        require(
            key not in indexed,
            f"Duplicate complete-addition record: {key}",
        )

        require(
            row["resource_scope"]
            == "verified_hierarchical_composition",
            "Complete-addition resource scope mismatch",
        )

        validate_operation_counts(
            row["operation_counts"],
            row["expanded_source_operations"],
        )

        require(
            row["expanded_source_depth_upper_bound"] >= 0,
            "Invalid source depth bound",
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
        "Unexpected complete-addition configuration grid",
    )

    require(
        set(indexed) == expected_keys,
        "Complete-addition configuration grid mismatch",
    )

    inputs = dict(manifest["input_sha256"])

    inputs[relative_path(manifest_path)] = sha256_file(
        manifest_path
    )

    for filename, digest in manifest["output_sha256"].items():
        inputs[relative_path(directory / filename)] = digest

    provenance = {
        "input_sha256": inputs,
        "previous_source_sha256": dict(
            manifest["source_sha256"]
        ),
    }

    return indexed, provenance


def merge_counts(*components):
    """Combine source gate histograms with multiplicities."""

    result = Counter()

    for counts, multiplicity in components:
        require(
            type(multiplicity) is int and multiplicity >= 0,
            "Invalid component multiplicity",
        )

        for gate, count in counts.items():
            result[gate] += count * multiplicity

    return {
        gate: count
        for gate, count in sorted(result.items())
        if count
    }


def resource_metrics(
    counts,
    num_qubits,
    hierarchical_size,
    hierarchical_depth,
    hierarchical_depth_upper_bound,
    expanded_depth_upper_bound,
    resource_scope,
    depth_bound_method,
):
    total = sum(counts.values())

    validate_operation_counts(counts, total)

    return {
        "num_qubits": num_qubits,
        "hierarchical_size": hierarchical_size,
        "hierarchical_depth": hierarchical_depth,
        "hierarchical_depth_upper_bound": (
            hierarchical_depth_upper_bound
        ),
        "expanded_source_operations": total,
        "expanded_source_depth_upper_bound": (
            expanded_depth_upper_bound
        ),
        "operation_counts": counts,
        "resource_scope": resource_scope,
        "depth_bound_method": depth_bound_method,
    }


def measure_negation(curve, architecture, controlled):
    """Directly measure a standalone point negator."""

    circuit = build_ec_point_negator(
        curve,
        architecture,
        controlled=controlled,
    )

    measured = analyze_hierarchical_source(circuit)

    counts = dict(
        sorted(measured.operation_counts.items())
    )

    require(
        measured.operation_count == sum(counts.values()),
        "Direct negation accounting mismatch",
    )

    return {
        **curve_fields(curve),
        "operation": "point_negation",
        "architecture": architecture,
        "controlled": controlled,
        **resource_metrics(
            counts=counts,
            num_qubits=circuit.num_qubits,
            hierarchical_size=circuit.size(),
            hierarchical_depth=circuit.depth(),
            hierarchical_depth_upper_bound=circuit.depth(),
            expanded_depth_upper_bound=(
                measured.depth_upper_bound
            ),
            resource_scope="direct_source_count",
            depth_bound_method="hierarchical_source_analysis",
        ),
    }


def derive_translation(curve, complete, negation):
    """Derive exact source counts for an EC point translator."""

    architecture = complete["architecture"]
    schedule = complete["inversion_schedule"]
    composition = complete["composition"]
    controlled = negation["controlled"]

    require(
        row_curve_key(complete) == curve_key(curve),
        "Complete-addition curve mismatch",
    )

    require(
        row_curve_key(negation) == curve_key(curve),
        "Negation curve mismatch",
    )

    require(
        negation["architecture"] == architecture,
        "Negation architecture mismatch",
    )

    encoding = PointEncoding(curve)

    layout = PointTranslationLayout(
        encoding,
        architecture,
        schedule,
        composition,
        controlled,
    )

    point_bits = 2 * curve.field_bits + 1

    require(
        layout.num_qubits
        == complete["num_qubits"] + int(controlled),
        "Translation workspace layout mismatch",
    )

    if controlled:
        swap_counts = {
            "cx": 2 * point_bits,
            "ccx": point_bits,
        }
    else:
        swap_counts = {
            "cx": 3 * point_bits,
        }

    counts = merge_counts(
        (complete["operation_counts"], 2),
        (negation["operation_counts"], 2),
        (swap_counts, 1),
    )

    hierarchical_size = 4 + 3 * point_bits

    expanded_depth = (
        2 * complete["expanded_source_depth_upper_bound"]
        + 2 * negation["expanded_source_depth_upper_bound"]
        + 3 * point_bits
    )

    return {
        **curve_fields(curve),
        "group_order": complete["group_order"],
        "operation": "point_translation",
        "architecture": architecture,
        "inversion_schedule": schedule,
        "composition": composition,
        "controlled": controlled,
        "point_bits": point_bits,
        "complete_addition_calls": 2,
        "point_negation_calls": 2,
        "swap_operations": 3 * point_bits,
        **resource_metrics(
            counts=counts,
            num_qubits=layout.num_qubits,
            hierarchical_size=hierarchical_size,
            hierarchical_depth=None,
            hierarchical_depth_upper_bound=hierarchical_size,
            expanded_depth_upper_bound=expanded_depth,
            resource_scope="verified_hierarchical_composition",
            depth_bound_method="conservative_serial_composition",
        ),
    }


def benchmark_base_points(curve):
    """Select deterministic base points for cross-field studies."""

    finite_points = sorted(
        point
        for point in curve.enumerate_points()
        if point is not INFINITY
    )

    require(
        bool(finite_points),
        "Curve contains no finite benchmark points",
    )

    # Sorting resolves ties deterministically.
    base = max(
        finite_points,
        key=curve.point_order,
    )

    cases = [
        ("max_order", base),
    ]

    # Deliberately include a low-order point to quantify
    # elimination of identity translation stages.
    if curve_key(curve) == (7, 1, 0):
        low_order = (0, 0)

        require(
            curve.point_order(low_order) == 2,
            "Unexpected order-two benchmark point",
        )

        cases.append(
            ("order_two", low_order)
        )

    return tuple(cases)


def benchmark_scalar_widths(curve, base_point):
    full_width = resolve_scalar_width(
        curve,
        base_point,
    )

    return tuple(sorted({
        1,
        2,
        4,
        8,
        full_width,
        full_width + 1,
    }))


def derive_scalar(
    curve,
    translation,
    base_point,
    scalar_bits,
    base_case,
    stage_policy,
):
    """Derive fixed-base scalar multiplication source resources."""

    require(
        translation["controlled"] is True,
        "Scalar multiplication requires controlled translation",
    )

    require(
        row_curve_key(translation) == curve_key(curve),
        "Scalar multiplication curve mismatch",
    )

    architecture = translation["architecture"]
    schedule = translation["inversion_schedule"]
    composition = translation["composition"]

    encoding = PointEncoding(curve)

    layout = ScalarMultiplicationLayout(
        encoding,
        scalar_bits,
        architecture,
        schedule,
        composition,
    )

    require(
        layout.arithmetic_width + 1
        == translation["num_qubits"],
        "Controlled translation width mismatch",
    )

    addends = tuple(
        precompute_addends(
            curve,
            base_point,
            scalar_bits,
        )
    )

    executed = tuple(
        active_stage_indices(
            addends,
            stage_policy,
        )
    )

    encoded = tuple(
        encoding.encode(point)
        for point in addends
    )

    active_stages = len(executed)

    identity_stages = sum(
        point is INFINITY
        for point in addends
    )

    load_operations = 2 * sum(
        encoded[index].bit_count()
        for index in executed
    )

    counts = merge_counts(
        (
            translation["operation_counts"],
            active_stages,
        ),
        ({"x": load_operations}, 1),
    )

    hierarchical_size = (
        active_stages + load_operations
    )

    expanded_depth = (
        active_stages
        * translation["expanded_source_depth_upper_bound"]
        + load_operations
    )

    return {
        **curve_fields(curve),
        "group_order": translation["group_order"],
        "operation": "scalar_multiplication",
        "architecture": architecture,
        "inversion_schedule": schedule,
        "composition": composition,
        "stage_policy": stage_policy,
        "base_case": base_case,
        "base_point": (
            None
            if base_point is INFINITY
            else list(base_point)
        ),
        "base_order": curve.point_order(base_point),
        "full_scalar_width": resolve_scalar_width(
            curve,
            base_point,
        ),
        "scalar_bits": scalar_bits,
        "encoded_addends": list(encoded),
        "active_stage_indices": list(executed),
        "active_stages": active_stages,
        "identity_stages": identity_stages,
        "skipped_identity_stages": (
            scalar_bits - active_stages
        ),
        "constant_load_x_count": load_operations,
        "shared_arithmetic_workspace": True,
        **resource_metrics(
            counts=counts,
            num_qubits=layout.num_qubits,
            hierarchical_size=hierarchical_size,
            hierarchical_depth=None,
            hierarchical_depth_upper_bound=hierarchical_size,
            expanded_depth_upper_bound=expanded_depth,
            resource_scope="verified_hierarchical_composition",
            depth_bound_method="conservative_serial_composition",
        ),
    }


def reduction_percent(before, after):
    if before == 0:
        return 0.0

    return 100.0 * (before - after) / before


def comparison_identity(row):
    return {
        name: row[name]
        for name in (
            "modulus",
            "curve_a",
            "curve_b",
            "field_bits",
            "architecture",
            "inversion_schedule",
            "base_case",
            "base_point",
            "base_order",
            "scalar_bits",
        )
    }


def stage_policy_comparisons(rows):
    grouped = {}

    for row in rows:
        key = (
            *row_curve_key(row),
            row["architecture"],
            row["inversion_schedule"],
            row["composition"],
            row["base_case"],
            row["scalar_bits"],
        )

        group = grouped.setdefault(key, {})

        policy = row["stage_policy"]

        require(
            policy not in group,
            f"Duplicate stage policy record: {key}",
        )

        group[policy] = row

    comparisons = []

    for group in grouped.values():
        require(
            set(group) == set(STAGE_POLICIES),
            "Incomplete stage policy comparison",
        )

        dense = group["dense"]
        skipped = group["skip_identity"]

        before = dense["expanded_source_operations"]
        after = skipped["expanded_source_operations"]

        require(
            before >= after,
            "Identity-stage elimination increased source cost",
        )

        require(
            dense["num_qubits"] == skipped["num_qubits"],
            "Stage policy changed the register layout",
        )

        comparisons.append({
            **comparison_identity(dense),
            "composition": dense["composition"],
            "num_qubits": dense["num_qubits"],
            "dense_active_stages": dense["active_stages"],
            "skip_identity_active_stages": (
                skipped["active_stages"]
            ),
            "stages_saved": (
                dense["active_stages"]
                - skipped["active_stages"]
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
                skipped["expanded_source_depth_upper_bound"]
            ),
        })

    return comparisons


def scalar_composition_comparisons(rows):
    grouped = {}

    for row in rows:
        key = (
            *row_curve_key(row),
            row["architecture"],
            row["inversion_schedule"],
            row["base_case"],
            row["scalar_bits"],
            row["stage_policy"],
        )

        group = grouped.setdefault(key, {})

        composition = row["composition"]

        require(
            composition not in group,
            f"Duplicate scalar composition record: {key}",
        )

        group[composition] = row

    comparisons = []

    for group in grouped.values():
        require(
            set(group) == set(COMPOSITIONS),
            "Incomplete scalar composition comparison",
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


def collect_source_resources(
    curves=None,
    *,
    addition_directory=ADDITION_DIRECTORY,
):
    """Collect the complete source resource experiment."""

    complete_rows, provenance = (
        load_verified_addition_resources(
            addition_directory
        )
    )

    if curves is None:
        curves = benchmark_curves()

    curves = tuple(curves)

    require(
        bool(curves),
        "At least one benchmark curve is required",
    )

    require(
        len({curve_key(curve) for curve in curves})
        == len(curves),
        "Duplicate benchmark curves",
    )

    negation_rows = []
    translation_rows = []
    scalar_rows = []

    for curve in curves:
        base_cases = benchmark_base_points(curve)

        for architecture in ARCHITECTURES:
            negators = {}

            for controlled in (False, True):
                negator = measure_negation(
                    curve,
                    architecture,
                    controlled,
                )

                negators[controlled] = negator
                negation_rows.append(negator)

            for composition in COMPOSITIONS:
                key = (
                    *curve_key(curve),
                    architecture,
                    "factorized",
                    composition,
                )

                complete = complete_rows[key]

                for controlled in (False, True):
                    translation = derive_translation(
                        curve,
                        complete,
                        negators[controlled],
                    )

                    translation_rows.append(translation)

                    if not controlled:
                        continue

                    for base_case, base_point in base_cases:
                        widths = benchmark_scalar_widths(
                            curve,
                            base_point,
                        )

                        for width in widths:
                            for policy in STAGE_POLICIES:
                                scalar_rows.append(
                                    derive_scalar(
                                        curve,
                                        translation,
                                        base_point,
                                        width,
                                        base_case,
                                        policy,
                                    )
                                )

    datasets = {
        "negation_resources": negation_rows,
        "translation_resources": translation_rows,
        "scalar_resources": scalar_rows,
        "stage_policy_comparisons": (
            stage_policy_comparisons(scalar_rows)
        ),
        "scalar_composition_comparisons": (
            scalar_composition_comparisons(scalar_rows)
        ),
    }

    return datasets, provenance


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
    require(
        bool(rows),
        f"Cannot write empty dataset: {path}",
    )

    fieldnames = sorted({
        key
        for row in rows
        for key in row
    })

    with Path(path).open("w", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=fieldnames,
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
                    if isinstance(value, (dict, list, tuple))
                    else value
                )
                for key, value in row.items()
            })


def write_resource_artifacts(
    datasets,
    provenance,
    output_directory=DEFAULT_OUTPUT_DIRECTORY,
):
    """Write deterministic CSV, JSON and integrity manifest."""

    output_directory = Path(output_directory)

    output_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    source_hashes = dict(
        provenance["previous_source_sha256"]
    )

    for filename, expected in source_hashes.items():
        verify_hash(ROOT / filename, expected)

    for filename in NEW_SOURCE_FILES:
        source_hashes[filename] = sha256_file(
            ROOT / filename
        )

    for filename, expected in (
        provenance["input_sha256"].items()
    ):
        verify_hash(ROOT / filename, expected)

    output_hashes = {}

    for name, rows in datasets.items():
        json_path = output_directory / f"{name}.json"
        csv_path = output_directory / f"{name}.csv"

        write_json(json_path, rows)
        write_csv(csv_path, rows)

        for path in (json_path, csv_path):
            output_hashes[path.name] = sha256_file(path)

    configuration_counts = {
        name: len(datasets[name])
        for name in PRIMARY_DATASETS
    }

    comparison_counts = {
        name: len(datasets[name])
        for name in COMPARISON_DATASETS
    }

    manifest = {
        "schema_version": 1,
        "experiment": (
            "ecc_parameterized_scalar_multiplication"
        ),
        "resource_scope": (
            "mixed_measured_and_verified_composition"
        ),
        "python_version": platform.python_version(),
        "qiskit_version": qiskit.__version__,
        "source_leaf_gates": sorted(SOURCE_LEAF_GATES),
        "configuration_count": sum(
            configuration_counts.values()
        ),
        "configuration_counts": configuration_counts,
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
            "Factorized inversion schedule only",
            "Source operation counts only",
            "Expanded source depths are upper bounds",
            "No Clifford-T decomposition",
            "No hardware transpilation or routing",
            "No physical fault-tolerant overhead",
            "Translation and scalar counts derived from "
            "integrity-verified component resources",
            "Independent explicit circuit checks limited "
            "to selected small-field configurations",
            "Skipping identity stages depends on known "
            "classical addends, not quantum scalar values",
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

    print("Verifying complete-addition input resources.")

    datasets, provenance = collect_source_resources()

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        args.output_dir,
    )

    print("\n=== SOURCE RESOURCE CONFIGURATIONS ===")

    for name, count in (
        manifest["configuration_counts"].items()
    ):
        print(f"{name}: {count}")

    print(
        "Total:",
        manifest["configuration_count"],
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

    policy_reductions = [
        row["source_operation_reduction_percent"]
        for row in datasets["stage_policy_comparisons"]
    ]

    composition_reductions = [
        row["source_operation_reduction_percent"]
        for row in datasets["scalar_composition_comparisons"]
    ]

    print("\n=== OPTIMIZATION SUMMARY ===")

    print(
        "Maximum identity-stage reduction: "
        f"{max(policy_reductions):.6f}%"
    )

    print(
        "Maximum composition reduction: "
        f"{max(composition_reductions):.6f}%"
    )

    print(
        "Verified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print(f"\nOutputs: {args.output_dir}")

    print(
        "PASS: Parameterized scalar source resources collected."
    )


if __name__ == "__main__":
    main()