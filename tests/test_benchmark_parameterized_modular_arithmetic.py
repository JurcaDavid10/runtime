import csv
import hashlib
import json
import tempfile
import unittest

from pathlib import Path

from parameterized_modular_inversion import (
    build_modular_inverter,
)

from benchmark_parameterized_modular_arithmetic import (
    make_plan,
    build_source_row,
    direct_source_metrics,
    hierarchical_source_metrics,
    verify_component_consistency,
    run_study,
)


class TestArithmeticSourceBenchmark(unittest.TestCase):

    def test_full_configuration_plan(self):
        plan = make_plan()

        self.assertEqual(len(plan), 90)
        self.assertEqual(len(set(plan)), 90)

    def test_invalid_modulus_selection(self):
        for moduli in ((), (17, 17), (13,)):
            with self.subTest(moduli=moduli):
                with self.assertRaises(ValueError):
                    make_plan(moduli)

    def test_direct_source_metrics(self):
        row = build_source_row(
            17,
            "addition",
            "exact_mcx",
        )

        self.assertEqual(row["source_qubits"], 13)

        self.assertEqual(
            row["source_operations"],
            sum(row["source_operation_counts"].values()),
        )

        self.assertEqual(
            row["source_depth"],
            row["source_depth_lower_bound"],
        )

        self.assertEqual(
            row["source_depth"],
            row["source_depth_upper_bound"],
        )

        self.assertFalse(row["hierarchical"])

    def test_hierarchical_flattened_equivalence(self):
        for architecture in (
            "exact_mcx",
            "clean_rccx",
        ):
            with self.subTest(architecture=architecture):
                hierarchical = build_modular_inverter(
                    5,
                    architecture,
                )

                flattened = build_modular_inverter(
                    5,
                    architecture,
                    flatten=True,
                )

                composed = hierarchical_source_metrics(
                    hierarchical
                )

                direct = direct_source_metrics(
                    flattened
                )

                for field in (
                    "source_qubits",
                    "source_operations",
                    "source_operation_counts",
                ):
                    self.assertEqual(
                        composed[field],
                        direct[field],
                    )

                self.assertIsNone(
                    composed["source_depth"]
                )

                self.assertLessEqual(
                    composed["source_depth_lower_bound"],
                    direct["source_depth"],
                )

                self.assertLessEqual(
                    direct["source_depth"],
                    composed["source_depth_upper_bound"],
                )

    def test_tampered_inversion_metadata_rejected(self):
        circuit = build_modular_inverter(
            5,
            "exact_mcx",
        )

        circuit.metadata[
            "expanded_source_operations"
        ] += 1

        with self.assertRaises(ValueError):
            hierarchical_source_metrics(circuit)

    def test_component_consistency(self):
        rows = [
            build_source_row(*configuration)
            for configuration in make_plan((5,))
        ]

        self.assertEqual(len(rows), 10)

        self.assertEqual(
            verify_component_consistency(rows),
            4,
        )

        multiplier = next(
            row for row in rows
            if row["operation"] == "multiplication"
            and row["architecture"] == "exact_mcx"
        )

        multiplier["source_operations"] += 1

        with self.assertRaises(ValueError):
            verify_component_consistency(rows)

    def test_reproducible_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            first_dir = Path(directory) / "first"
            second_dir = Path(directory) / "second"

            first = run_study(
                first_dir,
                moduli=(5,),
            )

            second = run_study(
                second_dir,
                moduli=(5,),
            )

            self.assertEqual(first, second)
            self.assertEqual(first["configurations"], 10)

            self.assertEqual(
                first["count_method_counts"],
                {
                    "direct_source_count": 8,
                    "verified_hierarchical_composition": 2,
                },
            )

            self.assertEqual(
                first["hierarchical_component_checks"],
                4,
            )

            for name, expected in first["output_sha256"].items():
                contents = (first_dir / name).read_bytes()

                actual = hashlib.sha256(
                    contents
                ).hexdigest()

                self.assertEqual(actual, expected)

                self.assertEqual(
                    contents,
                    (second_dir / name).read_bytes(),
                )

                if name.endswith(".csv"):
                    self.assertNotIn(b"\r", contents)
                    self.assertTrue(contents.endswith(b"\n"))

            with (
                first_dir / "source_resources.csv"
            ).open(newline="") as handle:
                csv_rows = list(csv.DictReader(handle))

            json_rows = json.loads(
                (
                    first_dir / "source_resources.json"
                ).read_text()
            )

            self.assertEqual(len(csv_rows), 10)
            self.assertEqual(len(json_rows), 10)


if __name__ == "__main__":
    unittest.main()
