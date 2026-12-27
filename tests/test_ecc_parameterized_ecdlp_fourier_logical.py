import math

import numpy as np
import pytest

from pathlib import Path

from qiskit.quantum_info import Operator

from ecc_ecdlp_fourier import (
    build_inverse_qft,
)

from ecc_parameterized_ecdlp_rotation_synthesis import (
    EPSILONS,
    load_verified_rotation_library,
)

from ecc_parameterized_ecdlp_fourier_logical import (
    account_inverse_qft,
    controlled_phase_denominator,
    expand_inverse_qft,
)

from q8s.runtime.qprov.fault_tolerant_resources import (
    estimate_fault_tolerant_resources,
)


DIRECTORY = (
    Path(__file__).resolve().parents[1]
    / "benchmark_outputs"
    / "ecc_parameterized_ecdlp_logical"
    / "rotation_synthesis"
)


@pytest.fixture(scope="module")
def candidates():
    rows, _ = load_verified_rotation_library(
        DIRECTORY
    )

    return rows


@pytest.mark.parametrize(
    "angle, expected",
    [
        (-math.pi / 2, 4),
        (-math.pi / 4, 8),
        (math.pi / 8, 16),
        (-math.pi / 512, 1024),
    ],
)
def test_controlled_phase_denominator(
    angle,
    expected,
):
    assert (
        controlled_phase_denominator(angle)
        == expected
    )


@pytest.mark.parametrize(
    "angle",
    [
        0,
        math.pi / 3,
        math.pi,
        float("nan"),
    ],
)
def test_invalid_controlled_phase(angle):
    with pytest.raises(ValueError):
        controlled_phase_denominator(angle)


@pytest.mark.parametrize("epsilon", EPSILONS)
@pytest.mark.parametrize("width", (1, 2, 3))
def test_direct_logical_resource_verification(
    candidates,
    width,
    epsilon,
):
    estimate = account_inverse_qft(
        candidates,
        width,
        epsilon,
    )

    expanded = expand_inverse_qft(
        candidates,
        width,
        epsilon,
    )

    direct = estimate_fault_tolerant_resources(
        expanded
    )

    assert estimate["logical_qubits"] == direct.logical_qubits

    assert (
        estimate["inverse_qft_t_count"]
        == direct.t_count
    )

    assert (
        estimate["inverse_qft_clifford_count"]
        == direct.clifford_count
    )

    assert (
        estimate["inverse_qft_t_depth"]
        == direct.t_depth
    )

    assert (
        estimate["gate_counts"]
        == direct.gate_counts
    )

    assert estimate["magic_states"] == direct.magic_states


@pytest.mark.parametrize(
    "width, epsilon",
    [
        (2, 1e-4),
        (3, 1e-2),
        (3, 1e-3),
        (3, 1e-4),
    ],
)
def test_synthesized_operator_error(
    candidates,
    width,
    epsilon,
):
    ideal = Operator(
        build_inverse_qft(width)
    ).data

    actual = Operator(
        expand_inverse_qft(
            candidates,
            width,
            epsilon,
        )
    ).data

    overlap = np.vdot(actual, ideal)

    assert abs(overlap) > 0

    phase = overlap / abs(overlap)

    error = np.linalg.norm(
        ideal - phase * actual,
        ord=2,
    )

    result = account_inverse_qft(
        candidates,
        width,
        epsilon,
    )

    assert (
        error
        <= result["rotation_error_bound"] + 1e-9
    )


def test_all_width_profiles(candidates):
    results = [
        account_inverse_qft(
            candidates,
            width,
            epsilon,
        )
        for width in range(1, 11)
        for epsilon in EPSILONS
    ]

    assert len(results) == 30

    for row in results:
        assert row["status"] == "complete"

        width = row["width"]

        t_count = row["inverse_qft_t_count"]

        depth = row["inverse_qft_t_depth"]

        assert (
            math.ceil(t_count / width)
            <= depth
            <= t_count
        )

        assert (
            row["rotation_count"]
            == 3 * width * (width - 1) // 2
        )

        assert row["additional_qubits"] == 0

        assert row["magic_states"] == t_count

        assert (
            row["gate_counts"].get("t", 0)
            + row["gate_counts"].get("tdg", 0)
            == t_count
        )


@pytest.mark.parametrize(
    "epsilon, expected",
    [
        (1e-2, 88710),
        (1e-3, 574290),
        (1e-4, 2875026),
    ],
)
def test_two_full_width_qfts(
    candidates,
    epsilon,
    expected,
):
    result = account_inverse_qft(
        candidates,
        10,
        epsilon,
    )

    assert (
        2 * result["inverse_qft_t_count"]
        == expected
    )

    assert result["rotation_count"] == 135

    assert result["inverse_qft_t_depth"] > 0


def test_reject_large_explicit_expansion(
    candidates,
):
    with pytest.raises(ValueError):
        expand_inverse_qft(
            candidates,
            10,
            1e-4,
        )
