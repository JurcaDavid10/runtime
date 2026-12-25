"""Canonical point encoding for parameterized toy ECC curves."""

from dataclasses import dataclass

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
    require_integer,
)


@dataclass(frozen=True)
class PointEncoding:
    """Fixed-width affine point representation."""

    curve: PrimeFieldCurve

    def __post_init__(self):
        if not isinstance(self.curve, PrimeFieldCurve):
            raise TypeError("Expected a PrimeFieldCurve")

    @property
    def coordinate_bits(self):
        return self.curve.field_bits

    @property
    def point_bits(self):
        return 2 * self.coordinate_bits + 1

    @property
    def coordinate_mask(self):
        return (1 << self.coordinate_bits) - 1

    @property
    def infinity_encoding(self):
        return 1 << (2 * self.coordinate_bits)

    @property
    def max_encoding(self):
        return (1 << self.point_bits) - 1

    def encode(self, point):
        self.curve.require_point(point)

        if point is INFINITY:
            return self.infinity_encoding

        x, y = point

        return x | (y << self.coordinate_bits)

    def decode(self, encoded):
        require_integer(encoded, "encoded point")

        if not 0 <= encoded <= self.max_encoding:
            raise ValueError(
                "Encoding outside supported register range"
            )

        if encoded & self.infinity_encoding:
            if encoded != self.infinity_encoding:
                raise ValueError(
                    "Noncanonical infinity encoding"
                )

            return INFINITY

        x = encoded & self.coordinate_mask

        y = (
            encoded >> self.coordinate_bits
        ) & self.coordinate_mask

        point = (x, y)

        return self.curve.require_point(point)

    def valid_encodings(self):
        return tuple(sorted(
            self.encode(point)
            for point in self.curve.enumerate_points()
        ))
