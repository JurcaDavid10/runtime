"""Validate compositional T-count predictions for complete ECC addition."""

import argparse
import json
from pathlib import Path

import qiskit
from qiskit import QuantumCircuit

from benchmark_fault_tolerant import (
    POLICIES,
    lower_controlled_x,
    estimate_fault_tolerant_resources,
)

from benchmark_modular_inversion import write_json

from ecc_case_selection import build_ec_case_selector_17

from ecc_point_addition import (
    build_ec_point_adder_17,
    build_optimized_ec_point_adder_17,
)

from ecc_point_doubling import (
    build_ec_point_doubler_17,
    build_optimized_ec_point_doubler_17,
)

from benchmark_ecc_complete_addition import (
    BUILDERS as COMPLETE_BUILDERS,
    OUTPUT_DIR,
)


ADDITION_PATH = Path(
    "benchmark_outputs/ecc_point_addition/"
    "point_addition_logical_resources.json"
)

DOUBLING_PATH = Path(
    "benchmark_outputs/ecc_point_doubling/"
    "point_doubling_logical_resources.json"
)

ADDITION_BUILDERS = {
    "baseline": build_ec_point_adder_17,
    "optimized_rccx": build_optimized_ec_point_adder_17,
}

DOUBLING_BUILDERS = {
    "baseline": build_ec_point_doubler_17,
    "optimized_rccx": build_optimized_ec_point_doubler_17,
}


def load_logical_rows(path, builders):
    """Load matched component measurements and verify circuit metadata."""
    rows = json.loads(path.read_text())

    indexed = {}

    for row in rows:
        key = (
            row["architecture"],
            row["mcx_policy"],
        )

        if key in indexed:
            raise ValueError(
                f"Duplicate logical configuration: {key}"
            )

        if row["qiskit_version"] != qiskit.__version__:
            raise ValueError(
                f"Qiskit version mismatch in {path}"
            )

        indexed[key] = row

    expected_keys = {
        (architecture, policy)
        for architecture in builders
        for policy in POLICIES
    }

    if set(indexed) != expected_keys:
        raise ValueError(
            f"Missing or unexpected configurations in {path}"
        )

    for architecture, builder in builders.items():
        circuit = builder()

        expected_metadata = {
            "source_qubits": circuit.num_qubits,
            "source_depth": circuit.depth(),
            "source_operations": circuit.size(),
        }

        for policy in POLICIES:
            row = indexed[(architecture, policy)]

            for field, expected in expected_metadata.items():
                if row[field] != expected:
                    raise ValueError(
                        f"{path}: {architecture}, "
                        f"{policy}, {field} mismatch"
                    )

            if "source_gate_counts" in row:
                if row["source_gate_counts"] != dict(
                    circuit.count_ops()
                ):
                    raise ValueError(
                        f"Gate distribution mismatch in {path}"
                    )

        del circuit

    return indexed


def measure_t_count(circuit, policy):
    """Measure a standalone component under one lowering policy."""
    lowered = lower_controlled_x(
        circuit,
        policy,
    )

    resources = estimate_fault_tolerant_resources(
        lowered
    )

    return int(resources.t_count)


def make_prediction(
    architecture,
    policy,
    measured_t_count,
    addition_t_count,
    doubling_t_count,
    selector_t_count,
    ccx_t_count,
    cx_t_count,
):
    """Predict T-count from independent component measurements."""
    components = [
        (
            "ec_point_addition",
            architecture,
            2,
            addition_t_count,
        ),
        (
            "ec_point_doubling",
            architecture,
            2,
            doubling_t_count,
        ),
        (
            "case_selection",
            "shared_selector",
            2,
            selector_t_count,
        ),
        (
            "controlled_output_copy",
            "exact_ccx",
            42,
            ccx_t_count,
        ),
        (
            "infinity_output",
            "clifford",
            2,
            cx_t_count,
        ),
    ]

    contributions = []

    for operation, variant, count, unit in components:
        contributions.append({
            "operation": operation,
            "architecture": variant,
            "applications": count,
            "unit_t_count": int(unit),
            "total_t_count": count * int(unit),
        })

    predicted = sum(
        row["total_t_count"]
        for row in contributions
    )

    error = int(measured_t_count) - predicted

    for row in contributions:
        row["contribution_percent"] = (
            100 * row["total_t_count"] / predicted
            if predicted
            else 0.0
        )

    return {
        "architecture": architecture,
        "mcx_policy": policy,
        "predicted_t_count": predicted,
        "measured_t_count": int(measured_t_count),
        "absolute_error": abs(error),
        "error_percent": (
            100 * error / predicted
            if predicted
            else None
        ),
        "exact_match": error == 0,
        "component_contributions": contributions,
    }


def validate_composition(
    output_dir,
    addition_path,
    doubling_path,
):
    complete_path = (
        output_dir
        / "complete_addition_logical_resources.json"
    )

    addition = load_logical_rows(
        addition_path,
        ADDITION_BUILDERS,
    )

    doubling = load_logical_rows(
        doubling_path,
        DOUBLING_BUILDERS,
    )

    measured = load_logical_rows(
        complete_path,
        COMPLETE_BUILDERS,
    )

    selector = build_ec_case_selector_17()

    ccx = QuantumCircuit(3)
    ccx.ccx(0, 1, 2)

    cx = QuantumCircuit(2)
    cx.cx(0, 1)

    shared_costs = {}

    for policy in POLICIES:
        selector_t_count = measure_t_count(
            selector,
            policy,
        )

        inverse_selector_t_count = measure_t_count(
            selector.inverse(),
            policy,
        )

        if selector_t_count != inverse_selector_t_count:
            raise ValueError(
                "Selector and inverse have different T-counts"
            )

        shared_costs[policy] = {
            "selector": selector_t_count,
            "ccx": measure_t_count(ccx, policy),
            "cx": measure_t_count(cx, policy),
        }

        print(
            f"{policy}: "
            f"selector T={selector_t_count}, "
            f"CCX T={shared_costs[policy]['ccx']}, "
            f"CX T={shared_costs[policy]['cx']}"
        )

    predictions = []

    for architecture in COMPLETE_BUILDERS:
        for policy in POLICIES:
            key = (architecture, policy)
            costs = shared_costs[policy]

            prediction = make_prediction(
                architecture=architecture,
                policy=policy,
                measured_t_count=measured[key]["t_count"],
                addition_t_count=addition[key]["t_count"],
                doubling_t_count=doubling[key]["t_count"],
                selector_t_count=costs["selector"],
                ccx_t_count=costs["ccx"],
                cx_t_count=costs["cx"],
            )

            prediction["qiskit_version"] = (
                qiskit.__version__
            )

            prediction["component_sources"] = {
                "addition": str(addition_path),
                "doubling": str(doubling_path),
                "complete": str(complete_path),
                "shared_components": "measured_directly",
            }

            predictions.append(prediction)

            print(
                f"{architecture:<18} | "
                f"{policy:<14} | "
                f"predicted={prediction['predicted_t_count']:<10} | "
                f"measured={prediction['measured_t_count']:<10} | "
                f"error={prediction['absolute_error']}",
                flush=True,
            )

    write_json(
        output_dir / "composition_prediction.json",
        predictions,
    )

    matches = sum(
        row["exact_match"]
        for row in predictions
    )

    print(
        f"\nExact prediction matches: "
        f"{matches}/{len(predictions)}"
    )

    return predictions


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
    )

    parser.add_argument(
        "--addition-logical",
        type=Path,
        default=ADDITION_PATH,
    )

    parser.add_argument(
        "--doubling-logical",
        type=Path,
        default=DOUBLING_PATH,
    )

    args = parser.parse_args()

    predictions = validate_composition(
        args.output_dir,
        args.addition_logical,
        args.doubling_logical,
    )

    if not all(
        row["exact_match"]
        for row in predictions
    ):
        raise SystemExit(
            "Compositional prediction mismatch."
        )


if __name__ == "__main__":
    main()
