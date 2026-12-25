import hashlib
import itertools
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from benchmark_ecc_ecdlp_scaling import (
    ARCHITECTURES,
    EPSILONS,
    POLICIES,
    WIDTHS,
    analyze,
    normalize_observations,
    relative_percent,
    run_study,
)


def make_rows():
    rows = []

    for architecture, policy, epsilon, width in itertools.product(
        ARCHITECTURES,
        POLICIES,
        EPSILONS,
        WIDTHS,
    ):
        ready = epsilon != 0.0001 or width <= 2

        oracle_t = (
            1000 if architecture == "baseline" else 800
        ) * width

        oracle_depth = 200 * width

        qft_t = 0 if width == 1 else width * 6
        qft_depth = qft_t // 2

        job = f"{architecture}_{policy}_{epsilon}_{width}"

        rows.append({
            "field_modulus": 17,
            "curve_order": 19,
            "architecture": architecture,
            "mcx_policy": policy,
            "epsilon_per_rotation": epsilon,
            "k_bits": width,
            "ell_bits": width,
            "total_scalar_bits": 2 * width,
            "job_id": job,
            "oracle_job_id": f"oracle_{job}",
            "fourier_job_id": f"fourier_{width}_{epsilon}",
            "logical_status": (
                "validated" if ready
                else "unmet_precision"
            ),
            "physical_input_status": (
                "READY" if ready
                else "UNAVAILABLE"
            ),
            "full_circuit_constructed": False,
            "count_method": "validated_component_composition",
            "depth_method": "maximum_and_sum_bounds",
            "logical_qubits": (
                50 + 2 * width
                + (3 if architecture == "optimized_rccx" else 0)
            ),
            "oracle_t_count": oracle_t,
            "oracle_t_depth": oracle_depth,
            "qft_t_count": qft_t,
            "qft_t_depth": qft_depth,
            "t_count": oracle_t + qft_t,
            "t_depth_lower_bound": max(oracle_depth, qft_depth),
            "t_depth_upper_bound": oracle_depth + qft_depth,
            "clifford_count": 3000 * width,
        })

    return rows


class TestECDLPScalarScaling(unittest.TestCase):

    def test_complete_coverage(self):
        datasets, groups = analyze(make_rows())

        self.assertEqual(len(groups), 12)

        expected = {
            "scaling_observations": (
                60, {"READY": 48, "UNAVAILABLE": 12}
            ),
            "scaling_transitions": (
                48, {"OK": 36, "NOT_EVALUATED": 12}
            ),
            "architecture_comparisons": (
                30, {"OK": 24, "NOT_EVALUATED": 6}
            ),
        }

        for name, (count, statuses) in expected.items():
            with self.subTest(dataset=name):
                self.assertEqual(len(datasets[name]), count)
                self.assertEqual(
                    dict(Counter(r["status"] for r in datasets[name])),
                    statuses,
                )

    def test_duplicate_configuration_rejected(self):
        rows = make_rows()

        with self.assertRaises(ValueError):
            normalize_observations(rows + [dict(rows[0])])

    def test_missing_configuration_rejected(self):
        with self.assertRaises(ValueError):
            normalize_observations(make_rows()[:-1])

    def test_asymmetric_width_rejected(self):
        rows = make_rows()
        rows[0]["ell_bits"] = 2

        with self.assertRaises(ValueError):
            normalize_observations(rows)

    def test_inconsistent_t_count_rejected(self):
        rows = make_rows()
        rows[0]["t_count"] += 1

        with self.assertRaises(ValueError):
            normalize_observations(rows)

    def test_invalid_provenance_rejected(self):
        rows = make_rows()
        rows[0]["full_circuit_constructed"] = True

        with self.assertRaises(ValueError):
            normalize_observations(rows)

    def test_unavailable_metrics_not_zero(self):
        datasets, _ = analyze(make_rows())

        for row in datasets["scaling_observations"]:
            if row["status"] == "UNAVAILABLE":
                self.assertIsNone(row["t_count"])
                self.assertIsNone(row["logical_qubits"])

        for row in datasets["scaling_transitions"]:
            if row["status"] == "NOT_EVALUATED":
                self.assertIsNone(row["t_count_delta"])
                self.assertIsNone(row["t_count_change_percent"])

    def test_transition_deltas(self):
        datasets, _ = analyze(make_rows())

        row = next(
            row for row in datasets["scaling_transitions"]
            if row["architecture"] == "baseline"
            and row["mcx_policy"] == "ccx_chain"
            and row["epsilon_per_rotation"] == 0.001
            and row["width_before"] == 1
        )

        self.assertEqual(row["oracle_t_count_delta"], 1000)
        self.assertEqual(row["logical_qubits_delta"], 2)
        self.assertEqual(row["qft_t_count_delta"], 12)
        self.assertIsNone(row["qft_t_count_change_percent"])

    def test_architecture_comparison(self):
        datasets, _ = analyze(make_rows())

        row = next(
            row for row in datasets["architecture_comparisons"]
            if row["mcx_policy"] == "ccx_chain"
            and row["epsilon_per_rotation"] == 0.001
            and row["width"] == 5
        )

        self.assertEqual(row["oracle_t_count_delta"], -1000)
        self.assertEqual(
            row["oracle_t_count_change_percent"],
            -20.0,
        )
        self.assertEqual(row["logical_qubits_delta"], 3)

    def test_observed_group_properties(self):
        _, groups = analyze(make_rows())

        for group in groups:
            self.assertTrue(
                group[
                    "oracle_t_count_proportional_on_observed_widths"
                ]
            )

            expected = (
                1000
                if group["architecture"] == "baseline"
                else 800
            )

            self.assertEqual(
                group["observed_oracle_t_per_width"],
                expected,
            )

            self.assertEqual(
                group["observed_uniform_qubit_increment"],
                2,
            )

    def test_zero_denominator(self):
        self.assertIsNone(relative_percent(0, 5))
        self.assertIsNone(relative_percent(None, 5))
        self.assertEqual(relative_percent(100, 80), -20.0)

    def test_deterministic_artifacts(self):
        rows = make_rows()

        source_hashes = {
            "logical_resources.csv": "a" * 64,
        }

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"

            with patch(
                "benchmark_ecc_ecdlp_scaling.load_logical_dataset",
                return_value=(rows, source_hashes),
            ):
                first = run_study(
                    Path("mock_input"),
                    output,
                )

                second = run_study(
                    Path("mock_input"),
                    output,
                )

            self.assertEqual(first, second)
            self.assertFalse(first["extrapolation_performed"])
            self.assertEqual(first["source_sha256"], source_hashes)
            self.assertEqual(len(first["output_sha256"]), 6)

            for name, expected in first["output_sha256"].items():
                actual = hashlib.sha256(
                    (output / name).read_bytes()
                ).hexdigest()

                self.assertEqual(actual, expected)

                if name.endswith(".csv"):
                    contents = (output / name).read_bytes()
                    self.assertNotIn(b"\r", contents)
                    self.assertTrue(contents.endswith(b"\n"))


if __name__ == "__main__":
    unittest.main()
