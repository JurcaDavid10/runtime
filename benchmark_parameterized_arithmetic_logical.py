"""Memory-guarded logical resources for parameterized arithmetic."""

import argparse
import csv
import hashlib
import itertools
import json
import sys
import time

from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np
import qiskit

from arithmetic_validation import simulate_monomial

from benchmark_fault_tolerant import (
    POLICIES,
    lower_controlled_x,
    estimate_fault_tolerant_resources,
)

from benchmark_memory_guard import (
    GuardLimits,
    run_guarded,
)

from consolidate_ecc_ecdlp_resources import (
    validate_logical_metrics,
)

from benchmark_parameterized_modular_arithmetic import (
    ROOT,
    SOURCE_FILES,
    SUPPORTED_MODULI,
    ARCHITECTURES,
    BUILDERS,
    csv_value,
    direct_source_metrics,
    make_plan,
    verify_component_consistency,
    write_csv,
    write_json,
)


SOURCE_DIR = (
    ROOT / "benchmark_outputs/ecc_parameterized_arithmetic/source"
)

OUTPUT_DIR = (
    ROOT / "benchmark_outputs/ecc_parameterized_arithmetic/logical"
)

DIRECT_OPERATIONS = (
    "addition",
    "subtraction",
    "multiplication",
    "squaring",
)

INVERSE_OPERATIONS = (
    "multiplication",
    "squaring",
)

GIB = 1024**3

RESOURCE_FIELDS = (
    "logical_qubits",
    "lowering_extra_qubits",
    "t_count",
    "t_depth",
    "t_depth_lower_bound",
    "t_depth_upper_bound",
    "clifford_count",
    "magic_states",
    "gate_counts",
    "lowering_validation_samples",
)

IMPLEMENTATION_FILES = (
    "benchmark_parameterized_arithmetic_logical.py",
    "benchmark_fault_tolerant.py",
    "benchmark_memory_guard.py",
    "arithmetic_validation.py",
    "consolidate_ecc_ecdlp_resources.py",
    "src/q8s/runtime/qprov/fault_tolerant_resources.py",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_source_dataset(source_dir):
    source_dir = Path(source_dir)

    manifest_path = source_dir / "experiment_manifest.json"

    manifest = json.loads(manifest_path.read_text())

    require(
        manifest["stage"] == "parameterized_arithmetic_source_resources",
        "Unexpected source benchmark stage",
    )

    require(
        manifest["qiskit_version"] == qiskit.__version__,
        "Qiskit version differs from source snapshot",
    )

    require(
        manifest["configurations"] == 90,
        "Expected complete source configuration coverage",
    )

    require(
        set(manifest["source_sha256"]) == set(SOURCE_FILES),
        "Unexpected source implementation file coverage",
    )

    for name, expected in manifest["source_sha256"].items():
        require(
            sha256_file(ROOT / name) == expected,
            f"Source implementation changed: {name}",
        )

    require(
        set(manifest["output_sha256"])
        == {"source_resources.csv", "source_resources.json"},
        "Unexpected source artifacts",
    )

    for name, expected in manifest["output_sha256"].items():
        require(
            sha256_file(source_dir / name) == expected,
            f"Source artifact integrity mismatch: {name}",
        )

    rows = json.loads(
        (source_dir / "source_resources.json").read_text()
    )

    with (source_dir / "source_resources.csv").open(
        newline=""
    ) as handle:
        csv_rows = list(csv.DictReader(handle))

    require(
        len(rows) == len(csv_rows) == 90,
        "Source CSV/JSON coverage mismatch",
    )

    indexed = {}

    for row, csv_row in zip(rows, csv_rows):
        expected = {}

        for name, value in row.items():
            value = csv_value(value)

            expected[name] = (
                "" if value is None else str(value)
            )

        require(
            csv_row == expected,
            "Source CSV/JSON content mismatch",
        )

        key = (
            row["field_modulus"],
            row["operation"],
            row["architecture"],
        )

        require(
            key not in indexed,
            "Duplicate source configuration",
        )

        require(
            row["status"] == "constructed",
            "Source configuration not constructed",
        )

        indexed[key] = row

    require(
        set(indexed) == set(make_plan()),
        "Invalid source configuration coverage",
    )

    require(
        verify_component_consistency(rows) == 36,
        "Source hierarchical consistency failure",
    )

    hashes = {
        "experiment_manifest.json": sha256_file(manifest_path),
        **manifest["output_sha256"],
    }

    return indexed, hashes


def make_groups(
    moduli=SUPPORTED_MODULI,
    architectures=ARCHITECTURES,
    policies=POLICIES,
):
    selections = (
        (tuple(moduli), SUPPORTED_MODULI),
        (tuple(architectures), ARCHITECTURES),
        (tuple(policies), POLICIES),
    )

    for selected, supported in selections:
        require(bool(selected), "Empty configuration selection")

        require(
            len(set(selected)) == len(selected),
            "Duplicate configuration selection",
        )

        require(
            all(value in supported for value in selected),
            "Unsupported configuration selection",
        )

    return tuple(
        itertools.product(
            sorted(selections[0][0]),
            selections[1][0],
            selections[2][0],
        )
    )


def group_id(modulus, architecture, policy):
    return f"p{modulus}_{architecture}_{policy}"


def base_row(source, policy, inverse=False, reason=None):
    operation = source["operation"]

    identifier = (
        f"{source['job_id']}"
        f"{'_inverse' if inverse else ''}_{policy}"
    )

    return {
        "job_id": identifier,
        "source_job_id": source["job_id"],
        "field_modulus": source["field_modulus"],
        "field_bits": source["field_bits"],
        "operation": (
            f"inverse_{operation}" if inverse else operation
        ),
        "architecture": source["architecture"],
        "mcx_policy": policy,
        "source_qubits": source["source_qubits"],
        "source_operations": source["source_operations"],
        "status": "NOT_EVALUATED",
        "reason": reason,
        "count_method": None,
        "depth_method": None,
        "composition_sources": None,
        **{
            field: None
            for field in RESOURCE_FIELDS
        },
    }


def validate_source_circuit(circuit, reference):
    actual = direct_source_metrics(circuit)

    for name in (
        "source_qubits",
        "source_operations",
        "source_depth",
        "source_operation_counts",
    ):
        require(
            actual[name] == reference[name],
            f"Reconstructed circuit mismatch: {name}",
        )


def lowering_samples(modulus, arity):
    width = modulus.bit_length()
    limit = 1 << width

    values = {
        (0,) * arity,
        (1,) * arity,
        (modulus - 1,) * arity,
        (limit - 1,) * arity,
    }

    for position in range(arity):
        row = [1] * arity
        row[position] = modulus
        values.add(tuple(row))

        row = [0] * arity
        row[position] = modulus - 1
        values.add(tuple(row))

    return np.asarray([
        sum(
            value << (i * width)
            for i, value in enumerate(row)
        )
        for row in sorted(values)
    ], dtype=object)


def profile_circuit(
    circuit,
    policy,
    modulus,
    arity,
):
    lowered = lower_controlled_x(
        circuit,
        policy,
    )

    inputs = lowering_samples(
        modulus,
        arity,
    )

    expected, expected_phases = simulate_monomial(
        circuit,
        inputs,
    )

    actual, actual_phases = simulate_monomial(
        lowered,
        inputs,
    )

    np.testing.assert_array_equal(
        actual,
        expected,
    )

    np.testing.assert_allclose(
        actual_phases / actual_phases[0],
        expected_phases / expected_phases[0],
        atol=1e-10,
        rtol=0,
    )

    resources = estimate_fault_tolerant_resources(
        lowered
    )

    validate_logical_metrics(
        resources.gate_counts,
        resources.t_count,
        resources.t_depth,
        resources.clifford_count,
        resources.magic_states,
    )

    require(
        resources.logical_qubits >= circuit.num_qubits,
        "Invalid logical qubit accounting",
    )

    return {
        "status": "OK",
        "reason": None,
        "count_method": "exact_lowered_gate_definitions",
        "depth_method": "direct_decomposed_t_depth",
        "logical_qubits": resources.logical_qubits,
        "lowering_extra_qubits": (
            resources.logical_qubits - circuit.num_qubits
        ),
        "t_count": resources.t_count,
        "t_depth": resources.t_depth,
        "t_depth_lower_bound": resources.t_depth,
        "t_depth_upper_bound": resources.t_depth,
        "clifford_count": resources.clifford_count,
        "magic_states": resources.magic_states,
        "gate_counts": resources.gate_counts,
        "lowering_validation_samples": len(inputs),
    }


def compose_inversion(
    source,
    policy,
    direct_rows,
    inverse_rows,
):
    require(
        source["hierarchical"] is True,
        "Expected hierarchical inversion source",
    )

    counts = Counter({
        "cx": source["field_bits"],
    })

    t_count = 0
    clifford_count = source["field_bits"]
    magic_states = 0

    depths = []
    extra_qubits = []
    composition_sources = {}

    for operation, multiplicity in (
        ("squaring", source["forward_squarings"]),
        ("multiplication", source["forward_multiplications"]),
    ):
        if multiplicity == 0:
            continue

        forward = direct_rows[operation]
        backward = inverse_rows[operation]

        for component in (forward, backward):
            require(
                component["status"] == "OK",
                "Unavailable logical component",
            )

            require(
                component["mcx_policy"] == policy,
                "Inconsistent logical decomposition policy",
            )

            for gate, count in component["gate_counts"].items():
                counts[gate] += multiplicity * count

            t_count += multiplicity * component["t_count"]

            clifford_count += (
                multiplicity * component["clifford_count"]
            )

            magic_states += (
                multiplicity * component["magic_states"]
            )

            depths.extend(
                [component["t_depth"]] * multiplicity
            )

            extra_qubits.append(
                component["lowering_extra_qubits"]
            )

        composition_sources[operation] = {
            "forward_job_id": forward["job_id"],
            "inverse_job_id": backward["job_id"],
            "occurrences_per_direction": multiplicity,
        }

    lower = max(depths)
    upper = sum(depths)
    extra = max(extra_qubits)

    counts = dict(sorted(counts.items()))

    validate_logical_metrics(
        counts,
        t_count,
        upper,
        clifford_count,
        magic_states,
    )

    return {
        **base_row(source, policy),
        "status": "OK",
        "reason": None,
        "count_method": "verified_hierarchical_logical_composition",
        "depth_method": "maximum_and_sum_t_depth_bounds",
        "composition_sources": composition_sources,
        "logical_qubits": source["source_qubits"] + extra,
        "lowering_extra_qubits": extra,
        "t_count": t_count,
        "t_depth": None,
        "t_depth_lower_bound": lower,
        "t_depth_upper_bound": upper,
        "clifford_count": clifford_count,
        "magic_states": magic_states,
        "gate_counts": counts,
    }


def compute_group(
    indexed,
    modulus,
    architecture,
    policy,
    progress_path=None,
):
    progress = {
        "group": [modulus, architecture, policy],
        "rows": [],
        "inverse_components": [],
    }

    def persist():
        if progress_path is not None:
            path = Path(progress_path)
            temporary = path.with_suffix(".tmp")

            write_json(temporary, progress)
            temporary.replace(path)

    direct_rows = {}
    inverse_rows = {}

    inversion_source = indexed[
        (modulus, "inversion", architecture)
    ]

    for operation in DIRECT_OPERATIONS:
        source = indexed[
            (modulus, operation, architecture)
        ]

        circuit = BUILDERS[operation](
            modulus,
            architecture,
        )

        validate_source_circuit(circuit, source)

        arity = 3 if operation == "multiplication" else 2

        row = {
            **base_row(source, policy),
            **profile_circuit(
                circuit,
                policy,
                modulus,
                arity,
            ),
        }

        direct_rows[operation] = row

        progress["rows"].append(row)
        persist()

        print(f"PASS: {row['job_id']}", flush=True)

        if operation in INVERSE_OPERATIONS:
            inverse = circuit.inverse()

            kind = (
                "square"
                if operation == "squaring"
                else "multiply"
            )

            expected = inversion_source[
                "hierarchical_components"
            ][f"inverse_{kind}"]

            validate_source_circuit(
                inverse,
                expected,
            )

            inverse_row = {
                **base_row(
                    source,
                    policy,
                    inverse=True,
                ),
                **profile_circuit(
                    inverse,
                    policy,
                    modulus,
                    arity,
                ),
            }

            inverse_rows[operation] = inverse_row

            progress["inverse_components"].append(
                inverse_row
            )

            persist()

            print(
                f"PASS: {inverse_row['job_id']}",
                flush=True,
            )

    inversion = compose_inversion(
        inversion_source,
        policy,
        direct_rows,
        inverse_rows,
    )

    progress["rows"].append(inversion)
    persist()

    print(
        f"PASS: {inversion['job_id']}",
        flush=True,
    )

    return progress


def complete_group(
    progress,
    indexed,
    modulus,
    architecture,
    policy,
    guard_status,
):
    expected_group = [
        modulus,
        architecture,
        policy,
    ]

    require(
        progress["group"] == expected_group,
        "Worker group mismatch",
    )

    def complete(items, operations, inverse=False):
        expected = {}

        for operation in operations:
            source = indexed[
                (modulus, operation, architecture)
            ]

            row = base_row(
                source,
                policy,
                inverse=inverse,
                reason=guard_status,
            )

            expected[row["job_id"]] = row

        received = {}

        for row in items:
            identifier = row["job_id"]

            require(
                identifier in expected
                and identifier not in received,
                "Unexpected or duplicate worker result",
            )

            require(
                row["status"] == "OK",
                "Invalid completed worker status",
            )

            for name in (
                "source_job_id",
                "field_modulus",
                "operation",
                "architecture",
                "mcx_policy",
                "source_qubits",
            ):
                require(
                    row[name] == expected[identifier][name],
                    f"Worker resource provenance mismatch: {name}",
                )

            validate_logical_metrics(
                row["gate_counts"],
                row["t_count"],
                row["t_depth_upper_bound"],
                row["clifford_count"],
                row["magic_states"],
            )

            received[identifier] = row

        if guard_status == "completed":
            require(
                set(received) == set(expected),
                "Completed worker omitted configurations",
            )

        return [
            received.get(identifier, fallback)
            for identifier, fallback in expected.items()
        ]

    rows = complete(
        progress["rows"],
        BUILDERS,
    )

    components = complete(
        progress["inverse_components"],
        INVERSE_OPERATIONS,
        inverse=True,
    )

    return rows, components


def run_study(
    source_dir=SOURCE_DIR,
    output_dir=OUTPUT_DIR,
    moduli=SUPPORTED_MODULI,
    architectures=ARCHITECTURES,
    policies=POLICIES,
    memory_limit_gib=6.0,
    reserve_gib=2.0,
    job_timeout_seconds=1800.0,
    session_budget_seconds=14400.0,
):
    source_dir = Path(source_dir).resolve()
    output_dir = Path(output_dir).resolve()

    require(
        session_budget_seconds > 0,
        "Invalid session budget",
    )

    indexed, source_hashes = load_source_dataset(source_dir)

    groups = make_groups(
        moduli,
        architectures,
        policies,
    )

    require(
        not output_dir.exists()
        or not any(output_dir.iterdir()),
        "Output directory must be empty",
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    memory = int(memory_limit_gib * GIB)
    reserve = int(reserve_gib * GIB)

    base_limits = GuardLimits(
        memory_limit_bytes=memory,
        reserve_bytes=reserve,
        timeout_seconds=job_timeout_seconds,
    )

    started = time.monotonic()

    rows = []
    inverse_components = []
    receipts = []

    for modulus, architecture, policy in groups:
        identifier = group_id(
            modulus,
            architecture,
            policy,
        )

        job_dir = (
            output_dir / "jobs" / identifier
        )

        job_dir.mkdir(
            parents=True,
            exist_ok=False,
        )

        progress_path = job_dir / "result.json"

        remaining = (
            session_budget_seconds
            - (time.monotonic() - started)
        )

        print(f"Running: {identifier}", flush=True)

        if remaining <= 0:
            receipt = {
                "status": "skipped_session_budget",
                "reason": "Session budget exhausted",
            }

        else:
            limits = GuardLimits(
                memory_limit_bytes=base_limits.memory_limit_bytes,
                reserve_bytes=base_limits.reserve_bytes,
                timeout_seconds=min(
                    job_timeout_seconds,
                    remaining,
                ),
            )

            command = [
                sys.executable,
                str(Path(__file__).resolve()),
                "--worker",
                "--source-dir", str(source_dir),
                "--modulus", str(modulus),
                "--architecture", architecture,
                "--policy", policy,
                "--worker-output", str(progress_path),
            ]

            receipt = asdict(
                run_guarded(
                    command,
                    job_dir / "worker.log",
                    limits=limits,
                    cwd=ROOT,
                )
            )

        if progress_path.exists():
            progress = json.loads(
                progress_path.read_text()
            )
        else:
            progress = {
                "group": [modulus, architecture, policy],
                "rows": [],
                "inverse_components": [],
            }

        completed, components = complete_group(
            progress,
            indexed,
            modulus,
            architecture,
            policy,
            receipt["status"],
        )

        rows.extend(completed)
        inverse_components.extend(components)

        receipts.append({
            "group_id": identifier,
            **receipt,
            "completed_configurations": sum(
                row["status"] == "OK"
                for row in completed
            ),
        })

        print(
            f"{receipt['status']}: {identifier} "
            f"({receipts[-1]['completed_configurations']}/5)",
            flush=True,
        )

    require(
        len(rows) == 5 * len(groups),
        "Incomplete logical configuration coverage",
    )

    require(
        len(inverse_components) == 2 * len(groups),
        "Incomplete inverse component coverage",
    )

    datasets = {
        "logical_resources": rows,
        "inverse_components": inverse_components,
    }

    output_hashes = {}

    for name, values in datasets.items():
        csv_path = output_dir / f"{name}.csv"
        json_path = output_dir / f"{name}.json"

        write_csv(csv_path, values)
        write_json(json_path, values)

        for path in (csv_path, json_path):
            output_hashes[path.name] = sha256_file(path)

    manifest = {
        "schema_version": 1,
        "stage": "parameterized_arithmetic_logical_resources",
        "model": "verified_logical_composition_v1",
        "qiskit_version": qiskit.__version__,
        "groups": [list(group) for group in groups],
        "configurations": len(rows),
        "inverse_components": len(inverse_components),
        "status_counts": dict(
            Counter(row["status"] for row in rows)
        ),
        "count_method_counts": dict(
            Counter(
                row["count_method"]
                for row in rows
                if row["status"] == "OK"
            )
        ),
        "source_sha256": source_hashes,
        "implementation_sha256": {
            name: sha256_file(ROOT / name)
            for name in IMPLEMENTATION_FILES
        },
        "output_sha256": output_hashes,
        "guard_limits": {
            "memory_limit_bytes": memory,
            "reserve_bytes": reserve,
            "job_timeout_seconds": job_timeout_seconds,
            "session_budget_seconds": session_budget_seconds,
        },
        "limitations": [
            "Logical Clifford+T resource estimates, not physical costs.",
            "Direct T-depth is decomposition-dependent.",
            "Hierarchical inversion T-depth is bounded.",
            "Lowering equivalence checks are deterministic samples.",
            "No unavailable configuration is treated as zero.",
            "Worker timing and memory telemetry are stored separately.",
        ],
    }

    write_json(
        output_dir / "experiment_manifest.json",
        manifest,
    )

    write_json(
        output_dir / "execution_receipt.json",
        receipts,
    )

    print("\nQARW PARAMETERIZED LOGICAL RESOURCES")
    print("Configurations:", manifest["configurations"])
    print("Statuses:", manifest["status_counts"])
    print("Methods:", manifest["count_method_counts"])
    print("Saved:", output_dir)

    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument("--source-dir", type=Path, default=SOURCE_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)

    parser.add_argument(
        "--moduli",
        type=int,
        nargs="+",
        default=SUPPORTED_MODULI,
    )

    parser.add_argument(
        "--architectures",
        choices=ARCHITECTURES,
        nargs="+",
        default=ARCHITECTURES,
    )

    parser.add_argument(
        "--policies",
        choices=POLICIES,
        nargs="+",
        default=POLICIES,
    )

    parser.add_argument("--memory-limit-gib", type=float, default=6)
    parser.add_argument("--reserve-gib", type=float, default=2)
    parser.add_argument("--job-timeout-seconds", type=float, default=1800)
    parser.add_argument("--session-budget-seconds", type=float, default=14400)

    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--modulus", type=int)
    parser.add_argument("--architecture", choices=ARCHITECTURES)
    parser.add_argument("--policy", choices=POLICIES)
    parser.add_argument("--worker-output", type=Path)

    args = parser.parse_args(argv)

    if args.worker:
        require(
            args.modulus is not None
            and args.architecture is not None
            and args.policy is not None
            and args.worker_output is not None,
            "Incomplete worker configuration",
        )

        indexed, _ = load_source_dataset(
            args.source_dir
        )

        compute_group(
            indexed,
            args.modulus,
            args.architecture,
            args.policy,
            args.worker_output,
        )

        return

    run_study(
        source_dir=args.source_dir,
        output_dir=args.output_dir,
        moduli=args.moduli,
        architectures=args.architectures,
        policies=args.policies,
        memory_limit_gib=args.memory_limit_gib,
        reserve_gib=args.reserve_gib,
        job_timeout_seconds=args.job_timeout_seconds,
        session_budget_seconds=args.session_budget_seconds,
    )


if __name__ == "__main__":
    main()
