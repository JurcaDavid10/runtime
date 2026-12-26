"""Source resource comparison of parameterized ECC addition circuits."""

import argparse
import csv
import json
import platform

from pathlib import Path

import qiskit

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_point_addition import (
    PointAdditionLayout,
    build_ec_point_adder,
)

from ecc_parameterized_complete_addition import (
    COMPOSITIONS,
    CompleteAdditionLayout,
    build_complete_ec_point_adder,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)

from parameterized_modular_inversion import (
    SCHEDULES,
)

from benchmark_ecc_parameterized_point_doubling import (
    SOURCE_FILES as DOUBLING_SOURCE_FILES,
    SOURCE_LEAF_GATES,
    analyze_hierarchical_source,
    benchmark_curves,
    sha256_file,
    write_json,
)

from ecc_parameterized_addition_source_accounting import (
    load_verified_prior_resources,
    derive_complete_resource_record,
)


DEFAULT_OUTPUT = Path(
    "benchmark_outputs/"
    "ecc_parameterized_complete_addition/source"
)


SOURCE_FILES = tuple(
    dict.fromkeys(
        [
            *DOUBLING_SOURCE_FILES,
            "benchmark_ecc_parameterized_complete_addition.py",
            "ecc_parameterized_point_addition.py",
            "ecc_parameterized_complete_addition.py",
            "ecc_parameterized_addition_source_accounting.py",
            "ecc_parameterized_addition_guarded.py",
            "benchmark_memory_guard.py",
        ]
    )
)


def resource_record(
    curve,
    architecture,
    schedule,
    operation,
    composition,
    circuit,
    data_qubits,
    candidate_qubits,
):
    metrics = analyze_hierarchical_source(
        circuit
    )

    return {
        "modulus": curve.p,
        "curve_a": curve.a,
        "curve_b": curve.b,
        "field_bits": curve.field_bits,
        "group_order": curve.group_order,
        "operation": operation,
        "composition": composition,
        "architecture": architecture,
        "inversion_schedule": schedule,
        "resource_scope": (
            "hierarchical_source_composition"
        ),
        "num_qubits": circuit.num_qubits,
        "data_qubits": data_qubits,
        "workspace_qubits": (
            circuit.num_qubits - data_qubits
        ),
        "candidate_qubits": candidate_qubits,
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
    }


def measure_general_source(
    curve,
    architecture,
    schedule,
):
    """Directly measure one general affine addition kernel."""

    encoding = PointEncoding(curve)

    layout = PointAdditionLayout(
        encoding,
        architecture,
        schedule,
    )

    general = build_ec_point_adder(
        curve,
        architecture,
        schedule,
    )

    if general.num_qubits != layout.num_qubits:
        raise RuntimeError(
            "General addition layout mismatch"
        )

    row = resource_record(
        curve=curve,
        architecture=architecture,
        schedule=schedule,
        operation="general_addition",
        composition="coordinate_kernel",
        circuit=general,
        data_qubits=layout.workspace_offset,
        candidate_qubits=0,
    )

    row["resource_scope"] = (
        "direct_hierarchical_measurement"
    )

    row["hierarchical_depth_upper_bound"] = (
        row["hierarchical_depth"]
    )

    row["depth_bound_method"] = (
        "weighted_hierarchical_schedule"
    )

    return row


def collect_source_resources(
    curves=None,
    schedules=None,
    *,
    measure=None,
):
    """Measure general kernels and derive complete resources."""

    if curves is None:
        curves = benchmark_curves()

    if schedules is None:
        schedules = ("factorized",)

    if measure is None:
        measure = measure_general_source

    prior = load_verified_prior_resources()

    rows = []

    for curve in curves:
        encoding = PointEncoding(curve)

        key = (
            curve.p,
            curve.a,
            curve.b,
        )

        selector = prior["selectors"][key]

        for architecture in ARCHITECTURES:
            for schedule in schedules:

                general = measure(
                    curve,
                    architecture,
                    schedule,
                )

                rows.append(general)

                doubler = prior["doublers"][
                    (
                        *key,
                        architecture,
                        schedule,
                    )
                ]

                for composition in COMPOSITIONS:
                    layout = CompleteAdditionLayout(
                        encoding,
                        architecture,
                        schedule,
                        composition,
                    )

                    rows.append(
                        derive_complete_resource_record(
                            general,
                            doubler,
                            selector,
                            layout,
                        )
                    )

    return rows


def reduction_percent(reference, optimized):
    if reference <= 0:
        raise ValueError(
            "Reference count must be positive"
        )

    return round(
        100.0 * (
            reference - optimized
        ) / reference,
        6,
    )


def composition_comparisons(rows):
    """Pair candidate-copy and controlled-copy resources."""

    grouped = {}

    for row in rows:
        if row["operation"] != "complete_addition":
            continue

        key = (
            row["modulus"],
            row["curve_a"],
            row["curve_b"],
            row["architecture"],
            row["inversion_schedule"],
        )

        group = grouped.setdefault(
            key,
            {},
        )

        composition = row["composition"]

        if composition in group:
            raise ValueError(
                "Duplicate composition configuration"
            )

        group[composition] = row

    comparisons = []

    for key, group in sorted(
        grouped.items()
    ):
        if set(group) != set(COMPOSITIONS):
            raise ValueError(
                f"Incomplete composition pair: {key}"
            )

        candidate = group["candidate_copy"]

        controlled = group["controlled_copy"]

        candidate_q = candidate["num_qubits"]
        controlled_q = controlled["num_qubits"]

        candidate_ops = (
            candidate["expanded_source_operations"]
        )

        controlled_ops = (
            controlled["expanded_source_operations"]
        )

        candidate_depth = (
            candidate["expanded_source_depth_upper_bound"]
        )

        controlled_depth = (
            controlled["expanded_source_depth_upper_bound"]
        )

        comparisons.append({
            "modulus": candidate["modulus"],
            "curve_a": candidate["curve_a"],
            "curve_b": candidate["curve_b"],
            "field_bits": candidate["field_bits"],
            "architecture": candidate["architecture"],
            "inversion_schedule": (
                candidate["inversion_schedule"]
            ),
            "candidate_qubits": candidate_q,
            "controlled_qubits": controlled_q,
            "qubits_saved": (
                candidate_q - controlled_q
            ),
            "qubit_reduction_percent": (
                reduction_percent(
                    candidate_q,
                    controlled_q,
                )
            ),
            "candidate_source_operations": candidate_ops,
            "controlled_source_operations": controlled_ops,
            "source_operations_saved": (
                candidate_ops - controlled_ops
            ),
            "source_operation_reduction_percent": (
                reduction_percent(
                    candidate_ops,
                    controlled_ops,
                )
            ),
            "candidate_depth_upper_bound": candidate_depth,
            "controlled_depth_upper_bound": controlled_depth,
            "depth_upper_bound_reduction_percent": (
                reduction_percent(
                    candidate_depth,
                    controlled_depth,
                )
            ),
        })

    return comparisons


def write_csv(path, rows):
    if not rows:
        raise ValueError(
            "Cannot write empty CSV dataset"
        )

    with path.open(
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
            writer.writerow({
                key: (
                    json.dumps(
                        value,
                        sort_keys=True,
                    )
                    if isinstance(value, dict)
                    else value
                )
                for key, value in row.items()
            })


def write_resource_artifacts(rows, output_dir):
    if not rows:
        raise ValueError(
            "Cannot write empty resource dataset"
        )

    comparisons = composition_comparisons(
        rows
    )

    if not comparisons:
        raise ValueError(
            "No composition comparisons available"
        )

    output_dir = Path(output_dir)

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    source_json = (
        output_dir / "source_resources.json"
    )

    source_csv = (
        output_dir / "source_resources.csv"
    )

    comparison_json = (
        output_dir / "composition_comparisons.json"
    )

    comparison_csv = (
        output_dir / "composition_comparisons.csv"
    )

    write_json(
        source_json,
        rows,
    )

    write_csv(
        source_csv,
        rows,
    )

    write_json(
        comparison_json,
        comparisons,
    )

    write_csv(
        comparison_csv,
        comparisons,
    )

    output_paths = (
        source_json,
        source_csv,
        comparison_json,
        comparison_csv,
    )

    source_root = Path(__file__).resolve().parent

    manifest = {
        "schema_version": 2,
        "experiment": (
            "ecc_parameterized_complete_addition"
        ),
        "resource_scope": (
            "mixed_measured_and_verified_composition"
        ),
        "configuration_count": len(rows),
        "comparison_count": len(comparisons),
        "python_version": platform.python_version(),
        "qiskit_version": qiskit.__version__,
        "source_leaf_gates": sorted(
            SOURCE_LEAF_GATES
        ),
        "input_sha256": (
        load_verified_prior_resources()["input_sha256"]
        ),
        "source_sha256": {
            name: sha256_file(
                source_root / name
            )
            for name in SOURCE_FILES
        },
        "output_sha256": {
            path.name: sha256_file(path)
            for path in output_paths
        },
        "limitations": [
            "Source operation counts only",
            "Expanded depth is an upper bound",
            "No Clifford-T decomposition",
            "No hardware transpilation or routing",
            "No physical fault-tolerant overhead",
            "Toy prime-field curves only",
            "Candidate functional-equivalence tests limited to selected curves",
            "Complete-addition operation counts derived from verified component measurements",
            "Complete-addition depth values are conservative compositional upper bounds",
        ],
    }

    write_json(
        output_dir / "experiment_manifest.json",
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
        default=["factorized"],
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    parser.add_argument(
        "--memory-limit-gib",
        type=float,
        default=6.0,
    )

    parser.add_argument(
        "--reserve-gib",
        type=float,
        default=2.0,
    )

    parser.add_argument(
        "--job-timeout-seconds",
        type=float,
        default=1800.0,
    )

    parser.add_argument(
        "--session-budget-seconds",
        type=float,
        default=14400.0,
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

    from ecc_parameterized_addition_guarded import (
        IncompleteStudy,
        run_guarded_source_resources,
    )

    try:
        rows = run_guarded_source_resources(
            curves,
            args.schedules,
            args.output_dir,
            memory_limit_gib=args.memory_limit_gib,
            reserve_gib=args.reserve_gib,
            job_timeout_seconds=args.job_timeout_seconds,
            session_budget_seconds=args.session_budget_seconds,
        )

    except (IncompleteStudy, ValueError) as exc:
        parser.exit(
            1,
            f"Benchmark stopped: {exc}\n",
        )

    manifest = write_resource_artifacts(
        rows,
        args.output_dir,
    )

    print(
        "Configurations:",
        manifest["configuration_count"],
    )

    print(
        "Composition comparisons:",
        manifest["comparison_count"],
    )

    for row in rows:
        print(
            f"p={row['modulus']:3d} "
            f"{row['architecture']:12s} "
            f"{row['inversion_schedule']:10s} "
            f"{row['operation']:18s} "
            f"{row['composition']:17s} "
            f"Q={row['num_qubits']:4d} "
            f"expanded={row['expanded_source_operations']:10d} "
            f"depth_ub={row['expanded_source_depth_upper_bound']:10d}"
        )

    print("\nComposition improvements:")

    for row in composition_comparisons(rows):
        print(
            f"p={row['modulus']:3d} "
            f"{row['architecture']:12s} "
            f"{row['inversion_schedule']:10s} "
            f"Q_saved={row['qubits_saved']:3d} "
            f"operations_saved={row['source_operations_saved']:10d} "
            f"operation_reduction="
            f"{row['source_operation_reduction_percent']:.4f}%"
        )

    print("Output:", args.output_dir)


if __name__ == "__main__":
    main()