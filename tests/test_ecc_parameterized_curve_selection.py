import unittest

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
    is_prime,
)

from ecc_parameterized_curve_selection import (
    CurveBenchmarkCase,
    PRIMARY_MODULI,
    SUPPORTED_MODULI,
    select_curve_case,
    select_curve_cases,
)


class TestParameterizedCurveSelection(unittest.TestCase):

    def test_catalog_coverage(self):
        cases = select_curve_cases()

        self.assertEqual(len(cases), 9)

        self.assertEqual(
            tuple(case.curve.p for case in cases),
            SUPPORTED_MODULI,
        )

        self.assertEqual(
            len({case.case_id for case in cases}),
            len(cases),
        )

    def test_primary_field_width_coverage(self):
        cases = select_curve_cases(primary_only=True)

        self.assertEqual(
            tuple(case.curve.p for case in cases),
            PRIMARY_MODULI,
        )

        self.assertEqual(
            tuple(case.curve.field_bits for case in cases),
            tuple(range(3, 10)),
        )

    def test_prime_group_and_subgroup_orders(self):
        for case in select_curve_cases():
            with self.subTest(p=case.curve.p):
                self.assertTrue(is_prime(case.group_order))

                self.assertEqual(
                    case.curve.group_order,
                    case.group_order,
                )

                self.assertNotEqual(
                    case.group_order,
                    case.curve.p,
                )

                self.assertEqual(
                    case.subgroup_order,
                    case.group_order,
                )

                self.assertEqual(case.cofactor, 1)

                self.assertEqual(
                    case.curve.point_order(case.generator),
                    case.subgroup_order,
                )

                self.assertIs(
                    case.curve.scalar_mul(
                        case.subgroup_order,
                        case.generator,
                    ),
                    INFINITY,
                )

    def test_reference_public_points(self):
        for case in select_curve_cases():
            self.assertTrue(
                case.curve.is_on_curve(case.public_key)
            )

            self.assertIsNot(case.public_key, INFINITY)

            self.assertEqual(
                case.curve.scalar_mul(
                    case.reference_scalar,
                    case.generator,
                ),
                case.public_key,
            )

    def test_original_curve_preserved(self):
        case = select_curve_case(17)

        self.assertEqual(case.curve.a, 2)
        self.assertEqual(case.curve.b, 2)
        self.assertEqual(case.generator, (5, 1))
        self.assertEqual(case.public_key, (0, 6))
        self.assertEqual(case.reference_scalar, 7)
        self.assertEqual(case.group_order, 19)
        self.assertEqual(case.point_bits, 11)
        self.assertEqual(case.scalar_bits, 5)

    def test_field_and_scalar_widths_distinguished(self):
        case = select_curve_case(11)

        self.assertEqual(case.curve.field_bits, 4)
        self.assertEqual(case.scalar_bits, 5)
        self.assertEqual(case.point_bits, 9)

    def test_invalid_case_parameters(self):
        curve = PrimeFieldCurve(17, 2, 2)

        for generator, order, scalar in (
            ((5, 1), 18, 7),
            (INFINITY, 19, 7),
            ((0, 0), 19, 7),
            ((5, 1), 19, 0),
            ((5, 1), 19, 19),
        ):
            with self.subTest(
                generator=generator,
                order=order,
                scalar=scalar,
            ):
                with self.assertRaises(ValueError):
                    CurveBenchmarkCase(
                        curve,
                        generator,
                        order,
                        scalar,
                    )

    def test_unsupported_modulus(self):
        for modulus in (13, 19, 23, 263):
            with self.assertRaises(ValueError):
                select_curve_case(modulus)

        with self.assertRaises(TypeError):
            select_curve_case(True)

    def test_deterministic_records(self):
        first = [
            case.to_record()
            for case in select_curve_cases()
        ]

        second = [
            case.to_record()
            for case in select_curve_cases()
        ]

        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
