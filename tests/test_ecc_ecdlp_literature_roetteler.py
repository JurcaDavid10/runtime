"""Regression tests for the reviewed Roetteler 2017 extraction."""

from copy import deepcopy
from fractions import Fraction
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ecc_ecdlp_literature_ingestion import (
    ingest_observations,
    merge_observations,
)

from ecc_ecdlp_literature_normalization import (
    assess_observation_comparability,
    normalize_observation,
)

from ecc_ecdlp_literature_observations import (
    build_empty_dataset,
    load_observations,
)

from ingest_ecc_ecdlp_literature_roetteler import (
    build_observations,
)


class TestRoettelerLiteratureExtraction(unittest.TestCase):

    def setUp(self):
        self.observations = build_observations()

    def test_observation_count_and_identity(self):
        self.assertEqual(len(self.observations), 21)

        self.assertEqual(
            len({
                item["observation_id"]
                for item in self.observations
            }),
            21,
        )

        self.assertEqual(
            len({
                item["scenario_id"]
                for item in self.observations
            }),
            7,
        )

    def test_verified_table2_values(self):
        expected = {
            110: (1014, 9440000000, 8660000000),
            160: (1466, 29700000000, 27300000000),
            192: (1754, 53000000000, 48600000000),
            224: (2042, 84300000000, 77300000000),
            256: (2330, 126000000000, 116000000000),
            384: (3484, 452000000000, 415000000000),
            521: (4719, 1140000000000, 1050000000000),
        }

        metric_index = {
            "logical_qubits": 0,
            "toffoli_count": 1,
            "toffoli_depth": 2,
        }

        for observation in self.observations:
            context = observation["context"]

            normalized = normalize_observation(observation)
            value = normalized["values"][0]

            actual = Fraction(
                int(value["numerator"]),
                int(value["denominator"]),
            )

            self.assertEqual(
                actual,
                expected[context["field_bits"]][
                    metric_index[context["metric_id"]]
                ],
            )

    def test_resource_value_semantics(self):
        for observation in self.observations:
            context = observation["context"]
            reported = observation["reported_value"]

            if context["metric_id"] == "logical_qubits":
                self.assertEqual(context["value_kind"], "exact")
                self.assertEqual(reported["relation"], "eq")
            else:
                self.assertEqual(context["value_kind"], "estimate")
                self.assertEqual(reported["relation"], "approx")

    def test_evidence_provenance(self):
        for observation in self.observations:
            self.assertEqual(
                observation["source_id"],
                "roetteler_2017",
            )

            self.assertEqual(
                observation["edition_identifier"],
                "1706.06752v3",
            )

            evidence = observation["evidence"]

            self.assertIn("Table 2", evidence["locator"])
            self.assertIn("page 21", evidence["locator"])

            self.assertEqual(
                evidence["review_status"],
                "source_reviewed",
            )

            self.assertIsNone(evidence["document_sha256"])

    def test_no_physical_or_inferred_curve_observations(self):
        for observation in self.observations:
            context = observation["context"]

            self.assertIn(
                context["metric_id"],
                {
                    "logical_qubits",
                    "toffoli_count",
                    "toffoli_depth",
                },
            )

            self.assertIsNone(context["curve_id"])

    def test_verified_repeat_ingestion(self):
        with TemporaryDirectory() as directory:
            destination = Path(directory) / "observations.json"

            destination.write_text(
                json.dumps(build_empty_dataset()),
                encoding="utf-8",
            )

            initial = ingest_observations(
                self.observations,
                destination,
            )

            initial_hash = hashlib.sha256(
                destination.read_bytes()
            ).hexdigest()

            repeat = ingest_observations(
                self.observations,
                destination,
            )

            repeat_hash = hashlib.sha256(
                destination.read_bytes()
            ).hexdigest()

            self.assertEqual(initial["added"], 21)
            self.assertEqual(initial["skipped"], 0)

            self.assertEqual(repeat["added"], 0)
            self.assertEqual(repeat["skipped"], 21)
            self.assertEqual(repeat["total"], 21)

            self.assertEqual(initial_hash, repeat_hash)

    def test_duplicate_incoming_batch_rejected(self):
        duplicate_batch = [
            self.observations[0],
            deepcopy(self.observations[0]),
        ]

        with self.assertRaisesRegex(ValueError, "Duplicate incoming"):
            merge_observations(
                build_empty_dataset(),
                duplicate_batch,
            )

    def test_conflicting_existing_observation_rejected(self):
        merged, _, _ = merge_observations(
            build_empty_dataset(),
            self.observations,
        )

        conflicting = deepcopy(self.observations[0])
        conflicting["notes"].append("Modified evidence")

        with self.assertRaisesRegex(ValueError, "Conflicting"):
            merge_observations(
                merged,
                [conflicting],
            )

    def test_failed_validation_preserves_existing_file(self):
        with TemporaryDirectory() as directory:
            destination = Path(directory) / "observations.json"

            destination.write_text(
                json.dumps(build_empty_dataset()),
                encoding="utf-8",
            )

            original = destination.read_bytes()

            invalid = deepcopy(self.observations[0])
            invalid["source_id"] = "unknown_source"

            with self.assertRaisesRegex(ValueError, "Unknown"):
                ingest_observations(
                    [invalid],
                    destination,
                )

            self.assertEqual(
                destination.read_bytes(),
                original,
            )

    def test_dataset_contains_reviewed_observations(self):
        dataset = load_observations()

        actual = {
            observation["observation_id"]: observation
            for observation in dataset["observations"]
        }

        for expected in self.observations:
            self.assertEqual(
                actual[expected["observation_id"]],
                expected,
            )

    def test_unknown_execution_context_remains_contextual(self):
        observation = self.observations[0]

        decision = assess_observation_comparability(
            observation,
            observation,
        )

        self.assertEqual(decision.status, "contextual_only")

        self.assertIn(
            "missing:curve_id",
            decision.reasons,
        )

        self.assertIn(
            "missing:execution_contract_id",
            decision.reasons,
        )


if __name__ == "__main__":
    unittest.main()
