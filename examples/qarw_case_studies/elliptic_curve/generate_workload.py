"""Generate and validate a controlled toy ECC point negation circuit."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from qiskit import qpy

from arithmetic_validation import simulate_monomial

from ecc_parameterized_reference import PrimeFieldCurve

from ecc_parameterized_point_encoding import PointEncoding

from ecc_parameterized_point_negation import (
    PointNegationLayout,
    build_ec_point_negator,
)


ARCHITECTURE = "clean_rccx"
CONTROLLED = True
TOLERANCE = 1e-10


def build_workload():
    """Construct the existing controlled point negation circuit."""

    curve = PrimeFieldCurve(17, 2, 2)

    encoding = PointEncoding(curve)

    layout = PointNegationLayout(
        encoding,
        ARCHITECTURE,
        CONTROLLED,
    )

    circuit = build_ec_point_negator(
        curve,
        ARCHITECTURE,
        controlled=CONTROLLED,
    )

    if circuit.num_qubits != layout.num_qubits:
        raise ValueError("Unexpected circuit width")

    if circuit.num_clbits:
        raise ValueError("Unexpected classical bits")

    circuit.name = "controlled_ecc_point_negation_17"

    return curve, encoding, layout, circuit


def verify_workload(curve, encoding, layout, circuit):
    """Check all canonical points for both control values."""

    points = list(curve.enumerate_points())

    if len(points) != 19:
        raise ValueError("Unexpected toy curve order")

    inputs = []
    expected = []

    for control in (0, 1):
        control_mask = control << layout.control_offset

        for point in points:
            result = (
                curve.point_neg(point)
                if control
                else point
            )

            inputs.append(
                encoding.encode(point) | control_mask
            )

            expected.append(
                encoding.encode(result) | control_mask
            )

    inputs = np.asarray(inputs, dtype=object)
    expected = np.asarray(expected, dtype=object)

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )

    restored, inverse_phases = simulate_monomial(
        circuit,
        outputs,
    )

    np.testing.assert_array_equal(
        restored,
        inputs,
    )

    np.testing.assert_allclose(
        phases * inverse_phases,
        1.0,
        atol=TOLERANCE,
        rtol=0,
    )

    return len(inputs)


def generate_workload(output_dir):
    """Verify and serialize the ECC workload."""

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    curve, encoding, layout, circuit = build_workload()

    verified_inputs = verify_workload(
        curve,
        encoding,
        layout,
        circuit,
    )

    workload_path = output_dir / "workload.qpy"

    with workload_path.open("xb") as handle:
        qpy.dump(circuit, handle)

    metadata = {
        "workload": "controlled_ec_point_negation",
        "field_modulus": 17,
        "curve_a": 2,
        "curve_b": 2,
        "curve_order": 19,
        "architecture": ARCHITECTURE,
        "controlled": CONTROLLED,
        "num_qubits": circuit.num_qubits,
        "source_depth": circuit.depth(),
        "source_operation_count": circuit.size(),
        "source_operations": dict(circuit.count_ops()),
        "verified_canonical_basis_inputs": verified_inputs,
        "phase_verification_passed": True,
        "clean_workspace_verification_passed": True,
        "inverse_round_trip_passed": True,
        "workload_sha256": hashlib.sha256(
            workload_path.read_bytes()
        ).hexdigest(),
        "approximation_performed": False,
        "complete_ecdlp_workload": False,
    }

    with (output_dir / "workload_metadata.json").open(
        "x",
        encoding="utf-8",
    ) as handle:
        json.dump(metadata, handle, indent=2)
        handle.write("\n")

    print(json.dumps(metadata, indent=2))

    print(
        f"PASS: {verified_inputs} controlled canonical "
        "ECC inputs verified."
    )

    print("PASS: Phase and clean workspace verified.")
    print("PASS: Inverse round-trip verified.")

    return circuit


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
    )

    args = parser.parse_args()
    generate_workload(args.output_dir)


if __name__ == "__main__":
    main()
