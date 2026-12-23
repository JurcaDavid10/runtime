"""Validation of precision-aware ECDLP rotation synthesis."""

import math

import numpy as np
import pytest

from qiskit.circuit.library import PhaseGate

from qiskit.quantum_info import Operator

from ecc_ecdlp_rotation_synthesis import (
    phase_aligned_operator_error,
    circuit_from_sequence,
    validate_sequence,
    validate_epsilon,
    select_synthesis,
    calibrate_rotations,
)


TOLERANCE = 1e-10


def test_global_phase_invariance():

    target = Operator(
        PhaseGate(math.pi / 8)
    ).data

    actual = np.exp(0.37j) * target

    assert phase_aligned_operator_error(
        target,
        actual,
    ) < TOLERANCE


def test_exact_t_rotation():

    result = validate_sequence(
        4,
        ["t"],
    )

    assert result["operator_error"] < TOLERANCE

    assert result["positive_operator_error"] < TOLERANCE

    assert result["negative_operator_error"] < TOLERANCE

    assert result["t_count"] == 1

    assert result["clifford_count"] == 0


def test_incorrect_rotation_detected():

    result = validate_sequence(
        8,
        ["t"],
    )

    assert result["operator_error"] > 0.01


def test_unknown_gate_rejected():

    with pytest.raises(ValueError):

        circuit_from_sequence(["rx"])


@pytest.mark.parametrize(
    "epsilon",
    [0, -0.01, float("inf"), float("nan"), 1.0],
)
def test_invalid_precision(epsilon):

    with pytest.raises(ValueError):

        validate_epsilon(epsilon)


def test_select_minimum_t_count():

    candidates = [
        {
            "denominator": 8,
            "operator_error": 0.0001,
            "t_count": 40,
            "gate_count": 70,
        },
        {
            "denominator": 8,
            "operator_error": 0.0005,
            "t_count": 20,
            "gate_count": 40,
        },
    ]

    selected = select_synthesis(
        candidates,
        denominator=8,
        epsilon=1e-3,
    )

    assert selected["t_count"] == 20


def test_unmet_precision():

    candidates = [
        {
            "denominator": 8,
            "operator_error": 0.01,
            "t_count": 10,
            "gate_count": 20,
        },
    ]

    assert select_synthesis(
        candidates,
        denominator=8,
        epsilon=1e-4,
    ) is None


def test_synthesis_calibration_smoke():

    report = calibrate_rotations(
        basic_depth=8,
        max_recursion_degree=1,
        epsilons=(1e-2, 1e-3),
    )

    assert len(report["candidates"]) == 7

    assert len(report["precision_selections"]) == 2

    for row in report["candidates"]:

        verified = validate_sequence(
            row["denominator"],
            row["gate_sequence"],
        )

        assert verified["t_count"] == row["t_count"]

        assert verified["operator_error"] == pytest.approx(
            row["operator_error"],
            abs=TOLERANCE,
        )

    for selection in report["precision_selections"]:

        for row in selection["selected"]:

            if row["status"] == "precision_verified":

                assert row["operator_error"] <= (
                    selection["epsilon_per_rotation"]
                )

        if selection["status"] == "incomplete":

            assert selection[
                "full_width_qft_rotation_t_count"
            ] is None
