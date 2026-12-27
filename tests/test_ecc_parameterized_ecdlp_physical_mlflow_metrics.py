import unittest

from import_ecc_parameterized_ecdlp_physical_mlflow import (
    GroupSpec,
    group_payload,
    scientific_metrics,
    scientific_parameters,
)


def make_row(job, physical_status, recovery_status, **kwargs):
    return dict(
        job_id=job,
        physical_status=physical_status,
        recovery_status=recovery_status,
        field_bits=5,
        physical_error_rate=0.001,
        cycle_time_us=1,
        factories=1,
        residual_magic_error=1e-10,
        failure_budget=0.01,
        confidence=0.99,
        **kwargs,
    )


def make_group(*rows):
    return GroupSpec(
        (
            "reference_recovery",
            "s1",
            17,
            "baseline",
        ),
        rows,
    )


class TestScientificMetrics(unittest.TestCase):

    def test_population_specific_metrics(self):
        group = make_group(
            make_row(
                "a",
                "OK",
                "CERTIFIED",
                total_physical_qubits=100,
                physical_runtime_s_99_percent_upper_bound=5,
            ),
            make_row(
                "b",
                "OK",
                "NO_LOGICAL_CERTIFICATE",
                total_physical_qubits=200,
                physical_runtime_s_99_percent_upper_bound=1000,
            ),
            make_row(
                "c",
                "INFEASIBLE",
                "PHYSICALLY_INFEASIBLE",
                total_physical_qubits=999999,
                physical_runtime_s_99_percent_upper_bound=999999,
            ),
        )

        metrics = scientific_metrics(group)

        self.assertEqual(
            metrics["configuration_count"],
            3,
        )

        self.assertEqual(
            metrics["feasible_total_physical_qubits_min"],
            100,
        )

        self.assertEqual(
            metrics["feasible_total_physical_qubits_median"],
            150,
        )

        self.assertEqual(
            metrics["feasible_total_physical_qubits_max"],
            200,
        )

        self.assertEqual(
            metrics[
                "certified_physical_runtime_s_99_percent_upper_bound_max"
            ],
            5,
        )

        self.assertEqual(
            group_payload(group, "snapshot")["record"]["rows"],
            list(group.rows),
        )

    def test_no_physical_estimates_for_infeasible(self):
        metrics = scientific_metrics(
            make_group(
                make_row(
                    "a",
                    "INFEASIBLE",
                    "PHYSICALLY_INFEASIBLE",
                    total_physical_qubits=999,
                )
            )
        )

        self.assertEqual(
            metrics[
                "feasible_total_physical_qubits_available_count"
            ],
            0,
        )

        self.assertNotIn(
            "feasible_total_physical_qubits_min",
            metrics,
        )

        self.assertNotIn(
            "certified_physical_shots_99_percent_upper_bound_max",
            metrics,
        )

    def test_mixed_assumptions_rejected(self):
        a = make_row("a", "OK", "CERTIFIED")
        b = make_row("b", "OK", "CERTIFIED")

        b["factories"] = 2

        with self.assertRaisesRegex(
            ValueError,
            "mixed group assumption",
        ):
            scientific_parameters(make_group(a, b))

    def test_certified_infeasible_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "not physically feasible",
        ):
            scientific_metrics(
                make_group(
                    make_row(
                        "a",
                        "INFEASIBLE",
                        "CERTIFIED",
                    )
                )
            )

    def test_missing_values_not_zero_filled(self):
        metrics = scientific_metrics(
            make_group(
                make_row(
                    "a",
                    "OK",
                    "CERTIFIED",
                    physical_expected_runtime_s_upper_bound=None,
                )
            )
        )

        self.assertEqual(
            metrics[
                "certified_physical_expected_runtime_s_upper_bound_available_count"
            ],
            0,
        )

        self.assertNotIn(
            "certified_physical_expected_runtime_s_upper_bound_min",
            metrics,
        )


if __name__ == "__main__":
    unittest.main()
