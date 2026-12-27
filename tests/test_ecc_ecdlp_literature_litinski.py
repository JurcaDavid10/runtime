"""Regression tests for reviewed Litinski 2023 estimates."""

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

from ingest_ecc_ecdlp_literature_litinski import (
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


class TestLitinskiLiteratureExtraction(unittest.TestCase):

    def setUp(self):
        self.observations = build_observations()

    def select(self, metric):
        return [
            item
            for item in self.observations
            if item["context"]["metric_id"] == metric
        ]

    def test_observation_count_and_identity(self):
        self.assertEqual(len(self.observations), 24)

        identifiers = {
            item["observation_id"]
            for item in self.observations
        }

        self.assertEqual(len(identifiers), 24)

        self.assertEqual(
            Counter(
                item["context"]["metric_id"]
                for item in self.observations
            ),
            {
                "logical_qubits": 3,
                "toffoli_count": 1,
                "total_physical_qubits": 6,
                "runtime_s": 14,
            },
        )

    def test_verified_physical_qubit_values(self):
        expected = {
            "baseline": Decimal("9.4e6"),
            "active_single": Decimal("6.9e6"),
            "active_parallel4": Decimal("28e6"),
        }

        for observation in self.select("total_physical_qubits"):
            actual = Decimal(
                observation["reported_value"]["values"][0]
            )

            architecture = observation["assumptions"][
                "architecture"
            ]

            self.assertEqual(
                actual,
                expected[architecture],
            )

    def test_verified_runtime_values(self):
        expected = {
            ("baseline", "superconducting", "1"):
                ("3.8", "hours"),
            ("baseline", "trapped_ions", "1000"):
                ("160", "days"),

            ("active_single", "superconducting", "1"):
                ("58", "seconds"),
            ("active_single", "trapped_ions", "1000"):
                ("16", "hours"),

            ("active_single", "photonic", "1"):
                ("58", "seconds"),
            ("active_single", "photonic", "10"):
                ("9.7", "minutes"),
            ("active_single", "photonic", "100"):
                ("1.6", "hours"),
            ("active_single", "photonic", "1000"):
                ("16", "hours"),

            ("active_parallel4", "superconducting", "1"):
                ("8.3", "seconds"),
            ("active_parallel4", "trapped_ions", "1000"):
                ("2.3", "hours"),

            ("active_parallel4", "photonic", "1"):
                ("8.3", "seconds"),
            ("active_parallel4", "photonic", "10"):
                ("1.4", "minutes"),
            ("active_parallel4", "photonic", "100"):
                ("14", "minutes"),
            ("active_parallel4", "photonic", "1000"):
                ("2.3", "hours"),
        }

        actual = {}

        for item in self.select("runtime_s"):
            assumptions = item["assumptions"]
            reported = item["reported_value"]

            key = (
                assumptions["architecture"],
                assumptions["hardware_platform"],
                assumptions["code_cycle_time_microseconds"],
            )

            actual[key] = (
                reported["values"][0],
                reported["unit"],
            )

        self.assertEqual(actual, expected)

    def test_logical_device_capacity(self):
        actual = {
            item["assumptions"]["architecture"]:
                item["reported_value"]["values"][0]
            for item in self.select("logical_qubits")
        }

        self.assertEqual(
            actual,
            {
                "baseline": "6000",
                "active_single": "6000",
                "active_parallel4": "24000",
            },
        )

    def test_toffoli_count_semantics(self):
        observation = self.select("toffoli_count")[0]

        self.assertEqual(
            Decimal(
                observation["reported_value"]["values"][0]
            ),
            Decimal("109e6"),
        )

        self.assertEqual(
            observation["context"]["scope"],
            "amortized_per_result",
        )

        self.assertEqual(
            observation["assumptions"]["runtime_overhead_factor"],
            "10/9",
        )

        self.assertIn(
            "before_runtime_adjustment",
            observation["assumptions"]["amortization_basis"],
        )

    def test_photonic_resources_not_converted_to_qubits(self):
        photonic = [
            item
            for item in self.observations
            if item["assumptions"].get("hardware_platform")
            == "photonic"
        ]

        self.assertEqual(len(photonic), 8)

        for observation in photonic:
            self.assertEqual(
                observation["context"]["metric_id"],
                "runtime_s",
            )

            self.assertIsNotNone(
                observation["assumptions"][
                    "resource_state_generation_rate"
                ]
            )

    def test_amortized_and_capacity_scopes(self):
        for observation in self.observations:
            context = observation["context"]

            if context["metric_id"] in {
                "runtime_s",
                "toffoli_count",
            }:
                self.assertEqual(
                    context["scope"],
                    "amortized_per_result",
                )
            else:
                self.assertEqual(
                    context["scope"],
                    "batch_execution",
                )

    def test_reaction_limit_qualification(self):
        flagged = [
            item
            for item in self.select("runtime_s")
            if item["assumptions"][
                "figure_reaction_limit_flag"
            ] == "asterisk"
        ]

        self.assertEqual(len(flagged), 6)

        for item in flagged:
            self.assertIn(
                item["assumptions"][
                    "code_cycle_time_microseconds"
                ],
                {"1", "10"},
            )

    def test_relative_physical_error_assumption(self):
        for observation in self.observations:
            assumptions = observation["assumptions"]

            if "hardware_platform" not in assumptions:
                continue

            self.assertIsNone(
                assumptions["physical_error_rate"]
            )

            self.assertEqual(
                assumptions[
                    "physical_error_fraction_of_threshold"
                ],
                "0.1",
            )

    def test_provenance_and_normalization(self):
        for observation in self.observations:
            self.assertEqual(
                observation["source_id"],
                "litinski_2023",
            )

            self.assertEqual(
                observation["edition_identifier"],
                "2306.08585v1",
            )

            self.assertEqual(
                observation["evidence"]["source_url"],
                "https://arxiv.org/abs/2306.08585v1",
            )

            self.assertEqual(
                observation["evidence"]["review_status"],
                "source_reviewed",
            )

            self.assertIsNone(
                observation["context"]["curve_id"]
            )

            self.assertIsNone(
                observation["context"]["execution_contract_id"]
            )

            normalize_observation(observation)

    def test_cross_model_comparability_remains_contextual(self):
        left = self.select("total_physical_qubits")[0]

        right = build_webber_observations()[0]

        decision = assess_observation_comparability(
            left,
            right,
        )

        self.assertEqual(
            decision.status,
            "contextual_only",
        )

    def test_dataset_preserves_all_four_sources(self):
        dataset = load_observations()

        stored = {
            item["observation_id"]: item
            for item in dataset["observations"]
        }

        expected = (
            build_roetteler_observations()
            + build_haner_observations()
            + build_webber_observations()
            + self.observations
        )

        for observation in expected:
            self.assertEqual(
                stored[observation["observation_id"]],
                observation,
            )


if __name__ == "__main__":
    unittest.main()
