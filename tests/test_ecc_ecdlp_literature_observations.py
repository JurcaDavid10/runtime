"""Tests for source-linked ECDLP literature observations."""

from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ecc_ecdlp_literature_metrics import ComparisonContext

from ecc_ecdlp_literature_observations import (
    build_empty_dataset,
    load_observations,
    main,
    parse_decimal,
    validate_dataset,
)


def synthetic_observation():
    return {
        "observation_id": "synthetic_observation_1",
        "source_id": "roetteler_2017",
        "edition_identifier": "1706.06752v3",
        "scenario_id": "synthetic_scenario",
        "context": asdict(ComparisonContext(
            metric_id="logical_qubits",
            definition_id="synthetic_definition",
            value_kind="exact",
            scope="single_execution",
            workload_id="ecdlp",
            field_type="prime",
            field_bits=256,
            curve_id="synthetic_curve",
            execution_contract_id="synthetic_execution",
        )),
        "reported_value": {
            "original_text": "1234",
            "source_unit_label": "logical qubits",
            "unit": "qubits",
            "relation": "eq",
            "values": ["1234"],
        },
        "evidence": {
            "source_url": (
                "https://arxiv.org/abs/1706.06752v3"
            ),
            "locator": "Synthetic test fixture; not source evidence",
            "document_url": None,
            "document_sha256": None,
            "review_status": "pending",
            "reviewed_on": None,
        },
        "assumptions": {
            "test_only": "Synthetic fixture",
        },
        "notes": [],
    }


class TestLiteratureObservations(unittest.TestCase):

    def setUp(self):
        self.dataset = build_empty_dataset()
        self.observation = synthetic_observation()

        self.dataset["observations"].append(self.observation)

    def test_initialized_dataset_valid(self):
        dataset = load_observations()
        self.assertEqual(dataset["schema_version"], 1)

    def test_empty_dataset_valid(self):
        validate_dataset(build_empty_dataset())

    def test_valid_synthetic_observation(self):
        validate_dataset(self.dataset)

    def test_decimal_precision_preserved(self):
        self.assertEqual(
            parse_decimal("123456789012345678901234567890"),
            Decimal("123456789012345678901234567890"),
        )

        self.assertEqual(
            parse_decimal("1.234567890123456789e12"),
            Decimal("1234567890123.456789"),
        )

    def test_invalid_decimal_values(self):
        for value in (
            -1, 1.5, True, "-1", "NaN", "Infinity",
            "1,000", "", None,
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_decimal(value)

    def test_unknown_source_rejected(self):
        self.observation["source_id"] = "unknown_source"

        with self.assertRaisesRegex(ValueError, "Unknown observation"):
            validate_dataset(self.dataset)

    def test_wrong_edition_rejected(self):
        self.observation["edition_identifier"] = "1706.06752v1"

        with self.assertRaisesRegex(ValueError, "edition"):
            validate_dataset(self.dataset)

    def test_registry_hash_mismatch(self):
        self.dataset["registry_sha256"] = "0" * 64

        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            validate_dataset(self.dataset)

    def test_incompatible_resource_unit(self):
        self.observation["reported_value"]["unit"] = "seconds"

        with self.assertRaisesRegex(ValueError, "Incompatible"):
            validate_dataset(self.dataset)

    def test_unregistered_resource_level(self):
        self.observation["context"]["metric_id"] = "runtime_s"

        with self.assertRaisesRegex(ValueError, "Metric level"):
            validate_dataset(self.dataset)

    def test_fractional_exact_count(self):
        self.observation["reported_value"]["values"] = ["12.5"]

        with self.assertRaisesRegex(ValueError, "integer"):
            validate_dataset(self.dataset)

    def test_strict_upper_bound_accepted(self):
        self.observation["context"]["value_kind"] = "upper_bound"
        self.observation["reported_value"]["relation"] = "lt"

        validate_dataset(self.dataset)

    def test_upper_bound_cannot_be_equality(self):
        self.observation["context"]["value_kind"] = "upper_bound"

        with self.assertRaisesRegex(ValueError, "relation conflicts"):
            validate_dataset(self.dataset)

    def test_valid_interval(self):
        self.observation["context"]["value_kind"] = "interval"

        self.observation["reported_value"].update({
            "original_text": "[100, 200]",
            "relation": "closed_interval",
            "values": ["100", "200"],
        })

        validate_dataset(self.dataset)

    def test_reversed_interval_rejected(self):
        self.observation["context"]["value_kind"] = "interval"

        self.observation["reported_value"].update({
            "relation": "closed_interval",
            "values": ["200", "100"],
        })

        with self.assertRaisesRegex(ValueError, "strictly ordered"):
            validate_dataset(self.dataset)

    def test_duplicate_observation_id(self):
        self.dataset["observations"].append(
            deepcopy(self.observation)
        )

        with self.assertRaisesRegex(ValueError, "Duplicate observation"):
            validate_dataset(self.dataset)

    def test_duplicate_scenario_metric(self):
        duplicate = deepcopy(self.observation)
        duplicate["observation_id"] = "synthetic_observation_2"

        self.dataset["observations"].append(duplicate)

        with self.assertRaisesRegex(ValueError, "Duplicate scenario"):
            validate_dataset(self.dataset)

    def test_wrong_evidence_url(self):
        self.observation["evidence"]["source_url"] = (
            "https://arxiv.org/abs/1706.06752v1"
        )

        with self.assertRaisesRegex(ValueError, "Evidence URL"):
            validate_dataset(self.dataset)

    def test_empty_evidence_locator(self):
        self.observation["evidence"]["locator"] = ""

        with self.assertRaisesRegex(ValueError, "evidence locator"):
            validate_dataset(self.dataset)

    def test_document_hash_requires_url(self):
        self.observation["evidence"]["document_sha256"] = "a" * 64

        with self.assertRaisesRegex(ValueError, "requires document URL"):
            validate_dataset(self.dataset)

    def test_malformed_document_hash(self):
        self.observation["evidence"].update({
            "document_url": "https://arxiv.org/pdf/1706.06752v3",
            "document_sha256": "invalid",
        })

        with self.assertRaisesRegex(ValueError, "Invalid document SHA"):
            validate_dataset(self.dataset)

    def test_review_date_predates_source(self):
        self.observation["evidence"].update({
            "review_status": "source_reviewed",
            "reviewed_on": "2017-01-01",
        })

        with self.assertRaisesRegex(ValueError, "predates"):
            validate_dataset(self.dataset)

    def test_pending_evidence_cannot_have_review_date(self):
        self.observation["evidence"]["reviewed_on"] = "2026-12-27"

        with self.assertRaisesRegex(ValueError, "Pending evidence"):
            validate_dataset(self.dataset)

    def test_unknown_context_remains_representable(self):
        self.observation["context"]["curve_id"] = None
        self.observation["context"]["execution_contract_id"] = None

        validate_dataset(self.dataset)

    def test_unknown_assumptions_remain_representable(self):
        self.observation["assumptions"]["physical_error_rate"] = None

        validate_dataset(self.dataset)

    def test_initialization_does_not_overwrite(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "observations.json"

            path.write_text("existing data", encoding="utf-8")

            with self.assertRaises(FileExistsError):
                main([
                    "--initialize",
                    "--observations", str(path),
                ])

            self.assertEqual(
                path.read_text(encoding="utf-8"),
                "existing data",
            )


if __name__ == "__main__":
    unittest.main()
