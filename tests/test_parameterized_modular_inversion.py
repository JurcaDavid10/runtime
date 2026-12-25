import itertools
import random
import unittest

import numpy as np

from qiskit import QuantumCircuit

from arithmetic_validation import simulate_monomial

from hierarchical_arithmetic_validation import (
    simulate_hierarchical_monomial,
)

from parameterized_modular_arithmetic import ARCHITECTURES

from parameterized_modular_inversion import (
    binary_exponentiation_plan,
    factorized_exponentiation_plan,
    build_modular_inverter,
)


MODULI = (5, 7, 11, 17, 31, 61, 127, 251, 257)


def inversion_inputs(modulus, exhaustive=False):
    width = modulus.bit_length()
    limit = 1 << width

    if exhaustive:
        return list(
            itertools.product(
                range(limit),
                repeat=2,
            )
        )

    boundaries = sorted({
        value
        for value in (
            0,
            1,
            2,
            modulus // 2,
            modulus - 1,
            modulus,
            modulus + 1,
            limit - 1,
        )
        if 0 <= value < limit
    })

    values = set(
        itertools.product(
            boundaries,
            (0, 1, limit - 1),
        )
    )

    rng = random.Random(modulus)

    for _ in range(16):
        values.add((
            rng.randrange(1, modulus),
            rng.randrange(limit),
        ))

    for _ in range(16):
        values.add((
            rng.randrange(limit),
            rng.randrange(limit),
        ))

    return sorted(values)


def validate_inverter(
    modulus,
    architecture,
    pairs,
    schedule="factorized",
):
    width = modulus.bit_length()

    circuit = build_modular_inverter(
        modulus,
        architecture,
        schedule,
    )

    inputs = np.asarray([
        a | (target << width)
        for a, target in pairs
    ], dtype=object)

    expected = []

    for a, target in pairs:
        inverse = (
            pow(a, -1, modulus)
            if 0 < a < modulus
            else 0
        )

        expected.append(
            a | ((target ^ inverse) << width)
        )

    outputs, phases = simulate_hierarchical_monomial(
        circuit,
        inputs,
    )

    # Whole-register comparison checks source preservation,
    # XOR output correctness and clean workspace restoration.
    np.testing.assert_array_equal(
        outputs,
        np.asarray(expected, dtype=object),
    )

    np.testing.assert_allclose(
        phases,
        1.0,
        atol=1e-10,
        rtol=0,
    )


class TestParameterizedModularInversion(unittest.TestCase):

    def test_exponentiation_plans(self):
        for modulus in MODULI:
            exponent = modulus - 2

            binary = binary_exponentiation_plan(exponent)
            factorized = factorized_exponentiation_plan(exponent)

            self.assertLessEqual(
                len(factorized),
                len(binary),
            )

            for plan in (binary, factorized):
                available = {1}

                for left, right, result in plan:
                    self.assertIn(left, available)
                    self.assertIn(right, available)

                    self.assertEqual(
                        result,
                        left + right,
                    )

                    self.assertNotIn(result, available)

                    available.add(result)

                self.assertIn(exponent, available)

        self.assertEqual(
            len(factorized_exponentiation_plan(15)),
            5,
        )

        self.assertEqual(
            len(factorized_exponentiation_plan(255)),
            10,
        )

    def test_exhaustive_small_field_domains(self):
        for modulus, architecture in itertools.product(
            (5, 7, 11, 17),
            ARCHITECTURES,
        ):
            with self.subTest(
                modulus=modulus,
                architecture=architecture,
            ):
                validate_inverter(
                    modulus,
                    architecture,
                    inversion_inputs(
                        modulus,
                        exhaustive=True,
                    ),
                )

    def test_sampled_larger_field_domains(self):
        for modulus, architecture in itertools.product(
            (31, 61, 127, 251, 257),
            ARCHITECTURES,
        ):
            with self.subTest(
                modulus=modulus,
                architecture=architecture,
            ):
                validate_inverter(
                    modulus,
                    architecture,
                    inversion_inputs(modulus),
                )

    def test_binary_schedule(self):
        validate_inverter(
            17,
            "exact_mcx",
            inversion_inputs(17),
            schedule="binary",
        )

    def test_hierarchical_flat_equivalence(self):
        for architecture in ARCHITECTURES:
            hierarchical = build_modular_inverter(
                5,
                architecture,
            )

            flattened = build_modular_inverter(
                5,
                architecture,
                flatten=True,
            )

            self.assertEqual(
                hierarchical.num_qubits,
                flattened.num_qubits,
            )

            self.assertEqual(
                flattened.size(),
                hierarchical.metadata[
                    "expanded_source_operations"
                ],
            )

            self.assertLessEqual(
                flattened.depth(),
                hierarchical.metadata[
                    "serial_depth_upper_bound"
                ],
            )

            inputs = np.asarray(
                list(range(64)),
                dtype=np.int64,
            )

            first, first_phases = (
                simulate_hierarchical_monomial(
                    hierarchical,
                    inputs,
                )
            )

            second, second_phases = simulate_monomial(
                flattened,
                inputs,
            )

            np.testing.assert_array_equal(
                first,
                second,
            )

            np.testing.assert_allclose(
                first_phases,
                second_phases,
                atol=1e-10,
                rtol=0,
            )

    def test_nested_simulator_phase_preservation(self):
        leaf = QuantumCircuit(8)

        leaf.rccx(0, 1, 2)
        leaf.cx(3, 7)
        leaf.global_phase = 0.25

        middle = QuantumCircuit(8)

        middle.append(
            leaf.to_gate(),
            list(reversed(range(8))),
        )

        top = QuantumCircuit(10)

        top.append(
            middle.to_gate(),
            list(range(2, 10)),
        )

        top.x(0)

        flat = QuantumCircuit(10)

        flat.compose(
            leaf,
            qubits=list(reversed(range(2, 10))),
            inplace=True,
        )

        flat.x(0)

        inputs = np.arange(
            1 << 10,
            dtype=np.int64,
        )

        observed, observed_phases = (
            simulate_hierarchical_monomial(
                top,
                inputs,
            )
        )

        expected, expected_phases = simulate_monomial(
            flat,
            inputs,
        )

        np.testing.assert_array_equal(
            observed,
            expected,
        )

        np.testing.assert_allclose(
            observed_phases,
            expected_phases,
            atol=1e-10,
            rtol=0,
        )

    def test_xor_involution(self):
        circuit = build_modular_inverter(
            7,
            "clean_rccx",
        )

        inputs = np.arange(
            64,
            dtype=np.int64,
        )

        intermediate, first_phases = (
            simulate_hierarchical_monomial(
                circuit,
                inputs,
            )
        )

        outputs, second_phases = (
            simulate_hierarchical_monomial(
                circuit,
                intermediate,
            )
        )

        np.testing.assert_array_equal(
            outputs,
            inputs,
        )

        np.testing.assert_allclose(
            first_phases * second_phases,
            1.0,
            atol=1e-10,
            rtol=0,
        )

    def test_invalid_parameters(self):
        for modulus in (3, 15, 263):
            with self.assertRaises(ValueError):
                build_modular_inverter(modulus)

        with self.assertRaises(TypeError):
            build_modular_inverter(True)

        with self.assertRaises(ValueError):
            build_modular_inverter(
                17,
                architecture="unsupported",
            )

        with self.assertRaises(ValueError):
            build_modular_inverter(
                17,
                schedule="unsupported",
            )

        with self.assertRaises(ValueError):
            binary_exponentiation_plan(0)

        with self.assertRaises(ValueError):
            factorized_exponentiation_plan(256)


if __name__ == "__main__":
    unittest.main()
