"""Compose validated resource profiles for the modulo-17 ECDLP program."""

import argparse
import csv
import hashlib
import json
import math

from collections import Counter
from pathlib import Path


ROOT = Path("benchmark_outputs")
OUTPUT_ROOT = ROOT / "ecc_ecdlp/end_to_end_resources"

ARCHITECTURES = ("baseline", "optimized_rccx")
POLICIES = ("ccx_chain", "rccx_chain")
WIDTHS = (1, 2, 3, 4, 5)
LEVELS = (0, 2)
EPSILONS = (1e-2, 1e-3, 1e-4)

ARITHMETIC = Path("ecc_double_scalar_multiplication")
STAGES = Path("ecc_ecdlp/stage_resources")
LOGICAL_STAGES = Path("ecc_ecdlp/logical_stages")

CONSTRUCTION = (
    "consolidated_construction/construction_resources.json"
)

REPORT_MANIFEST = "comparison_reports/report_manifest.json"

COMPILER_METRICS = (
    "compiled_operations",
    "compiled_depth",
    "cx_count",
    "u_count",
    "two_qubit_depth",
)

CURVE_METADATA = {
    "field_modulus": 17,
    "curve_order": 19,
    "base_g": [5, 1],
    "base_q": [0, 6],
    "point_bits": 11,
}

CLIFFORD_GATES = {
    "id", "x", "y", "z", "h", "s", "sdg",
    "sx", "sxdg", "cx", "cy", "cz", "swap",
    "ecr", "dcx",
}

T_GATES = {"t", "tdg"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_verified(path, expected=None):
    raw = Path(path).read_bytes()
    actual = hashlib.sha256(raw).hexdigest()

    if expected is not None:
        require(
            actual == expected,
            f"Checksum mismatch: {path}",
        )

    return raw, actual


def nonnegative_integer(value):
    return type(value) is int and value >= 0


def validate_histogram(counts, total):
    require(isinstance(counts, dict), "Invalid gate histogram")

    require(
        all(
            isinstance(gate, str)
            and nonnegative_integer(count)
            for gate, count in counts.items()
        ),
        "Invalid gate histogram entries",
    )

    require(
        sum(counts.values()) == total,
        "Gate histogram total mismatch",
    )


def index_rows(rows, key, expected=None):
    require(isinstance(rows, list), "Expected a row list")

    result = {}

    for row in rows:
        identity = key(row)

        require(
            identity not in result,
            f"Duplicate configuration: {identity}",
        )

        result[identity] = row

    if expected is not None:
        require(
            set(result) == set(expected),
            "Unexpected or incomplete configuration matrix",
        )

    return result


def scalar_key(row):
    architecture = row["architecture"]
    width = row["k_bits"]

    require(
        architecture in ARCHITECTURES
        and width in WIDTHS
        and row["ell_bits"] == width
        and row["total_scalar_bits"] == 2 * width,
        "Invalid scalar configuration",
    )

    return architecture, width


def compiler_key(row):
    require(row["seed"] == 42, "Unexpected compiler seed")

    return (
        *scalar_key(row),
        row["optimization_level"],
    )


def source_metadata(reference):
    return {
        "operation": "ecdlp_mod17",
        **CURVE_METADATA,
        "architecture": reference["architecture"],
        "k_bits": reference["k_bits"],
        "ell_bits": reference["ell_bits"],
        "total_scalar_bits": reference["total_scalar_bits"],
        "qiskit_version": reference["qiskit_version"],
        "oracle_source_qubits": reference["source_qubits"],
        "oracle_source_depth": reference["source_depth"],
        "oracle_source_operations": reference["source_operations"],
        "source_clbits": reference["total_scalar_bits"],
        "full_circuit_constructed": False,
    }


def validate_reference(row, reference):
    fields = (
        "architecture",
        "k_bits",
        "ell_bits",
        "total_scalar_bits",
        "qiskit_version",
        "source_qubits",
        "source_depth",
        "source_operations",
    )

    for field in fields:
        require(
            row[field] == reference[field],
            f"Oracle reference mismatch: {field}",
        )

    for field, value in CURVE_METADATA.items():
        require(
            row[field] == value,
            f"Curve metadata mismatch: {field}",
        )

    if "source_gate_counts" in row:
        require(
            row["source_gate_counts"]
            == reference["source_gate_counts"],
            "Oracle source histogram mismatch",
        )


def depth_bounds(*depths):
    require(
        bool(depths)
        and all(nonnegative_integer(d) for d in depths),
        "Invalid component depths",
    )

    return max(depths), sum(depths)


def validate_logical_metrics(counts, t_count, t_depth,
                             clifford_count, magic_states):
    metrics = (t_count, t_depth, clifford_count, magic_states)

    require(
        all(nonnegative_integer(x) for x in metrics),
        "Invalid logical metrics",
    )

    validate_histogram(counts, t_count + clifford_count)

    require(
        set(counts) <= CLIFFORD_GATES | T_GATES,
        "Unsupported logical gate in histogram",
    )

    require(
        sum(counts.get(gate, 0) for gate in T_GATES)
        == t_count,
        "T-count mismatch",
    )

    require(
        t_depth <= t_count
        and (t_count == 0) == (t_depth == 0),
        "Invalid T-depth",
    )

    require(magic_states == t_count, "Magic-state mismatch")


def compose_logical(reference, oracle, qft):
    validate_reference(oracle, reference)

    width = reference["k_bits"]
    architecture = reference["architecture"]
    policy = oracle["mcx_policy"]
    epsilon = qft["epsilon_per_rotation"]

    require(
        policy in POLICIES and epsilon in EPSILONS,
        "Invalid logical composition configuration",
    )

    require(
        qft["k_bits"] == qft["ell_bits"] == width
        and qft["total_scalar_bits"] == 2 * width
        and qft["qft_logical_qubits"] == 2 * width,
        "Fourier width mismatch",
    )

    require(
        qft["preparation_clifford_count"] == 2 * width + 1
        and qft["measurement_operations"] == 2 * width,
        "Preparation or measurement count mismatch",
    )

    require(
        oracle["logical_qubits"] >= reference["source_qubits"],
        "Invalid oracle logical width",
    )

    validate_logical_metrics(
        oracle["gate_counts"],
        oracle["t_count"],
        oracle["t_depth"],
        oracle["clifford_count"],
        oracle["magic_states"],
    )

    row = {
        **source_metadata(reference),
        "job_id": (
            f"{architecture}_k{width}_ell{width}_"
            f"{policy}_eps{epsilon:g}"
        ),
        "mcx_policy": policy,
        "epsilon_per_rotation": epsilon,
        "oracle_job_id": oracle["job_id"],
        "fourier_job_id": qft["job_id"],
        "oracle_t_count": oracle["t_count"],
        "oracle_t_depth": oracle["t_depth"],
        "oracle_clifford_count": oracle["clifford_count"],
        "qft_t_count": qft["qft_t_count"],
        "qft_t_depth": qft["qft_t_depth"],
        "qft_clifford_count": qft["qft_clifford_count"],
        "preparation_clifford_count": 2 * width + 1,
        "measurement_operations": 2 * width,
        "logical_qubits": oracle["logical_qubits"],
        "status": qft["status"],
        "missing_denominators": qft["missing_denominators"],
        "count_method": "validated_component_composition",
        "depth_method": "maximum_and_sum_bounds",
        "t_count": None,
        "t_depth_lower_bound": None,
        "t_depth_upper_bound": None,
        "clifford_count": None,
        "magic_states": None,
        "gate_counts": None,
        "fourier_t_overhead_percent": None,
        "rotation_error_bound": None,
        "two_register_operator_error_bound": None,
    }

    if qft["status"] == "unmet_precision":
        require(
            bool(qft["missing_denominators"]),
            "Missing rotations were not identified",
        )

        for field in (
            "qft_t_count",
            "qft_t_depth",
            "qft_clifford_count",
            "qft_magic_states",
            "qft_gate_counts",
        ):
            require(
                qft[field] is None,
                f"Unsupported resource estimate: {field}",
            )

        return row

    require(
        qft["status"] == "validated"
        and not qft["missing_denominators"],
        "Unexpected Fourier validation status",
    )

    validate_logical_metrics(
        qft["qft_gate_counts"],
        qft["qft_t_count"],
        qft["qft_t_depth"],
        qft["qft_clifford_count"],
        qft["qft_magic_states"],
    )

    rotation_bound = qft["rotation_error_bound"]
    operator_bound = qft["two_register_operator_error_bound"]

    require(
        math.isfinite(rotation_bound)
        and math.isfinite(operator_bound)
        and 0 <= operator_bound <= rotation_bound + 1e-9,
        "Invalid Fourier synthesis error bounds",
    )

    counts = Counter(oracle["gate_counts"])
    counts.update(qft["qft_gate_counts"])
    counts.update({"h": 2 * width, "x": 1})

    t_count = oracle["t_count"] + qft["qft_t_count"]

    clifford_count = (
        oracle["clifford_count"]
        + qft["qft_clifford_count"]
        + 2 * width + 1
    )

    lower, upper = depth_bounds(
        oracle["t_depth"],
        qft["qft_t_depth"],
    )

    validate_histogram(counts, t_count + clifford_count)

    row.update({
        "t_count": t_count,
        "t_depth_lower_bound": lower,
        "t_depth_upper_bound": upper,
        "clifford_count": clifford_count,
        "magic_states": t_count,
        "gate_counts": dict(sorted(counts.items())),
        "fourier_t_overhead_percent": (
            100 * qft["qft_t_count"] / oracle["t_count"]
            if oracle["t_count"] else None
        ),
        "rotation_error_bound": rotation_bound,
        "two_register_operator_error_bound": operator_bound,
    })

    return row


def validate_compiler_metrics(row):
    for field in ("compiled_depth", "compiled_operations",
                  "cx_count", "u_count"):
        require(
            nonnegative_integer(row[field]),
            f"Invalid compiler metric: {field}",
        )

    require(
        row["compiled_operations"]
        == row["cx_count"] + row["u_count"],
        "Compiled operation count mismatch",
    )

    require(
        row["compiled_depth"] <= row["compiled_operations"],
        "Invalid compiled depth",
    )


def compose_compiler(
    reference,
    ledger,
    preparation,
    fourier,
    measured=None,
    predicted=None,
):
    key = compiler_key(ledger)

    require(
        scalar_key(reference) == key[:2],
        "Compiler reference mismatch",
    )

    level = key[2]
    width = reference["k_bits"]

    for stage, name in (
        (preparation, "preparation"),
        (fourier, "fourier"),
    ):
        require(
            compiler_key(stage) == key
            and stage["stage"] == name,
            "Compiler stage configuration mismatch",
        )

        require(
            stage["basis_gates"] == ["u", "cx"]
            and stage["qiskit_version"] == reference["qiskit_version"]
            and stage["compiled_qubits"] == reference["source_qubits"],
            "Incompatible compiler stage",
        )

        validate_compiler_metrics(stage)

    require(
        not (measured is not None and predicted is not None),
        "Ambiguous oracle provenance",
    )

    row = {
        **source_metadata(reference),
        "job_id": ledger["job_id"],
        "optimization_level": level,
        "seed": 42,
        "basis_gates": ["u", "cx"],
        "oracle_status": ledger["status"],
        "oracle_attempt_count": ledger["attempt_count"],
        "oracle_status_reason": ledger.get("reason"),
        "measurement_operations": 2 * width,
        "preparation_compiled_operations": preparation[
            "compiled_operations"
        ],
        "fourier_compiled_operations": fourier[
            "compiled_operations"
        ],
        "status": "unmeasured_no_prediction",
        "oracle_metric_kind": "unavailable",
        "oracle_compiled_operations": None,
        "oracle_compiled_depth": None,
        "oracle_cx_count": None,
        "oracle_u_count": None,
        "compiled_qubits": None,
        "compiled_operations": None,
        "measured_program_operations": None,
        "compiled_depth_lower_bound": None,
        "compiled_depth_upper_bound": None,
        "cx_count": None,
        "u_count": None,
        "depth_method": None,
        "joint_compilation_performed": False,
    }

    if measured is not None:
        require(
            ledger["status"] == "measured"
            and compiler_key(measured) == key
            and measured["basis_gates"] == ["u", "cx"],
            "Measured compiler provenance mismatch",
        )

        validate_reference(measured, reference)

        require(
            measured["compiled_qubits"]
            == reference["source_qubits"],
            "Unexpected oracle compiled width",
        )

        metrics = measured

        row.update({
            "status": "composed_measured_components",
            "oracle_metric_kind": "measured",
            "compiled_qubits": measured["compiled_qubits"],
            "depth_method": "separate_stage_concatenation_bounds",
        })

    elif predicted is not None:
        require(
            level == 0 and ledger["status"] != "measured",
            "Unexpected compiler extrapolation",
        )

        metrics = predicted

        row.update({
            "status": "composed_l0_extrapolation",
            "oracle_metric_kind": "unvalidated_extrapolation",
            "depth_method": "model_conditional_depth_bounds",
        })

    else:
        require(
            ledger["status"] != "measured",
            "Missing measured oracle resources",
        )

        return row

    validate_compiler_metrics(metrics)

    components = (metrics, preparation, fourier)

    lower, upper = depth_bounds(
        *(stage["compiled_depth"] for stage in components)
    )

    operations = sum(
        stage["compiled_operations"] for stage in components
    )

    row.update({
        "oracle_compiled_operations": metrics[
            "compiled_operations"
        ],
        "oracle_compiled_depth": metrics["compiled_depth"],
        "oracle_cx_count": metrics["cx_count"],
        "oracle_u_count": metrics["u_count"],
        "compiled_operations": operations,
        "measured_program_operations": operations + 2 * width,
        "compiled_depth_lower_bound": lower,
        "compiled_depth_upper_bound": upper,
        "cx_count": sum(stage["cx_count"] for stage in components),
        "u_count": sum(stage["u_count"] for stage in components),
    })

    validate_compiler_metrics({
        **row,
        "compiled_depth": upper,
    })

    return row


def load_and_compose(root):
    root = Path(root)
    hashes = {}

    def read(relative, expected=None, parse=True):
        relative = Path(relative)

        require(
            not relative.is_absolute() and ".." not in relative.parts,
            f"Invalid dataset path: {relative}",
        )

        raw, digest = read_verified(root / relative, expected)

        if str(relative) in hashes:
            require(
                hashes[str(relative)] == digest,
                f"Input changed during processing: {relative}",
            )

        hashes[str(relative)] = digest

        return json.loads(raw) if parse else raw

    report = read(ARITHMETIC / REPORT_MANIFEST)

    def arithmetic_read(name):
        require(
            name in report["input_sha256"],
            f"Arithmetic input not covered by manifest: {name}",
        )

        return read(
            ARITHMETIC / name,
            report["input_sha256"][name],
        )

    def verified_stage_group(directory, required):
        manifest = read(directory / "experiment_manifest.json")
        outputs = manifest["output_sha256"]

        require(
            set(required) <= set(outputs),
            "Required stage output not covered by manifest",
        )

        for name, digest in outputs.items():
            read(directory / name, digest, parse=False)

        datasets = {
            name: read(directory / name, outputs[name])
            for name in required
        }

        return manifest, datasets

    construction = arithmetic_read(CONSTRUCTION)

    measured = arithmetic_read(
        "consolidated_compiler/compiler_resources.json"
    )

    predictions = arithmetic_read(
        "consolidated_compiler/compiler_l0_predictions.json"
    )

    ledger = arithmetic_read(
        "consolidated_compiler/configuration_summary.json"
    )

    logical = arithmetic_read(
        "logical_consolidated/logical_resources.json"
    )

    stage_manifest, stages = verified_stage_group(
        STAGES,
        (
            "source_composition.json",
            "compiler_stage_resources.json",
        ),
    )

    qft_manifest, qft_data = verified_stage_group(
        LOGICAL_STAGES,
        ("logical_stage_resources.json",),
    )

    upstream_hashes = set(stage_manifest["input_sha256"].values())

    for name in (CONSTRUCTION, REPORT_MANIFEST):
        require(
            hashes[str(ARITHMETIC / name)] in upstream_hashes,
            f"Source stage provenance mismatch: {name}",
        )

    calibration = Path(
        "ecc_ecdlp/rotation_synthesis/rotation_calibration.json"
    )

    read(
        calibration,
        qft_manifest["calibration_sha256"],
        parse=False,
    )

    scalar_plan = {
        (architecture, width)
        for architecture in ARCHITECTURES
        for width in WIDTHS
    }

    compiler_plan = {
        (*key, level)
        for key in scalar_plan
        for level in LEVELS
    }

    logical_plan = {
        (*key, policy)
        for key in scalar_plan
        for policy in POLICIES
    }

    references = index_rows(
        construction, scalar_key, scalar_plan
    )

    compiler_rows = index_rows(measured, compiler_key)

    statuses = index_rows(
        ledger, compiler_key, compiler_plan
    )

    require(
        set(compiler_rows) == {
            key for key, row in statuses.items()
            if row["status"] == "measured"
        },
        "Compiler ledger and measurements disagree",
    )

    oracle_logical = index_rows(
        logical,
        lambda row: (*scalar_key(row), row["mcx_policy"]),
        logical_plan,
    )

    source_rows = index_rows(
        stages["source_composition.json"],
        scalar_key,
        scalar_plan,
    )

    compiler_stages = index_rows(
        stages["compiler_stage_resources.json"],
        lambda row: (*compiler_key(row), row["stage"]),
        {
            (*key, stage)
            for key in compiler_plan
            for stage in ("preparation", "fourier")
        },
    )

    qfts = index_rows(
        qft_data["logical_stage_resources.json"],
        lambda row: (row["k_bits"], row["epsilon_per_rotation"]),
        {
            (width, epsilon)
            for width in WIDTHS
            for epsilon in EPSILONS
        },
    )

    prediction_rows = index_rows(
        predictions,
        lambda row: (*compiler_key(row), row["metric"]),
        {
            (*key, 0, metric)
            for key in scalar_plan
            for metric in COMPILER_METRICS
        },
    )

    # Revalidate the L0 model against its measured anchor.
    for (architecture, width, level, metric), row in (
        prediction_rows.items()
    ):
        key = architecture, width, level
        measured_row = compiler_rows.get(key)
        anchor = compiler_rows[(architecture, 1, 0)]

        require(
            row["model"] == "width1_linear_scaling"
            and row["calibration_job_id"] == anchor["job_id"]
            and row["predicted_value"] == width * anchor[metric],
            "Invalid compiler scaling prediction",
        )

        expected_kind = (
            "calibration" if width == 1
            else "held_out_validation" if measured_row is not None
            else "unmeasured_extrapolation"
        )

        require(
            row["prediction_kind"] == expected_kind
            and row["measured_value"] == (
                measured_row[metric]
                if measured_row is not None else None
            ),
            "Compiler prediction provenance mismatch",
        )

    source_output = []
    compiler_output = []
    logical_output = []

    for architecture, width in sorted(scalar_plan):
        key = architecture, width
        reference = references[key]

        for field, value in CURVE_METADATA.items():
            require(
                reference[field] == value,
                "Invalid construction curve metadata",
            )

        validate_histogram(
            reference["source_gate_counts"],
            reference["source_operations"],
        )

        source = source_rows[key]

        require(
            source["oracle_job_id"] == reference["job_id"]
            and source["source_qubits"] == reference["source_qubits"]
            and source["oracle_source_operations"]
            == reference["source_operations"]
            and source["source_clbits"] == 2 * width
            and source["qiskit_version"] == reference["qiskit_version"],
            "Source composition reference mismatch",
        )

        validate_histogram(
            source["unitary_source_gate_counts"],
            source["unitary_source_operations"],
        )

        validate_histogram(
            source["measured_source_gate_counts"],
            source["measured_source_operations"],
        )

        require(
            source["measured_source_operations"]
            == source["unitary_source_operations"] + 2 * width,
            "Source measurement overhead mismatch",
        )

        source_output.append({
            **source,
            **CURVE_METADATA,
            "operation": "ecdlp_mod17",
        })

        for level in LEVELS:
            c_key = architecture, width, level
            actual = compiler_rows.get(c_key)
            estimates = None

            if actual is None and level == 0:
                estimates = {
                    metric: prediction_rows[
                        (*c_key, metric)
                    ]["predicted_value"]
                    for metric in COMPILER_METRICS
                }

            compiler_output.append(compose_compiler(
                reference,
                statuses[c_key],
                compiler_stages[(*c_key, "preparation")],
                compiler_stages[(*c_key, "fourier")],
                measured=actual,
                predicted=estimates,
            ))

        for policy in POLICIES:
            oracle = oracle_logical[(*key, policy)]

            for epsilon in EPSILONS:
                logical_output.append(compose_logical(
                    reference,
                    oracle,
                    qfts[(width, epsilon)],
                ))

    versions = {
        row["qiskit_version"] for row in construction
    }

    require(
        len(versions) == 1
        and qft_manifest["qiskit_version"] in versions,
        "Incompatible dataset Qiskit versions",
    )

    return source_output, compiler_output, logical_output, hashes


def write_dataset(directory, name, rows):
    json_path = directory / f"{name}.json"
    csv_path = directory / f"{name}.csv"

    json_path.write_text(
        json.dumps(rows, indent=2, allow_nan=False) + "\n"
    )

    fields = list(dict.fromkeys(
        field for row in rows for field in row
    ))

    with csv_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")

        writer.writeheader()

        for row in rows:
            writer.writerow({
                field: (
                    json.dumps(value, sort_keys=True)
                    if isinstance(value, (dict, list))
                    else value
                )
                for field, value in row.items()
            })

    return {
        path.name: sha256_file(path)
        for path in (json_path, csv_path)
    }


def run_study(root=ROOT, output_dir=OUTPUT_ROOT):
    output_dir = Path(output_dir)

    if output_dir.exists():
        raise FileExistsError(output_dir)

    source, compiler, logical, inputs = load_and_compose(root)

    output_dir.mkdir(parents=True, exist_ok=False)

    output_hashes = {}

    for name, rows in (
        ("source_resources", source),
        ("compiler_resources", compiler),
        ("logical_resources", logical),
    ):
        output_hashes.update(
            write_dataset(output_dir, name, rows)
        )

    manifest = {
        "schema_version": 1,
        "operation": "ecdlp_mod17",
        "stage": "end_to_end_resource_composition",
        **CURVE_METADATA,
        "source_configurations": len(source),
        "compiler_configurations": len(compiler),
        "logical_configurations": len(logical),
        "compiler_status_counts": dict(Counter(
            row["status"] for row in compiler
        )),
        "logical_status_counts": dict(Counter(
            row["status"] for row in logical
        )),
        "full_arithmetic_circuit_constructed": False,
        "joint_compilation_performed": False,
        "input_sha256": inputs,
        "output_sha256": output_hashes,
        "limitations": [
            "Compiler counts describe separately compiled components.",
            "Unmeasured L0 oracle metrics are extrapolations.",
            "No missing L2 compiler metrics are predicted.",
            "T-depth is reported as component composition bounds.",
            "Unmet synthesis precision yields null total resources.",
            "Logical magic-state demand is not a factory count.",
            "No physical execution or hardware error model is used.",
        ],
    }

    (output_dir / "experiment_manifest.json").write_text(
        json.dumps(manifest, indent=2, allow_nan=False) + "\n"
    )

    print("Source configurations:", len(source))
    print("Compiler configurations:", len(compiler))
    print("Logical configurations:", len(logical))

    print()
    print("Compiler coverage:")
    print(json.dumps(manifest["compiler_status_counts"], indent=2))

    print()
    print("Logical coverage:")
    print(json.dumps(manifest["logical_status_counts"], indent=2))

    print()
    print("Verified input artifacts:", len(inputs))
    print("Output:", output_dir)

    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--output-dir", type=Path, default=OUTPUT_ROOT
    )

    args = parser.parse_args()

    run_study(args.root, args.output_dir)


if __name__ == "__main__":
    main()
