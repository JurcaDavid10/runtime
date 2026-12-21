"""Validation of canonical ECC point encoding and case classification."""

from collections import Counter

import pytest

from ecc_reference import (
    CURVE_ORDER,
    GENERATOR,
    PUBLIC_KEY,
    enumerate_curve_points,
    point_neg,
)

from ecc_point_encoding import (
    FIELD_BITS,
    POINT_BITS,
    INFINITY_CODE,
    ECAdditionCase,
    encode_point,
    decode_point,
    classify_addition_case,
    addition_case_mask,
)


def test_register_layout():
    assert FIELD_BITS == 5
    assert POINT_BITS == 11

    assert encode_point(GENERATOR) == 5 | (1 << FIELD_BITS)
    assert encode_point(PUBLIC_KEY) == 6 << FIELD_BITS
    assert encode_point(None) == INFINITY_CODE


def test_point_encoding_round_trip():
    for point in enumerate_curve_points():
        assert decode_point(encode_point(point)) == point


def test_exhaustive_encoding_domain():
    accepted = set()

    for encoded in range(1 << POINT_BITS):
        try:
            point = decode_point(encoded)
        except ValueError:
            continue

        assert encode_point(point) == encoded
        accepted.add(point)

    assert len(accepted) == CURVE_ORDER
    assert accepted == set(enumerate_curve_points())


def test_invalid_encodings():
    for encoded in (
        -1,
        1 << POINT_BITS,
        INFINITY_CODE | 1,
        INFINITY_CODE | (1 << FIELD_BITS),
        0,
        17,
    ):
        with pytest.raises(ValueError):
            decode_point(encoded)


def test_invalid_points():
    with pytest.raises(ValueError):
        encode_point((1, 1))

    with pytest.raises(ValueError):
        classify_addition_case((1, 1), GENERATOR)


def test_exhaustive_case_classification():
    points = enumerate_curve_points()

    for p in points:
        for q in points:
            expected = {
                ECAdditionCase.GENERAL_ADD: (
                    p is not None
                    and q is not None
                    and p[0] != q[0]
                ),
                ECAdditionCase.DOUBLE: (
                    p is not None and p == q and p[1] != 0
                ),
                ECAdditionCase.INVERSE_OR_ZERO_DOUBLE: (
                    p is not None and q == point_neg(p)
                ),
                ECAdditionCase.LEFT_INFINITY: (
                    p is None and q is not None
                ),
                ECAdditionCase.RIGHT_INFINITY: (
                    p is not None and q is None
                ),
                ECAdditionCase.BOTH_INFINITY: (
                    p is None and q is None
                ),
            }

            case = classify_addition_case(p, q)

            assert sum(expected.values()) == 1
            assert expected[case]


def test_case_distribution():
    points = enumerate_curve_points()

    counts = Counter(
        classify_addition_case(p, q)
        for p in points
        for q in points
    )

    assert sum(counts.values()) == CURVE_ORDER**2

    assert counts == {
        ECAdditionCase.GENERAL_ADD: 288,
        ECAdditionCase.DOUBLE: 18,
        ECAdditionCase.INVERSE_OR_ZERO_DOUBLE: 18,
        ECAdditionCase.LEFT_INFINITY: 18,
        ECAdditionCase.RIGHT_INFINITY: 18,
        ECAdditionCase.BOTH_INFINITY: 1,
    }


def test_one_hot_case_masks():
    points = enumerate_curve_points()

    for p in points:
        for q in points:
            mask = addition_case_mask(p, q)

            assert mask.bit_count() == 1
            assert mask == 1 << classify_addition_case(p, q)
