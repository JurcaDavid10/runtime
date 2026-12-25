"""Parameterized reference arithmetic for small prime-field ECC curves.

Intended for exhaustive validation of toy cryptographic workloads.
Not a constant-time or production cryptography implementation.
"""

from dataclasses import dataclass, field as dc_field
from math import isqrt
from typing import Optional


MAX_TOY_FIELD_MODULUS = 257

Point = Optional[tuple[int, int]]
INFINITY = None


def require_integer(value, name):
    if type(value) is not int:
        raise TypeError(f"{name} must be an integer")

    return value


def is_prime(value):
    require_integer(value, "value")

    if value < 2:
        return False

    if value == 2:
        return True

    if value % 2 == 0:
        return False

    return all(
        value % divisor != 0
        for divisor in range(3, isqrt(value) + 1, 2)
    )


@dataclass(frozen=True)
class PrimeField:
    """Small prime field with canonical modular arithmetic."""

    p: int

    def __post_init__(self):
        require_integer(self.p, "p")

        if not 3 < self.p <= MAX_TOY_FIELD_MODULUS:
            raise ValueError(
                "Field modulus outside supported toy range"
            )

        if not is_prime(self.p):
            raise ValueError("Field modulus must be prime")

    @property
    def bits(self):
        return self.p.bit_length()

    def normalize(self, value):
        require_integer(value, "field element")
        return value % self.p

    def add(self, a, b):
        return (
            self.normalize(a) + self.normalize(b)
        ) % self.p

    def sub(self, a, b):
        return (
            self.normalize(a) - self.normalize(b)
        ) % self.p

    def mul(self, a, b):
        return (
            self.normalize(a) * self.normalize(b)
        ) % self.p

    def square(self, a):
        return self.mul(a, a)

    def inv(self, a):
        value = self.normalize(a)

        if value == 0:
            raise ZeroDivisionError(
                "Zero has no multiplicative inverse"
            )

        return pow(value, -1, self.p)


@dataclass(frozen=True)
class PrimeFieldCurve:
    """Short Weierstrass curve over a supported prime field."""

    p: int
    a: int
    b: int

    field: PrimeField = dc_field(
        init=False,
        repr=False,
    )

    def __post_init__(self):
        field = PrimeField(self.p)

        a = field.normalize(self.a)
        b = field.normalize(self.b)

        discriminant_term = (
            4 * a**3 + 27 * b**2
        ) % self.p

        if discriminant_term == 0:
            raise ValueError("Singular elliptic curve")

        object.__setattr__(self, "field", field)
        object.__setattr__(self, "a", a)
        object.__setattr__(self, "b", b)

    @property
    def field_bits(self):
        return self.field.bits

    def is_on_curve(self, point):
        if point is INFINITY:
            return True

        if not isinstance(point, tuple) or len(point) != 2:
            return False

        x, y = point

        if type(x) is not int or type(y) is not int:
            return False

        if not (
            0 <= x < self.p
            and 0 <= y < self.p
        ):
            return False

        return (
            y * y - x * x * x - self.a * x - self.b
        ) % self.p == 0

    def require_point(self, point):
        if not self.is_on_curve(point):
            raise ValueError(
                f"Invalid point for curve: {point!r}"
            )

        return point

    def point_neg(self, point):
        self.require_point(point)

        if point is INFINITY:
            return INFINITY

        x, y = point

        return x, (-y) % self.p

    def point_add(self, first, second):
        self.require_point(first)
        self.require_point(second)

        if first is INFINITY:
            return second

        if second is INFINITY:
            return first

        x1, y1 = first
        x2, y2 = second

        if x1 == x2 and (y1 + y2) % self.p == 0:
            return INFINITY

        if x1 == x2:
            numerator = (
                3 * x1 * x1 + self.a
            ) % self.p

            denominator = (2 * y1) % self.p

        else:
            numerator = (y2 - y1) % self.p
            denominator = (x2 - x1) % self.p

        slope = (
            numerator * self.field.inv(denominator)
        ) % self.p

        x3 = (
            slope * slope - x1 - x2
        ) % self.p

        y3 = (
            slope * (x1 - x3) - y1
        ) % self.p

        return x3, y3

    def point_double(self, point):
        return self.point_add(point, point)

    def scalar_mul(self, scalar, point):
        require_integer(scalar, "scalar")
        self.require_point(point)

        if scalar < 0:
            scalar = -scalar
            point = self.point_neg(point)

        result = INFINITY
        addend = point

        while scalar:
            if scalar & 1:
                result = self.point_add(result, addend)

            addend = self.point_double(addend)
            scalar >>= 1

        return result

    def double_scalar_mul(self, k, ell, base_g, base_q):
        first = self.scalar_mul(k, base_g)
        second = self.scalar_mul(ell, base_q)

        return self.point_add(first, second)

    def enumerate_points(self):
        """Return every point, including infinity, deterministically."""

        square_roots = {}

        for y in range(self.p):
            residue = y * y % self.p

            square_roots.setdefault(
                residue,
                [],
            ).append(y)

        points = [INFINITY]

        for x in range(self.p):
            rhs = (
                x**3 + self.a * x + self.b
            ) % self.p

            for y in square_roots.get(rhs, ()):
                points.append((x, y))

        return tuple(points)

    @property
    def group_order(self):
        return len(self.enumerate_points())

    def point_order(self, point):
        self.require_point(point)

        if point is INFINITY:
            return 1

        current = INFINITY

        for order in range(1, self.group_order + 1):
            current = self.point_add(current, point)

            if current is INFINITY:
                return order

        raise RuntimeError(
            "Point order not found within curve group order"
        )
