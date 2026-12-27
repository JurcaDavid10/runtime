"""Verified Clifford-T resource calibration for reversible ECC gates."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

from collections import Counter

import numpy as np
import qiskit

from qiskit import QuantumCircuit

from qiskit.circuit.library import RCCXGate

from arithmetic_validation import (
    simulate_monomial,
)

from benchmark_fault_tolerant import (
    POLICIES,
    lower_controlled_x,
    estimate_fault_tolerant_resources,
)

from consolidate_ecc_ecdlp_resources import (
    validate_logical_metrics,
)

from ecc_parameterized_reference import (
    require_integer,
)

from ecc_parameterized_gate_accounting import (
    FIXED_CONTROL_COUNTS,
    GateSignature,
    gate_signature,
    normalize_counts,
    analyze_arity_hierarchy,
)


ROOT = Path(__file__).resolve().parent

DEFAULT_OUTPUT_DIRECTORY = (
    ROOT
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_logical"
    / "gate_calibration"
)

DEFAULT_MAX_CONTROLS = 24

MAX_CALIBRATED_CONTROLS = 24

EXHAUSTIVE_SOURCE_QUBITS = 8

SOURCE_FILES = (
    "ecc_parameterized_gate_accounting.py",
    "ecc_parameterized_logical_resources.py",
    "arithmetic_validation.py",
    "benchmark_fault_tolerant.py",
    "consolidate_ecc_ecdlp_resources.py",
    "src/q8s/runtime/qprov/fault_tolerant_resources.py",
)


# ============================================================
# VALIDATION HELPERS
# ============================================================

def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_policy(policy):
    require(
        policy in POLICIES,
        f"Unsupported MCX lowering policy: {policy}",
    )

    return policy


def sha256_file(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def write_json(path, data):
    Path(path).write_text(
        json.dumps(
            data,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )


def read_json(path):
    return json.loads(
        Path(path).read_text(
            encoding="utf-8"
        )
    )


# ============================================================
# SINGLE SOURCE GATE CONSTRUCTION
# ============================================================

def build_source_gate(
    signature: GateSignature,
) -> QuantumCircuit:
    """Construct an isolated source gate for cost calibration."""

    if not isinstance(
        signature,
        GateSignature,
    ):
        raise TypeError(
            "Expected source gate signature"
        )

    require(
        signature.num_controls <= MAX_CALIBRATED_CONTROLS,
        "Source gate exceeds calibration arity limit",
    )

    circuit = QuantumCircuit(
        signature.num_qubits,
        name=(
            f"calibration_{signature.name}_"
            f"{signature.num_controls}"
        ),
    )

    name = signature.name

    if name == "x":

        circuit.x(0)

    elif name == "cx":

        circuit.cx(0, 1)

    elif name == "ccx":

        circuit.ccx(0, 1, 2)

    elif name == "mcx":

        circuit.mcx(
            list(
                range(signature.num_controls)
            ),
            signature.num_controls,
        )

    elif name == "rccx":

        circuit.rccx(
            0,
            1,
            2,
        )

    elif name == "rccx_dg":

        circuit.append(
            RCCXGate().inverse(),
            [0, 1, 2],
        )

    else:

        raise ValueError(
            f"Unsupported source gate: {name}"
        )

    accounting = analyze_arity_hierarchy(
        circuit
    )

    require(
        accounting.signature_counts
        == {signature: 1},
        "Constructed gate signature mismatch",
    )

    return circuit


# ============================================================
# PHASE-AWARE LOWERING VALIDATION
# ============================================================

def lowering_validation_inputs(
    source_qubits,
):
    """Exhaustive or deterministic sampled basis inputs.

    Small source gates are checked exhaustively.

    Larger gates include all-controls-active, single-control-off,
    individual active controls, both target values and seeded
    additional basis states.
    """

    require_integer(
        source_qubits,
        "source_qubits",
    )

    require(
        1 <= source_qubits <= (
            MAX_CALIBRATED_CONTROLS + 1
        ),
        "Unsupported validation register width",
    )

    if source_qubits <= EXHAUSTIVE_SOURCE_QUBITS:

        return np.arange(
            1 << source_qubits,
            dtype=np.uint64,
        )

    control_count = (
        source_qubits - 1
    )

    control_mask = (
        (1 << control_count) - 1
    )

    target_mask = (
        1 << control_count
    )

    control_patterns = {
        0,
        control_mask,
    }

    for bit in range(control_count):

        control_patterns.add(
            1 << bit
        )

        control_patterns.add(
            control_mask ^ (1 << bit)
        )

    values = {
        pattern | target
        for pattern in control_patterns
        for target in (
            0,
            target_mask,
        )
    }

    rng = np.random.default_rng(
        42
    )

    values.update(
        int(value)
        for value in rng.integers(
            0,
            1 << source_qubits,
            size=128,
            dtype=np.uint64,
        )
    )

    return np.asarray(
        sorted(values),
        dtype=np.uint64,
    )


def validate_gate_lowering(
    source,
    lowered,
):
    """Validate original data outputs, ancillas and relative phases."""

    require(
        lowered.num_qubits >= source.num_qubits,
        "Lowered circuit width is too small",
    )

    require(
        lowered.num_qubits <= 64,
        "Packed basis-state validation width exceeded",
    )

    inputs = lowering_validation_inputs(
        source.num_qubits
    )

    expected, expected_phases = (
        simulate_monomial(
            source,
            inputs,
        )
    )

    actual, actual_phases = (
        simulate_monomial(
            lowered,
            inputs,
        )
    )

    # Equality of complete packed outputs also checks that
    # every added clean lowering ancilla returns to zero.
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

    return {
        "lowering_validation_samples": len(inputs),
        "lowering_validation_scope": (
            "exhaustive_basis_and_relative_phase"
            if source.num_qubits <= EXHAUSTIVE_SOURCE_QUBITS
            else "sampled_basis_and_relative_phase"
        ),
    }


# ============================================================
# LOGICAL GATE CALIBRATION
# ============================================================

def calibrate_gate_signature(
    signature,
    policy,
):
    """Measure the logical resource cost of one source gate."""

    validate_policy(policy)

    source = build_source_gate(
        signature
    )

    lowered = lower_controlled_x(
        source,
        policy,
    )

    validation = validate_gate_lowering(
        source,
        lowered,
    )

    resources = (
        estimate_fault_tolerant_resources(
            lowered
        )
    )

    validate_logical_metrics(
        resources.gate_counts,
        resources.t_count,
        resources.t_depth,
        resources.clifford_count,
        resources.magic_states,
    )

    require(
        resources.logical_qubits >= source.num_qubits,
        "Invalid logical qubit accounting",
    )

    return {
        "name": signature.name,
        "num_qubits": signature.num_qubits,
        "num_controls": signature.num_controls,
        "mcx_policy": policy,
        "source_operations": 1,
        "source_qubits": source.num_qubits,
        "logical_qubits": resources.logical_qubits,
        "lowering_extra_qubits": (
            resources.logical_qubits
            - source.num_qubits
        ),
        "t_count": resources.t_count,
        "t_depth": resources.t_depth,
        "clifford_count": resources.clifford_count,
        "magic_states": resources.magic_states,
        "gate_counts": dict(
            resources.gate_counts
        ),
        "count_method": (
            "exact_isolated_lowered_gate_definitions"
        ),
        "depth_method": (
            "direct_isolated_decomposed_t_depth"
        ),
        "status": "OK",
        **validation,
    }


def calibrate_gate_library(
    max_controls=DEFAULT_MAX_CONTROLS,
):
    require_integer(
        max_controls,
        "max_controls",
    )

    require(
        3 <= max_controls <= MAX_CALIBRATED_CONTROLS,
        "Unsupported maximum calibrated control count",
    )

    signatures = [
        gate_signature(name)
        for name in sorted(
            FIXED_CONTROL_COUNTS
        )
    ]

    signatures.extend(
        gate_signature(
            "mcx",
            controls,
        )
        for controls in range(
            3,
            max_controls + 1,
        )
    )

    return [
        calibrate_gate_signature(
            signature,
            policy,
        )
        for policy in POLICIES
        for signature in signatures
    ]


# ============================================================
# CALIBRATION LIBRARY VALIDATION
# ============================================================

def index_calibrations(rows):
    indexed = {}

    for row in rows:

        signature = GateSignature(
            name=row["name"],
            num_qubits=row["num_qubits"],
            num_controls=row["num_controls"],
        )

        policy = validate_policy(
            row["mcx_policy"]
        )

        key = (
            policy,
            signature,
        )

        require(
            key not in indexed,
            "Duplicate logical calibration record",
        )

        require(
            row["status"] == "OK",
            "Unsuccessful logical calibration",
        )

        require(
            row["source_operations"] == 1,
            "Invalid source gate calibration size",
        )

        require(
            row["source_qubits"]
            == signature.num_qubits,
            "Calibration source width mismatch",
        )

        require(
            row["logical_qubits"]
            == (
                row["source_qubits"]
                + row["lowering_extra_qubits"]
            ),
            "Invalid lowering ancilla accounting",
        )

        require(
            row["lowering_extra_qubits"] >= 0,
            "Negative lowering ancilla count",
        )

        validate_logical_metrics(
            row["gate_counts"],
            row["t_count"],
            row["t_depth"],
            row["clifford_count"],
            row["magic_states"],
        )

        indexed[key] = row

    return indexed


# ============================================================
# COMPOSITIONAL LOGICAL RESOURCE ESTIMATION
# ============================================================

def estimate_histogram_logical_resources(
    source_counts,
    calibration_rows,
    policy,
    source_qubits,
):
    """Derive logical resources from an arity-aware histogram.

    Gate counts are additive relative to the calibrated,
    unsimplified decomposition of each source gate.

    Additional clean lowering ancillas are assumed reusable
    across gates after verified cleanup.

    T-depth is bounded rather than directly measured because
    the histogram does not retain the complete gate ordering.
    """

    validate_policy(policy)

    require_integer(
        source_qubits,
        "source_qubits",
    )

    require(
        source_qubits >= 1,
        "Source circuit width must be positive",
    )

    counts = normalize_counts(
        source_counts
    )

    indexed = index_calibrations(
        calibration_rows
    )

    gate_counts = Counter()

    source_operations = 0

    t_count = 0

    clifford_count = 0

    magic_states = 0

    extra_qubits = 0

    serial_t_depth = 0

    largest_single_gate_t_depth = 0

    for signature, multiplicity in counts.items():

        require(
            signature.num_qubits <= source_qubits,
            "Source gate exceeds circuit width",
        )

        key = (
            policy,
            signature,
        )

        require(
            key in indexed,
            f"Missing gate calibration: {key}",
        )

        row = indexed[key]

        source_operations += multiplicity

        t_count += (
            multiplicity
            * row["t_count"]
        )

        clifford_count += (
            multiplicity
            * row["clifford_count"]
        )

        magic_states += (
            multiplicity
            * row["magic_states"]
        )

        extra_qubits = max(
            extra_qubits,
            row["lowering_extra_qubits"],
        )

        serial_t_depth += (
            multiplicity
            * row["t_depth"]
        )

        largest_single_gate_t_depth = max(
            largest_single_gate_t_depth,
            row["t_depth"],
        )

        for name, count in row[
            "gate_counts"
        ].items():

            gate_counts[name] += (
                multiplicity * count
            )

    logical_qubits = (
        source_qubits + extra_qubits
    )

    qubit_capacity_lower_bound = (
        (
            t_count + logical_qubits - 1
        ) // logical_qubits
        if t_count
        else 0
    )

    lower_bound = max(
        largest_single_gate_t_depth,
        qubit_capacity_lower_bound,
    )

    require(
        lower_bound <= serial_t_depth,
        "Inconsistent logical T-depth bounds",
    )

    require(
        t_count == (
            gate_counts.get("t", 0)
            + gate_counts.get("tdg", 0)
        ),
        "Derived T-count histogram mismatch",
    )

    require(
        magic_states == t_count,
        "Derived magic-state accounting mismatch",
    )

    return {
        "status": "OK",
        "mcx_policy": policy,
        "source_qubits": source_qubits,
        "source_operations": source_operations,
        "logical_qubits": logical_qubits,
        "lowering_extra_qubits": extra_qubits,
        "t_count": t_count,
        "t_depth": None,
        "t_depth_lower_bound": lower_bound,
        "t_depth_upper_bound": serial_t_depth,
        "clifford_count": clifford_count,
        "magic_states": magic_states,
        "gate_counts": dict(
            sorted(gate_counts.items())
        ),
        "count_method": (
            "calibrated_unsimplified_gate_composition"
        ),
        "depth_method": (
            "fixed_decomposition_compositional_bounds"
        ),
        "lowering_workspace_policy": (
            "reused_clean_ancillas"
        ),
    }


# ============================================================
# REPRODUCIBLE CALIBRATION ARTIFACTS
# ============================================================

def write_calibration_artifacts(
    rows,
    directory=DEFAULT_OUTPUT_DIRECTORY,
):
    indexed = index_calibrations(
        rows
    )

    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    max_controls = max(
        row["num_controls"]
        for row in rows
    )

    expected_signatures = {
        gate_signature(name)
        for name in FIXED_CONTROL_COUNTS
    }

    expected_signatures.update(
        gate_signature(
            "mcx",
            controls,
        )
        for controls in range(
            3,
            max_controls + 1,
        )
    )

    expected_keys = {
        (policy, signature)
        for policy in POLICIES
        for signature in expected_signatures
    }

    require(
        set(indexed) == expected_keys,
        "Incomplete gate calibration library",
    )

    json_path = (
        directory / "gate_calibration.json"
    )

    csv_path = (
        directory / "gate_calibration.csv"
    )

    write_json(
        json_path,
        rows,
    )

    fields = sorted({
        key
        for row in rows
        for key in row
    })

    with csv_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:

        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
            lineterminator="\n",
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

    manifest = {
        "schema_version": 1,
        "experiment": (
            "ecc_parameterized_logical_gate_calibration"
        ),
        "qiskit_version": qiskit.__version__,
        "configuration_count": len(rows),
        "maximum_controls": max_controls,
        "mcx_policies": list(POLICIES),
        "exhaustive_source_qubits": (
            EXHAUSTIVE_SOURCE_QUBITS
        ),
        "source_sha256": {
            filename: sha256_file(
                ROOT / filename
            )
            for filename in SOURCE_FILES
        },
        "output_sha256": {
            json_path.name: sha256_file(
                json_path
            ),
            csv_path.name: sha256_file(
                csv_path
            ),
        },
        "limitations": [
            "Closed-control reversible arithmetic gates",
            "Exact isolated lowered gate definitions",
            "No inter-gate cancellation or optimization",
            "Larger gates validated on deterministic basis samples",
            "T-depth composition uses fixed-decomposition bounds",
            "Clean lowering ancillas reused compositionally",
            "No physical fault-tolerant resource estimation",
        ],
    }

    write_json(
        directory / "experiment_manifest.json",
        manifest,
    )

    return manifest


def load_verified_calibration(
    directory=DEFAULT_OUTPUT_DIRECTORY,
):
    directory = Path(directory)

    manifest = read_json(
        directory / "experiment_manifest.json"
    )

    require(
        manifest["experiment"]
        == "ecc_parameterized_logical_gate_calibration",
        "Unexpected calibration experiment",
    )

    require(
        manifest["qiskit_version"]
        == qiskit.__version__,
        "Qiskit version mismatch",
    )

    for section in (
        "source_sha256",
        "output_sha256",
    ):
        for filename, expected in manifest[
            section
        ].items():

            path = (
                ROOT / filename
                if section == "source_sha256"
                else directory / filename
            )

            require(
                path.is_file(),
                f"Missing calibration file: {path}",
            )

            require(
                sha256_file(path) == expected,
                f"SHA-256 mismatch: {path}",
            )

    rows = read_json(
        directory / "gate_calibration.json"
    )

    require(
        len(rows) == manifest["configuration_count"],
        "Calibration configuration count mismatch",
    )

    indexed = index_calibrations(
        rows
    )

    max_controls = manifest[
        "maximum_controls"
    ]

    expected_signatures = {
        gate_signature(name)
        for name in FIXED_CONTROL_COUNTS
    }

    expected_signatures.update(
        gate_signature(
            "mcx",
            controls,
        )
        for controls in range(
            3,
            max_controls + 1,
        )
    )

    require(
        set(indexed) == {
            (policy, signature)
            for policy in POLICIES
            for signature in expected_signatures
        },
        "Incomplete verified calibration library",
    )

    return rows, manifest


# ============================================================
# COMMAND-LINE CALIBRATION
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--max-controls",
        type=int,
        default=DEFAULT_MAX_CONTROLS,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )

    args = parser.parse_args()

    rows = calibrate_gate_library(
        args.max_controls
    )

    manifest = write_calibration_artifacts(
        rows,
        args.output_dir,
    )

    print("=== LOGICAL GATE CALIBRATION ===")

    print(
        "Configurations:",
        manifest["configuration_count"],
    )

    print(
        "Maximum controls:",
        manifest["maximum_controls"],
    )

    for policy in POLICIES:

        print(f"\nPolicy: {policy}")

        for row in rows:

            if row["mcx_policy"] != policy:
                continue

            print(
                f'{row["name"]:8s} | '
                f'controls={row["num_controls"]:2d} | '
                f'T={row["t_count"]:5d} | '
                f'T-depth={row["t_depth"]:5d} | '
                f'extra qubits={row["lowering_extra_qubits"]:2d} | '
                f'validation={row["lowering_validation_samples"]}'
            )

    print(
        "\nVerified output artifacts:",
        len(manifest["output_sha256"]),
    )

    print("Outputs:", args.output_dir)

    print(
        "PASS: Verified Clifford-T gate calibration completed."
    )


if __name__ == "__main__":
    main()