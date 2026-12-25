import itertools
import random
import unittest

import numpy as np

from arithmetic_validation import simulate_monomial

from ecc_parameterized_reference import PrimeField

from parameterized_modular_arithmetic import ARCHITECTURES

from parameterized_modular_products import (
    build_modular_multiplier,
    build_modular_squarer,
)


BUILDERS = {
    "multiply": build_modular_multiplier,
    "square": build_modular_squarer,
}


def encode_registers(values, width):
    return sum(
        value << (i * width)
        for i, value in enumerate(values)
    )


def expected_registers(values, modulus, operation):
    if any(value >= modulus for value in values):
        return values

    field = PrimeField(modulus)

    if operation == "multiply":
        a, b, c = values

        return (
            a,
            b,
            field.add(c, field.mul(a, b)),
        )

    if operation == "square":
        a, c = values

        return (
            a,
            field.add(c, field.square(a)),
        )

    raise ValueError("Unsupported operation")


def exhaustive_inputs(modulus, arity):
    limit = 1 << modulus.bit_length()

    return list(
        itertools.product(
            range(limit),
            repeat=arity,
        )
    )


def sampled_inputs(modulus, arity):
    limit = 1 << modulus.bit_length()

    boundaries = sorted({
        value
        for value in (
            0,
            1,
            modulus // 2,
            modulus - 1,
            modulus,
            limit - 1,
        )
        if 0 <= value < limit
    })

    values = set(
        itertools.product(
            boundaries,
            repeat=arity,
        )
    )

    rng = random.Random(modulus * 7 + arity)

    # Explicit valid-domain samples.
    for _ in range(128):
        values.add(tuple(
            rng.randrange(modulus)
            for _ in range(arity)
        ))

    # Samples from the entire binary register domain.
    for _ in range(128):
        values.add(tuple(
            rng.randrange(limit)
            for _ in range(arity)
        ))

    return sorted(values)


def validate_operation(
    modulus,
    architecture,
    operation,
    values,
):
    width = modulus.bit_length()

    circuit = BUILDERS[operation](
        modulus,
        architecture,
    )

    inputs = np.asarray([
        encode_registers(row, width)
        for row in values
    ], dtype=np.int64)

    expected = np.asarray([
        encode_registers(
            expected_registers(
                row,
                modulus,
                operation,
            ),
            width,
        )
        for row in values
    ], dtype=np.int64)

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    # Full basis indices check preserved inputs, the
    # accumulator and all workspace qubits simultaneously.
    np.testing.assert_array_equal(
        outputs,
        expected,
    )

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=1e-10,
        rtol=0,
    )


class TestParameterizedModularProducts(unittest.TestCase):

    def test_exhaustive_small_field_domains(self):
        for modulus, architecture, operation in itertools.product(
            (5, 7, 11),
            ARCHITECTURES,
            BUILDERS,
        ):
            with self.subTest(
                modulus=modulus,
                architecture=architecture,
                operation=operation,
            ):
                arity = 3 if operation == "multiply" else 2

                validate_operation(
                    modulus,
                    architecture,
                    operation,
                    exhaustive_inputs(modulus, arity),
                )

    def test_sampled_larger_field_domains(self):
        for modulus, architecture, operation in itertools.product(
            (17, 31, 61, 127, 251, 257),
            ARCHITECTURES,
            BUILDERS,
        ):
            with self.subTest(
                modulus=modulus,
                architecture=architecture,
                operation=operation,
            ):
                arity = 3 if operation == "multiply" else 2

                validate_operation(
                    modulus,
                    architecture,
                    operation,
                    sampled_inputs(modulus, arity),
                )

    def test_mod17_zero_accumulator(self):
        for architecture in ARCHITECTURES:
            multiplication_inputs = [
                (a, b, 0)
                for a, b in itertools.product(
                    range(17),
                    repeat=2,
                )
            ]

            square_inputs = [
                (a, 0)
                for a in range(17)
            ]

            validate_operation(
                17,
                architecture,
                "multiply",
                multiplication_inputs,
            )

            validate_operation(
                17,
                architecture,
                "square",
                square_inputs,
            )

    def test_square_multiplier_equivalence(self):
        for modulus, architecture in itertools.product(
            (7, 17, 31),
            ARCHITECTURES,
        ):
            width = modulus.bit_length()
            mask = (1 << width) - 1

            pairs = list(
                itertools.product(
                    range(modulus),
                    (0, 1, modulus - 1),
                )
            )

            multiplier = build_modular_multiplier(
                modulus,
                architecture,
            )

            squarer = build_modular_squarer(
                modulus,
                architecture,
            )

            mul_inputs = np.asarray([
                encode_registers((a, a, c), width)
                for a, c in pairs
            ], dtype=np.int64)

            sq_inputs = np.asarray([
                encode_registers((a, c), width)
                for a, c in pairs
            ], dtype=np.int64)

            mul_outputs, mul_phases = simulate_monomial(
                multiplier,
                mul_inputs,
            )

            sq_outputs, sq_phases = simulate_monomial(
                squarer,
                sq_inputs,
            )

            np.testing.assert_array_equal(
                (mul_outputs >> (2 * width)) & mask,
                (sq_outputs >> width) & mask,
            )

            np.testing.assert_allclose(
                mul_phases,
                sq_phases,
                atol=1e-10,
                rtol=0,
            )

    def test_register_layout(self):
        for modulus, architecture in itertools.product(
            (7, 17, 61, 257),
            ARCHITECTURES,
        ):
            width = modulus.bit_length()

            multiplier = build_modular_multiplier(
                modulus,
                architecture,
            )

            squarer = build_modular_squarer(
                modulus,
                architecture,
            )

            expected_mul = 3 * width + 4
            expected_square = 2 * width + 3

            if architecture == "clean_rccx":
                expected_mul += width + 3
                expected_square += width + 2

            self.assertEqual(
                multiplier.num_qubits,
                expected_mul,
            )

            self.assertEqual(
                squarer.num_qubits,
                expected_square,
            )

            self.assertEqual(
                multiplier.metadata["partial_product_terms"],
                width**2,
            )

            self.assertEqual(
                squarer.metadata["partial_product_terms"],
                width * (width + 1) // 2,
            )

    def test_inverse_round_trip(self):
        for architecture, operation in itertools.product(
            ARCHITECTURES,
            BUILDERS,
        ):
            circuit = BUILDERS[operation](
                5,
                architecture,
            )

            combined = circuit.compose(
                circuit.inverse()
            )

            limit = 1 << circuit.num_qubits

            rng = random.Random(42)

            # Include nonzero-workspace inputs to check
            # the full circuit/inverse composition.
            inputs = np.asarray(
                [0, 1, limit - 1]
                + [
                    rng.randrange(limit)
                    for _ in range(128)
                ],
                dtype=np.int64,
            )

            outputs, phases = simulate_monomial(
                combined,
                inputs,
            )

            np.testing.assert_array_equal(
                outputs,
                inputs,
            )

            np.testing.assert_allclose(
                phases,
                1.0,
                atol=1e-10,
                rtol=0,
            )

    def test_invalid_parameters(self):
        for builder in BUILDERS.values():
            with self.assertRaises(ValueError):
                builder(15)

            with self.assertRaises(ValueError):
                builder(263)

            with self.assertRaises(TypeError):
                builder(True)

            with self.assertRaises(ValueError):
                builder(17, "unsupported")


if __name__ == "__main__":
    unittest.main()
