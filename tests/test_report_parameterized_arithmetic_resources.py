import hashlib
import json
import shutil
import tempfile
import unittest

from pathlib import Path

from report_parameterized_arithmetic_resources import (
    SOURCE_DIR,
    LOGICAL_DIR,
    PLOT_FILES,
    build_comparisons,
    load_verified_study,
    percent_change,
    run_study,
    summarize,
)


class TestParameterizedArithmeticReport(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        (
            cls.indexed,
            cls.receipts,
            cls.hashes,
        ) = load_verified_study(
            SOURCE_DIR,
            LOGICAL_DIR,
        )

        cls.datasets = build_comparisons(
            cls.indexed
        )

    def test_verified_input_coverage(self):
        self.assertEqual(len(self.indexed), 180)
        self.assertEqual(len(self.receipts), 36)

    def test_comparison_coverage(self):
        expected = {
            "architecture_comparisons": 90,
            "policy_comparisons": 90,
            "squaring_comparisons": 36,
            "same_width_comparisons": 40,
            "inversion_relative_costs": 36,
        }

        self.assertEqual(
            {
                name: len(rows)
                for name, rows in self.datasets.items()
            },
            expected,
        )

        self.assertEqual(
            sum(expected.values()),
            292,
        )

    def test_pilot_control_resources(self):
        baseline = self.indexed[
            (5, "inversion", "exact_mcx", "ccx_chain")
        ]

        optimized = self.indexed[
            (5, "inversion", "exact_mcx", "rccx_chain")
        ]

        self.assertEqual(baseline["t_count"], 11676)
        self.assertEqual(optimized["t_count"], 7536)

        self.assertEqual(baseline["logical_qubits"], 22)
        self.assertEqual(optimized["logical_qubits"], 22)

    def test_policy_comparison_direction(self):
        row = next(
            row
            for row in self.datasets["policy_comparisons"]
            if row["field_modulus"] == 5
            and row["operation"] == "addition"
            and row["architecture"] == "exact_mcx"
        )

        self.assertEqual(row["t_count_before"], 791)
        self.assertEqual(row["t_count_after"], 539)
        self.assertEqual(row["t_count_delta"], -252)

        self.assertLess(
            row["t_count_change_percent"],
            0,
        )

    def test_same_width_controls(self):
        pairs = {
            (
                row["field_modulus_before"],
                row["field_modulus_after"],
            )
            for row in self.datasets["same_width_comparisons"]
        }

        self.assertEqual(
            pairs,
            {(5, 7), (17, 31)},
        )

        for row in self.datasets["same_width_comparisons"]:
            self.assertEqual(
                row["field_modulus_before"].bit_length(),
                row["field_modulus_after"].bit_length(),
            )

    def test_zero_denominator(self):
        self.assertIsNone(percent_change(0, 10))
        self.assertEqual(percent_change(100, 80), -20.0)

    def test_summary(self):
        summary = summarize(
            self.indexed,
            self.receipts,
            self.datasets,
        )

        self.assertEqual(
            summary["logical_configurations"],
            180,
        )

        self.assertEqual(
            len(summary["largest_field_results"]),
            20,
        )

        self.assertEqual(
            summary["worker_status_counts"],
            {"completed": 36},
        )

    def test_tampered_logical_artifact_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory)

            for name in (
                "experiment_manifest.json",
                "logical_resources.csv",
                "logical_resources.json",
                "inverse_components.csv",
                "inverse_components.json",
                "execution_receipt.json",
            ):
                shutil.copy2(
                    LOGICAL_DIR / name,
                    copy / name,
                )

            path = copy / "logical_resources.csv"

            path.write_bytes(
                path.read_bytes() + b"\n"
            )

            with self.assertRaises(ValueError):
                load_verified_study(
                    SOURCE_DIR,
                    copy,
                )

    def test_report_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)

            manifest = run_study(
                SOURCE_DIR,
                LOGICAL_DIR,
                output,
            )

            self.assertEqual(
                manifest["hierarchical_reconstruction_checks"],
                36,
            )

            self.assertEqual(
                len(manifest["output_sha256"]),
                20,
            )

            self.assertFalse(
                manifest["extrapolation_performed"]
            )

            for name, digest in manifest["output_sha256"].items():
                contents = (output / name).read_bytes()

                self.assertEqual(
                    hashlib.sha256(contents).hexdigest(),
                    digest,
                )

                if name.endswith(".csv"):
                    self.assertNotIn(b"\r", contents)

            for name in PLOT_FILES:
                self.assertTrue(
                    (output / name).read_bytes().startswith(
                        b"\x89PNG\r\n\x1a\n"
                    )
                )

            summary = json.loads(
                (output / "summary_metrics.json").read_text()
            )

            self.assertEqual(
                summary["logical_configurations"],
                180,
            )


if __name__ == "__main__":
    unittest.main()
