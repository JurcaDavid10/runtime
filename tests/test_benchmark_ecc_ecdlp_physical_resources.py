import copy
import csv
import json
import tempfile
import unittest

from collections import Counter
from pathlib import Path

import benchmark_ecc_ecdlp_physical_resources as bench


IDENTITY = {
    "operation": "ecdlp_mod17",
    "field_modulus": 17,
    "curve_order": 19,
    "base_g": [5, 1],
    "base_q": [0, 6],
    "point_bits": 11,
}

READY = {
    **IDENTITY,
    "job_id": "baseline_k1_ell1_ccx_chain_eps0.01",
    "architecture": "baseline",
    "k_bits": 1,
    "ell_bits": 1,
    "total_scalar_bits": 2,
    "mcx_policy": "ccx_chain",
    "epsilon_per_rotation": 0.01,
    "status": "validated",
    "missing_denominators": [],
    "count_method": "validated_component_composition",
    "depth_method": "maximum_and_sum_bounds",
    "full_circuit_constructed": False,
    "logical_qubits": 79,
    "t_count": 3_682_770,
    "t_depth_lower_bound": 1_885_630,
    "t_depth_upper_bound": 1_885_630,
    "clifford_count": 4_659_299,
    "magic_states": 3_682_770,
}

UNAVAILABLE = {
    **READY,
    "job_id": "baseline_k3_ell3_ccx_chain_eps0.0001",
    "k_bits": 3,
    "ell_bits": 3,
    "total_scalar_bits": 6,
    "epsilon_per_rotation": 0.0001,
    "status": "unmet_precision",
    "missing_denominators": [8],
    "t_count": None,
    "t_depth_lower_bound": None,
    "t_depth_upper_bound": None,
    "clifford_count": None,
    "magic_states": None,
}


class TestPhysicalLogicalInputs(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)
        self.source = self.root / "source"

        self.source.mkdir()

        self.rows = copy.deepcopy(
            [READY, UNAVAILABLE]
        )

    def fixture(self):
        jp = self.source / "logical_resources.json"
        cp = self.source / "logical_resources.csv"

        bench.write_json(jp, self.rows)

        with cp.open("w", newline="") as f:
            writer = csv.DictWriter(
                f, fieldnames=list(READY)
            )
            writer.writeheader()
            writer.writerows(self.rows)

        manifest = {
            **IDENTITY,
            "stage": bench.SOURCE_STAGE,
            "schema_version": 1,
            "full_arithmetic_circuit_constructed": False,
            "logical_configurations": len(self.rows),
            "logical_status_counts": dict(
                Counter(
                    r["status"] for r in self.rows
                )
            ),
            "output_sha256": {
                p.name: bench.sha256(p.read_bytes())
                for p in (jp, cp)
            },
        }

        bench.write_json(
            self.source / "experiment_manifest.json",
            manifest,
        )

    def test_retains_both_logical_statuses(self):
        self.fixture()

        rows, hashes = bench.load_logical_dataset(
            self.source
        )

        ready, unavailable = rows

        self.assertEqual(
            ready["physical_input_status"], "READY"
        )
        self.assertEqual(
            ready["t_count"], READY["t_count"]
        )
        self.assertEqual(
            ready["logical_status"], "validated"
        )
        self.assertEqual(
            unavailable["physical_input_status"],
            "UNAVAILABLE",
        )
        self.assertEqual(
            unavailable["logical_status"],
            "unmet_precision",
        )
        self.assertIsNone(unavailable["t_count"])
        self.assertEqual(
            unavailable["missing_denominators"], [8]
        )
        self.assertEqual(len(hashes), 3)
        self.assertNotIn(
            "code_distance", unavailable
        )

    def test_tampered_json_rejected(self):
        self.fixture()

        p = self.source / "logical_resources.json"
        p.write_bytes(p.read_bytes() + b"\n")

        with self.assertRaisesRegex(
            ValueError, "SHA-256 mismatch"
        ):
            bench.load_logical_dataset(self.source)

    def test_tampered_csv_rejected(self):
        self.fixture()

        p = self.source / "logical_resources.csv"
        p.write_bytes(p.read_bytes() + b"\n")

        with self.assertRaisesRegex(
            ValueError, "SHA-256 mismatch"
        ):
            bench.load_logical_dataset(self.source)

    def test_duplicate_job_rejected(self):
        self.rows.append(copy.deepcopy(self.rows[0]))
        self.fixture()

        with self.assertRaisesRegex(
            ValueError, "Duplicate logical job_id"
        ):
            bench.load_logical_dataset(self.source)

    def test_invalid_depth_bounds_rejected(self):
        self.rows[0]["t_depth_lower_bound"] = (
            self.rows[0]["t_count"] + 1
        )
        self.fixture()

        with self.assertRaisesRegex(
            ValueError, "invalid T-depth bounds"
        ):
            bench.load_logical_dataset(self.source)

    def test_missing_total_cannot_be_validated(self):
        self.rows[0]["t_count"] = None
        self.fixture()

        with self.assertRaisesRegex(
            ValueError,
            "invalid validated resource counts",
        ):
            bench.load_logical_dataset(self.source)

    def test_unmet_precision_cannot_supply_total_t_count(self):
        self.rows[1]["t_count"] = 100
        self.fixture()

        with self.assertRaisesRegex(
            ValueError,
            "unmet precision contains a total T-count",
        ):
            bench.load_logical_dataset(self.source)

    def test_status_counts_mismatch_rejected(self):
        self.fixture()

        p = self.source / "experiment_manifest.json"

        manifest = json.loads(p.read_text())
        manifest["logical_status_counts"] = {
            "validated": 2
        }

        bench.write_json(p, manifest)

        with self.assertRaisesRegex(
            ValueError,
            "Logical status counts mismatch",
        ):
            bench.load_logical_dataset(self.source)

    def test_outputs_deterministic_and_verified(self):
        self.fixture()

        rows, hashes = bench.load_logical_dataset(
            self.source
        )

        a = self.root / "out_a"
        b = self.root / "out_b"

        ma = bench.write_inputs(rows, hashes, a)
        mb = bench.write_inputs(rows, hashes, b)

        self.assertEqual(ma, mb)

        self.assertEqual(
            ma["physical_input_status_counts"],
            {"READY": 1, "UNAVAILABLE": 1},
        )

        for name, digest in ma["output_sha256"].items():
            self.assertEqual(
                bench.sha256((a / name).read_bytes()),
                digest,
            )

            self.assertEqual(
                (a / name).read_bytes(),
                (b / name).read_bytes(),
            )


if __name__ == "__main__":
    unittest.main()
