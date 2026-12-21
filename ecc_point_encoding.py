"""Canonical affine ECC encoding and addition cases for the modulo-17 curve."""

from enum import IntEnum
from operator import index

from ecc_reference import MODULUS, Point, is_on_curve

FIELD_BITS = (MODULUS - 1).bit_length()
FIELD_MASK = (1 << FIELD_BITS) - 1
INFINITY_BIT = 2 * FIELD_BITS
POINT_BITS = INFINITY_BIT + 1
INFINITY_CODE = 1 << INFINITY_BIT


class ECAdditionCase(IntEnum):
    GENERAL_ADD = 0
    DOUBLE = 1
    INVERSE_OR_ZERO_DOUBLE = 2
    LEFT_INFINITY = 3
    RIGHT_INFINITY = 4
    BOTH_INFINITY = 5


def encode_point(point: Point) -> int:
    """Encode x, y and infinity flag into an 11-bit integer."""
    if not is_on_curve(point):
        raise ValueError("Invalid elliptic-curve point.")

    if point is None:
        return INFINITY_CODE

    x, y = point
    return x | (y << FIELD_BITS)


def decode_point(encoded: int) -> Point:
    """Decode a canonical encoding; reject invalid or off-curve states."""
    encoded = index(encoded)

    if not 0 <= encoded < (1 << POINT_BITS):
        raise ValueError("Point encoding is outside the register range.")

    if encoded & INFINITY_CODE:
        if encoded != INFINITY_CODE:
            raise ValueError("Noncanonical point-at-infinity encoding.")
        return None

    x = encoded & FIELD_MASK
    y = (encoded >> FIELD_BITS) & FIELD_MASK
    point = (x, y)

    if not is_on_curve(point):
        raise ValueError("Invalid elliptic-curve point encoding.")

    return point


def classify_addition_case(p: Point, q: Point) -> ECAdditionCase:
    """Classify a pair of valid group elements into exactly one case."""
    if not is_on_curve(p) or not is_on_curve(q):
        raise ValueError("Invalid elliptic-curve point.")

    if p is None and q is None:
        return ECAdditionCase.BOTH_INFINITY
    if p is None:
        return ECAdditionCase.LEFT_INFINITY
    if q is None:
        return ECAdditionCase.RIGHT_INFINITY

    x1, y1 = p
    x2, y2 = q

    if x1 != x2:
        return ECAdditionCase.GENERAL_ADD
    if y1 != y2 or y1 == 0:
        return ECAdditionCase.INVERSE_OR_ZERO_DOUBLE

    return ECAdditionCase.DOUBLE


def addition_case_mask(p: Point, q: Point) -> int:
    """Return a one-hot mask in ECAdditionCase bit order."""
    return 1 << classify_addition_case(p, q)
