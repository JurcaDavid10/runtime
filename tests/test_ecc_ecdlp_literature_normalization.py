"""Tests for exact normalization and comparison eligibility."""

from copy import deepcopy
from dataclasses import asdict
from fractions import Fraction
import unittest

from ecc_ecdlp_literature_metrics import (
    METRIC_DEFINITIONS,
    ComparisonContext,
)

from ecc_ecdlp_literature_normalization import (
    assess_observation_comparability,
    normalize_observation,
)


def physical_observation(
    metric_id="runtime_s",
    unit="seconds",
    value="1",
    scope="single_execution",
):
    return {
        "observation_id": "synthetic_observation",
        "source_id": "webber_2022",
        "edition_identifier": "2108.12371v3",
        "scenario_id": "synthetic_scenario",
        "context": asdict(ComparisonContext(
            metric_id=metric_id,
            definition_id="synthetic_metric_definition",
            value_kind="estimate",
            scope=scope,
            workload_id="ecdlp",
            field_type="prime",
            field_bits=256,
            curve_id="synthetic_curve",
            execution_contract_id="synthetic_execution",
            physical_assumption_id="synthetic_hardware",
        )),
        "reported_value": {
            "original_text": value,
            "source_unit_label": unit,
            "unit": unit,
            "relation": "approx",
            "values": [value],
        },
        "evidence": {
            "source_url": (
                "https://arxiv.org/abs/2108.12371v3"
            ),
            "locator": "Synthetic test fixture only",
            "document_url": None,
            "document_sha256": None,
            "review_status": "source_reviewed",
            "reviewed_on": "2026-12-27",
        },
        "assumptions": {},
        "notes": [],
    }


def fraction_value(normalized, index=0):
    value = normalized["values"][index]

    return Fraction(
        int(value["numerator"]),
        int(value["denominator"]),
    )


class TestLiteratureNormalization(unittest.TestCase):

    def test_extended_metric_catalog(self):
        self.assertEqual(len(METRIC_DEFINITIONS), 13)
        self.assertEqual(
            METRIC_DEFINITIONS[
                "result_throughput"
            ].canonical_unit,
            "results_per_second",
        )

    def test_hour_to_seconds(self):
        observation = physical_observation(
            unit="hours", value="1.5"
        )

        result = normalize_observation(observation)

        self.assertEqual(fraction_value(result), 5400)
        self.assertEqual(result["canonical_unit"], "seconds")

    def test_microseconds_to_seconds(self):
        observation = physical_observation(
            unit="microseconds", value="0.5"
        )

        result = normalize_observation(observation)

        self.assertEqual(
            fraction_value(result),
            Fraction(1, 2_000_000),
        )

    def test_qubit_hours_to_qubit_seconds(self):
        observation = physical_observation(
            metric_id="physical_qubit_seconds",
            unit="qubit_hours",
            value="2.5",
        )

        result = normalize_observation(observation)

        self.assertEqual(fraction_value(result), 9000)

    def test_throughput_fraction_preserved(self):
        observation = physical_observation(
            metric_id="result_throughput",
            unit="results_per_minute",
            value="1",
            scope="steady_state_throughput",
        )

        result = normalize_observation(observation)

        self.assertEqual(
            fraction_value(result),
            Fraction(1, 60),
        )

    def test_large_decimal_no_rounding(self):
        value = "123456789012345678901234567890"

        observation = physical_observation(
            unit="hours",
            value=value,
        )

        result = normalize_observation(observation)

        self.assertEqual(
            fraction_value(result),
            Fraction(value) * 3600,
        )

    def test_interval_normalization(self):
        observation = physical_observation(unit="minutes")
        observation["context"]["value_kind"] = "interval"

        observation["reported_value"].update({
            "original_text": "[1, 2]",
            "relation": "closed_interval",
            "values": ["1", "2"],
        })

        result = normalize_observation(observation)

        self.assertEqual(fraction_value(result, 0), 60)
        self.assertEqual(fraction_value(result, 1), 120)
        self.assertEqual(result["relation"], "closed_interval")

    def test_strict_bound_preserved(self):
        observation = physical_observation(unit="minutes")
        observation["context"]["value_kind"] = "upper_bound"
        observation["reported_value"]["relation"] = "lt"

        result = normalize_observation(observation)

        self.assertEqual(result["relation"], "lt")
        self.assertEqual(result["value_kind"], "upper_bound")

    def test_incompatible_unit_prevents_conversion(self):
        observation = physical_observation(
            unit="results_per_second"
        )

        with self.assertRaisesRegex(ValueError, "Incompatible"):
            normalize_observation(observation)

    def test_throughput_requires_correct_scope(self):
        with self.assertRaisesRegex(ValueError, "Throughput metric"):
            physical_observation(
                metric_id="result_throughput",
                scope="single_execution",
            )

    def test_latency_cannot_use_throughput_scope(self):
        with self.assertRaisesRegex(ValueError, "Throughput scope"):
            physical_observation(
                scope="steady_state_throughput"
            )

    def test_amortized_qubits_rejected(self):
        with self.assertRaisesRegex(ValueError, "amortized"):
            physical_observation(
                metric_id="total_physical_qubits",
                unit="qubits",
                scope="amortized_per_result",
            )

    def test_fixed_execution_count_validation(self):
        observation = physical_observation(
            scope="fixed_execution_budget"
        )

        observation["assumptions"]["execution_count"] = "0"

        with self.assertRaisesRegex(ValueError, "execution count"):
            normalize_observation(observation)

    def test_reviewed_equivalent_units_comparable(self):
        left = physical_observation(
            unit="minutes", value="1"
        )

        right = physical_observation(
            unit="seconds", value="60"
        )

        decision = assess_observation_comparability(left, right)

        self.assertTrue(decision.direct_comparison_allowed)

    def test_pending_evidence_blocks_direct_comparison(self):
        left = physical_observation()
        right = deepcopy(left)

        right["evidence"]["review_status"] = "pending"
        right["evidence"]["reviewed_on"] = None

        decision = assess_observation_comparability(left, right)

        self.assertEqual(decision.status, "contextual_only")
        self.assertIn("unreviewed:right", decision.reasons)

    def test_different_bound_relations_contextual(self):
        left = physical_observation()
        right = physical_observation()

        for observation in (left, right):
            observation["context"]["value_kind"] = "upper_bound"

        left["reported_value"]["relation"] = "lt"
        right["reported_value"]["relation"] = "le"

        decision = assess_observation_comparability(left, right)

        self.assertIn(
            "different:resource_relation",
            decision.reasons,
        )

    def test_single_vs_fixed_budget_contextual(self):
        left = physical_observation()

        right = physical_observation(
            scope="fixed_execution_budget"
        )

        right["assumptions"]["execution_count"] = "5"

        decision = assess_observation_comparability(left, right)

        self.assertIn("different:scope", decision.reasons)

    def test_different_execution_counts_contextual(self):
        left = physical_observation(
            scope="fixed_execution_budget"
        )

        right = deepcopy(left)

        left["assumptions"]["execution_count"] = "5"
        right["assumptions"]["execution_count"] = "10"

        decision = assess_observation_comparability(left, right)

        self.assertIn(
            "different:assumptions.execution_count",
            decision.reasons,
        )

    def test_missing_amortization_basis(self):
        left = physical_observation(
            scope="amortized_per_result"
        )

        right = deepcopy(left)

        decision = assess_observation_comparability(left, right)

        self.assertIn(
            "missing:assumptions.amortization_basis",
            decision.reasons,
        )

    def test_batch_policy_difference(self):
        left = physical_observation(scope="batch_execution")
        right = deepcopy(left)

        left["assumptions"] = {
            "batch_instance_count": "10",
            "batch_execution_policy": "serial",
        }

        right["assumptions"] = {
            "batch_instance_count": "10",
            "batch_execution_policy": "parallel",
        }

        decision = assess_observation_comparability(left, right)

        self.assertIn(
            "different:assumptions.batch_execution_policy",
            decision.reasons,
        )

    def test_runtime_and_throughput_incompatible(self):
        left = physical_observation()

        right = physical_observation(
            metric_id="result_throughput",
            unit="results_per_second",
            scope="steady_state_throughput",
        )

        decision = assess_observation_comparability(left, right)

        self.assertEqual(decision.status, "incompatible")

    def test_normalization_does_not_modify_original(self):
        observation = physical_observation(unit="hours")
        original = deepcopy(observation)

        normalize_observation(observation)

        self.assertEqual(observation, original)

    def test_normalization_precision_policy(self):
        observation = physical_observation(value="1e1001")

        with self.assertRaisesRegex(ValueError, "precision policy"):
            normalize_observation(observation)

    def test_matched_throughput_context_comparable(self):
        left = physical_observation(
            metric_id="result_throughput",
            unit="results_per_hour",
            scope="steady_state_throughput",
        )

        left["assumptions"] = {
            "throughput_basis": "synthetic_steady_state",
            "result_definition": "synthetic_verified_result",
        }

        right = deepcopy(left)

        decision = assess_observation_comparability(left, right)

        self.assertTrue(decision.direct_comparison_allowed)

    def test_unknown_curve_remains_contextual(self):
        left = physical_observation()
        right = deepcopy(left)

        left["context"]["curve_id"] = None
        right["context"]["curve_id"] = None

        decision = assess_observation_comparability(left, right)

        self.assertIn("missing:curve_id", decision.reasons)


if __name__ == "__main__":
    unittest.main()
