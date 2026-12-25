import copy
import tempfile
import unittest

from pathlib import Path

import benchmark_ecc_ecdlp_surface_code as surface
import benchmark_ecc_ecdlp_factory_tradeoffs as bench


READY = {
    "job_id": "baseline_k1_ell1_ccx_chain_eps0.01",
    "logical_status": "validated",
    "physical_input_status": "READY",
    "logical_qubits": 79,
    "t_count": 3_682_770,
    "t_depth_lower_bound": 1_885_630,
    "t_depth_upper_bound": 1_885_630,
    "clifford_count": 4_659_299,
}

UNAVAILABLE = {
    **READY,
    "job_id": "baseline_k3_ell3_ccx_chain_eps0.0001",
    "logical_status": "unmet_precision",
    "physical_input_status": "UNAVAILABLE",
    "t_count": None,
    "t_depth_lower_bound": None,
    "t_depth_upper_bound": None,
    "clifford_count": None,
}


class TestFactoryTradeoffs(unittest.TestCase):

    def setUp(self):
        self.logical = copy.deepcopy(
            [READY, UNAVAILABLE]
        )

        self.scenarios = bench.make_scenarios()

        self.rows = surface.run_scenarios(
            self.logical,
            self.scenarios,
        )

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)

        self.hashes = {
            "logical_source": {
                "fixture": "checksum"
            }
        }

        self.reference = self.root / "reference"

        surface.write_results(
            surface.run_scenarios(self.logical),
            surface.DEFAULT_SCENARIOS,
            self.hashes,
            self.reference,
        )

    def test_scenario_coverage(self):
        self.assertEqual(len(self.rows), 12)

        self.assertEqual(
            [a.factories for a in self.scenarios.values()],
            list(bench.FACTORY_COUNTS),
        )

        rows = bench.enrich_factory_metrics(self.rows)

        for row in rows:
            if row["logical_status"] == "unmet_precision":

                self.assertEqual(
                    row["physical_status"],
                    "NOT_EVALUATED",
                )

                self.assertNotIn(
                    "factory_runtime_s", row
                )

            else:
                self.assertEqual(
                    row["physical_status"], "OK"
                )

    def test_runtime_and_qubit_accounting(self):
        rows = bench.enrich_factory_metrics(self.rows)

        for row in rows:
            if row["physical_status"] != "OK":
                continue

            self.assertAlmostEqual(
                row["factory_runtime_s"]
                + row["gate_runtime_s"],
                row["serial_runtime_s"],
            )

            self.assertAlmostEqual(
                row["modeled_physical_qubit_seconds"],
                row["total_physical_qubits"]
                * row["serial_runtime_s"],
            )

            self.assertLessEqual(
                row["average_batch_output_states_per_s"],
                row["idealized_factory_capacity_states_per_s"]
                * (1 + 1e-12),
            )

    def test_reference_control_and_ratios(self):
        hashes = bench.verify_reference_control(
            self.rows,
            self.reference,
            self.hashes,
        )

        self.assertEqual(len(hashes), 3)

        rows = bench.enrich_factory_metrics(self.rows)

        control = next(
            row for row in rows
            if row["scenario_id"] == bench.CONTROL
            and row["physical_status"] == "OK"
        )

        self.assertEqual(
            control["serial_speedup_vs_4_factories"], 1
        )

        self.assertEqual(
            control["physical_qubit_ratio_vs_4_factories"], 1
        )

    def test_reference_control_mismatch(self):
        control = next(
            row for row in self.rows
            if row["scenario_id"] == bench.CONTROL
        )

        control["total_physical_qubits"] += 1

        with self.assertRaisesRegex(
            ValueError,
            "Four-factory reference mismatch",
        ):
            bench.verify_reference_control(
                self.rows,
                self.reference,
                self.hashes,
            )

    def test_reference_tampering_rejected(self):
        path = self.reference / "physical_resources.json"

        path.write_bytes(path.read_bytes() + b"\n")

        with self.assertRaisesRegex(
            ValueError, "Reference SHA-256 mismatch"
        ):
            bench.verify_reference_control(
                self.rows,
                self.reference,
                self.hashes,
            )

    def test_pareto_frontier(self):
        rows = [
            {
                "job_id": "a",
                "physical_status": "OK",
                "total_physical_qubits": q,
                "serial_runtime_s": t,
            }
            for q, t in [
                (10, 10),
                (20, 5),
                (20, 10),
                (10, 10),
            ]
        ]

        bench.mark_pareto_frontier(rows)

        self.assertEqual(
            [r["pareto_efficient"] for r in rows],
            [True, True, False, True],
        )

    def test_output_manifest_is_deterministic(self):
        rows = bench.enrich_factory_metrics(self.rows)

        summary = bench.factory_summary(
            rows, self.scenarios
        )

        kwargs = {
            "stage": bench.STAGE,
            "analysis_summary": summary,
        }

        one = surface.write_results(
            rows,
            self.scenarios,
            self.hashes,
            self.root / "one",
            **kwargs,
        )

        two = surface.write_results(
            rows,
            self.scenarios,
            self.hashes,
            self.root / "two",
            **kwargs,
        )

        self.assertEqual(one, two)

        self.assertEqual(
            one["stage"], bench.STAGE
        )

        self.assertEqual(
            one["analysis_summary"], summary
        )


if __name__ == "__main__":
    unittest.main()
