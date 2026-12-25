"""Consolidated source resource study of parameterized arithmetic."""

import argparse
import csv
import hashlib
import itertools
import json

from collections import Counter
from pathlib import Path

import qiskit

from ecc_parameterized_curve_selection import (
    SUPPORTED_MODULI,
    select_curve_case,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
    build_modular_adder,
    build_modular_subtractor,
)

from parameterized_modular_products import (
    build_modular_multiplier,
    build_modular_squarer,
)

from parameterized_modular_inversion import (
    build_modular_inverter,
)


ROOT = Path(__file__).resolve().parent

OUTPUT_DIR = (
    ROOT / "benchmark_outputs/ecc_parameterized_arithmetic/source"
)

BUILDERS = {
    "addition": build_modular_adder,
    "subtraction": build_modular_subtractor,
    "multiplication": build_modular_multiplier,
    "squaring": build_modular_squarer,
    "inversion": build_modular_inverter,
}

SOURCE_FILES = (
    "ecc_parameterized_reference.py",
    "ecc_parameterized_point_encoding.py",
    "ecc_parameterized_curve_selection.py",
    "parameterized_modular_arithmetic.py",
    "parameterized_modular_products.py",
    "parameterized_modular_inversion.py",
    "benchmark_parameterized_modular_arithmetic.py",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def histogram(circuit):
    return {
        name: int(count)
        for name, count in sorted(
            circuit.count_ops().items()
        )
    }


def make_plan(moduli=SUPPORTED_MODULI):
    moduli = tuple(moduli)

    require(bool(moduli), "Empty modulus selection")

    require(
        len(set(moduli)) == len(moduli),
        "Duplicate modulus selection",
    )

    require(
        all(p in SUPPORTED_MODULI for p in moduli),
        "Unsupported modulus selection",
    )

    return tuple(
        itertools.product(
            sorted(moduli),
            BUILDERS,
            ARCHITECTURES,
        )
    )


def direct_source_metrics(circuit):
    counts = histogram(circuit)
    operations = circuit.size()
    depth = circuit.depth()

    require(
        sum(counts.values()) == operations,
        "Direct source operation mismatch",
    )

    return {
        "source_qubits": circuit.num_qubits,
        "source_operations": operations,
        "source_operation_counts": counts,
        "source_depth": depth,
        "source_depth_lower_bound": depth,
        "source_depth_upper_bound": depth,
        "source_count_method": "direct_source_count",
        "source_depth_method": "direct_source_depth",
        "hierarchical": False,
        "outer_operations": operations,
        "outer_depth": depth,
        "hierarchical_components": None,
    }


def hierarchical_source_metrics(circuit):
    metadata = circuit.metadata

    require(
        metadata["hierarchical"] is True,
        "Expected hierarchical inverter",
    )

    width = metadata["field_bits"]
    plan = metadata["addition_chain"]
    stages = len(plan)

    require(
        metadata["forward_stages"] == stages,
        "Invalid exponentiation stage count",
    )

    require(
        stages > 0,
        "Empty inversion schedule",
    )

    instructions = list(circuit.data)

    require(
        len(instructions) == 2 * stages + width,
        "Unexpected inversion outer structure",
    )

    forward = instructions[:stages]

    copies = instructions[
        stages:stages + width
    ]

    backward = instructions[stages + width:]

    expected_kinds = [
        "square" if left == right else "multiply"
        for left, right, _ in plan
    ]

    require(
        expected_kinds.count("square")
        == metadata["forward_squarings"],
        "Incorrect squaring stage metadata",
    )

    require(
        expected_kinds.count("multiply")
        == metadata["forward_multiplications"],
        "Incorrect multiplication stage metadata",
    )

    copy_positions = []

    for item in copies:
        require(
            item.operation.name == "cx",
            "Unexpected output-copy operation",
        )

        copy_positions.extend(
            circuit.find_bit(qubit).index
            for qubit in item.qubits
        )

    require(
        len(set(copy_positions)) == 2 * width,
        "Output-copy operations do not form one parallel layer",
    )

    counts = Counter({"cx": width})
    depths = [1]
    components = {}

    def record_stage(item, kind, direction):
        operation = item.operation

        expected_prefix = (
            "square_acc_mod_"
            if kind == "square"
            else "mul_acc_mod_"
        )

        require(
            operation.name.startswith(expected_prefix),
            "Unexpected hierarchical arithmetic component",
        )

        definition = operation.definition

        require(
            definition is not None,
            "Missing hierarchical gate definition",
        )

        require(
            definition.num_qubits == operation.num_qubits,
            "Hierarchical component register mismatch",
        )

        stage_counts = histogram(definition)
        stage_operations = definition.size()
        stage_depth = definition.depth()

        require(
            sum(stage_counts.values()) == stage_operations,
            "Hierarchical component count mismatch",
        )

        counts.update(stage_counts)
        depths.append(stage_depth)

        key = f"{direction}_{kind}"

        summary = {
            "source_qubits": definition.num_qubits,
            "source_operations": stage_operations,
            "source_depth": stage_depth,
            "source_operation_counts": stage_counts,
        }

        if key in components:
            previous = {
                name: value
                for name, value in components[key].items()
                if name != "occurrences"
            }

            require(
                previous == summary,
                "Inconsistent repeated component",
            )

            components[key]["occurrences"] += 1

        else:
            components[key] = {
                **summary,
                "occurrences": 1,
            }

    for item, kind in zip(
        forward,
        expected_kinds,
    ):
        record_stage(
            item,
            kind,
            "forward",
        )

    for item, kind in zip(
        backward,
        reversed(expected_kinds),
    ):
        record_stage(
            item,
            kind,
            "inverse",
        )

    expanded_operations = sum(counts.values())

    lower_bound = max(depths)
    upper_bound = sum(depths)

    require(
        expanded_operations
        == metadata["expanded_source_operations"],
        "Expanded source operation metadata mismatch",
    )

    require(
        upper_bound
        == metadata["serial_depth_upper_bound"],
        "Serial depth bound metadata mismatch",
    )

    for kind in ("square", "multiply"):
        forward_key = f"forward_{kind}"
        inverse_key = f"inverse_{kind}"

        if forward_key not in components:
            require(
                inverse_key not in components,
                "Unexpected inverse component",
            )
            continue

        require(
            inverse_key in components,
            "Missing inverse component",
        )

        first = components[forward_key]
        second = components[inverse_key]

        for field in (
            "source_qubits",
            "source_operations",
            "source_depth",
            "occurrences",
        ):
            require(
                first[field] == second[field],
                f"Forward/inverse mismatch: {field}",
            )

    return {
        "source_qubits": circuit.num_qubits,
        "source_operations": expanded_operations,
        "source_operation_counts": dict(sorted(counts.items())),
        "source_depth": None,
        "source_depth_lower_bound": lower_bound,
        "source_depth_upper_bound": upper_bound,
        "source_count_method": "verified_hierarchical_composition",
        "source_depth_method": "component_maximum_and_sum_bounds",
        "hierarchical": True,
        "outer_operations": circuit.size(),
        "outer_depth": circuit.depth(),
        "hierarchical_components": components,
    }


def build_source_row(modulus, operation, architecture):
    case = select_curve_case(modulus)

    circuit = BUILDERS[operation](
        modulus,
        architecture,
    )

    metadata = circuit.metadata

    require(
        metadata["modulus"] == modulus,
        "Circuit modulus mismatch",
    )

    require(
        metadata["field_bits"] == case.curve.field_bits,
        "Circuit field width mismatch",
    )

    require(
        metadata["architecture"] == architecture,
        "Circuit architecture mismatch",
    )

    require(
        metadata["operation"] == f"modular_{operation}",
        "Circuit operation mismatch",
    )

    if operation == "inversion":
        resources = hierarchical_source_metrics(circuit)

    else:
        resources = direct_source_metrics(circuit)

    return {
        **case.to_record(),
        "job_id": (
            f"p{modulus}_{operation}_{architecture}"
        ),
        "operation": operation,
        "architecture": architecture,
        "qiskit_version": qiskit.__version__,
        "status": "constructed",
        "partial_product_terms": metadata.get(
            "partial_product_terms"
        ),
        "inversion_exponent": metadata.get("exponent"),
        "inversion_schedule": metadata.get("schedule"),
        "addition_chain": metadata.get("addition_chain"),
        "forward_stages": metadata.get("forward_stages"),
        "forward_squarings": metadata.get(
            "forward_squarings"
        ),
        "forward_multiplications": metadata.get(
            "forward_multiplications"
        ),
        "requires_clean_workspace": metadata[
            "requires_clean_workspace"
        ],
        **resources,
    }


def verify_component_consistency(rows):
    indexed = {}

    for row in rows:
        key = (
            row["field_modulus"],
            row["operation"],
            row["architecture"],
        )

        require(
            key not in indexed,
            "Duplicate source configuration",
        )

        indexed[key] = row

    comparisons = 0

    for row in rows:
        if row["operation"] != "inversion":
            continue

        components = row["hierarchical_components"]

        for kind, operation in (
            ("square", "squaring"),
            ("multiply", "multiplication"),
        ):
            name = f"forward_{kind}"

            if name not in components:
                continue

            component = components[name]

            reference = indexed[
                (
                    row["field_modulus"],
                    operation,
                    row["architecture"],
                )
            ]

            for metric in (
                "source_qubits",
                "source_operations",
                "source_depth",
                "source_operation_counts",
            ):
                require(
                    component[metric] == reference[metric],
                    (
                        "Hierarchical component does not match "
                        f"standalone primitive: {metric}"
                    ),
                )

            comparisons += 1

    return comparisons


def write_json(path, value):
    path.write_text(
        json.dumps(
            value,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
    )


def csv_value(value):
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
        )

    return value


def write_csv(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(rows[0]),
            lineterminator="\n",
        )

        writer.writeheader()

        for row in rows:
            writer.writerow({
                name: csv_value(value)
                for name, value in row.items()
            })


def run_study(
    output_dir=OUTPUT_DIR,
    moduli=SUPPORTED_MODULI,
):
    output_dir = Path(output_dir)

    moduli = tuple(moduli)

    plan = make_plan(moduli)

    rows = [
        build_source_row(*configuration)
        for configuration in plan
    ]

    require(
        len(rows) == len(plan),
        "Source configuration coverage mismatch",
    )

    component_checks = verify_component_consistency(rows)

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    csv_path = output_dir / "source_resources.csv"
    json_path = output_dir / "source_resources.json"

    write_csv(csv_path, rows)
    write_json(json_path, rows)

    manifest = {
        "schema_version": 1,
        "stage": "parameterized_arithmetic_source_resources",
        "model": "verified_source_hierarchy_v1",
        "qiskit_version": qiskit.__version__,
        "moduli": sorted(moduli),
        "operations": list(BUILDERS),
        "architectures": list(ARCHITECTURES),
        "configurations": len(rows),
        "status_counts": dict(
            Counter(row["status"] for row in rows)
        ),
        "count_method_counts": dict(
            Counter(row["source_count_method"] for row in rows)
        ),
        "hierarchical_component_checks": component_checks,
        "source_sha256": {
            name: sha256_file(ROOT / name)
            for name in SOURCE_FILES
        },
        "output_sha256": {
            path.name: sha256_file(path)
            for path in (csv_path, json_path)
        },
        "limitations": [
            "Uncompiled source circuit resources.",
            "Raw gate granularities differ between architectures.",
            "Inversion counts are verified hierarchical compositions.",
            "Hierarchical source depth is bounded, not directly measured.",
            "No Clifford+T or physical resource estimation performed.",
            "Curve field moduli are limited to the validated toy catalog.",
        ],
    }

    write_json(
        output_dir / "experiment_manifest.json",
        manifest,
    )

    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
    )

    parser.add_argument(
        "--moduli",
        type=int,
        nargs="+",
        default=SUPPORTED_MODULI,
    )

    args = parser.parse_args(argv)

    manifest = run_study(
        args.output_dir,
        args.moduli,
    )

    print("QARW PARAMETERIZED ARITHMETIC SOURCE RESOURCES")
    print("Configurations:", manifest["configurations"])
    print("Statuses:", manifest["status_counts"])
    print("Methods:", manifest["count_method_counts"])

    print(
        "Standalone component checks:",
        manifest["hierarchical_component_checks"],
    )

    print(f"Saved: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
