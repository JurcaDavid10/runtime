import itertools
import shutil
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from benchmark_memory_guard import GuardResult

from parameterized_modular_inversion import (
    build_modular_inverter,
)

from benchmark_parameterized_arithmetic_logical import (
    SOURCE_DIR,
    ARCHITECTURES,
    POLICIES,
    make_groups,
    load_source_dataset,
    profile_circuit,
    compute_group,
    run_study,
)


class TestParameterizedArithmeticLogical(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.indexed, cls.hashes = load_source_dataset(
            SOURCE_DIR
        )

    def test_source_configuration_coverage(self):
        self.assertEqual(len(self.indexed), 90)
        self.assertEqual(len(self.hashes), 3)

    def test_worker_configuration_plan(self):
        groups = make_groups()

        self.assertEqual(len(groups), 36)
        self.assertEqual(len(set(groups)), 36)

        self.assertEqual(
            len(groups) * 5,
            180,
        )

    def test_invalid_selection(self):
        for moduli in ((), (5, 5), (13,)):
            with self.subTest(moduli=moduli):
                with self.assertRaises(ValueError):
                    make_groups(moduli=moduli)

    def test_tampered_source_artifact_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / "source"

            shutil.copytree(
                SOURCE_DIR,
                copy,
            )

            path = copy / "source_resources.csv"

            path.write_bytes(
                path.read_bytes() + b"\n"
            )

            with self.assertRaises(ValueError):
                load_source_dataset(copy)

    def test_hierarchical_flat_logical_equivalence(self):
        for architecture, policy in itertools.product(
            ARCHITECTURES,
            POLICIES,
        ):
            with self.subTest(
                architecture=architecture,
                policy=policy,
            ):
                progress = compute_group(
                    self.indexed,
                    5,
                    architecture,
                    policy,
                )

                self.assertEqual(
                    len(progress["rows"]),
                    5,
                )

                self.assertEqual(
                    len(progress["inverse_components"]),
                    2,
                )

                inversion = next(
                    row
                    for row in progress["rows"]
                    if row["operation"] == "inversion"
                )

                flattened = build_modular_inverter(
                    5,
                    architecture,
                    flatten=True,
                )

                direct = profile_circuit(
                    flattened,
                    policy,
                    5,
                    2,
                )

                for field in (
                    "logical_qubits",
                    "t_count",
                    "clifford_count",
                    "magic_states",
                    "gate_counts",
                ):
                    self.assertEqual(
                        inversion[field],
                        direct[field],
                    )

                self.assertIsNone(
                    inversion["t_depth"]
                )

                self.assertLessEqual(
                    inversion["t_depth_lower_bound"],
                    direct["t_depth"],
                )

                self.assertLessEqual(
                    direct["t_depth"],
                    inversion["t_depth_upper_bound"],
                )

    def test_memory_guard_abort_preserves_coverage(self):
        result = GuardResult(
            status="aborted_memory_guard",
            return_code=None,
            elapsed_seconds=0.1,
            peak_rss_bytes=None,
            minimum_available_bytes=1,
            reason="Mock memory guard",
        )

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "logical"

            with patch(
                "benchmark_parameterized_arithmetic_logical.run_guarded",
                return_value=result,
            ):
                manifest = run_study(
                    source_dir=SOURCE_DIR,
                    output_dir=output,
                    moduli=(5,),
                    architectures=("exact_mcx",),
                    policies=("ccx_chain",),
                )

            self.assertEqual(
                manifest["configurations"],
                5,
            )

            self.assertEqual(
                manifest["inverse_components"],
                2,
            )

            self.assertEqual(
                manifest["status_counts"],
                {"NOT_EVALUATED": 5},
            )

            import json

            rows = json.loads(
                (output / "logical_resources.json").read_text()
            )

            for row in rows:
                self.assertEqual(
                    row["reason"],
                    "aborted_memory_guard",
                )

                self.assertIsNone(row["t_count"])
                self.assertIsNone(row["logical_qubits"])
                self.assertIsNone(row["magic_states"])


if __name__ == "__main__":
    unittest.main()
