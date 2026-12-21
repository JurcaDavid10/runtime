"""Profile compiler bottlenecks for complete reversible ECC addition."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import mlflow
import qiskit
from mlflow.tracking import MlflowClient

from q8s.runtime.mlflow.qiskit.autologging import autolog

from benchmark_cryptographic_arithmetic import (
    BASIS_GATES,
    benchmark_circuit,
    save_csv,
)

from benchmark_modular_inversion import write_json

from benchmark_ecc_complete_addition import (
    OPERATION,
    BUILDERS,
    OUTPUT_DIR,
)


EXPERIMENT_NAME = "QARW-Elliptic-Curve-Arithmetic"


def get_seed(row):
    for field in (
        "seed",
        "seed_transpiler",
        "transpiler_seed",
    ):
        if field in row:
            return int(row[field])

    raise ValueError("Missing transpiler seed")


def load_reference(directory):
    path = (
        directory / "complete_addition_resources.json"
    )

    payload = path.read_bytes()
    dataset = json.loads(payload)

    if dataset["status"] != "complete":
        raise ValueError("Reference dataset is incomplete")

    configuration = dataset["configuration"]

    if configuration["qiskit_version"] != qiskit.__version__:
        raise ValueError("Qiskit version mismatch")

    if configuration["basis_gates"] != list(BASIS_GATES):
        raise ValueError("Compiler basis mismatch")

    indexed = {}

    for row in dataset["results"]:
        key = (
            row["architecture"],
            int(row["optimization_level"]),
            get_seed(row),
        )

        if key in indexed:
            raise ValueError(
                f"Duplicate reference configuration: {key}"
            )

        indexed[key] = row

    return (
        indexed,
        hashlib.sha256(payload).hexdigest(),
    )


def compare_resources(profiled, reference):
    """Check that instrumentation leaves resource results unchanged."""
    fields = [
        "compiled_qubits",
        "compiled_depth",
        "cx_count",
    ]

    for field in (
        "compiled_operations",
        "compiled_gate_count",
        "compiled_size",
    ):
        if field in profiled and field in reference:
            fields.append(field)

    for field in fields:
        if profiled[field] != reference[field]:
            raise AssertionError(
                f"{field} mismatch: "
                f"profiled={profiled[field]}, "
                f"reference={reference[field]}"
            )


def profile_configuration(
    architecture,
    level,
    seed,
    reference,
    reference_hash,
    output_dir,
    client,
):
    configuration_name = (
        f"{architecture}_L{level}_seed{seed}"
    )

    directory = output_dir / configuration_name
    checkpoint = directory / "result.json"

    summary_path = (
        directory
        / "compiler_bottlenecks"
        / "summary.json"
    )

    # Reuse completed measurements for the same reference dataset.
    if checkpoint.exists():
        row = json.loads(checkpoint.read_text())

        if row["reference_sha256"] != reference_hash:
            raise ValueError(
                f"Reference changed for {configuration_name}"
            )

        if not summary_path.is_file():
            raise ValueError(
                f"Missing profiler artifacts for {configuration_name}"
            )

        print(f"SKIP: {configuration_name}", flush=True)

        return row

    run_name = (
        f"mod17_complete_ecc_profile_{configuration_name}"
    )

    print(f"\nRUN: {run_name}", flush=True)

    with mlflow.start_run(run_name=run_name) as run:
        run_id = run.info.run_id

        mlflow.set_tags({
            "milestone": "8.3.3C.3",
            "workload": OPERATION,
            "architecture": architecture,
            "connectivity": "unrestricted",
            "profile_type": "compiler_bottleneck",
        })

        mlflow.log_params({
            "ecc_architecture": architecture,
            "ecc_optimization_level": level,
            "ecc_seed": seed,
            "ecc_basis": ",".join(BASIS_GATES),
            "ecc_reference_sha256": reference_hash,
        })

        # Reuse the exact original compiler benchmark.
        result = benchmark_circuit(
            OPERATION,
            architecture,
            BUILDERS[architecture],
            level,
            seed,
        )

        compare_resources(
            result,
            reference,
        )

        mlflow.set_tag(
            "correctness_check",
            "resource_equivalence_to_reference",
        )

        mlflow.log_metrics({
            "ecc_compiled_qubits":
                result["compiled_qubits"],

            "ecc_compiled_depth":
                result["compiled_depth"],

            "ecc_cx_count":
                result["cx_count"],

            "ecc_profiled_transpilation_seconds":
                result["transpilation_seconds"],
        })

    # QARW exports its compiler reports when the run finishes.
    downloaded = Path(
        client.download_artifacts(
            run_id,
            "compiler_bottlenecks",
        )
    )

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    shutil.copytree(
        downloaded,
        directory / "compiler_bottlenecks",
        dirs_exist_ok=True,
    )

    summary = json.loads(summary_path.read_text())

    if summary["pass_count"] < 2:
        raise AssertionError(
            "Insufficient compiler-pass records"
        )

    slowest = summary["top_slowest_passes"]
    stages = summary["stage_summaries"]

    row = {
        "architecture": architecture,
        "optimization_level": level,
        "seed": seed,

        "compiled_qubits": result["compiled_qubits"],
        "compiled_depth": result["compiled_depth"],
        "cx_count": result["cx_count"],

        "reference_transpilation_seconds":
            reference["transpilation_seconds"],

        "profiled_transpilation_seconds":
            result["transpilation_seconds"],

        "pass_count": summary["pass_count"],

        "recorded_pass_time_s":
            summary["total_recorded_pass_time_s"],

        "slowest_pass": (
            slowest[0]["pass_name"]
            if slowest
            else ""
        ),

        "slowest_pass_time_s": (
            slowest[0]["duration_s"]
            if slowest
            else None
        ),

        "dominant_stage": (
            stages[0]["stage"]
            if stages
            else ""
        ),

        "dominant_stage_share_pct": (
            stages[0]["time_share_pct"]
            if stages
            else None
        ),

        "resource_match": True,
        "mlflow_run_id": run_id,
        "reference_sha256": reference_hash,
    }

    write_json(checkpoint, row)

    print(
        f"PASS: depth={row['compiled_depth']} | "
        f"CX={row['cx_count']} | "
        f"passes={row['pass_count']} | "
        f"slowest={row['slowest_pass']} | "
        f"dominant_stage={row['dominant_stage']}",
        flush=True,
    )

    return row


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--architectures",
        nargs="+",
        choices=list(BUILDERS),
        default=list(BUILDERS),
    )

    parser.add_argument(
        "--levels",
        nargs="+",
        type=int,
        choices=[0, 3],
        default=[0, 3],
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=42,
    )

    parser.add_argument(
        "--tracking-uri",
        default="http://127.0.0.1:5000",
    )

    parser.add_argument(
        "--reference-dir",
        type=Path,
        default=OUTPUT_DIR,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR / "compiler_profiles",
    )

    args = parser.parse_args()

    reference, reference_hash = load_reference(
        args.reference_dir
    )

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    mlflow.set_tracking_uri(args.tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    autolog(silent=True)

    client = MlflowClient(
        tracking_uri=args.tracking_uri
    )

    rows = []

    for architecture in args.architectures:
        for level in args.levels:
            key = (
                architecture,
                level,
                args.seed,
            )

            if key not in reference:
                raise ValueError(
                    f"Missing reference measurement: {key}"
                )

            row = profile_configuration(
                architecture,
                level,
                args.seed,
                reference[key],
                reference_hash,
                args.output_dir,
                client,
            )

            rows.append(row)

            save_csv(
                args.output_dir / "compiler_profile_summary.csv",
                rows,
            )

            write_json(
                args.output_dir / "compiler_profile_summary.json",
                rows,
            )

    print(f"\nCompiler profiles: {len(rows)}")
    print(f"Results: {args.output_dir}")
    print(f"MLflow experiment: {EXPERIMENT_NAME}")


if __name__ == "__main__":
    main()
