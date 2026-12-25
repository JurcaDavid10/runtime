import copy
import tempfile
import unittest

from pathlib import Path

import benchmark_ecc_ecdlp_surface_code as surface
import benchmark_ecc_ecdlp_hardware_sensitivity as bench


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


class TestHardwareSensitivity(unittest.TestCase):

    def setUp(self):
        self.logical = copy.deepcopy(
            [READY, UNAVAILABLE]
        )

        self.scenarios = bench.make_scenarios()

        self.rows = surface.run_scenarios(
            self.logical,
            self.scenarios,
        )

    def test_scenario_matrix_and_coverage(self):
        self.assertEqual(len(self.scenarios), 27)

        self.assertEqual(len(self.rows), 54)

        self.assertEqual(
            {a.factories for a in self.scenarios.values()},
            {4},
        )

        unavailable = [
            r for r in self.rows
            if r["physical_status"] == "NOT_EVALUATED"
        ]

        self.assertEqual(len(unavailable), 27)

        self.assertTrue(
            all(
                "code_distance" not in r
                for r in unavailable
            )
        )

    def test_magic_error_changes_feasibility(self):
        ready = [
            r for r in self.rows
            if r["job_id"] == READY["job_id"]
        ]

        legacy = [
            r for r in ready
            if r["residual_magic_error"] == 1e-7
        ]

        low = [
            r for r in ready
            if r["residual_magic_error"] == 1e-10
        ]

        self.assertTrue(
            all(
                r["physical_status"] == "INFEASIBLE"
                for r in legacy
            )
        )

        self.assertTrue(
            all(
                r["physical_status"] == "OK"
                for r in low
            )
        )

    def test_cycle_time_invariance(self):
        self.assertEqual(
            bench.validate_cycle_time_invariance(
                self.rows
            ),
            18,
        )

        row = next(
            r for r in self.rows
            if r["physical_status"] == "OK"
            and r["cycle_time_us"] == 10.0
        )

        row["serial_runtime_s"] *= 2

        with self.assertRaisesRegex(
            ValueError,
            "Cycle-time runtime scaling mismatch",
        ):
            bench.validate_cycle_time_invariance(
                self.rows
            )

    def test_cycle_time_coverage_rejected(self):
        self.rows.pop()

        with self.assertRaisesRegex(
            ValueError,
            "Incomplete cycle-time group",
        ):
            bench.validate_cycle_time_invariance(
                self.rows
            )

    def test_physical_noise_and_reference_ratios(self):
        rows = bench.enrich_sensitivity_metrics(
            self.rows
        )

        by_id = {
            r["scenario_id"]: r
            for r in rows
            if r["job_id"] == READY["job_id"]
        }

        reference = by_id[bench.CONTROL]

        quiet = by_id[
            bench.scenario_id(1e-4, 1e-10, 1.0)
        ]

        noisy = by_id[
            bench.scenario_id(3e-3, 1e-10, 1.0)
        ]

        fast = by_id[
            bench.scenario_id(1e-3, 1e-10, 0.1)
        ]

        self.assertEqual(
            reference[
                "physical_qubit_ratio_vs_reference"
            ],
            1,
        )

        self.assertEqual(
            reference["runtime_ratio_vs_reference"],
            1,
        )

        self.assertLessEqual(
            quiet["code_distance"],
            reference["code_distance"],
        )

        self.assertGreaterEqual(
            noisy["code_distance"],
            reference["code_distance"],
        )

        self.assertAlmostEqual(
            fast["runtime_ratio_vs_reference"], 0.1
        )

    def test_reference_control(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            hashes = {"fixture": "checksum"}

            surface.write_results(
                surface.run_scenarios(self.logical),
                surface.DEFAULT_SCENARIOS,
                hashes,
                root,
            )

            result = bench.verify_reference_control(
                self.rows,
                root,
                hashes,
            )

            self.assertEqual(len(result), 3)

            row = next(
                r for r in self.rows
                if r["scenario_id"] == bench.CONTROL
                and r["physical_status"] == "OK"
            )

            row["total_physical_qubits"] += 1

            with self.assertRaisesRegex(
                ValueError,
                "Four-factory reference mismatch",
            ):
                bench.verify_reference_control(
                    self.rows,
                    root,
                    hashes,
                )

    def test_summary_and_deterministic_outputs(self):
        groups = bench.validate_cycle_time_invariance(
            self.rows
        )

        rows = bench.enrich_sensitivity_metrics(
            self.rows
        )

        summary = bench.sensitivity_summary(
            rows, groups
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            a = surface.write_results(
                rows,
                self.scenarios,
                {},
                root / "a",
                stage=bench.STAGE,
                analysis_summary=summary,
            )

            b = surface.write_results(
                rows,
                self.scenarios,
                {},
                root / "b",
                stage=bench.STAGE,
                analysis_summary=summary,
            )

            self.assertEqual(a, b)

            self.assertEqual(
                a["configurations"], 54
            )

            self.assertEqual(
                a["analysis_summary"][
                    "cycle_time_invariance_groups_checked"
                ],
                18,
            )


if __name__ == "__main__":
    unittest.main()
