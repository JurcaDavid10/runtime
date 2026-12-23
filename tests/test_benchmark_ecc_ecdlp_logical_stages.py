"""Validation of precision-aware logical QFT profiling."""

import numpy as np
import pytest

from qiskit import QuantumCircuit
from qiskit.quantum_info import Operator

from q8s.runtime.qprov.fault_tolerant_resources import (
    estimate_fault_tolerant_resources,
)

from ecc_ecdlp_rotation_synthesis import (
    validate_sequence,
    calibrate_rotations,
)

from benchmark_ecc_ecdlp_logical_stages import (
    validate_calibration,
    required_denominators,
    select_rotations,
    synthesize_inverse_qft,
    validate_synthesized_qft,
    profile_width,
)


TOLERANCE = 1e-10


@pytest.mark.parametrize(
    "width, expected",
    [
        (1, ()),
        (2, (4,)),
        (3, (4, 8)),
        (4, (4, 8, 16)),
        (5, (4, 8, 16, 32)),
    ],
)
def test_required_denominators(width, expected):

    assert required_denominators(width) == expected


def test_exact_two_qubit_qft():

    selected = {
        4: validate_sequence(4, ["t"]),
    }

    synthesized = synthesize_inverse_qft(
        2,
        selected,
    )

    resources, error = validate_synthesized_qft(
        2,
        synthesized,
    )

    assert error < TOLERANCE

    assert resources.t_count == 3

    assert synthesized.rotation_counts == {4: 3}


def test_compact_representation_equivalence():

    # A deliberately coarse rotation approximation
    # used only to keep the unit test compact.
    selected = {
        4: validate_sequence(4, ["t"]),
        8: validate_sequence(8, ["t"]),
    }

    synthesized = synthesize_inverse_qft(
        3,
        selected,
    )

    expanded = Operator(
        synthesized.expanded
    ).data

    compact = Operator(
        synthesized.compact
    ).data

    np.testing.assert_allclose(
        expanded,
        compact,
        atol=TOLERANCE,
        rtol=0,
    )

    resources, error = validate_synthesized_qft(
        3,
        synthesized,
    )

    assert resources.t_count == 9

    assert error <= (
        synthesized.rotation_error_bound
        + TOLERANCE
    )


def test_independent_t_depth_composition():

    selected = {
        4: validate_sequence(4, ["t"]),
    }

    synthesized = synthesize_inverse_qft(
        2,
        selected,
    )

    single = estimate_fault_tolerant_resources(
        synthesized.expanded,
    )

    circuit = QuantumCircuit(4)

    circuit.compose(
        synthesized.expanded,
        qubits=[0, 1],
        inplace=True,
    )

    circuit.compose(
        synthesized.expanded,
        qubits=[2, 3],
        inplace=True,
    )

    both = estimate_fault_tolerant_resources(
        circuit,
    )

    assert both.t_count == 2 * single.t_count

    assert both.t_depth == single.t_depth

    assert both.clifford_count == (
        2 * single.clifford_count
    )


def test_exact_only_low_width():

    candidates = [
        validate_sequence(4, ["t"]),
    ]

    row = profile_width(
        2,
        1e-4,
        candidates,
    )

    assert row["status"] == "validated"

    assert row["qft_t_count"] == 6


def test_incomplete_precision_not_undercounted():

    candidates = [
        validate_sequence(4, ["t"]),
    ]

    row = profile_width(
        3,
        1e-4,
        candidates,
    )

    assert row["status"] == "unmet_precision"

    assert row["missing_denominators"] == [8]

    assert row["qft_t_count"] is None

    assert row["qft_t_depth"] is None


def test_calibration_revalidation():

    report = calibrate_rotations(
        basic_depth=6,
        max_recursion_degree=0,
        epsilons=(1e-2,),
    )

    candidates, epsilons = validate_calibration(
        report,
    )

    assert len(candidates) == 4

    assert epsilons == [1e-2]


def test_modified_calibration_rejected():

    report = calibrate_rotations(
        basic_depth=6,
        max_recursion_degree=0,
        epsilons=(1e-2,),
    )

    report["candidates"][0]["t_count"] = 999

    with pytest.raises(ValueError):

        validate_calibration(report)
