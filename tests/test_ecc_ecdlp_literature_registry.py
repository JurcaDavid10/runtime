"""Validation tests for external ECDLP literature metadata."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ecc_ecdlp_literature_registry import (
    DEFAULT_REGISTRY,
    load_registry,
    registry_summary,
    validate_registry,
)


class TestLiteratureRegistry(unittest.TestCase):

    def setUp(self):
        self.registry = load_registry(DEFAULT_REGISTRY)

    def test_committed_registry_is_valid(self):

        sources = {
            source["source_id"]: source
            for source in self.registry["sources"]
        }

        self.assertTrue({
            "roetteler_2017",
            "haner_2020",
            "webber_2022",
        } <= set(sources))

        self.assertEqual(
            sources["roetteler_2017"]["arxiv_version"],
            "1706.06752v3",
        )

        self.assertEqual(
            sources["haner_2020"]["arxiv_version"],
            "2001.09580v1",
        )

        self.assertEqual(
            sources["webber_2022"]["arxiv_version"],
            "2108.12371v3",
        )

    def test_registry_summary(self):

        summary = registry_summary(self.registry)

        self.assertEqual(
            summary["source_count"],
            len(self.registry["sources"]),
        )

        self.assertEqual(
            summary["quantitative_review_pending_count"],
            summary["source_count"],
        )

    def test_duplicate_source_id_rejected(self):

        registry = deepcopy(self.registry)
        registry["sources"].append(
            deepcopy(registry["sources"][0])
        )

        with self.assertRaisesRegex(
            ValueError, "Duplicate source ID"
        ):
            validate_registry(registry)

    def test_duplicate_doi_rejected(self):

        registry = deepcopy(self.registry)

        registry["sources"][1]["publication_doi"] = (
            registry["sources"][0]["publication_doi"]
        )

        with self.assertRaisesRegex(
            ValueError, "Duplicate publication DOI"
        ):
            validate_registry(registry)

    def test_unpinned_arxiv_version_rejected(self):

        registry = deepcopy(self.registry)
        registry["sources"][0]["arxiv_version"] = "1706.06752"

        with self.assertRaisesRegex(
            ValueError, "Unpinned"
        ):
            validate_registry(registry)

    def test_mismatched_source_url_rejected(self):

        registry = deepcopy(self.registry)

        registry["sources"][0]["source_url"] = (
            "https://arxiv.org/abs/1706.06752v1"
        )

        with self.assertRaisesRegex(
            ValueError, "Source URL does not match"
        ):
            validate_registry(registry)

    def test_malformed_doi_rejected(self):

        registry = deepcopy(self.registry)
        registry["sources"][0]["publication_doi"] = "invalid"

        with self.assertRaisesRegex(
            ValueError, "Invalid publication DOI"
        ):
            validate_registry(registry)

    def test_invalid_resource_level_rejected(self):

        registry = deepcopy(self.registry)
        registry["sources"][0]["resource_levels"] = ["measured"]

        with self.assertRaisesRegex(
            ValueError, "Unsupported resource level"
        ):
            validate_registry(registry)

    def test_future_revision_rejected(self):

        registry = deepcopy(self.registry)
        registry["sources"][0]["arxiv_revision_date"] = "2099-01-01"

        with self.assertRaisesRegex(
            ValueError, "Revision postdates"
        ):
            validate_registry(registry)

    def test_unreviewed_numeric_estimates_rejected(self):

        registry = deepcopy(self.registry)
        registry["sources"][0]["logical_qubits"] = 100

        with self.assertRaisesRegex(
            ValueError, "fields mismatch"
        ):
            validate_registry(registry)

    def test_unsupported_review_status_rejected(self):

        registry = deepcopy(self.registry)
        registry["sources"][0]["quantitative_review_status"] = (
            "verified"
        )

        with self.assertRaisesRegex(
            ValueError, "Unexpected quantitative review status"
        ):
            validate_registry(registry)

    def test_duplicate_json_keys_rejected(self):

        with TemporaryDirectory() as directory:

            path = Path(directory) / "registry.json"

            path.write_text(
                '{"schema_version": 1, "schema_version": 2}',
                encoding="utf-8",
            )

            with self.assertRaisesRegex(
                ValueError, "Duplicate JSON key"
            ):
                load_registry(path)


if __name__ == "__main__":
    unittest.main()
