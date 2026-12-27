"""Regression tests for reviewed Webber 2022 physical estimates."""

import unittest

from decimal import Decimal

from ecc_ecdlp_literature_observations import (
    load_observations,
)

from ecc_ecdlp_literature_normalization import (
    normalize_observation,
    assess_observation_comparability,
)

from ingest_ecc_ecdlp_literature_webber import (
    build_observations,
)

from ingest_ecc_ecdlp_literature_roetteler import (
    build_observations as build_roetteler_observations,
)

from ingest_ecc_ecdlp_literature_haner import (
    build_observations as build_haner_observations,
)


class TestWebberLiteratureExtraction(unittest.TestCase):

    def setUp(self):
        self.observations = build_observations()

        self.index = {
            item["scenario_id"]: item
            for item in self.observations
        }

    def get_observation(self, suffix):
        return self.index[f"webber_2022_{suffix}"]

    def test_observation_count_and_identity(self):
        self.assertEqual(len(self.observations), 4)
        self.assertEqual(len(self.index), 4)

        identifiers = {
            item["observation_id"]
            for item in self.observations
        }

        self.assertEqual(len(identifiers), 4)

    def test_verified_physical_qubit_values(self):
        expected = {
            "ten_minutes_p1e3": 1900000000,
            "one_hour_p1e3": 317000000,
            "one_day_p1e3": 13000000,
            "one_hour_p1e4": 33000000,
        }

        for suffix, value in expected.items():
            observation = self.get_observation(suffix)

            self.assertEqual(
                Decimal(
                    observation["reported_value"]["values"][0]
                ),
                Decimal(value),
            )

            self.assertEqual(
                observation["reported_value"]["relation"],
                "approx",
            )

    def test_runtime_constraints(self):
        expected = {
            "ten_minutes_p1e3": "600",
            "one_hour_p1e3": "3600",
            "one_day_p1e3": "86400",
            "one_hour_p1e4": "3600",
        }

        for suffix, seconds in expected.items():
            observation = self.get_observation(suffix)

            assumptions = observation["assumptions"]

            self.assertEqual(
                assumptions["maximum_runtime_seconds"],
                seconds,
            )

            self.assertEqual(
                assumptions["runtime_semantics"],
                "maximum_runtime_constraint",
            )

        self.assertTrue(
            all(
                item["context"]["metric_id"]
                == "total_physical_qubits"
                for item in self.observations
            )
        )

    def test_hardware_error_rate_sensitivity(self):
        for suffix in (
            "ten_minutes_p1e3",
            "one_hour_p1e3",
            "one_day_p1e3",
        ):
            self.assertEqual(
                self.get_observation(suffix)["assumptions"][
                    "physical_error_rate"
                ],
                "1e-3",
            )

        self.assertEqual(
            self.get_observation("one_hour_p1e4")[
                "assumptions"
            ]["physical_error_rate"],
            "1e-4",
        )

    def test_model_assumptions(self):
        for observation in self.observations:
            assumptions = observation["assumptions"]

            self.assertEqual(
                assumptions["error_correction_code"],
                "surface_code",
            )

            self.assertEqual(
                assumptions["factory_model"],
                "autoccz",
            )

            self.assertEqual(
                assumptions["code_cycle_time_microseconds"],
                "1",
            )

            self.assertEqual(
                assumptions["reaction_time_model"],
                "code_cycle_time / 4 + 10 microseconds",
            )

            self.assertEqual(
                assumptions["reported_output_error"],
                "approximately 0.06",
            )

    def test_logical_input_provenance(self):
        for observation in self.observations:
            assumptions = observation["assumptions"]

            self.assertEqual(
                assumptions["logical_resource_source"],
                "haner_2020",
            )

            self.assertEqual(
                assumptions["logical_resource_reference"],
                "haner_2020_p256_low_d",
            )

            self.assertEqual(
                assumptions["input_logical_qubits"],
                "2871",
            )

            self.assertEqual(
                assumptions["input_t_count"],
                "5.76e9",
            )

            self.assertEqual(
                assumptions["input_measurement_depth"],
                "1.88e7",
            )

    def test_evidence_provenance(self):
        for observation in self.observations:
            self.assertEqual(
                observation["source_id"],
                "webber_2022",
            )

            self.assertEqual(
                observation["edition_identifier"],
                "2108.12371v3",
            )

            evidence = observation["evidence"]

            self.assertEqual(
                evidence["source_url"],
                "https://arxiv.org/abs/2108.12371v3",
            )

            self.assertIn(
                "Section 3.2",
                evidence["locator"],
            )

            self.assertIn(
                "Figure 2",
                evidence["locator"],
            )

            self.assertEqual(
                evidence["review_status"],
                "source_reviewed",
            )

            self.assertIsNone(
                evidence["document_sha256"]
            )

    def test_no_inferred_recovery_or_curve(self):
        for observation in self.observations:
            context = observation["context"]

            self.assertIsNone(context["curve_id"])

            self.assertIsNone(
                context["execution_contract_id"]
            )

            self.assertIsNone(
                observation["assumptions"][
                    "recovery_probability"
                ]
            )

            self.assertEqual(
                context["value_kind"],
                "estimate",
            )

            self.assertEqual(
                context["scope"],
                "single_execution",
            )

            normalize_observation(observation)

    def test_differing_physical_assumptions_contextual(self):
        left = self.get_observation("one_hour_p1e3")
        right = self.get_observation("one_hour_p1e4")

        decision = assess_observation_comparability(
            left,
            right,
        )

        self.assertEqual(
            decision.status,
            "contextual_only",
        )

        self.assertNotEqual(
            left["context"]["physical_assumption_id"],
            right["context"]["physical_assumption_id"],
        )

    def test_dataset_preserves_all_three_sources(self):
        dataset = load_observations()

        stored = {
            item["observation_id"]: item
            for item in dataset["observations"]
        }

        expected = (
            build_roetteler_observations()
            + build_haner_observations()
            + self.observations
        )

        for observation in expected:
            self.assertEqual(
                stored[observation["observation_id"]],
                observation,
            )


if __name__ == "__main__":
    unittest.main()
