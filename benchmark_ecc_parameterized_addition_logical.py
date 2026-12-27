"""Verified compositional Clifford-T resources for parameterized ECC."""

import argparse
import csv
import gc
import hashlib
import json
import platform

from collections import Counter
from pathlib import Path
from unittest.mock import patch

import qiskit

from qiskit import QuantumCircuit

import ecc_parameterized_point_addition as addition
import ecc_parameterized_point_doubling as doubling

from ecc_parameterized_case_selection import (
    build_ec_case_selector,
)

from ecc_parameterized_complete_addition import (
    COMPOSITIONS,
    build_complete_ec_point_adder,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)

from parameterized_modular_products import (
    build_modular_multiplier,
    build_modular_squarer,
)

from parameterized_modular_inversion import (
    select_exponentiation_plan,
)

from benchmark_ecc_parameterized_complete_addition import (
    benchmark_curves,
)

from ecc_parameterized_gate_accounting import (
    SOURCE_LEAF_GATES,
    gate_signature,
    signature_from_operation,
    analyze_arity_hierarchy,
    inverse_operation_counts,
    collapse_operation_counts,
    derive_complete_addition_arity_counts,
    counts_to_records,
    counts_from_records,
)

from ecc_parameterized_logical_resources import (
    load_verified_calibration,
    estimate_histogram_logical_resources,
)


ROOT = Path(__file__).resolve().parent

BASE_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_logical"
)

DEFAULT_OUTPUT_DIRECTORY = (
    BASE_DIRECTORY / "addition_resources"
)

CALIBRATION_DIRECTORY = (
    BASE_DIRECTORY / "gate_calibration"
)

ADDITION_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_complete_addition"
    / "source"
)

DOUBLING_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_point_doubling"
    / "source"
)

POLICIES = (
    "ccx_chain",
    "rccx_chain",
)

SCHEDULE = "factorized"

DATASETS = (
    "arity_resources",
    "logical_resources",
)

SOURCE_FILES = (
    "benchmark_ecc_parameterized_addition_logical.py",
    "ecc_parameterized_gate_accounting.py",
    "ecc_parameterized_logical_resources.py",
    "ecc_parameterized_point_addition.py",
    "ecc_parameterized_point_doubling.py",
    "ecc_parameterized_complete_addition.py",
    "ecc_parameterized_case_selection.py",
    "parameterized_modular_products.py",
    "parameterized_modular_inversion.py",
    "parameterized_modular_arithmetic.py",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_file(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def relative_path(path):
    return Path(path).resolve().relative_to(
        ROOT
    ).as_posix()


def remember_hash(mapping, filename, digest):
    require(
        filename not in mapping
        or mapping[filename] == digest,
        f"Conflicting provenance: {filename}",
    )

    mapping[filename] = digest


def verify_manifest(directory, provenance):
    directory = Path(directory)

    manifest_path = (
        directory / "experiment_manifest.json"
    )

    manifest = json.loads(
        manifest_path.read_text()
    )

    remember_hash(
        provenance["input_sha256"],
        relative_path(manifest_path),
        sha256_file(manifest_path),
    )

    require(
        manifest["qiskit_version"] == qiskit.__version__,
        f"Qiskit version mismatch: {directory}",
    )

    for section in (
        "source_sha256",
        "input_sha256",
        "output_sha256",
    ):
        for filename, expected in manifest.get(
            section, {}
        ).items():

            path = (
                directory / filename
                if section == "output_sha256"
                else ROOT / filename
            )

            require(
                sha256_file(path) == expected,
                f"Integrity failure: {path}",
            )

            destination = (
                "source_sha256"
                if section == "source_sha256"
                else "input_sha256"
            )

            remember_hash(
                provenance[destination],
                relative_path(path),
                expected,
            )

    return manifest


def load_verified_inputs():
    provenance = {
        "source_sha256": {},
        "input_sha256": {},
    }

    for filename in SOURCE_FILES:
        remember_hash(
            provenance["source_sha256"],
            filename,
            sha256_file(ROOT / filename),
        )

    for directory in (
        ADDITION_DIRECTORY,
        DOUBLING_DIRECTORY,
        CALIBRATION_DIRECTORY,
    ):
        verify_manifest(
            directory,
            provenance,
        )

    addition_rows = json.loads(
        (
            ADDITION_DIRECTORY
            / "source_resources.json"
        ).read_text()
    )

    doubling_rows = json.loads(
        (
            DOUBLING_DIRECTORY
            / "source_resources.json"
        ).read_text()
    )

    calibrations, _ = load_verified_calibration(
        CALIBRATION_DIRECTORY
    )

    require(
        len(addition_rows) == 60,
        "Unexpected complete-addition dataset size",
    )

    require(
        len(doubling_rows) == 40,
        "Unexpected point-doubling dataset size",
    )

    require(
        len(calibrations) == 54,
        "Unexpected calibration dataset size",
    )

    return (
        addition_rows,
        doubling_rows,
        calibrations,
        provenance,
    )


def measure_component(
    builder,
    modulus,
    architecture,
):
    """Measure an individual arithmetic component."""

    circuit = builder(
        modulus,
        architecture,
    )

    width = circuit.num_qubits

    counts = Counter(
        analyze_arity_hierarchy(
            circuit
        ).signature_counts
    )

    del circuit

    gc.collect()

    return width, counts


def derive_inversion_counts(
    modulus,
    square_counts,
    multiply_counts,
    schedule=SCHEDULE,
):
    """Compute inversion counts from its addition chain."""

    n = modulus.bit_length()

    plan = select_exponentiation_plan(
        modulus - 2,
        schedule,
    )

    counts = Counter()

    for left, right, _ in plan:

        component = (
            square_counts
            if left == right
            else multiply_counts
        )

        counts.update(component)

        counts.update(
            inverse_operation_counts(
                component
            )
        )

    counts[
        gate_signature("cx")
    ] += n

    return counts, plan


def accounting_marker(name, width):
    """Return a nonfunctional resource-accounting marker.

    The circuit must never be executed or used as an
    implementation of modular arithmetic.
    """

    require(
        width > 0,
        "Marker width must be positive",
    )

    circuit = QuantumCircuit(
        width,
        name=name,
    )

    circuit.x(0)

    return circuit


def account_marked_circuit(
    circuit,
    components,
):
    """Replace accounting markers with real arity counts."""

    counts = Counter()

    def visit(block, level=0):

        require(
            level <= 64,
            "Hierarchy depth limit exceeded",
        )

        for instruction in block.data:

            operation = instruction.operation

            name = operation.name

            base_name = name

            inverse = False

            while base_name.endswith("_dg"):

                base_name = base_name[:-3]

                inverse = not inverse

            if base_name in components:

                original = components[base_name]

                counts.update(
                    inverse_operation_counts(
                        original
                    )
                    if inverse
                    else original
                )

            elif name in SOURCE_LEAF_GATES:

                signature = (
                    signature_from_operation(
                        operation
                    )
                )

                counts[signature] += 1

            else:

                definition = operation.definition

                require(
                    definition is not None,
                    f"Unknown operation: {name}",
                )

                visit(
                    definition,
                    level + 1,
                )

    visit(circuit)

    return counts


def component_accounting(
    curve,
    architecture,
    schedule=SCHEDULE,
):
    """Account for coordinate formulas without building
    their large multiplication and inversion hierarchies.

    Accounting markers are confined to this function.
    Production circuit builders are restored automatically.
    Only resource counts and widths are returned.
    """

    p = curve.p

    n = curve.field_bits

    square_width, square = measure_component(
        build_modular_squarer,
        p,
        architecture,
    )

    multiply_width, multiply = measure_component(
        build_modular_multiplier,
        p,
        architecture,
    )

    inversion, plan = derive_inversion_counts(
        p,
        square,
        multiply,
        schedule,
    )

    inversion_width = (
        2 * n
        + n * len(plan)
        + 4
        + (
            n + 3
            if architecture == "clean_rccx"
            else 0
        )
    )

    components = {
        "qarw_account_square": square,
        "qarw_account_multiply": multiply,
        "qarw_account_invert": inversion,
    }

    def square_builder(*args, **kwargs):

        return accounting_marker(
            "qarw_account_square",
            square_width,
        )

    def multiply_builder(*args, **kwargs):

        return accounting_marker(
            "qarw_account_multiply",
            multiply_width,
        )

    def inversion_builder(*args, **kwargs):

        return accounting_marker(
            "qarw_account_invert",
            inversion_width,
        )

    results = {}

    for name, module, builder in (
        (
            "general_addition",
            addition,
            addition.build_ec_point_adder,
        ),
        (
            "point_doubling",
            doubling,
            doubling.build_ec_point_doubler,
        ),
    ):

        with (
            patch.object(
                module,
                "build_modular_squarer",
                square_builder,
            ),
            patch.object(
                module,
                "build_modular_multiplier",
                multiply_builder,
            ),
            patch.object(
                module,
                "build_modular_inverter",
                inversion_builder,
            ),
        ):

            circuit = builder(
                curve,
                architecture,
                schedule,
            )

        require(
            circuit.num_clbits == 0,
            "Classical instructions are unsupported",
        )

        results[name] = (
            circuit.num_qubits,
            account_marked_circuit(
                circuit,
                components,
            ),
        )

        del circuit

    gc.collect()

    return results


def find_source_record(
    rows,
    curve,
    architecture,
    operation,
    composition=None,
):
    matches = [
        row for row in rows
        if row["modulus"] == curve.p
        and row["curve_a"] == curve.a
        and row["curve_b"] == curve.b
        and row["architecture"] == architecture
        and row["inversion_schedule"] == SCHEDULE
        and row["operation"] == operation
        and (
            composition is None
            or row["composition"] == composition
        )
    ]

    require(
        len(matches) == 1,
        (
            "Expected one source record: "
            f"{curve.p}, {architecture}, "
            f"{operation}, {composition}"
        ),
    )

    return matches[0]


def validate_source_counts(counts, source):
    require(
        dict(collapse_operation_counts(counts))
        == source["operation_counts"],
        "Source gate histogram mismatch",
    )

    require(
        sum(counts.values())
        == source["expanded_source_operations"],
        "Expanded source operation count mismatch",
    )

    require(
        all(count > 0 for count in counts.values()),
        "Invalid gate multiplicity",
    )


def arity_record(
    source,
    counts,
    *,
    direct_verified=False,
):
    validate_source_counts(
        counts,
        source,
    )

    composition = source.get(
        "composition",
        "doubling_kernel",
    )

    job_id = (
        f'p{source["modulus"]}_'
        f'a{source["curve_a"]}_'
        f'b{source["curve_b"]}_'
        f'{source["architecture"]}_'
        f'{source["inversion_schedule"]}_'
        f'{source["operation"]}_'
        f'{composition}'
    )

    return {
        "job_id": job_id,
        "modulus": source["modulus"],
        "curve_a": source["curve_a"],
        "curve_b": source["curve_b"],
        "field_bits": source["field_bits"],
        "group_order": source["group_order"],
        "architecture": source["architecture"],
        "composition": composition,
        "inversion_schedule": (
            source["inversion_schedule"]
        ),
        "operation": source["operation"],
        "source_qubits": source["num_qubits"],
        "source_operations": sum(counts.values()),
        "source_depth_upper_bound": (
            source["expanded_source_depth_upper_bound"]
        ),
        "maximum_mcx_controls": max(
            (
                signature.num_controls
                for signature in counts
                if signature.name == "mcx"
            ),
            default=0,
        ),
        "source_operation_counts": dict(
            collapse_operation_counts(counts)
        ),
        "signature_counts": counts_to_records(
            counts
        ),
        "maximum_controls": max(
            (
                signature.num_controls
                for signature in counts
            ),
            default=0,
        ),
        "previous_source_counts_verified": True,
        "direct_arity_verified": direct_verified,
        "count_method": (
            "verified_component_arity_composition"
        ),
    }


def derive_logical_record(
    arity,
    calibrations,
    policy,
):
    counts = counts_from_records(
        arity["signature_counts"]
    )

    metrics = estimate_histogram_logical_resources(
        counts,
        calibrations,
        policy,
        arity["source_qubits"],
    )

    row = {
        key: value
        for key, value in arity.items()
        if key != "signature_counts"
    }

    row["source_count_method"] = row.pop(
        "count_method"
    )

    row.update(metrics)

    row["arity_job_id"] = arity["job_id"]

    row["job_id"] = (
        f'{arity["job_id"]}_{policy}'
    )

    row["mcx_policy"] = policy

    row["status"] = "estimated"

    row["resource_scope"] = (
        "calibrated_unsimplified_clifford_t"
    )

    return row


def collect_resources(
    curves=None,
    *,
    verify_small=True,
    verbose=False,
):
    (
        addition_rows,
        doubling_rows,
        calibrations,
        provenance,
    ) = load_verified_inputs()

    if curves is None:
        curves = benchmark_curves()

    curves = tuple(curves)

    require(
        len(curves) > 0,
        "At least one curve is required",
    )

    arity_rows = []

    for curve in curves:

        selector = analyze_arity_hierarchy(
            build_ec_case_selector(curve)
        ).signature_counts

        for architecture in ARCHITECTURES:

            if verbose:
                print(
                    f"RUNNING: p={curve.p}, "
                    f"a={curve.a}, b={curve.b}, "
                    f"{architecture}",
                    flush=True,
                )

            components = component_accounting(
                curve,
                architecture,
            )

            general_width, general = components[
                "general_addition"
            ]

            doubler_width, doubler = components[
                "point_doubling"
            ]

            general_source = find_source_record(
                addition_rows,
                curve,
                architecture,
                "general_addition",
            )

            doubler_source = find_source_record(
                doubling_rows,
                curve,
                architecture,
                "point_doubling",
            )

            require(
                general_width
                == general_source["num_qubits"],
                "General addition width mismatch",
            )

            require(
                doubler_width
                == doubler_source["num_qubits"],
                "Point doubling width mismatch",
            )

            arity_rows.append(
                arity_record(
                    general_source,
                    general,
                )
            )

            arity_rows.append(
                arity_record(
                    doubler_source,
                    doubler,
                )
            )

            for composition in COMPOSITIONS:

                counts = (
                    derive_complete_addition_arity_counts(
                        general,
                        doubler,
                        selector,
                        curve.field_bits,
                        composition,
                    )
                )

                source = find_source_record(
                    addition_rows,
                    curve,
                    architecture,
                    "complete_addition",
                    composition,
                )

                direct_verified = False

                if verify_small and curve.p == 5:

                    circuit = (
                        build_complete_ec_point_adder(
                            curve,
                            architecture,
                            composition=composition,
                        )
                    )

                    direct = analyze_arity_hierarchy(
                        circuit
                    ).signature_counts

                    require(
                        direct == counts,
                        "Direct arity histogram mismatch",
                    )

                    require(
                        circuit.num_qubits
                        == source["num_qubits"],
                        "Direct circuit width mismatch",
                    )

                    direct_verified = True

                    del circuit

                    gc.collect()

                row = arity_record(
                    source,
                    counts,
                    direct_verified=direct_verified,
                )

                arity_rows.append(row)

                if verbose:
                    print(
                        f"PASS: {composition} | "
                        f'operations={row["source_operations"]:,} | '
                        f'controls={row["maximum_controls"]}',
                        flush=True,
                    )

    logical_rows = [
        derive_logical_record(
            row,
            calibrations,
            policy,
        )
        for row in arity_rows
        for policy in POLICIES
    ]

    require(
        len({
            row["job_id"]
            for row in arity_rows
        }) == len(arity_rows),
        "Duplicate arity configuration",
    )

    require(
        len({
            row["job_id"]
            for row in logical_rows
        }) == len(logical_rows),
        "Duplicate logical configuration",
    )

    return (
        {
            "arity_resources": arity_rows,
            "logical_resources": logical_rows,
        },
        provenance,
    )


def write_json(path, value):
    Path(path).write_text(
        json.dumps(
            value,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + '\n',
        encoding="utf-8",
    )


def write_csv(path, rows):
    fields = sorted({
        key
        for row in rows
        for key in row
    })

    with Path(path).open(
        "w",
        newline="",
        encoding="utf-8",
    ) as stream:

        writer = csv.DictWriter(
            stream,
            fieldnames=fields,
            lineterminator='\n',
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
                    if isinstance(
                        value,
                        (dict, list, tuple),
                    )
                    else value
                )
                for key, value in row.items()
            })


def write_resource_artifacts(
    datasets,
    provenance,
    directory=DEFAULT_OUTPUT_DIRECTORY,
):
    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_hashes = {}

    for name in DATASETS:

        rows = datasets[name]

        json_path = directory / f"{name}.json"
        csv_path = directory / f"{name}.csv"

        write_json(
            json_path,
            rows,
        )

        write_csv(
            csv_path,
            rows,
        )

        for path in (
            json_path,
            csv_path,
        ):
            output_hashes[
                path.name
            ] = sha256_file(path)

    arity = datasets["arity_resources"]
    logical = datasets["logical_resources"]

    manifest = {
        "schema_version": 1,
        "experiment": (
            "ecc_parameterized_addition_logical"
        ),
        "python_version": platform.python_version(),
        "qiskit_version": qiskit.__version__,
        "inversion_schedule": SCHEDULE,
        "mcx_policies": list(POLICIES),
        "configuration_counts": {
            name: len(datasets[name])
            for name in DATASETS
        },
        "direct_arity_check_count": sum(
            row["direct_arity_verified"]
            for row in arity
        ),
        "maximum_observed_controls": max(
            (
                row["maximum_controls"]
                for row in arity
            ),
            default=0,
        ),
        "maximum_logical_qubits": max(
            (
                row["logical_qubits"]
                for row in logical
            ),
            default=0,
        ),
        "source_sha256": provenance["source_sha256"],
        "input_sha256": provenance["input_sha256"],
        "output_sha256": output_hashes,
        "limitations": [
            "Toy prime-field elliptic curves",
            "Factorized inversion schedule only",
            "Clifford-T counts for fixed unsimplified decompositions",
            "Reusable clean lowering ancillas",
            "T-depth reported as compositional bounds",
            "No full-circuit compiler optimization",
            "No physical fault-tolerant overhead",
            "Nonfunctional markers used only for source accounting",
            "Direct complete-circuit arity checks limited to F5",
        ],
    }

    write_json(
        directory / "experiment_manifest.json",
        manifest,
    )

    for name, expected in output_hashes.items():

        require(
            sha256_file(directory / name) == expected,
            f"Output integrity failure: {name}",
        )

    return manifest


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )

    args = parser.parse_args()

    print(
        "Verifying previous resources "
        "and gate calibrations."
    )

    datasets, provenance = collect_resources(
        verbose=True,
    )

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        args.output_dir,
    )

    logical = datasets["logical_resources"]

    complete = [
        row
        for row in logical
        if row["operation"] == "complete_addition"
    ]

    print("\n=== LOGICAL RESOURCE SUMMARY ===")

    for name, count in (
        manifest["configuration_counts"].items()
    ):
        print(f"{name}: {count}")

    print(
        "Direct arity checks:",
        manifest["direct_arity_check_count"],
    )

    print(
        "Maximum observed controls:",
        manifest["maximum_observed_controls"],
    )

    print(
        "Maximum logical qubits:",
        manifest["maximum_logical_qubits"],
    )

    print(
        "Maximum T-count:",
        max(
            row["t_count"]
            for row in logical
        ),
    )

    print("\n=== LARGEST PRIMARY FIELD ===")

    for row in complete:

        if row["modulus"] == 257:

            print(
                f'{row["architecture"]:10s} | '
                f'{row["composition"]:15s} | '
                f'{row["mcx_policy"]:10s} | '
                f'Q={row["logical_qubits"]:,} | '
                f'T={row["t_count"]:,} | '
                f'T-depth LB={row["t_depth_lower_bound"]:,} | '
                f'T-depth UB={row["t_depth_upper_bound"]:,}'
            )

    print(
        "\nVerified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print("Outputs:", args.output_dir)

    print(
        "PASS: Parameterized ECC arithmetic "
        "logical resources collected."
    )


if __name__ == "__main__":
    main()
