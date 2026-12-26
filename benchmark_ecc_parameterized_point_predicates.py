"""Reproducible source resource benchmarks for ECC point predicates."""

import argparse
import csv
import hashlib
import json
import platform

from pathlib import Path

import qiskit

from ecc_parameterized_reference import PrimeFieldCurve

from ecc_parameterized_curve_selection import (
    select_curve_cases,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_case_selection import (
    CaseSelectionLayout,
    build_ec_case_selector,
)

from ecc_parameterized_point_validity import (
    PointValidityLayout,
    build_ec_point_validity,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)


DEFAULT_OUTPUT = Path(
    "benchmark_outputs/"
    "ecc_parameterized_point_predicates/source"
)

ZERO_Y_CURVE = PrimeFieldCurve(7, 1, 0)

SOURCE_FILES = (
    "benchmark_ecc_parameterized_point_predicates.py",
    "ecc_parameterized_case_selection.py",
    "ecc_parameterized_point_validity.py",
    "ecc_parameterized_curve_selection.py",
    "ecc_parameterized_point_encoding.py",
    "ecc_parameterized_reference.py",
    "ecc_point_encoding.py",
    "ecc_reference.py",
    "parameterized_modular_arithmetic.py",
    "parameterized_modular_products.py",
)


def sha256_file(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def benchmark_curves():
    return tuple(
        dict.fromkeys(
            [
                case.curve
                for case in select_curve_cases()
            ]
            + [ZERO_Y_CURVE]
        )
    )


def resource_record(
    curve,
    operation,
    architecture,
    circuit,
    data_qubits,
):
    counts = {
        str(name): int(count)
        for name, count in sorted(
            circuit.count_ops().items()
        )
    }

    source_size = int(circuit.size())

    if sum(counts.values()) != source_size:
        raise RuntimeError(
            "Source operation count mismatch"
        )

    if data_qubits > circuit.num_qubits:
        raise RuntimeError(
            "Invalid data-register size"
        )

    return {
        "modulus": curve.p,
        "curve_a": curve.a,
        "curve_b": curve.b,
        "field_bits": curve.field_bits,
        "group_order": curve.group_order,
        "curve_role": (
            "exceptional_zero_y"
            if curve == ZERO_Y_CURVE
            else "selected_curve"
        ),
        "operation": operation,
        "architecture": architecture,
        "resource_scope": "direct_source_count",
        "num_qubits": circuit.num_qubits,
        "data_qubits": data_qubits,
        "workspace_qubits": (
            circuit.num_qubits - data_qubits
        ),
        "source_depth": int(circuit.depth()),
        "source_size": source_size,
        "operation_counts": counts,
    }


def collect_source_resources(curves=None):
    if curves is None:
        curves = benchmark_curves()

    rows = []

    for curve in curves:
        encoding = PointEncoding(curve)

        # Parameterized case selector.

        case_layout = CaseSelectionLayout(
            encoding
        )

        selector = build_ec_case_selector(
            curve
        )

        if selector.num_qubits != case_layout.num_qubits:
            raise RuntimeError(
                "Case selector layout mismatch"
            )

        rows.append(
            resource_record(
                curve=curve,
                operation="case_selection",
                architecture="exact_mcx",
                circuit=selector,
                data_qubits=(
                    2 * encoding.point_bits
                    + case_layout.case_bits
                ),
            )
        )

        # Reversible point validity under both architectures.

        for architecture in ARCHITECTURES:
            validity_layout = PointValidityLayout(
                encoding,
                architecture,
            )

            validity = build_ec_point_validity(
                curve,
                architecture,
            )

            if (
                validity.num_qubits
                != validity_layout.num_qubits
            ):
                raise RuntimeError(
                    "Point validity layout mismatch"
                )

            rows.append(
                resource_record(
                    curve=curve,
                    operation="point_validity",
                    architecture=architecture,
                    circuit=validity,
                    data_qubits=encoding.point_bits + 1,
                )
            )

    return rows


def write_json(path, value):
    path.write_text(
        json.dumps(
            value,
            indent=2,
            sort_keys=True,
        ) + "\n",
        encoding="utf-8",
    )


def write_resource_artifacts(rows, output_dir):
    if not rows:
        raise ValueError(
            "Cannot write empty resource dataset"
        )

    output_dir = Path(output_dir)

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    json_path = (
        output_dir / "source_resources.json"
    )

    csv_path = (
        output_dir / "source_resources.csv"
    )

    manifest_path = (
        output_dir / "experiment_manifest.json"
    )

    write_json(json_path, rows)

    with csv_path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(rows[0]),
            lineterminator="\n",
        )

        writer.writeheader()

        for row in rows:
            csv_row = dict(row)

            csv_row["operation_counts"] = json.dumps(
                row["operation_counts"],
                sort_keys=True,
            )

            writer.writerow(csv_row)

    source_root = Path(__file__).resolve().parent

    manifest = {
        "schema_version": 1,
        "experiment": (
            "ecc_parameterized_point_predicates"
        ),
        "resource_scope": "direct_source_count",
        "configuration_count": len(rows),
        "python_version": platform.python_version(),
        "qiskit_version": qiskit.__version__,
        "source_sha256": {
            name: sha256_file(
                source_root / name
            )
            for name in SOURCE_FILES
        },
        "output_sha256": {
            json_path.name: sha256_file(json_path),
            csv_path.name: sha256_file(csv_path),
        },
        "limitations": [
            "Source circuit counts only",
            "No Clifford-T decomposition",
            "No hardware transpilation or routing",
            "No physical fault-tolerant overhead",
            "Toy prime-field curves only",
        ],
    }

    write_json(
        manifest_path,
        manifest,
    )

    return manifest


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--moduli",
        nargs="+",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    args = parser.parse_args()

    curves = benchmark_curves()

    if args.moduli is not None:
        selected = set(args.moduli)

        available = {
            curve.p
            for curve in curves
        }

        if selected - available:
            parser.error(
                "Unsupported moduli: "
                f"{sorted(selected - available)}"
            )

        curves = tuple(
            curve
            for curve in curves
            if curve.p in selected
        )

    rows = collect_source_resources(curves)

    manifest = write_resource_artifacts(
        rows,
        args.output_dir,
    )

    print(
        "Configurations:",
        manifest["configuration_count"],
    )

    for row in rows:
        print(
            f"p={row['modulus']:3d} "
            f"a={row['curve_a']:3d} "
            f"b={row['curve_b']:3d} "
            f"{row['operation']:16s} "
            f"{row['architecture']:12s} "
            f"Q={row['num_qubits']:3d} "
            f"depth={row['source_depth']:8d} "
            f"size={row['source_size']:8d}"
        )

    print("Output:", args.output_dir)


if __name__ == "__main__":
    main()