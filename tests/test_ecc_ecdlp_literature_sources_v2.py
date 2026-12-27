"""Regression tests for the extended literature source dataset."""

import unittest

from ecc_ecdlp_literature_registry_v2 import load_registry_v2


class TestLiteratureSourcesV2(unittest.TestCase):

    def setUp(self):
        registry = load_registry_v2()

        self.sources = {
            source["source_id"]: source
            for source in registry["sources"]
        }

    def test_registered_source_editions(self):
        expected = {
            "litinski_2023": "2306.08585v1",
            "garn_kan_2025": "2503.02984v2",
            "babbush_2026": "2603.28846v2",
            "chevignard_2026": "10.1007/978-3-032-25291-3_13",
            "schrottenloher_2026": "2606.02235v1",
            "luo_2026": "2607.13816v3",
        }

        for source_id, identifier in expected.items():
            self.assertEqual(
                self.sources[source_id]["edition"]["identifier"],
                identifier,
            )

    def test_publication_metadata(self):
        expected_dois = {
            "garn_kan_2025": "10.1109/TQE.2025.3586541",
            "babbush_2026": "10.1103/j3xf-bw18",
            "chevignard_2026": "10.1007/978-3-032-25291-3_13",
        }

        for source_id, doi in expected_dois.items():
            source = self.sources[source_id]

            self.assertEqual(source["publication_status"], "published")
            self.assertEqual(source["publication_doi"], doi)

        for source_id in (
            "litinski_2023",
            "schrottenloher_2026",
            "luo_2026",
        ):
            source = self.sources[source_id]

            self.assertEqual(source["publication_status"], "preprint")
            self.assertIsNone(source["publication_doi"])

    def test_superseded_publication_not_independently_registered(self):
        self.assertIn(
            "2604.02311",
            self.sources["luo_2026"]["superseded_arxiv_ids"],
        )

        for source in self.sources.values():
            if source["edition"]["kind"] == "arxiv":
                identifier = source["edition"]["identifier"]

                self.assertNotEqual(
                    identifier.rsplit("v", 1)[0],
                    "2604.02311",
                )

    def test_resource_level_coverage(self):
        expected = {
            "litinski_2023": {"logical", "physical"},
            "garn_kan_2025": {"logical", "physical"},
            "babbush_2026": {"logical", "physical"},
            "chevignard_2026": {"logical"},
            "schrottenloher_2026": {"logical"},
            "luo_2026": {"logical"},
        }

        for source_id, levels in expected.items():
            self.assertEqual(
                set(self.sources[source_id]["resource_levels"]),
                levels,
            )

        self.assertIn(
            "Binary-field",
            self.sources["garn_kan_2025"]["study_scope"],
        )


if __name__ == "__main__":
    unittest.main()
