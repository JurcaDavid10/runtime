"""Hierarchical source resource benchmarking for ECC point doubling."""

import argparse
import csv
import json
import platform

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import qiskit

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_point_doubling import (
    PointDoublingLayout,
    build_ec_point_doubler,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)

from parameterized_modular_inversion import (
    SCHEDULES,
)

from benchmark_ecc_parameterized_point_predicates import (
    SOURCE_FILES as PREDICATE_SOURCE_FILES,
    benchmark_curves,
    sha256_file,
    write_json,
)


DEFAULT_OUTPUT = Path(
    "benchmark_outputs/"
    "ecc_parameterized_point_doubling/source"
)


SOURCE_FILES = tuple(
    dict.fromkeys(
        [
            *PREDICATE_SOURCE_FILES,
            "benchmark_ecc_parameterized_point_doubling.py",
            "ecc_parameterized_point_doubling.py",
            "parameterized_modular_inversion.py",
        ]
    )
)


# Stop expansion at the existing source-level gate basis.
# In particular, do not decompose MCX or RCCX gates.

SOURCE_LEAF_GATES = frozenset({
    "x",
    "cx",
    "ccx",
    "mcx",
    "rccx",
    "rccx_dg",
})


HIERARCHICAL_PREFIXES = (
    "square_acc_mod_",
    "mul_acc_mod_",
    "inverse_mod_",
)


@dataclass(frozen=True)
class HierarchicalSourceMetrics:
    operation_counts: dict
    depth_upper_bound: int

    @property
    def operation_count(self):
        return sum(
            self.operation_counts.values()
        )


def analyze_hierarchical_source(circuit):
    """Count expanded source operations without flattening.

    Hierarchical arithmetic blocks are recursively accounted
    for while preserving the original source gate basis.

    Depth is a conservative weighted scheduling bound:
    each block reserves all its participating qubits for
    its recursively determined depth upper bound.
    """

    cache = {}

    def analyze(block):
        direct_counts = dict(
            block.count_ops()
        )

        # A non-hierarchical source block can be measured
        # directly using Qiskit's source metrics.

        if set(direct_counts).issubset(
            SOURCE_LEAF_GATES
        ):
            return HierarchicalSourceMetrics(
                operation_counts={
                    str(name): int(count)
                    for name, count in sorted(
                        direct_counts.items()
                    )
                },
                depth_upper_bound=int(
                    block.depth()
                ),
            )

        counts = Counter()

        available = [
            0
            for _ in range(block.num_qubits)
        ]

        for instruction in block.data:
            operation = instruction.operation
            name = operation.name

            if name in SOURCE_LEAF_GATES:
                counts[name] += 1
                duration = 1

            else:
                if not name.startswith(
                    HIERARCHICAL_PREFIXES
                ):
                    raise ValueError(
                        f"Unsupported source operation: {name}"
                    )

                key = id(operation)

                if key not in cache:
                    definition = operation.definition

                    if definition is None:
                        raise ValueError(
                            "Missing hierarchical definition: "
                            f"{name}"
                        )

                    child_metrics = analyze(
                        definition
                    )

                    # Retain the operation reference to
                    # prevent object identity reuse.

                    cache[key] = (
                        operation,
                        child_metrics,
                    )

                _, child = cache[key]

                counts.update(
                    child.operation_counts
                )

                duration = (
                    child.depth_upper_bound
                )

            positions = [
                block.find_bit(qubit).index
                for qubit in instruction.qubits
            ]

            if not positions:
                raise ValueError(
                    "Expected nonempty qubit operands"
                )

            start = max(
                available[position]
                for position in positions
            )

            finish = start + duration

            for position in positions:
                available[position] = finish

        return HierarchicalSourceMetrics(
            operation_counts=dict(
                sorted(counts.items())
            ),
            depth_upper_bound=max(
                available,
                default=0,
            ),
        )

    return analyze(circuit)


def collect_source_resources(
    curves=None,
    schedules=None,
):
    if curves is None:
        curves = benchmark_curves()

    if schedules is None:
        schedules = SCHEDULES

    rows = []

    for curve in curves:
        encoding = PointEncoding(curve)

        for architecture in ARCHITECTURES:
            for schedule in schedules:
                layout = PointDoublingLayout(
                    encoding,
                    architecture,
                    schedule,
                )

                circuit = build_ec_point_doubler(
                    curve,
                    architecture,
                    schedule,
                )

                if (
                    circuit.num_qubits
                    != layout.num_qubits
                ):
                    raise RuntimeError(
                        "Point doubling layout mismatch"
                    )

                metrics = (
                    analyze_hierarchical_source(
                        circuit
                    )
                )

                plan = layout.addition_chain

                square_count = sum(
                    left == right
                    for left, right, _ in plan
                )

                multiply_count = (
                    len(plan) - square_count
                )

                rows.append({
                    "modulus": curve.p,
                    "curve_a": curve.a,
                    "curve_b": curve.b,
                    "field_bits": curve.field_bits,
                    "group_order": curve.group_order,
                    "operation": "point_doubling",
                    "architecture": architecture,
                    "inversion_schedule": schedule,
                    "resource_scope": (
                        "hierarchical_source_composition"
                    ),
                    "num_qubits": circuit.num_qubits,
                    "data_qubits": (
                        2 * encoding.point_bits
                    ),
                    "workspace_qubits": (
                        circuit.num_qubits
                        - 2 * encoding.point_bits
                    ),
                    "inversion_stages": len(plan),
                    "inversion_forward_squarings": (
                        square_count
                    ),
                    "inversion_forward_multiplications": (
                        multiply_count
                    ),
                    "inversion_history_qubits": (
                        layout.history_bits
                    ),
                    "hierarchical_size": int(
                        circuit.size()
                    ),
                    "hierarchical_depth": int(
                        circuit.depth()
                    ),
                    "expanded_source_operations": (
                        metrics.operation_count
                    ),
                    "expanded_source_depth_upper_bound": (
                        metrics.depth_upper_bound
                    ),
                    "operation_counts": (
                        metrics.operation_counts
                    ),
                })

    return rows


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

    write_json(
        json_path,
        rows,
    )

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

            writer.writerow(
                csv_row
            )

    source_root = Path(__file__).resolve().parent

    manifest = {
        "schema_version": 1,
        "experiment": (
            "ecc_parameterized_point_doubling"
        ),
        "resource_scope": (
            "hierarchical_source_composition"
        ),
        "configuration_count": len(rows),
        "python_version": platform.python_version(),
        "qiskit_version": qiskit.__version__,
        "source_leaf_gates": sorted(
            SOURCE_LEAF_GATES
        ),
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
            "Expanded source operations counted compositionally",
            "Expanded source depth is an upper bound",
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
        "--schedules",
        nargs="+",
        choices=SCHEDULES,
        default=list(SCHEDULES),
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    args = parser.parse_args()

    curves = benchmark_curves()

    if args.moduli is not None:
        requested = set(args.moduli)

        available = {
            curve.p
            for curve in curves
        }

        if requested - available:
            parser.error(
                "Unsupported moduli: "
                f"{sorted(requested - available)}"
            )

        curves = tuple(
            curve
            for curve in curves
            if curve.p in requested
        )

    rows = collect_source_resources(
        curves,
        args.schedules,
    )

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
            f"{row['architecture']:12s} "
            f"{row['inversion_schedule']:10s} "
            f"Q={row['num_qubits']:3d} "
            f"chain={row['inversion_stages']:2d} "
            f"hierarchical={row['hierarchical_size']:8d} "
            f"expanded={row['expanded_source_operations']:10d} "
            f"depth_ub={row['expanded_source_depth_upper_bound']:10d}"
        )

    print("Output:", args.output_dir)


if __name__ == "__main__":
    main()