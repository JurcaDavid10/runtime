"""Regression tests for reviewed Häner 2020 observations."""

import unittest

from collections import Counter
from decimal import Decimal
from fractions import Fraction

from ecc_ecdlp_literature_observations import (
    load_observations,
)

from ecc_ecdlp_literature_normalization import (
    normalize_observation,
    assess_observation_comparability,
)

from ingest_ecc_ecdlp_literature_haner import (
    build_observations,
)

from ingest_ecc_ecdlp_literature_roetteler import (
    build_observations as build_roetteler_observations,
)


class TestHanerLiteratureExtraction(unittest.TestCase):

    def setUp(self):
        self.observations = build_observations()

        self.index = {
            item["observation_id"]: item
            for item in self.observations
        }

    def get_observation(self, bits, strategy, metric):
        return self.index[
            f"haner_2020_p{bits}_{strategy}_{metric}"
        ]

    def test_observation_count_and_identity(self):
        self.assertEqual(len(self.observations), 45)
        self.assertEqual(len(self.index), 45)

        scenarios = Counter(
            item["scenario_id"]
            for item in self.observations
        )

        self.assertEqual(len(scenarios), 9)

        self.assertTrue(
            all(count == 5 for count in scenarios.values())
        )

    def test_metric_coverage(self):
        counts = Counter(
            item["context"]["metric_id"]
            for item in self.observations
        )

        self.assertEqual(
            counts,
            {
                "logical_qubits": 9,
                "clifford_count": 9,
                "t_count": 9,
                "t_depth": 9,
                "circuit_depth": 9,
            },
        )

    def test_curve_coverage(self):
        counts = Counter(
            (
                item["context"]["field_bits"],
                item["context"]["curve_id"],
            )
            for item in self.observations
        )

        self.assertEqual(
            counts,
            {
                (256, "nist_p256"): 15,
                (384, "nist_p384"): 15,
                (521, "nist_p521"): 15,
            },
        )

    def test_verified_logical_qubit_values(self):
        expected = {
            (256, "low_w"): 2124,
            (256, "low_t"): 2619,
            (256, "low_d"): 2871,
            (384, "low_w"): 3151,
            (384, "low_t"): 3901,
            (384, "low_d"): 4278,
            (521, "low_w"): 4258,
            (521, "low_t"): 5273,
            (521, "low_d"): 5789,
        }

        for (bits, strategy), width in expected.items():
            observation = self.get_observation(
                bits, strategy, "logical_qubits"
            )

            self.assertEqual(
                observation["reported_value"]["values"],
                [str(width)],
            )

    def test_verified_binary_exponent_values(self):
        cases = (
            (256, "low_w", "t_count", "1.72", 32),
            (256, "low_d", "t_depth", "1.12", 24),
            (384, "low_t", "clifford_count", "1.05", 35),
            (384, "low_d", "circuit_depth", "1.48", 28),
            (521, "low_t", "t_count", "1.00", 34),
            (521, "low_d", "t_depth", "1.13", 26),
        )

        for bits, strategy, metric, coefficient, exponent in cases:
            observation = self.get_observation(
                bits, strategy, metric
            )

            reported = observation["reported_value"]

            actual = Fraction(
                Decimal(reported["values"][0])
            )

            expected = (
                Fraction(coefficient) * (2 ** exponent)
            )

            self.assertEqual(actual, expected)

            self.assertEqual(
                reported["original_text"],
                f"{coefficient} · 2^{exponent}",
            )

            self.assertEqual(
                reported["relation"],
                "approx",
            )

    def test_evidence_provenance(self):
        for observation in self.observations:
            self.assertEqual(
                observation["source_id"],
                "haner_2020",
            )

            self.assertEqual(
                observation["edition_identifier"],
                "2001.09580v1",
            )

            evidence = observation["evidence"]

            self.assertEqual(
                evidence["source_url"],
                "https://arxiv.org/abs/2001.09580v1",
            )

            self.assertIn("Table 1", evidence["locator"])
            self.assertIn("page 12", evidence["locator"])

            self.assertEqual(
                evidence["review_status"],
                "source_reviewed",
            )

            self.assertIsNone(
                evidence["document_sha256"]
            )

    def test_resource_semantics(self):
        for observation in self.observations:
            context = observation["context"]

            self.assertEqual(
                context["value_kind"],
                "estimate",
            )

            self.assertEqual(
                context["scope"],
                "single_execution",
            )

            self.assertEqual(
                context["field_type"],
                "prime",
            )

            self.assertIsNone(
                context["execution_contract_id"]
            )

            self.assertIsNone(
                observation["assumptions"][
                    "recovery_probability"
                ]
            )

            normalize_observation(observation)

    def test_lookup_extrapolation_recorded(self):
        extrapolated = [
            item
            for item in self.observations
            if item["assumptions"][
                "lookup_cost_extrapolation"
            ] == "yes"
        ]

        self.assertEqual(len(extrapolated), 30)

        for item in extrapolated:
            self.assertGreater(
                int(item["assumptions"]["window_size"]),
                18,
            )

    def test_unknown_execution_contract_contextual(self):
        left = self.get_observation(
            256, "low_w", "t_count"
        )

        right = self.get_observation(
            256, "low_t", "t_count"
        )

        decision = assess_observation_comparability(
            left,
            right,
        )

        self.assertEqual(
            decision.status,
            "contextual_only",
        )

        self.assertIn(
            "missing:execution_contract_id",
            decision.reasons,
        )

    def test_dataset_preserves_both_sources(self):
        dataset = load_observations()

        stored = {
            item["observation_id"]: item
            for item in dataset["observations"]
        }

        expected = (
            build_roetteler_observations()
            + self.observations
        )

        for observation in expected:
            self.assertEqual(
                stored[observation["observation_id"]],
                observation,
            )


if __name__ == "__main__":
    unittest.main()
