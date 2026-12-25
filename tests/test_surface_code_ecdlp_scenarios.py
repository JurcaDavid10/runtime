import unittest
from dataclasses import replace

from q8s.runtime.qprov.surface_code_resources import (
    SurfaceCodeAssumptions,
    SurfaceCodeInfeasibleError,
    estimate_surface_code,
    evaluate_surface_code_scenario,
)


# Validated component composition:
# baseline_k1_ell1_ccx_chain_eps0.01
WORKLOAD = (
    79,
    3_682_770,
    1_885_630,
    1_885_630,
    4_659_299,
)

DEFAULT = SurfaceCodeAssumptions()

LOW_MAGIC_ERROR = replace(
    DEFAULT,
    residual_magic_error=1e-10,
)


class TestECDLPSurfaceCodeScenarios(unittest.TestCase):

    def test_default_magic_budget_is_infeasible(self):
        row = evaluate_surface_code_scenario(*WORKLOAD, DEFAULT)

        self.assertEqual(row["status"], "INFEASIBLE")
        self.assertEqual(
            row["reason_code"], "magic_budget_exhausted"
        )
        self.assertAlmostEqual(
            row["magic_failure_union_term"], 0.368277
        )
        self.assertLess(
            row["remaining_patch_failure_budget"], 0
        )
        self.assertNotIn("code_distance", row)
        self.assertNotIn("total_physical_qubits", row)

    def test_feasible_scenario_and_minimum_distance(self):
        row = evaluate_surface_code_scenario(
            *WORKLOAD, LOW_MAGIC_ERROR
        )

        self.assertEqual(row["status"], "OK")
        self.assertEqual(row["code_distance"], 23)
        self.assertEqual(row["total_patches"], 206)
        self.assertEqual(
            row["total_physical_qubits"], 217_742
        )
        self.assertEqual(
            row["total_cycles"], 424_802_916
        )
        self.assertAlmostEqual(
            row["serial_runtime_s"], 424.802916
        )
        self.assertLessEqual(
            row["modeled_failure_union_bound"],
            DEFAULT.failure_budget,
        )

        smaller = replace(
            LOW_MAGIC_ERROR, max_distance=21
        )
        row = evaluate_surface_code_scenario(
            *WORKLOAD, smaller
        )
        self.assertEqual(
            row["reason_code"], "distance_limit_exceeded"
        )

    def test_t_depth_bounds_preserved(self):
        exact = evaluate_surface_code_scenario(
            *WORKLOAD, LOW_MAGIC_ERROR
        )

        bounded = evaluate_surface_code_scenario(
            79,
            3_682_770,
            1_885_630,
            1_885_730,
            4_659_299,
            LOW_MAGIC_ERROR,
        )

        self.assertEqual(
            bounded["t_depth_lower_bound"], 1_885_630
        )
        self.assertEqual(
            bounded["t_depth_upper_bound"], 1_885_730
        )
        self.assertNotIn("t_depth", bounded)
        self.assertNotIn(
            "idealized_t_layer_time_s", bounded
        )
        self.assertEqual(
            bounded["serial_runtime_s"],
            exact["serial_runtime_s"],
        )
        self.assertAlmostEqual(
            bounded["idealized_t_layer_time_lower_bound_s"],
            1_885_630 * bounded["code_distance"] * 1e-6,
        )
        self.assertGreater(
            bounded["idealized_t_layer_time_upper_bound_s"],
            bounded["idealized_t_layer_time_lower_bound_s"],
        )

    def test_legacy_api_remains_compatible(self):
        old = estimate_surface_code(
            13, 2576, 1328, 3212, DEFAULT
        )

        new = evaluate_surface_code_scenario(
            13, 2576, 1328, 1328, 3212, DEFAULT
        )

        for key, value in old.items():
            if key not in {
                "t_depth",
                "idealized_t_layer_time_s",
            }:
                self.assertEqual(new[key], value)

        with self.assertRaisesRegex(
            ValueError, "exhausts"
        ) as exc:
            estimate_surface_code(
                79,
                3_682_770,
                1_885_630,
                4_659_299,
                DEFAULT,
            )

        self.assertIsInstance(
            exc.exception,
            SurfaceCodeInfeasibleError,
        )

    def test_no_factory_and_invalid_input(self):
        row = evaluate_surface_code_scenario(
            *WORKLOAD,
            replace(LOW_MAGIC_ERROR, factories=0),
        )

        self.assertEqual(
            row["reason_code"], "no_magic_factory"
        )

        with self.assertRaisesRegex(
            ValueError, "logical_qubits"
        ):
            evaluate_surface_code_scenario(
                -1, 10, 1, 2, 20, DEFAULT
            )

    def test_invalid_depth_bounds(self):
        cases = [
            (-1, 2),
            (3, 2),
            (1, 11),
            (0, 5),
            (True, 5),
        ]

        for bounds in cases:
            with self.subTest(bounds=bounds):
                with self.assertRaisesRegex(
                    ValueError, "Invalid T-depth bounds"
                ):
                    evaluate_surface_code_scenario(
                        3, 10, *bounds, 20, DEFAULT
                    )

    def test_no_t_gates(self):
        row = evaluate_surface_code_scenario(
            3,
            0,
            0,
            0,
            20,
            replace(DEFAULT, factories=0),
        )

        self.assertEqual(row["status"], "OK")
        self.assertIsNone(
            row["residual_magic_error_ceiling_exclusive"]
        )
        self.assertEqual(
            row["magic_failure_union_term"], 0
        )
        self.assertEqual(
            row["idealized_t_layer_time_upper_bound_s"], 0
        )

    def test_magic_budget_boundary(self):
        row = evaluate_surface_code_scenario(
            3, 100_000, 1, 10, 20, DEFAULT
        )
        self.assertEqual(
            row["reason_code"], "magic_budget_exhausted"
        )

    def test_residual_error_ceiling(self):
        row = evaluate_surface_code_scenario(
            *WORKLOAD, LOW_MAGIC_ERROR
        )

        self.assertAlmostEqual(
            row["residual_magic_error_ceiling_exclusive"],
            DEFAULT.failure_budget / WORKLOAD[1],
            places=16,
        )
