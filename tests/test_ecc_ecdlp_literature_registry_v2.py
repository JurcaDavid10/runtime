"""Validation tests for the extended literature registry."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ecc_ecdlp_literature_registry_v2 import (
    DEFAULT_LEGACY,
    load_registry_v2,
    main,
    migrate_legacy_registry,
    validate_registry_v2,
)


def synthetic_source(kind="arxiv"):
    source = {
        "source_id": "synthetic_test_source",
        "title": "Synthetic validation fixture",
        "authors": ["Synthetic Author"],
        "publication_year": 2026,
        "publication_status": "preprint",
        "publication_venue": None,
        "publication_doi": None,
        "edition": {
            "kind": "arxiv",
            "identifier": "2601.99999v1",
            "revision_date": "2026-01-15",
            "url": "https://arxiv.org/abs/2601.99999v1",
        },
        "resource_levels": ["logical"],
        "study_scope": "Synthetic schema validation",
        "quantitative_review_status": "pending",
        "superseded_arxiv_ids": [],
    }

    if kind == "publisher":
        doi = "10.9999/synthetic.test"

        source["publication_status"] = "published"
        source["publication_venue"] = "Synthetic Venue"
        source["publication_doi"] = doi
        source["edition"] = {
            "kind": "publisher",
            "identifier": doi,
            "revision_date": None,
            "url": f"https://doi.org/{doi}",
        }

    return source


class TestLiteratureRegistryV2(unittest.TestCase):

    def setUp(self):
        self.registry = migrate_legacy_registry()

    def add_source(self, source=None):
        source = synthetic_source() if source is None else source
        self.registry["sources"].append(source)

        return source

    def test_committed_registry_valid(self):
        registry = load_registry_v2()

        self.assertEqual(registry["schema_version"], 2)

        registered = {
            source["source_id"]
            for source in registry["sources"]
        }

        self.assertTrue({
            "roetteler_2017",
            "haner_2020",
            "webber_2022",
        } <= registered)

    def test_migration_valid(self):
        validate_registry_v2(self.registry)
        self.assertEqual(len(self.registry["sources"]), 3)

    def test_migration_deterministic(self):
        self.assertEqual(
            self.registry,
            migrate_legacy_registry(),
        )

    def test_legacy_fingerprint_preserved(self):
        self.assertEqual(
            self.registry["legacy_registry_sha256"],
            "82a5db3c87302500f2b9db2384381d988ac6faba43df66b99a7810591f76ecb4",
        )

    def test_preprint_without_publication_doi(self):
        self.add_source()
        validate_registry_v2(self.registry)

    def test_publisher_without_arxiv(self):
        self.add_source(synthetic_source("publisher"))
        validate_registry_v2(self.registry)

    def test_multiple_resource_levels(self):
        source = self.add_source()
        source["resource_levels"] = ["logical", "physical"]

        validate_registry_v2(self.registry)

    def test_duplicate_source_identifier(self):
        source = self.add_source()
        self.add_source(deepcopy(source))

        with self.assertRaisesRegex(ValueError, "Duplicate source"):
            validate_registry_v2(self.registry)

    def test_duplicate_publication_doi(self):
        source = self.add_source(synthetic_source("publisher"))

        duplicate = deepcopy(source)
        duplicate["source_id"] = "duplicate_doi_fixture"
        self.add_source(duplicate)

        with self.assertRaisesRegex(ValueError, "Duplicate publication"):
            validate_registry_v2(self.registry)

    def test_duplicate_arxiv_work(self):
        source = self.add_source()

        duplicate = deepcopy(source)
        duplicate["source_id"] = "duplicate_arxiv_fixture"
        duplicate["edition"]["identifier"] = "2601.99999v2"
        duplicate["edition"]["url"] = (
            "https://arxiv.org/abs/2601.99999v2"
        )

        self.add_source(duplicate)

        with self.assertRaisesRegex(ValueError, "Duplicate arXiv"):
            validate_registry_v2(self.registry)

    def test_unpinned_arxiv_edition(self):
        source = self.add_source()
        source["edition"]["identifier"] = "2601.99999"

        with self.assertRaisesRegex(ValueError, "Unpinned arXiv"):
            validate_registry_v2(self.registry)

    def test_future_revision_date(self):
        source = self.add_source()
        source["edition"]["revision_date"] = "2099-01-01"

        with self.assertRaisesRegex(ValueError, "Future arXiv"):
            validate_registry_v2(self.registry)

    def test_mismatched_arxiv_url(self):
        source = self.add_source()
        source["edition"]["url"] = "https://example.com"

        with self.assertRaisesRegex(ValueError, "Mismatched arXiv"):
            validate_registry_v2(self.registry)

    def test_preprint_cannot_claim_publication_doi(self):
        source = self.add_source()
        source["publication_doi"] = "10.9999/synthetic.test"

        with self.assertRaisesRegex(ValueError, "Preprint must not"):
            validate_registry_v2(self.registry)

    def test_publisher_doi_mismatch(self):
        source = self.add_source(synthetic_source("publisher"))
        source["edition"]["identifier"] = "10.9999/other"

        with self.assertRaisesRegex(ValueError, "DOI mismatch"):
            validate_registry_v2(self.registry)

    def test_superseded_work_preserved_as_metadata(self):
        source = self.add_source()
        source["superseded_arxiv_ids"] = ["2601.99998"]

        validate_registry_v2(self.registry)

    def test_superseded_work_cannot_be_registered(self):
        source = self.add_source()
        source["superseded_arxiv_ids"] = ["2601.99998"]

        earlier = synthetic_source()
        earlier["source_id"] = "superseded_fixture"
        earlier["edition"]["identifier"] = "2601.99998v1"
        earlier["edition"]["url"] = (
            "https://arxiv.org/abs/2601.99998v1"
        )

        self.add_source(earlier)

        with self.assertRaisesRegex(ValueError, "Superseded arXiv"):
            validate_registry_v2(self.registry)

    def test_legacy_fingerprint_mismatch(self):
        self.registry["legacy_registry_sha256"] = "0" * 64

        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            validate_registry_v2(self.registry)

    def test_missing_legacy_source(self):
        self.registry["sources"].pop()

        with self.assertRaisesRegex(ValueError, "Missing or modified"):
            validate_registry_v2(self.registry)

    def test_modified_legacy_source(self):
        self.registry["sources"][0]["title"] = "Modified title"

        with self.assertRaisesRegex(ValueError, "Missing or modified"):
            validate_registry_v2(self.registry)

    def test_quantitative_fields_not_yet_admitted(self):
        source = self.add_source()
        source["estimated_gate_count"] = 100

        with self.assertRaisesRegex(ValueError, "Invalid fields"):
            validate_registry_v2(self.registry)

    def test_duplicate_json_keys_rejected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "registry.json"

            path.write_text(
                '{"schema_version": 2, "schema_version": 2}',
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "Duplicate JSON"):
                load_registry_v2(path)

    def test_initialization_does_not_overwrite(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "registry.json"
            path.write_text("existing content", encoding="utf-8")

            with self.assertRaises(FileExistsError):
                main([
                    "--initialize",
                    "--registry", str(path),
                    "--legacy", str(DEFAULT_LEGACY),
                ])

            self.assertEqual(
                path.read_text(encoding="utf-8"),
                "existing content",
            )


if __name__ == "__main__":
    unittest.main()
