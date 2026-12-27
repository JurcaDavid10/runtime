from collections import Counter

import pytest

from ecc_parameterized_gate_accounting import (
    gate_signature,
)

from ecc_parameterized_scalar_logical_accounting import (
    scale_counts,
    derive_translation_counts,
    derive_scalar_counts,
    derive_double_scalar_counts,
    validate_stage_accounting,
)


X = gate_signature("x")
CX = gate_signature("cx")
CCX = gate_signature("ccx")
RCCX = gate_signature("rccx")
RCCX_DG = gate_signature("rccx_dg")
MCX = gate_signature("mcx", 5)


def test_histogram_scaling():
    counts = Counter({
        X: 4,
        MCX: 3,
    })

    assert scale_counts(counts, 3) == {
        X: 12,
        MCX: 9,
    }

    assert scale_counts(counts, 0) == {}


@pytest.mark.parametrize(
    "controlled,expected_cx,expected_ccx",
    [
        (False, 21, 0),
        (True, 14, 7),
    ],
)
def test_translation_swap_accounting(
    controlled,
    expected_cx,
    expected_ccx,
):
    counts = derive_translation_counts(
        {},
        {},
        7,
        controlled,
    )

    assert counts[CX] == expected_cx
    assert counts[CCX] == expected_ccx


def test_translation_forward_gate_accounting():
    complete = Counter({
        RCCX: 10,
        RCCX_DG: 4,
        MCX: 6,
    })

    negation = Counter({
        RCCX: 2,
        RCCX_DG: 1,
        X: 8,
    })

    counts = derive_translation_counts(
        complete,
        negation,
        7,
        True,
    )

    assert counts[RCCX] == 24
    assert counts[RCCX_DG] == 10
    assert counts[MCX] == 12
    assert counts[X] == 16
    assert counts[CX] == 14
    assert counts[CCX] == 7


def test_scalar_accounting():
    translation = Counter({
        MCX: 5,
        CX: 3,
        X: 2,
    })

    counts = derive_scalar_counts(
        translation,
        4,
        10,
    )

    assert counts == {
        MCX: 20,
        CX: 12,
        X: 18,
    }


def test_all_identity_stages_skipped():
    counts = derive_scalar_counts(
        Counter({
            MCX: 10,
            X: 5,
        }),
        0,
        0,
    )

    assert counts == {}


def test_double_scalar_accounting():
    translation = Counter({
        MCX: 4,
        X: 3,
    })

    counts = derive_double_scalar_counts(
        translation,
        2,
        3,
        8,
        12,
    )

    assert counts == {
        MCX: 20,
        X: 35,
    }


def test_double_scalar_one_register_inactive():
    translation = Counter({
        MCX: 9,
    })

    counts = derive_double_scalar_counts(
        translation,
        0,
        2,
        0,
        6,
    )

    assert counts == {
        MCX: 18,
        X: 6,
    }


@pytest.mark.parametrize(
    "policy,indices,expected_active,expected_skipped,loads",
    [
        ("dense", [0, 1, 2], 3, 0, 10),
        ("skip_identity", [0, 2], 2, 1, 8),
    ],
)
def test_stage_accounting(
    policy,
    indices,
    expected_active,
    expected_skipped,
    loads,
):
    result = validate_stage_accounting(
        [3, 8, 5],
        indices,
        policy,
        8,
        loads,
    )

    assert result["active_stages"] == expected_active
    assert result["identity_stages"] == 1

    assert (
        result["skipped_identity_stages"]
        == expected_skipped
    )

    assert result["constant_load_x_count"] == loads


@pytest.mark.parametrize(
    "value",
    [-1, 1.5, True],
)
def test_invalid_multiplicity(value):
    with pytest.raises(ValueError):
        scale_counts({X: 1}, value)


def test_invalid_translation_width():
    with pytest.raises(ValueError):
        derive_translation_counts(
            {},
            {},
            0,
            False,
        )


def test_invalid_constant_loading():
    with pytest.raises(ValueError):
        derive_scalar_counts(
            {MCX: 1},
            1,
            3,
        )


def test_inactive_scalar_with_loading():
    with pytest.raises(ValueError):
        derive_scalar_counts(
            {MCX: 1},
            0,
            2,
        )


def test_invalid_stage_selection():
    with pytest.raises(ValueError):
        validate_stage_accounting(
            [3, 8, 5],
            [0, 1, 2],
            "skip_identity",
            8,
            10,
        )


def test_incorrect_constant_load_count():
    with pytest.raises(ValueError):
        validate_stage_accounting(
            [3, 8, 5],
            [0, 2],
            "skip_identity",
            8,
            6,
        )
