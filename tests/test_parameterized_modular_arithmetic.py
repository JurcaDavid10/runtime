import itertools
import random
import unittest

import numpy as np

from arithmetic_validation import simulate_monomial

from modular_arithmetic import build_modular_adder_17
from modular_arithmetic_optimized import (
    build_optimized_modular_adder_17,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
    build_modular_adder,
    build_modular_subtractor,
)


BUILDERS = {
    "add": build_modular_adder,
    "sub": build_modular_subtractor,
}


def expected_output(a, b, modulus, operation):
    if a >= modulus or b >= modulus:
        return b

    if operation == "add":
        return (a + b) % modulus

    if operation == "sub":
        return (b - a) % modulus

    raise ValueError("Unsupported operation")


def exhaustive_pairs(modulus):
    limit = 1 << modulus.bit_length()

    return list(
        itertools.product(range(limit), repeat=2)
    )


def sampled_pairs(modulus):
    limit = 1 << modulus.bit_length()

    boundaries = sorted({
        value
        for value in (
            0,
            1,
            2,
            modulus // 2,
            modulus - 2,
            modulus - 1,
            modulus,
            modulus + 1,
            limit - 1,
        )
        if 0 <= value < limit
    })

    pairs = set(
        itertools.product(boundaries, repeat=2)
    )

    rng = random.Random(modulus)

    for _ in range(128):
        pairs.add((
            rng.randrange(limit),
            rng.randrange(limit),
        ))

    return sorted(pairs)


def validate_operation(
    modulus,
    architecture,
    operation,
    pairs,
):
    width = modulus.bit_length()

    circuit = BUILDERS[operation](
        modulus,
        architecture,
    )

    inputs = np.asarray([
        a | (b << width)
        for a, b in pairs
    ], dtype=np.int64)

    expected = np.asarray([
        a | (
            expected_output(
                a,
                b,
                modulus,
                operation,
            ) << width
        )
        for a, b in pairs
    ], dtype=np.int64)

    outputs, phases = simulate_monomial(
        circuit,
        inputs,
    )

    # Comparing complete register indices also verifies
    # preservation of a and cleanup of every workspace qubit.
    np.testing.assert_array_equal(outputs, expected)

    # Every basis state must have the intended phase.
    np.testing.assert_allclose(
        phases,
        1.0,
        atol=1e-10,
        rtol=0,
    )


class TestParameterizedModularArithmetic(unittest.TestCase):

    def test_exhaustive_small_field_domains(self):
        for modulus, architecture, operation in itertools.product(
            (5, 7, 11, 17, 31),
            ARCHITECTURES,
            BUILDERS,
        ):
            with self.subTest(
                modulus=modulus,
                architecture=architecture,
                operation=operation,
            ):
                validate_operation(
                    modulus,
                    architecture,
                    operation,
                    exhaustive_pairs(modulus),
                )

    def test_sampled_larger_field_domains(self):
        for modulus, architecture, operation in itertools.product(
            (61, 127, 251, 257),
            ARCHITECTURES,
            BUILDERS,
        ):
            with self.subTest(
                modulus=modulus,
                architecture=architecture,
                operation=operation,
            ):
                validate_operation(
                    modulus,
                    architecture,
                    operation,
                    sampled_pairs(modulus),
                )

    def test_register_layout(self):
        for modulus, architecture in itertools.product(
            (7, 17, 61, 257),
            ARCHITECTURES,
        ):
            width = modulus.bit_length()

            circuit = build_modular_adder(
                modulus,
                architecture,
            )

            expected = 2 * width + 3

            if architecture == "clean_rccx":
                expected += width + 1

            self.assertEqual(
                circuit.num_qubits,
                expected,
            )

            self.assertEqual(
                circuit.qregs[0].name,
                "a",
            )

            self.assertEqual(
                circuit.qregs[1].name,
                "b",
            )

            self.assertEqual(
                circuit.qregs[2].name,
                "flags",
            )

            self.assertEqual(
                circuit.metadata["modulus"],
                modulus,
            )

    def test_architecture_gate_types(self):
        exact = build_modular_adder(17, "exact_mcx")
        relative = build_modular_adder(17, "clean_rccx")

        self.assertEqual(
            exact.count_ops().get("rccx", 0),
            0,
        )

        self.assertGreater(
            relative.count_ops().get("rccx", 0),
            0,
        )

    def test_invalid_moduli_and_architectures(self):
        for modulus in (2, 3, 4, 9, 15, 263):
            with self.subTest(modulus=modulus):
                with self.assertRaises(ValueError):
                    build_modular_adder(modulus)

        with self.assertRaises(TypeError):
            build_modular_adder(True)

        with self.assertRaises(ValueError):
            build_modular_adder(17, "unsupported")

    def test_add_sub_inverse_round_trip(self):
        for architecture in ARCHITECTURES:
            adder = build_modular_adder(
                7,
                architecture,
            )

            subtractor = build_modular_subtractor(
                7,
                architecture,
            )

            circuit = adder.compose(subtractor)

            limit = 1 << circuit.num_qubits

            # Include states with nonzero workspace:
            # the composed inverse must still be identity.
            rng = random.Random(42)

            inputs = np.asarray(
                [0, 1, limit - 1]
                + [rng.randrange(limit) for _ in range(128)],
                dtype=np.int64,
            )

            outputs, phases = simulate_monomial(
                circuit,
                inputs,
            )

            np.testing.assert_array_equal(outputs, inputs)

            np.testing.assert_allclose(
                phases,
                1.0,
                atol=1e-10,
                rtol=0,
            )

    def test_legacy_mod17_valid_domain_compatibility(self):
        pairs = list(
            itertools.product(range(17), repeat=2)
        )

        inputs = np.asarray([
            a | (b << 5)
            for a, b in pairs
        ], dtype=np.int64)

        implementations = (
            (
                "exact_mcx",
                build_modular_adder_17,
            ),
            (
                "clean_rccx",
                build_optimized_modular_adder_17,
            ),
        )

        for architecture, legacy_builder in implementations:
            with self.subTest(architecture=architecture):
                legacy_outputs, legacy_phases = simulate_monomial(
                    legacy_builder(),
                    inputs,
                )

                new_outputs, new_phases = simulate_monomial(
                    build_modular_adder(17, architecture),
                    inputs,
                )

                np.testing.assert_array_equal(
                    new_outputs,
                    legacy_outputs,
                )

                np.testing.assert_allclose(
                    new_phases,
                    legacy_phases,
                    atol=1e-10,
                    rtol=0,
                )


if __name__ == "__main__":
    unittest.main()
