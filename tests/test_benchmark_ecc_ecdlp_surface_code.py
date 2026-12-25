import copy
import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

import benchmark_ecc_ecdlp_physical_resources as inputs
import benchmark_ecc_ecdlp_surface_code as bench


READY = {
    "job_id": "baseline_k1_ell1_ccx_chain_eps0.01",
    "architecture": "baseline",
    "logical_status": "validated",
    "physical_input_status": "READY",
    "physical_input_reason": "",
    "logical_qubits": 79,
    "t_count": 3_682_770,
    "t_depth_lower_bound": 1_885_630,
    "t_depth_upper_bound": 1_885_630,
    "clifford_count": 4_659_299,
    "epsilon_per_rotation": 0.01,
}

UNAVAILABLE = {
    **READY,
    "job_id": "baseline_k3_ell3_ccx_chain_eps0.0001",
    "logical_status": "unmet_precision",
    "physical_input_status": "UNAVAILABLE",
    "physical_input_reason": "unmet_rotation_precision",
    "t_count": None,
    "t_depth_lower_bound": None,
    "t_depth_upper_bound": None,
    "clifford_count": None,
    "epsilon_per_rotation": 0.0001,
}


class TestECDLPSurfaceCodeBenchmark(unittest.TestCase):

    def setUp(self):
        self.logical = copy.deepcopy(
            [READY, UNAVAILABLE]
        )

        self.hashes = {
            "logical_resources.json": "fixture"
        }

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)

        self.input_dir = self.root / "physical_inputs"

        inputs.write_inputs(
            self.logical,
            self.hashes,
            self.input_dir,
        )

    def test_reference_scenarios_preserve_all_rows(self):
        rows = bench.run_scenarios(self.logical)

        self.assertEqual(len(rows), 4)

        legacy, missing1, low, missing2 = rows

        self.assertEqual(
            legacy["physical_status"], "INFEASIBLE"
        )

        self.assertEqual(
            legacy["physical_reason_code"],
            "magic_budget_exhausted",
        )

        self.assertEqual(
            low["physical_status"], "OK"
        )

        self.assertEqual(
            low["code_distance"], 23
        )

        self.assertEqual(
            low["total_physical_qubits"], 217_742
        )

        self.assertAlmostEqual(
            low["serial_runtime_s"], 424.802916
        )

        for row in (missing1, missing2):

            self.assertEqual(
                row["physical_status"],
                "NOT_EVALUATED",
            )

            self.assertEqual(
                row["logical_status"],
                "unmet_precision",
            )

            self.assertNotIn(
                "total_physical_qubits", row
            )

            self.assertNotIn(
                "serial_runtime_s", row
            )

    def test_metadata_and_bounds_preserved(self):
        rows = bench.run_scenarios(self.logical)

        for row in rows:
            src = next(
                r for r in self.logical
                if r["job_id"] == row["job_id"]
            )

            for key, value in src.items():
                self.assertEqual(row[key], value)

            self.assertNotIn("status", row)

        self.assertEqual(
            len({
                r["scenario_job_id"] for r in rows
            }),
            4,
        )

    def test_integrity_checked_inputs(self):
        with patch.object(
            inputs,
            "load_logical_dataset",
            return_value=(self.logical, self.hashes),
        ):
            rows, hashes = bench.load_physical_inputs(
                self.input_dir,
                self.root,
            )

        self.assertEqual(rows, self.logical)

        self.assertEqual(
            hashes["logical_source"], self.hashes
        )

        self.assertEqual(
            len(hashes["physical_inputs"]), 3
        )

    def test_tampered_physical_input_rejected(self):
        p = self.input_dir / "physical_inputs.json"

        p.write_bytes(p.read_bytes() + b"\n")

        with self.assertRaisesRegex(
            ValueError, "SHA-256 mismatch"
        ):
            bench.load_physical_inputs(
                self.input_dir, self.root
            )

    def test_upstream_provenance_mismatch_rejected(self):
        with patch.object(
            inputs,
            "load_logical_dataset",
            return_value=(self.logical, {}),
        ):
            with self.assertRaisesRegex(
                ValueError, "provenance mismatch"
            ):
                bench.load_physical_inputs(
                    self.input_dir, self.root
                )

    def test_changed_logical_rows_rejected(self):
        changed = copy.deepcopy(self.logical)

        changed[0]["t_count"] += 1

        with patch.object(
            inputs,
            "load_logical_dataset",
            return_value=(changed, self.hashes),
        ):
            with self.assertRaisesRegex(
                ValueError,
                "differ from validated logical dataset",
            ):
                bench.load_physical_inputs(
                    self.input_dir, self.root
                )

    def test_deterministic_outputs_and_summary(self):

        rows = bench.run_scenarios(self.logical)

        a = self.root / "a"
        b = self.root / "b"

        ma = bench.write_results(
            rows,
            bench.DEFAULT_SCENARIOS,
            self.hashes,
            a,
        )

        mb = bench.write_results(
            rows,
            bench.DEFAULT_SCENARIOS,
            self.hashes,
            b,
        )

        self.assertEqual(ma, mb)

        self.assertEqual(
            ma["status_counts"],
            {
                "OK": 1,
                "INFEASIBLE": 1,
                "NOT_EVALUATED": 2,
            },
        )

        for name, digest in ma["output_sha256"].items():

            self.assertEqual(
                inputs.sha256((a / name).read_bytes()),
                digest,
            )

            self.assertEqual(
                (a / name).read_bytes(),
                (b / name).read_bytes(),
            )

        self.assertEqual(
            json.loads(
                (a / "physical_resources.json").read_text()
            ),
            rows,
        )


if __name__ == "__main__":
    unittest.main()
