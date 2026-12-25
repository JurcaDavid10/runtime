import unittest

import ecc_point_encoding as legacy_encoding
import ecc_reference as legacy_reference

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import PointEncoding

from ecc_parameterized_curve_selection import select_curve_cases


class TestParameterizedPointEncoding(unittest.TestCase):

    def test_register_widths(self):
        for case in select_curve_cases():
            with self.subTest(p=case.curve.p):
                encoding = PointEncoding(case.curve)

                self.assertEqual(
                    encoding.coordinate_bits,
                    case.curve.p.bit_length(),
                )

                self.assertEqual(
                    encoding.point_bits,
                    2 * encoding.coordinate_bits + 1,
                )

                self.assertEqual(
                    encoding.max_encoding,
                    (1 << encoding.point_bits) - 1,
                )

    def test_all_point_round_trips(self):
        for case in select_curve_cases():
            encoding = PointEncoding(case.curve)

            points = case.curve.enumerate_points()
            observed = set()

            for point in points:
                encoded = encoding.encode(point)

                self.assertEqual(
                    encoding.decode(encoded),
                    point,
                )

                self.assertNotIn(encoded, observed)
                observed.add(encoded)

            self.assertEqual(len(observed), case.group_order)

            self.assertEqual(
                tuple(sorted(observed)),
                encoding.valid_encodings(),
            )

    def test_exhaustive_encoding_domains(self):
        for case in select_curve_cases():
            with self.subTest(p=case.curve.p):
                encoding = PointEncoding(case.curve)

                expected = {
                    encoding.encode(point): point
                    for point in case.curve.enumerate_points()
                }

                accepted = {}

                for value in range(1 << encoding.point_bits):
                    try:
                        accepted[value] = encoding.decode(value)
                    except ValueError:
                        continue

                self.assertEqual(accepted, expected)

    def test_noncanonical_infinity_rejected(self):
        for case in select_curve_cases():
            encoding = PointEncoding(case.curve)

            self.assertEqual(
                encoding.encode(INFINITY),
                encoding.infinity_encoding,
            )

            with self.assertRaises(ValueError):
                encoding.decode(
                    encoding.infinity_encoding | 1
                )

            with self.assertRaises(ValueError):
                encoding.decode(
                    encoding.infinity_encoding
                    | (1 << encoding.coordinate_bits)
                )

    def test_invalid_integer_encodings(self):
        encoding = PointEncoding(
            PrimeFieldCurve(17, 2, 2)
        )

        for value in (True, 1.0, "1", None):
            with self.assertRaises(TypeError):
                encoding.decode(value)

        for value in (-1, encoding.max_encoding + 1):
            with self.assertRaises(ValueError):
                encoding.decode(value)

    def test_invalid_points(self):
        encoding = PointEncoding(
            PrimeFieldCurve(17, 2, 2)
        )

        for point in ((0, 0), (17, 1), (-1, 1)):
            with self.assertRaises(ValueError):
                encoding.encode(point)

    def test_legacy_encoding_compatibility(self):
        curve = PrimeFieldCurve(17, 2, 2)
        encoding = PointEncoding(curve)

        G = (5, 1)

        legacy_infinity = legacy_reference.point_add(
            G,
            legacy_reference.point_neg(G),
        )

        self.assertEqual(encoding.point_bits, 11)

        for point in curve.enumerate_points():
            legacy_point = (
                legacy_infinity
                if point is INFINITY
                else point
            )

            expected = legacy_encoding.encode_point(
                legacy_point
            )

            self.assertEqual(
                encoding.encode(point),
                expected,
            )

            self.assertEqual(
                legacy_encoding.decode_point(expected),
                legacy_point,
            )

            self.assertEqual(
                encoding.decode(expected),
                point,
            )


if __name__ == "__main__":
    unittest.main()
