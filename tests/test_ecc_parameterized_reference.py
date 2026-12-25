import itertools
import unittest

import ecc_reference as legacy

from ecc_parameterized_reference import (
    INFINITY,
    MAX_TOY_FIELD_MODULUS,
    PrimeField,
    PrimeFieldCurve,
    is_prime,
)


class TestPrimeField(unittest.TestCase):

    def test_prime_validation(self):
        for p in (5, 7, 11, 17, 31, 61, 127, 251, 257):
            with self.subTest(p=p):
                self.assertTrue(is_prime(p))
                self.assertEqual(PrimeField(p).p, p)

        for p in (4, 9, 15, 21, 25, 49, 255):
            with self.subTest(p=p):
                self.assertFalse(is_prime(p))

                with self.assertRaises(ValueError):
                    PrimeField(p)

    def test_unsupported_field_sizes(self):
        for p in (-1, 0, 1, 2, 3, 263):
            with self.subTest(p=p):
                with self.assertRaises(ValueError):
                    PrimeField(p)

        self.assertEqual(
            PrimeField(MAX_TOY_FIELD_MODULUS).bits,
            9,
        )

    def test_invalid_integer_types(self):
        for value in (True, 17.0, "17", None):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    PrimeField(value)

        field = PrimeField(17)

        with self.assertRaises(TypeError):
            field.normalize(True)

    def test_modular_arithmetic(self):
        for p in (5, 7, 17, 31):
            field = PrimeField(p)

            for a, b in itertools.product(
                range(p),
                repeat=2,
            ):
                self.assertEqual(
                    field.add(a, b),
                    (a + b) % p,
                )

                self.assertEqual(
                    field.sub(a, b),
                    (a - b) % p,
                )

                self.assertEqual(
                    field.mul(a, b),
                    (a * b) % p,
                )

                self.assertEqual(
                    field.square(a),
                    a**2 % p,
                )

    def test_inverse(self):
        for p in (5, 17, 31, 127, 257):
            field = PrimeField(p)

            for value in range(1, p):
                inverse = field.inv(value)

                self.assertEqual(
                    field.mul(value, inverse),
                    1,
                )

            with self.assertRaises(ZeroDivisionError):
                field.inv(0)

            with self.assertRaises(ZeroDivisionError):
                field.inv(p)

    def test_normalization(self):
        field = PrimeField(17)

        self.assertEqual(field.normalize(-1), 16)
        self.assertEqual(field.normalize(18), 1)
        self.assertEqual(field.add(-1, 2), 1)


class TestPrimeFieldCurve(unittest.TestCase):

    def test_singular_curves_rejected(self):
        for p in (5, 7, 17, 31):
            with self.subTest(p=p):
                with self.assertRaises(ValueError):
                    PrimeFieldCurve(p, 0, 0)

        with self.assertRaises(ValueError):
            PrimeFieldCurve(5, 2, 2)

    def test_coefficient_normalization(self):
        curve = PrimeFieldCurve(17, 19, -15)

        self.assertEqual(curve.a, 2)
        self.assertEqual(curve.b, 2)

        self.assertEqual(
            curve,
            PrimeFieldCurve(17, 2, 2),
        )

    def test_point_enumeration(self):
        configurations = (
            (5, 1, 1),
            (7, 1, 1),
            (11, 2, 2),
            (17, 2, 2),
            (31, 2, 2),
            (61, 2, 2),
            (127, 2, 2),
            (251, 2, 2),
            (257, 2, 2),
        )

        for p, a, b in configurations:
            with self.subTest(p=p):
                curve = PrimeFieldCurve(p, a, b)

                expected = {INFINITY}

                for x, y in itertools.product(
                    range(p),
                    repeat=2,
                ):
                    if (
                        y**2 - x**3 - a*x - b
                    ) % p == 0:
                        expected.add((x, y))

                observed = curve.enumerate_points()

                self.assertEqual(set(observed), expected)
                self.assertEqual(len(observed), len(expected))
                self.assertEqual(curve.group_order, len(expected))
                self.assertEqual(observed[0], INFINITY)

                self.assertTrue(
                    all(curve.is_on_curve(P) for P in observed)
                )

    def test_invalid_points(self):
        curve = PrimeFieldCurve(17, 2, 2)

        for point in (
            (0, 0),
            (17, 1),
            (-1, 1),
            (True, 1),
            [5, 1],
            (5,),
            "point",
        ):
            with self.subTest(point=point):
                self.assertFalse(curve.is_on_curve(point))

                with self.assertRaises(ValueError):
                    curve.point_add(point, INFINITY)

    def test_group_identity_inverse_and_closure(self):
        for p, a, b in (
            (5, 1, 1),
            (7, 1, 1),
            (17, 2, 2),
            (31, 2, 2),
        ):
            curve = PrimeFieldCurve(p, a, b)
            points = curve.enumerate_points()

            for point in points:
                self.assertEqual(
                    curve.point_add(point, INFINITY),
                    point,
                )

                self.assertEqual(
                    curve.point_add(INFINITY, point),
                    point,
                )

                self.assertIs(
                    curve.point_add(
                        point,
                        curve.point_neg(point),
                    ),
                    INFINITY,
                )

            for first, second in itertools.product(
                points,
                repeat=2,
            ):
                result = curve.point_add(first, second)

                self.assertTrue(curve.is_on_curve(result))

                self.assertEqual(
                    result,
                    curve.point_add(second, first),
                )

    def test_associativity(self):
        for p, a, b in (
            (5, 1, 1),
            (7, 1, 1),
            (17, 2, 2),
        ):
            curve = PrimeFieldCurve(p, a, b)
            points = curve.enumerate_points()

            for P, Q, R in itertools.product(
                points,
                repeat=3,
            ):
                left = curve.point_add(
                    curve.point_add(P, Q),
                    R,
                )

                right = curve.point_add(
                    P,
                    curve.point_add(Q, R),
                )

                self.assertEqual(left, right)

    def test_doubling_point_with_zero_y(self):
        curve = PrimeFieldCurve(5, 1, 0)

        self.assertTrue(curve.is_on_curve((0, 0)))

        self.assertIs(
            curve.point_double((0, 0)),
            INFINITY,
        )

    def test_scalar_multiplication(self):
        for p, a, b in (
            (5, 1, 1),
            (17, 2, 2),
            (31, 2, 2),
        ):
            curve = PrimeFieldCurve(p, a, b)

            for point in curve.enumerate_points():
                expected = INFINITY

                for scalar in range(curve.group_order + 1):
                    self.assertEqual(
                        curve.scalar_mul(scalar, point),
                        expected,
                    )

                    self.assertEqual(
                        curve.scalar_mul(-scalar, point),
                        curve.point_neg(expected),
                    )

                    expected = curve.point_add(
                        expected,
                        point,
                    )

    def test_double_scalar_multiplication(self):
        curve = PrimeFieldCurve(17, 2, 2)

        G = (5, 1)
        Q = (0, 6)

        for k, ell in itertools.product(
            range(8),
            repeat=2,
        ):
            expected = INFINITY

            for _ in range(k):
                expected = curve.point_add(expected, G)

            for _ in range(ell):
                expected = curve.point_add(expected, Q)

            self.assertEqual(
                curve.double_scalar_mul(k, ell, G, Q),
                expected,
            )

    def test_point_order(self):
        for p, a, b in (
            (5, 1, 1),
            (17, 2, 2),
            (31, 2, 2),
        ):
            curve = PrimeFieldCurve(p, a, b)

            for point in curve.enumerate_points():
                order = curve.point_order(point)

                self.assertGreaterEqual(order, 1)

                self.assertEqual(
                    curve.group_order % order,
                    0,
                )

                self.assertIs(
                    curve.scalar_mul(order, point),
                    INFINITY,
                )

                for smaller in range(1, order):
                    self.assertIsNot(
                        curve.scalar_mul(smaller, point),
                        INFINITY,
                    )

    def test_original_curve_compatibility(self):
        curve = PrimeFieldCurve(17, 2, 2)

        G = (5, 1)
        Q = (0, 6)

        legacy_infinity = legacy.point_add(
            G,
            legacy.point_neg(G),
        )

        def to_legacy(point):
            return (
                legacy_infinity
                if point is INFINITY
                else point
            )

        def from_legacy(point):
            return (
                INFINITY
                if point == legacy_infinity
                else point
            )

        self.assertEqual(curve.group_order, 19)
        self.assertEqual(curve.point_order(G), 19)
        self.assertEqual(curve.scalar_mul(7, G), Q)

        for x, y in itertools.product(
            range(17),
            repeat=2,
        ):
            self.assertEqual(
                curve.is_on_curve((x, y)),
                legacy.is_on_curve((x, y)),
            )

        for P, Q in itertools.product(
            curve.enumerate_points(),
            repeat=2,
        ):
            self.assertEqual(
                curve.point_add(P, Q),
                from_legacy(
                    legacy.point_add(
                        to_legacy(P),
                        to_legacy(Q),
                    )
                ),
            )

        for point in curve.enumerate_points():
            for scalar in range(20):
                self.assertEqual(
                    curve.scalar_mul(scalar, point),
                    from_legacy(
                        legacy.scalar_mul(
                            scalar,
                            to_legacy(point),
                        )
                    ),
                )


if __name__ == "__main__":
    unittest.main()
