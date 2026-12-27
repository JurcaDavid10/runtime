"""Regression tests for Garn and Kan binary-field observations."""

import unittest

from collections import Counter
from decimal import Decimal

from ecc_ecdlp_literature_observations import (
    load_observations,
)

from ecc_ecdlp_literature_normalization import (
    normalize_observation,
    assess_observation_comparability,
)

from ingest_ecc_ecdlp_literature_garn_kan import (
    build_observations,
)

from ingest_ecc_ecdlp_literature_roetteler import (
    build_observations as build_roetteler_observations,
)

from ingest_ecc_ecdlp_literature_haner import (
    build_observations as build_haner_observations,
)

from ingest_ecc_ecdlp_literature_webber import (
    build_observations as build_webber_observations,
)

from ingest_ecc_ecdlp_literature_litinski import (
    build_observations as build_litinski_observations,
)


class TestGarnKanLiteratureExtraction(unittest.TestCase):

    def setUp(self):
        self.observations = build_observations()

        self.index = {
            item["observation_id"]: item
            for item in self.observations
        }

    def get(self, bits, scenario, metric):
        return self.index[
            f"garn_kan_2025_n{bits}_{scenario}_{metric}"
        ]

    def test_observation_count_and_coverage(self):
        self.assertEqual(len(self.observations), 76)
        self.assertEqual(len(self.index), 76)

        self.assertEqual(
            Counter(
                item["context"]["metric_id"]
                for item in self.observations
            ),
            {
                "cnot_count": 8,
                "toffoli_count": 20,
                "logical_qubits": 12,
                "total_physical_qubits": 4,
                "runtime_s": 32,
            },
        )

    def test_binary_field_identity(self):
        counts = Counter()

        for item in self.observations:
            context = item["context"]

            self.assertEqual(
                context["field_type"],
                "binary",
            )

            self.assertIsNone(context["curve_id"])

            counts[context["field_bits"]] += 1

        self.assertEqual(
            counts,
            {163: 19, 233: 19, 283: 19, 571: 19},
        )

    def test_exact_component_gate_counts(self):
        cases = (
            (163, "modular_multiplication", "cnot_count", 110956),
            (233, "modular_multiplication", "toffoli_count", 1448),
            (283, "modular_inversion", "cnot_count", 6254129),
            (571, "modular_inversion", "toffoli_count", 77200),
        )

        for bits, scenario, metric, value in cases:
            item = self.get(bits, scenario, metric)

            self.assertEqual(
                item["reported_value"]["values"],
                [str(value)],
            )

            self.assertEqual(
                item["context"]["value_kind"],
                "exact",
            )

            self.assertEqual(
                item["context"]["scope"],
                "component",
            )

    def test_complete_point_addition(self):
        expected = {
            163: ("7.13e4", "1963"),
            233: ("1.15e5", "2803"),
            283: ("1.55e5", "3403"),
            571: ("3.65e5", "6859"),
        }

        for bits, (toffolis, qubits) in expected.items():
            for metric, value in (
                ("toffoli_count", toffolis),
                ("logical_qubits", qubits),
            ):
                item = self.get(
                    bits, "complete_point_addition", metric
                )

                self.assertEqual(
                    item["reported_value"]["values"],
                    [value],
                )

                self.assertEqual(
                    item["assumptions"]["exceptional_cases"],
                    "included",
                )

    def test_verified_phase_estimation_values(self):
        expected = {
            163: ("2.05e6", "2126"),
            233: ("4.42e6", "3036"),
            283: ("7.09e6", "3686"),
            571: ("3.09e7", "7430"),
        }

        for bits, (toffolis, qubits) in expected.items():
            self.assertEqual(
                self.get(
                    bits, "phase_estimation_full",
                    "toffoli_count",
                )["reported_value"]["values"],
                [toffolis],
            )

            self.assertEqual(
                self.get(
                    bits, "phase_estimation_full",
                    "logical_qubits",
                )["reported_value"]["values"],
                [qubits],
            )

    def test_hybrid_configuration_separate(self):
        full = self.get(
            233, "phase_estimation_full", "toffoli_count"
        )

        hybrid = self.get(
            233, "phase_estimation_hybrid", "toffoli_count"
        )

        self.assertEqual(
            full["assumptions"]["classically_precomputed_bits"],
            "0",
        )

        self.assertEqual(
            hybrid["assumptions"]["classically_precomputed_bits"],
            "48",
        )

        self.assertEqual(
            hybrid["reported_value"]["values"],
            ["3.65e6"],
        )

        self.assertEqual(
            full["assumptions"]["toffoli_optimal_window"],
            "13",
        )

        self.assertEqual(
            full["assumptions"]["active_volume_optimal_window"],
            "14",
        )

        self.assertNotEqual(
            full["scenario_id"],
            hybrid["scenario_id"],
        )

    def test_verified_matter_device_footprints(self):
        expected = {
            163: "2.45e6",
            233: "3.79e6",
            283: "4.98e6",
            571: "1.16e7",
        }

        for bits, value in expected.items():
            item = self.get(
                bits, "matter_device_footprint",
                "total_physical_qubits",
            )

            self.assertEqual(
                Decimal(item["reported_value"]["values"][0]),
                Decimal(value),
            )

    def test_verified_matter_runtime_values(self):
        cases = (
            (
                163, "matter_full_superconducting",
                "3.6", "minutes",
            ),
            (
                233, "matter_full_trapped_ion_or_neutral_atom",
                "5.7", "days",
            ),
            (
                283, "matter_hybrid_superconducting",
                "11.2", "minutes",
            ),
            (
                571, "matter_hybrid_trapped_ion_or_neutral_atom",
                "40.0", "days",
            ),
        )

        for bits, scenario, value, unit in cases:
            item = self.get(bits, scenario, "runtime_s")

            self.assertEqual(
                item["reported_value"]["values"],
                [value],
            )

            self.assertEqual(
                item["reported_value"]["unit"],
                unit,
            )

    def test_verified_photonic_runtime_values(self):
        cases = (
            (163, "photonic_full_1us", "10.9", "seconds"),
            (233, "photonic_full_10us", "3.9", "minutes"),
            (283, "photonic_hybrid_1us", "29.9", "seconds"),
            (571, "photonic_hybrid_10us", "23.5", "minutes"),
        )

        for bits, scenario, value, unit in cases:
            item = self.get(bits, scenario, "runtime_s")

            self.assertEqual(
                item["reported_value"]["values"],
                [value],
            )

            self.assertEqual(
                item["reported_value"]["unit"],
                unit,
            )

    def test_photonic_modules_not_treated_as_qubits(self):
        photonic = [
            item
            for item in self.observations
            if item["assumptions"].get("hardware_platform")
            == "photonic"
        ]

        self.assertEqual(len(photonic), 16)

        for item in photonic:
            self.assertEqual(
                item["context"]["metric_id"],
                "runtime_s",
            )

            self.assertGreater(
                int(item["assumptions"][
                    "interleaving_module_count"
                ]),
                0,
            )

            self.assertEqual(
                item["assumptions"][
                    "generation_rate_per_module"
                ],
                "1 GHz",
            )

    def test_runtime_semantics(self):
        for item in self.observations:
            context = item["context"]

            if context["metric_id"] != "runtime_s":
                continue

            assumptions = item["assumptions"]

            self.assertEqual(
                context["scope"],
                "amortized_per_result",
            )

            self.assertEqual(
                assumptions["average_runtime_adjustment"],
                "10/9",
            )

            self.assertEqual(
                assumptions[
                    "physical_error_fraction_of_threshold"
                ],
                "0.1",
            )

            self.assertIsNone(
                assumptions["physical_error_rate"]
            )

            self.assertIsNone(
                assumptions["recovery_probability"]
            )

    def test_provenance_normalization_and_field_comparability(self):
        for item in self.observations:
            self.assertEqual(
                item["edition_identifier"],
                "2503.02984v2",
            )

            self.assertEqual(
                item["evidence"]["source_url"],
                "https://arxiv.org/abs/2503.02984v2",
            )

            self.assertEqual(
                item["evidence"]["review_status"],
                "source_reviewed",
            )

            normalize_observation(item)

        binary = self.get(
            163, "phase_estimation_full", "toffoli_count"
        )

        prime = next(
            item
            for item in build_roetteler_observations()
            if item["context"]["metric_id"] == "toffoli_count"
        )

        decision = assess_observation_comparability(
            binary,
            prime,
        )

        self.assertFalse(
            decision.direct_comparison_allowed
        )

        self.assertTrue(
            any(
                "field_type" in reason
                for reason in decision.reasons
            )
        )

    def test_dataset_preserves_all_five_sources(self):
        dataset = load_observations()

        stored = {
            item["observation_id"]: item
            for item in dataset["observations"]
        }

        expected = (
            build_roetteler_observations()
            + build_haner_observations()
            + build_webber_observations()
            + build_litinski_observations()
            + self.observations
        )

        for observation in expected:
            self.assertEqual(
                stored[observation["observation_id"]],
                observation,
            )


if __name__ == "__main__":
    unittest.main()
