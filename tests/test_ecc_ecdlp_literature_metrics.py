"""Tests for literature metric definitions and comparison eligibility."""

from dataclasses import replace
import unittest

from ecc_ecdlp_literature_metrics import (
    METRIC_DEFINITIONS,
    ComparisonContext,
    assess_comparability,
)


def logical_context(**changes):
    context = ComparisonContext(
        metric_id="t_count",
        definition_id="reviewed_t_count_v1",
        value_kind="exact",
        scope="single_execution",
        workload_id="ecdlp",
        field_type="prime",
        field_bits=256,
        curve_id="synthetic_curve_a",
        execution_contract_id="reviewed_execution_v1",
        gate_basis_id="clifford_t_v1",
    )

    return replace(context, **changes)


def physical_context(**changes):
    context = ComparisonContext(
        metric_id="runtime_s",
        definition_id="reviewed_runtime_v1",
        value_kind="estimate",
        scope="single_execution",
        workload_id="ecdlp",
        field_type="prime",
        field_bits=256,
        curve_id="synthetic_curve_a",
        execution_contract_id="reviewed_execution_v1",
        physical_assumption_id="reviewed_hardware_v1",
    )

    return replace(context, **changes)


class TestLiteratureMetrics(unittest.TestCase):

    def test_metric_catalog(self):
        self.assertEqual(len(METRIC_DEFINITIONS), 13)

        self.assertEqual(
            sum(
                item.resource_level == "logical"
                for item in METRIC_DEFINITIONS.values()
            ),
            9,
        )

        self.assertEqual(
            METRIC_DEFINITIONS["runtime_s"].canonical_unit,
            "seconds",
        )

    def test_equal_known_contexts_are_comparable(self):
        result = assess_comparability(
            logical_context(),
            logical_context(),
        )

        self.assertTrue(result.direct_comparison_allowed)
        self.assertEqual(result.status, "comparable")
        self.assertEqual(result.reasons, ())

    def test_t_count_and_toffoli_count_incompatible(self):
        result = assess_comparability(
            logical_context(),
            logical_context(metric_id="toffoli_count"),
        )

        self.assertEqual(result.status, "incompatible")
        self.assertFalse(result.direct_comparison_allowed)

    def test_logical_and_physical_qubits_incompatible(self):
        result = assess_comparability(
            logical_context(metric_id="logical_qubits"),
            physical_context(metric_id="total_physical_qubits"),
        )

        self.assertEqual(result.status, "incompatible")

    def test_t_depth_and_circuit_depth_incompatible(self):
        result = assess_comparability(
            logical_context(metric_id="t_depth"),
            logical_context(metric_id="circuit_depth"),
        )

        self.assertEqual(result.status, "incompatible")

    def test_different_field_widths(self):
        result = assess_comparability(
            logical_context(field_bits=5),
            logical_context(field_bits=256),
        )

        self.assertEqual(result.status, "contextual_only")
        self.assertIn("different:field_bits", result.reasons)

    def test_different_curves(self):
        result = assess_comparability(
            logical_context(),
            logical_context(curve_id="synthetic_curve_b"),
        )

        self.assertIn("different:curve_id", result.reasons)
        self.assertFalse(result.direct_comparison_allowed)

    def test_different_counting_definitions(self):
        result = assess_comparability(
            logical_context(),
            logical_context(definition_id="alternative_definition"),
        )

        self.assertIn("different:definition_id", result.reasons)

    def test_exact_and_upper_bound_are_contextual(self):
        result = assess_comparability(
            logical_context(),
            logical_context(value_kind="upper_bound"),
        )

        self.assertEqual(result.status, "contextual_only")
        self.assertIn("different:value_kind", result.reasons)

    def test_unknown_metadata_is_not_equivalence(self):
        unknown = logical_context(curve_id=None)

        result = assess_comparability(unknown, unknown)

        self.assertEqual(result.status, "contextual_only")
        self.assertIn("missing:curve_id", result.reasons)

    def test_unknown_gate_basis(self):
        result = assess_comparability(
            logical_context(),
            logical_context(gate_basis_id=None),
        )

        self.assertIn("missing:gate_basis_id", result.reasons)

    def test_different_execution_contracts(self):
        result = assess_comparability(
            logical_context(),
            logical_context(
                execution_contract_id="different_execution"
            ),
        )

        self.assertIn(
            "different:execution_contract_id",
            result.reasons,
        )

    def test_component_vs_complete_execution(self):
        result = assess_comparability(
            logical_context(),
            logical_context(
                scope="component",
                component_id="point_addition",
            ),
        )

        self.assertEqual(result.status, "contextual_only")
        self.assertIn("different:scope", result.reasons)

    def test_physical_assumptions_match(self):
        result = assess_comparability(
            physical_context(),
            physical_context(),
        )

        self.assertTrue(result.direct_comparison_allowed)

    def test_physical_assumptions_differ(self):
        result = assess_comparability(
            physical_context(),
            physical_context(
                physical_assumption_id="alternative_hardware"
            ),
        )

        self.assertEqual(result.status, "contextual_only")
        self.assertIn(
            "different:physical_assumption_id",
            result.reasons,
        )

    def test_physical_assumptions_missing(self):
        result = assess_comparability(
            physical_context(),
            physical_context(physical_assumption_id=None),
        )

        self.assertIn(
            "missing:physical_assumption_id",
            result.reasons,
        )

    def test_single_execution_vs_expected_recovery(self):
        result = assess_comparability(
            physical_context(),
            physical_context(
                scope="expected_recovery",
                recovery_model_id="reviewed_recovery_v1",
            ),
        )

        self.assertIn("different:scope", result.reasons)
        self.assertFalse(result.direct_comparison_allowed)

    def test_target_confidence_mismatch(self):
        left = physical_context(
            scope="target_confidence_recovery",
            recovery_model_id="reviewed_recovery_v1",
            target_confidence=0.95,
        )

        right = replace(left, target_confidence=0.99)

        result = assess_comparability(left, right)

        self.assertIn(
            "different:target_confidence",
            result.reasons,
        )

    def test_missing_recovery_model(self):
        context = physical_context(
            scope="expected_recovery",
        )

        result = assess_comparability(context, context)

        self.assertIn("missing:recovery_model_id", result.reasons)

    def test_unknown_metric_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown metric"):
            logical_context(metric_id="unsupported_metric")

    def test_invalid_field_width_rejected(self):
        for value in (0, -1, True, 2.5):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "field width"):
                    logical_context(field_bits=value)

    def test_invalid_confidence_rejected(self):
        for value in (0, -0.5, 1.1, True, float("nan")):
            with self.subTest(value=value):
                with self.assertRaisesRegex(
                    ValueError, "Invalid target confidence"
                ):
                    physical_context(
                        scope="target_confidence_recovery",
                        target_confidence=value,
                    )

    def test_confidence_requires_correct_scope(self):
        with self.assertRaisesRegex(
            ValueError, "Target confidence requires"
        ):
            physical_context(target_confidence=0.99)

    def test_physical_assumptions_invalid_for_logical_metric(self):
        with self.assertRaisesRegex(
            ValueError, "Physical assumptions require"
        ):
            logical_context(
                physical_assumption_id="hardware_v1"
            )


if __name__ == "__main__":
    unittest.main()
