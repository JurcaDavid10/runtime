"""Predict scalar multiplication resources from a single reusable translator.

Only standalone controlled point translators are constructed. A max-plus
dependency transfer represents each component's action on incoming wire
depths, including its exact expanded Clifford+T dependencies. No full scalar
multiplier is built and no scalar measurements are used to fit the predictor.
"""

import argparse
from collections import Counter
from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import sys
from time import perf_counter

import numpy as np

from benchmark_memory_guard import GIB, GuardLimits, run_guarded
from benchmark_ecc_scalar_logical import (
    ARCHITECTURES, POLICIES, DECOMPOSITION_METHOD, OPERATION,
    OUTPUT_ROOT, DEFAULT_REFERENCE, load_construction_reference,
    make_plan as make_scalar_plan, validate_logical_result,
)
from benchmark_ecc_scalar_multiplication import write_csv, write_json


WIDTHS = (1, 2, 3, 4, 5)
DEFAULT_LOGICAL = OUTPUT_ROOT / "logical_consolidated" / "logical_resources.json"
METHOD = "independent_translator_max_plus_dependency_transfer"
COUNT_METRICS = (
    "source_qubits", "source_depth", "source_operations",
    "lowered_qubits", "lowered_depth", "lowered_operations",
    "added_clean_ancillas", "logical_qubits", "t_count", "t_depth",
    "clifford_count", "magic_states",
)
DISTRIBUTION_METRICS = ("source_gate_counts", "gate_counts")
METRICS = COUNT_METRICS + DISTRIBUTION_METRICS
IDS = ("job_id", "architecture", "scalar_bits", "mcx_policy")
STATUS_FIELDS = (
    "job_id", "architecture", "mcx_policy", "status", "guard_status",
    "return_code", "elapsed_seconds", "peak_rss_bytes",
    "minimum_available_bytes", "effective_timeout_seconds", "reason",
    "result_file", "log_file",
)
COMPONENT_FIELDS = (
    "job_id", "architecture", "mcx_policy", "qiskit_version",
    "field_modulus", "curve_order", "base_point", "method",
    "arithmetic_width", "addend_offset", "point_bits",
    "addends", "encoded_addends",
) + METRICS + (
    "construction_seconds", "lowering_seconds", "profiling_seconds",
)
PREDICTION_FIELDS = IDS + (
    "component_job_id", "component_applications", "constant_x_operations",
    "prediction_status", "matched_metric_count", "expected_metric_count",
) + tuple(
    f"{prefix}_{metric}"
    for metric in COUNT_METRICS
    for prefix in ("predicted", "measured", "error")
) + tuple(
    f"{prefix}_{metric}"
    for metric in DISTRIBUTION_METRICS
    for prefix in ("predicted", "measured", "match")
)


def make_plan(architectures=ARCHITECTURES, policies=POLICIES):
    return [
        {"job_id": f"{arch}_{policy}", "architecture": arch, "mcx_policy": policy}
        for arch in dict.fromkeys(architectures)
        for policy in dict.fromkeys(policies)
    ]


def new_transfer(width):
    """Identity max-plus matrix: M[i,j] is a dependency weight j -> i."""
    if type(width) is not int or width < 1:
        raise ValueError("Transfer width must be positive.")
    matrix = np.full((width, width), -np.inf, dtype=np.float64)
    np.fill_diagonal(matrix, 0)
    return matrix


def add_event(matrix, wires, weight):
    """Apply one ordered gate with a depth weight of zero or one."""
    if not wires:
        raise ValueError("A dependency event needs at least one wire.")
    if len(wires) == 1:
        if weight:
            matrix[wires[0]] += weight
    elif len(wires) == 2:
        left, right = wires
        row = np.maximum(matrix[left], matrix[right])
        if weight:
            row += weight
        matrix[left] = row
        matrix[right] = row
    else:
        indices = list(wires)
        row = np.max(matrix[indices], axis=0)
        if weight:
            row += weight
        matrix[indices] = row


def apply_transfer(matrix, frontier, mapping):
    """Apply a component on mapped global wires; preserve untouched wires."""
    indices = list(mapping)
    if len(indices) != matrix.shape[0] or len(set(indices)) != len(indices):
        raise ValueError("Invalid component wire mapping.")
    local = frontier[indices]
    frontier[indices] = np.max(matrix + local[np.newaxis, :], axis=1)


def zero_depth(matrix):
    return int(np.max(matrix))


def source_transfer(circuit):
    """Exact gate-depth transfer for the unitary, directive-free source."""
    matrix = new_transfer(circuit.num_qubits)
    index = {q: i for i, q in enumerate(circuit.qubits)}
    for inst in circuit.data:
        op = inst.operation
        if (
            inst.clbits or getattr(op, "condition", None) is not None
            or getattr(op, "_directive", False)
            or op.name in {"barrier", "measure", "reset", "delay"}
        ):
            raise ValueError(f"Unsupported source depth event: {op.name}")
        add_event(matrix, tuple(index[q] for q in inst.qubits), 1)
    if zero_depth(matrix) != circuit.depth():
        raise ValueError("Source transfer depth disagrees with Qiskit.")
    return matrix


def logical_transfer(circuit, clifford_gates, t_gates, unsupported_rotations,
                     max_levels=32):
    """Stream exact definitions into the weighted dependency transfer.

    The scheduler mirrors the existing resource estimator's semantics:
    Clifford gates synchronize, T/Tdg add one, and barriers synchronize.
    No expanded circuit is materialized. Unsupported operations fail closed.
    """
    matrix = new_transfer(circuit.num_qubits)
    counts = Counter()

    def visit(op, wires, level):
        name = op.name
        if name == "barrier":
            add_event(matrix, wires, 0)
            return
        if name in clifford_gates or name in t_gates:
            add_event(matrix, wires, int(name in t_gates))
            counts[name] += 1
            return
        if (
            name in unsupported_rotations or level >= max_levels
            or getattr(op, "condition", None) is not None
        ):
            raise ValueError(f"Cannot exactly expand gate: {name}")
        definition = op.definition
        if definition is None or not definition.data:
            raise ValueError(f"No exact definition for gate: {name}")
        if len(definition.qubits) != len(wires):
            raise ValueError(f"Qubit mapping mismatch: {name}")
        local = dict(zip(definition.qubits, wires))
        for inst in definition.data:
            if inst.clbits:
                raise ValueError(f"Classical instruction in {name}")
            visit(inst.operation, tuple(local[q] for q in inst.qubits), level + 1)

    index = {q: i for i, q in enumerate(circuit.qubits)}
    for inst in circuit.data:
        if inst.clbits:
            raise ValueError("Classical instructions are unsupported.")
        visit(inst.operation, tuple(index[q] for q in inst.qubits), 0)
    return matrix, dict(sorted(counts.items()))


def scaled_counts(counts, coefficient, extra_x):
    result = Counter({gate: count * coefficient for gate, count in counts.items()})
    if extra_x:
        result["x"] += extra_x
    return dict(sorted(result.items()))


def predict_prefixes(component, source_matrix, lowered_matrix, t_matrix):
    """Predict every prefix by propagating three independent frontiers.

    A single component has one scalar control. When composed, its arithmetic
    wires and lowering scratch are shared, its control is the next fresh bit.
    Constant loading/clearing adds X gates only on the addend register.
    """
    encodings = component["encoded_addends"]
    width = len(encodings)
    arithmetic = component["arithmetic_width"]
    scratch = component["added_clean_ancillas"]
    point_bits = component["point_bits"]
    offset = component["addend_offset"]
    if not encodings or offset < 0 or offset + point_bits > arithmetic:
        raise ValueError("Invalid addend register.")
    if any(type(value) is not int or not 0 <= value < 2**point_bits
           for value in encodings):
        raise ValueError("Invalid point encoding.")
    if source_matrix.shape != (arithmetic + 1,) * 2:
        raise ValueError("Invalid source transfer shape.")
    if any(m.shape != (arithmetic + 1 + scratch,) * 2
           for m in (lowered_matrix, t_matrix)):
        raise ValueError("Invalid lowered transfer shape.")

    source_layers = np.zeros(arithmetic + width)
    lowered_layers = np.zeros(arithmetic + width + scratch)
    t_layers = np.zeros(arithmetic + width + scratch)
    shared = list(range(arithmetic))
    scratch_wires = list(range(arithmetic + width, arithmetic + width + scratch))
    predictions = []
    x_count = 0

    for bit, encoded in enumerate(encodings):
        toggled = [offset + i for i in range(point_bits) if (encoded >> i) & 1]
        # Independent local X gates contribute one source/lowered layer on each
        # affected wire; a Clifford X does not change its T-layer frontier.
        source_layers[toggled] += 1
        lowered_layers[toggled] += 1
        mapping = shared + [arithmetic + bit]
        apply_transfer(source_matrix, source_layers, mapping)
        apply_transfer(lowered_matrix, lowered_layers, mapping + scratch_wires)
        apply_transfer(t_matrix, t_layers, mapping + scratch_wires)
        source_layers[toggled] += 1
        lowered_layers[toggled] += 1
        x_count += 2 * len(toggled)
        n = bit + 1
        predictions.append({
            "job_id": f"{component['architecture']}_bits{n}_{component['mcx_policy']}",
            "architecture": component["architecture"],
            "scalar_bits": n,
            "mcx_policy": component["mcx_policy"],
            "component_job_id": component["job_id"],
            "component_applications": n,
            "constant_x_operations": x_count,
            "source_qubits": arithmetic + n,
            "source_depth": int(np.max(source_layers)),
            "source_operations": n * component["source_operations"] + x_count,
            "lowered_qubits": arithmetic + n + scratch,
            "lowered_depth": int(np.max(lowered_layers)),
            "lowered_operations": n * component["lowered_operations"] + x_count,
            "added_clean_ancillas": scratch,
            "logical_qubits": arithmetic + n + scratch,
            "t_count": n * component["t_count"],
            "t_depth": int(np.max(t_layers)),
            "clifford_count": n * component["clifford_count"] + x_count,
            "magic_states": n * component["magic_states"],
            "source_gate_counts": scaled_counts(component["source_gate_counts"], n, x_count),
            "gate_counts": scaled_counts(component["gate_counts"], n, x_count),
        })
    return predictions


def profile_translator(source, policy, lower_controlled_x, estimator,
                       clifford_gates, t_gates, unsupported_rotations):
    """Measure one standalone translator and verify its transfer matrices."""
    started = perf_counter()
    source_matrix = source_transfer(source)
    source_metrics = {
        "source_qubits": source.num_qubits,
        "source_depth": source.depth(),
        "source_operations": source.size(),
        "source_gate_counts": dict(sorted(source.count_ops().items())),
    }
    source_profile_seconds = perf_counter() - started
    started = perf_counter()
    lowered = lower_controlled_x(source, policy)
    lowering_seconds = perf_counter() - started

    started = perf_counter()
    lowered_matrix = source_transfer(lowered)
    resources = estimator(lowered)
    t_matrix, counts = logical_transfer(
        lowered, clifford_gates, t_gates, unsupported_rotations,
    )
    if zero_depth(t_matrix) != resources.t_depth or counts != resources.gate_counts:
        raise ValueError("Logical transfer disagrees with standalone estimator.")
    if resources.decomposition_method != DECOMPOSITION_METHOD:
        raise ValueError("Unexpected decomposition method.")
    metrics = {
        **source_metrics,
        "lowered_qubits": lowered.num_qubits,
        "lowered_depth": lowered.depth(),
        "lowered_operations": lowered.size(),
        "added_clean_ancillas": lowered.num_qubits - source.num_qubits,
        **asdict(resources),
        "lowering_seconds": lowering_seconds,
        "profiling_seconds": source_profile_seconds + perf_counter() - started,
    }
    return metrics, source_matrix, lowered_matrix, t_matrix


def build_component_profile(architecture, policy):
    import qiskit
    from benchmark_fault_tolerant import lower_controlled_x, estimate_fault_tolerant_resources
    from q8s.runtime.qprov.fault_tolerant_resources import (
        CLIFFORD_GATES, T_GATES, UNSUPPORTED_ROTATIONS,
    )
    from ecc_reference import CURVE_ORDER, GENERATOR
    from ecc_point_encoding import POINT_BITS, encode_point
    from ecc_complete_addition import Q_OFFSET
    from ecc_scalar_multiplication import precompute_addends
    from ecc_controlled_translation import (
        build_controlled_ec_point_translator_17,
        build_optimized_controlled_ec_point_translator_17,
    )

    builders = {
        "baseline": build_controlled_ec_point_translator_17,
        "optimized_rccx": build_optimized_controlled_ec_point_translator_17,
    }
    job = make_plan([architecture], [policy])[0]
    print(f"Building standalone {job['job_id']} translator...", flush=True)
    started = perf_counter()
    source = builders[architecture]()
    construction_seconds = perf_counter() - started
    addends = precompute_addends(GENERATOR, max(WIDTHS))
    print("Constructing and cross-checking dependency transfers...", flush=True)
    metrics, source_matrix, lowered_matrix, t_matrix = profile_translator(
        source, policy, lower_controlled_x, estimate_fault_tolerant_resources,
        CLIFFORD_GATES, T_GATES, UNSUPPORTED_ROTATIONS,
    )
    component = {
        **job, "method": METHOD, "qiskit_version": qiskit.__version__,
        "field_modulus": 17, "curve_order": CURVE_ORDER, "base_point": list(GENERATOR),
        "arithmetic_width": source.num_qubits - 1,
        "addend_offset": Q_OFFSET, "point_bits": POINT_BITS,
        "addends": [list(point) if point is not None else None for point in addends],
        "encoded_addends": [encode_point(point) for point in addends],
        "construction_seconds": construction_seconds,
        **metrics,
    }
    return component, source_matrix, lowered_matrix, t_matrix


def component_worker(architecture, policy, result_file):

    component, source_matrix, lowered_matrix, t_matrix = (
        build_component_profile(architecture, policy)
    )

    predictions = predict_prefixes(component, source_matrix, lowered_matrix, t_matrix)
    write_json(result_file, {"component": component, "predictions": predictions})
    print(f"Standalone component T={component['t_count']}, "
          f"T-depth={component['t_depth']}; predicted {len(predictions)} prefixes.",
          flush=True)


def load_logical_reference(path, construction_path):
    construction, construction_hash = load_construction_reference(construction_path)
    raw = Path(path).read_bytes()
    rows = json.loads(raw)
    manifest_path = Path(path).parent / "experiment_manifest.json"
    manifest_raw = manifest_path.read_bytes()
    manifest = json.loads(manifest_raw)
    if (
        manifest.get("stage") != "logical_consolidation"
        or manifest.get("operation") != OPERATION
        or manifest.get("status") != "measurements_complete"
        or manifest.get("measured_count") != len(make_scalar_plan("scaling"))
        or manifest.get("expected_count") != len(make_scalar_plan("scaling"))
        or manifest.get("decomposition_method") != DECOMPOSITION_METHOD
        or manifest.get("source_is_untranspiled") is not True
        or manifest.get("construction_reference_sha256") != construction_hash
    ):
        raise ValueError("Incompatible or incomplete consolidated logical manifest.")
    plan = {job["job_id"]: job for job in make_scalar_plan("scaling")}
    if not isinstance(rows, list) or len(rows) != len(plan):
        raise ValueError("Expected the complete logical configuration matrix.")
    indexed = {}
    for row in rows:
        job_id = row["job_id"]
        if job_id not in plan or job_id in indexed:
            raise ValueError(f"Unexpected or duplicate logical reference: {job_id}")
        job = plan[job_id]
        validate_logical_result(
            row, job, construction[(job["architecture"], job["scalar_bits"])],
        )
        indexed[job_id] = row
    return indexed, {
        "logical_reference_sha256": hashlib.sha256(raw).hexdigest(),
        "logical_manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(),
        "construction_reference_sha256": construction_hash,
    }


def validate_metrics(row):
    for metric in COUNT_METRICS:
        if type(row.get(metric)) is not int or row[metric] < 0:
            raise ValueError(f"Invalid predicted metric: {metric}")
    for metric in DISTRIBUTION_METRICS:
        counts = row.get(metric)
        if not isinstance(counts, dict) or any(
            type(value) is not int or value < 0 for value in counts.values()
        ):
            raise ValueError(f"Invalid predicted distribution: {metric}")


def compare_prediction(predicted, measured, ids=IDS):
    """Report signed scalar residuals and full dictionary equality."""
    if any(predicted[key] != measured[key] for key in ids):
        raise ValueError("Prediction configuration is incompatible with reference.")
    validate_metrics(predicted)
    row = {key: predicted[key] for key in ids}
    row.update({
        key: predicted[key] for key in (
            "component_job_id", "component_applications", "constant_x_operations",
        )
    })
    matches = 0
    for metric in METRICS:
        expected = predicted[metric]
        actual = measured[metric]
        row[f"predicted_{metric}"] = expected
        row[f"measured_{metric}"] = actual
        matches += int(expected == actual)
        if metric in COUNT_METRICS:
            row[f"error_{metric}"] = actual - expected
        else:
            row[f"match_{metric}"] = expected == actual
    row.update(
        matched_metric_count=matches, expected_metric_count=len(METRICS),
        prediction_status="exact_match" if matches == len(METRICS) else "mismatch",
    )
    return row


def validate_worker_result(result, job, references):
    component = result["component"]
    validate_metrics(component)
    for key in ("job_id", "architecture", "mcx_policy"):
        if component[key] != job[key]:
            raise ValueError(f"Component metadata mismatch: {key}")
    if component["method"] != METHOD or component["decomposition_method"] != DECOMPOSITION_METHOD:
        raise ValueError("Unexpected component prediction method.")
    predictions = result["predictions"]
    if [row["scalar_bits"] for row in predictions] != list(WIDTHS):
        raise ValueError("Missing or duplicate prediction widths.")
    comparisons = []
    for row in predictions:
        bits = row["scalar_bits"]
        expected_id = f"{job['architecture']}_bits{bits}_{job['mcx_policy']}"
        if (
            row["job_id"] != expected_id or row["component_job_id"] != job["job_id"]
            or row["component_applications"] != bits
        ):
            raise ValueError("Unexpected component prediction configuration.")
        measured = references[expected_id]
        for field in ("qiskit_version", "field_modulus", "curve_order", "base_point"):
            if component[field] != measured[field]:
                raise ValueError(f"Component/reference metadata mismatch: {field}")
        comparisons.append(compare_prediction(row, measured))
    return component, comparisons


def save_progress(directory, manifest, profiles, comparisons):
    write_json(directory / "component_profiles.json", profiles)
    write_csv(directory / "component_profiles.csv", profiles, COMPONENT_FIELDS)
    write_json(directory / "composition_predictions.json", comparisons)
    write_csv(directory / "composition_predictions.csv", comparisons, PREDICTION_FIELDS)
    write_csv(directory / "configuration_status.csv", manifest["jobs"], STATUS_FIELDS)
    write_json(directory / "experiment_manifest.json", manifest)


def run_experiment(plan, directory, reference, construction_reference, limits, budget):
    directory = Path(directory).resolve()
    if directory.exists():
        raise FileExistsError(f"Output directory already exists: {directory}")
    references, hashes = load_logical_reference(reference, construction_reference)
    directory.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema_version": 1, "operation": OPERATION, "stage": "composition",
        "method": METHOD, "decomposition_method": DECOMPOSITION_METHOD,
        "source_is_untranspiled": True, "full_scalar_circuit_constructed": False,
        "scalar_widths": list(WIDTHS), "logical_reference": str(reference),
        "construction_reference": str(construction_reference), **hashes,
        "platform": platform.platform(), "python_version": platform.python_version(),
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "guard_limits": asdict(limits), "session_budget_seconds": budget,
        "status": "in_progress",
        "jobs": [
            {
                **job, "status": "pending",
                "result_file": f"jobs/{job['job_id']}/result.json",
                "log_file": f"jobs/{job['job_id']}/worker.log",
            } for job in plan
        ],
    }
    profiles, comparisons = [], []
    save_progress(directory, manifest, profiles, comparisons)
    started = perf_counter()
    script = Path(__file__).resolve()

    for job in manifest["jobs"]:
        remaining = budget - (perf_counter() - started)
        if remaining <= 0:
            job.update(status="skipped_policy", reason="Session time budget exhausted.")
            save_progress(directory, manifest, profiles, comparisons)
            continue
        job_limits = replace(limits, timeout_seconds=min(limits.timeout_seconds, remaining))
        result_file = directory / job["result_file"]
        result_file.parent.mkdir(parents=True, exist_ok=True)
        job.update(status="running", effective_timeout_seconds=job_limits.timeout_seconds)
        save_progress(directory, manifest, profiles, comparisons)
        print(f"Running {job['job_id']}...", flush=True)
        try:
            guard = run_guarded(
                command=[sys.executable, "-u", str(script), "_worker",
                         job["architecture"], job["mcx_policy"], str(result_file)],
                log_path=directory / job["log_file"], limits=job_limits, cwd=script.parent,
            )
        except KeyboardInterrupt:
            job.update(status="interrupted", reason="Controller interrupted.")
            manifest["status"] = "interrupted"
            save_progress(directory, manifest, profiles, comparisons)
            return 130
        job.update(asdict(guard), guard_status=guard.status)
        if guard.status == "completed":
            try:
                result = json.loads(result_file.read_text(encoding="utf-8"))
                component, rows = validate_worker_result(result, job, references)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                job.update(status="failed_result", reason=str(exc))
            else:
                job["status"] = "measured"
                profiles.append(component)
                comparisons.extend(rows)
        print(f"{job['job_id']}: {job['status']}", flush=True)
        save_progress(directory, manifest, profiles, comparisons)

    expected = len(plan) * len(WIDTHS)
    matched = sum(row["prediction_status"] == "exact_match" for row in comparisons)
    manifest.update(
        finished_utc=datetime.now(timezone.utc).isoformat(),
        component_count=len(profiles), expected_component_count=len(plan),
        predictions_compared=len(comparisons), expected_prediction_count=expected,
        exact_prediction_count=matched,
        exact_metric_count=sum(row["matched_metric_count"] for row in comparisons),
        expected_metric_count=expected * len(METRICS),
        status_counts=dict(Counter(job["status"] for job in manifest["jobs"])),
        status=("predictions_validated" if matched == expected
                else "finished_with_unmeasured_configurations"
                if len(comparisons) != expected else "finished_with_mismatches"),
    )
    save_progress(directory, manifest, profiles, comparisons)
    print(f"Components measured: {len(profiles)}/{len(plan)}")
    print(f"Configurations matched: {matched}/{expected}")
    print(f"Exact metric matches: {manifest['exact_metric_count']}/{manifest['expected_metric_count']}")
    print(f"Output directory: {directory}")
    return 0 if manifest["status"] == "predictions_validated" else 1


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "_worker":
        parser = argparse.ArgumentParser()
        parser.add_argument("architecture", choices=ARCHITECTURES)
        parser.add_argument("policy", choices=POLICIES)
        parser.add_argument("result_file", type=Path)
        args = parser.parse_args(argv[1:])
        component_worker(args.architecture, args.policy, args.result_file)
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--architectures", nargs="+", choices=ARCHITECTURES, default=ARCHITECTURES)
    parser.add_argument("--policies", nargs="+", choices=POLICIES, default=POLICIES)
    parser.add_argument("--logical-reference", type=Path, default=DEFAULT_LOGICAL)
    parser.add_argument("--construction-reference", type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_ROOT / "composition_first")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--memory-limit-gib", type=float, default=6)
    parser.add_argument("--reserve-gib", type=float, default=2)
    parser.add_argument("--job-timeout-seconds", type=float, default=1800)
    parser.add_argument("--session-budget-seconds", type=float, default=7200)
    args = parser.parse_args(argv)
    numeric = (args.memory_limit_gib, args.reserve_gib, args.job_timeout_seconds,
               args.session_budget_seconds)
    if not all(math.isfinite(value) for value in numeric):
        parser.error("Guard limits must be finite.")
    if (args.memory_limit_gib <= 0 or args.reserve_gib < 0
        or args.job_timeout_seconds <= 0 or args.session_budget_seconds <= 0):
        parser.error("Invalid memory or time limits.")
    try:
        limits = GuardLimits(
            memory_limit_bytes=int(args.memory_limit_gib * GIB),
            reserve_bytes=int(args.reserve_gib * GIB),
            timeout_seconds=args.job_timeout_seconds,
        )
        plan = make_plan(args.architectures, args.policies)
        if args.plan_only:
            print(json.dumps({
                "method": METHOD, "scalar_widths": list(WIDTHS),
                "guard_limits": asdict(limits), "session_budget_seconds": args.session_budget_seconds,
                "logical_reference": str(args.logical_reference),
                "construction_reference": str(args.construction_reference),
                "jobs": plan,
            }, indent=2))
            return 0
        return run_experiment(
            plan, args.output_dir, args.logical_reference, args.construction_reference,
            limits, args.session_budget_seconds,
        )
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
