import copy
import json
import tempfile
import unittest

from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import import_ecc_ecdlp_physical_mlflow as bench

from q8s.runtime.qprov.surface_code_resources import (
    SurfaceCodeAssumptions,
)


def fixture():

    assumptions = asdict(
        SurfaceCodeAssumptions(
            residual_magic_error=1e-10
        )
    )

    ready = {
        **assumptions,

        "job_id": "baseline_k5_ell5_ccx_chain_eps0.001",

        "architecture": "baseline",

        "k_bits": 5,
        "ell_bits": 5,

        "mcx_policy": "ccx_chain",

        "epsilon_per_rotation": 0.001,

        "physical_status": "OK",

        "model": "surface_code_serial_scenario_v1",

        "logical_qubits": 87,

        "t_count": 18_510_714,

        "code_distance": 25,

        "total_physical_qubits": 277_278,

        "serial_runtime_s": 2319.78535,

        "modeled_failure_union_bound": 0.003,
    }

    missing = {
        **assumptions,

        "job_id": "missing",

        "physical_status": "NOT_EVALUATED",

        "model": ready["model"],
    }

    datasets = {}

    for stage, count in zip(
        bench.STAGES, (2, 6, 27)
    ):

        datasets[stage] = [
            {
                **row,
                "scenario_id": f"scenario_{i}",
            }
            for i in range(count)
            for row in (ready, missing)
        ]

    summary = {
        "total_scenario_records": 70,

        "minimum_tested_space_time": {
            "baseline": {
                "factories": 8,

                "modeled_physical_qubit_seconds":
                567_719_833.94,
            },
        },
    }

    return datasets, summary


class TestPhysicalMLflowPlan(unittest.TestCase):

    def setUp(self):

        self.datasets, self.summary = fixture()

    def test_grouped_plan_has_36_runs_and_preserves_every_row(self):

        specs = bench.make_specs(
            self.datasets,
            self.summary,
            "snapshot",
            (),
        )

        self.assertEqual(len(specs), 36)

        self.assertEqual(
            len({s.key for s in specs}), 36
        )

        scenario_specs = [
            s for s in specs
            if s.stage != "summary"
        ]

        self.assertEqual(
            sum(
                len(s.record["rows"])
                for s in scenario_specs
            ),
            70,
        )

        plan = bench.plan_summary(
            specs,
            "snapshot",
            bench.EXPERIMENT,
            "local",
        )

        self.assertEqual(
            plan["stage_counts"],
            {
                "reference_scenarios": 2,
                "factory_tradeoffs": 6,
                "hardware_sensitivity": 27,
                "summary": 1,
            },
        )

        self.assertEqual(
            plan["feasible_records"], 35
        )

        self.assertEqual(
            plan["not_evaluated_records"], 35
        )

    def test_infeasible_scenario_does_not_log_physical_estimates(self):

        row = dict(
            self.datasets[bench.STAGES[0]][0]
        )

        row["physical_status"] = "INFEASIBLE"

        spec = bench.scenario_spec(
            "stage", "id", [row]
        )

        self.assertEqual(
            spec.metrics["infeasible_records"], 1
        )

        self.assertNotIn(
            "total_physical_qubits_min",
            spec.metrics,
        )

        self.assertNotIn(
            "baseline_full_width_code_distance",
            spec.metrics,
        )

    def test_mixed_assumptions_rejected(self):

        rows = copy.deepcopy(
            self.datasets[bench.STAGES[0]][:2]
        )

        rows[1]["factories"] = 8

        with self.assertRaisesRegex(
            ValueError,
            "Inconsistent hardware assumptions",
        ):
            bench.scenario_spec(
                "stage", "id", rows
            )

    def test_summary_record_count_mismatch_rejected(self):

        self.summary["total_scenario_records"] += 1

        with self.assertRaisesRegex(
            ValueError,
            "Summary scenario record count mismatch",
        ):
            bench.make_specs(
                self.datasets,
                self.summary,
                "snapshot",
                (),
            )

    def test_snapshot_integrity_and_tampering(self):

        with tempfile.TemporaryDirectory() as tmp:

            root = Path(tmp)

            logical = root / "logical_source"

            out = root / "comparison_reports"

            def write(directory, names):

                directory.mkdir(
                    parents=True,
                    exist_ok=True,
                )

                digests = {}

                for name in names:

                    path = directory / name

                    path.write_text(
                        "{}\n",
                        encoding="utf-8",
                    )

                    digests[name] = (
                        bench.read_verified(path)[1]
                    )

                return digests

            src = write(
                logical,
                (
                    "experiment_manifest.json",
                    "logical_resources.csv",
                    "logical_resources.json",
                ),
            )

            physical = write(
                root / "logical_inputs",
                (
                    "experiment_manifest.json",
                    "physical_inputs.csv",
                    "physical_inputs.json",
                ),
            )

            hashes = {
                "logical_inputs": {
                    "logical_source": src,
                    "physical_inputs": physical,
                },

                "physical_datasets": {
                    stage: write(
                        root / stage,
                        (
                            "experiment_manifest.json",
                            "physical_resources.csv",
                            "physical_resources.json",
                        ),
                    )
                    for stage in bench.STAGES
                },
            }

            outputs = write(
                out,
                (
                    *bench.report.PLOTS,
                    "physical_resource_report.md",
                    "summary_metrics.json",
                ),
            )

            summary_path = out / "summary_metrics.json"

            summary_path.write_text(
                json.dumps(self.summary)
            )

            outputs["summary_metrics.json"] = (
                bench.read_verified(summary_path)[1]
            )

            manifest = {
                "schema_version": 1,

                "stage": "ecdlp_physical_comparison_reports",

                "model": "surface_code_serial_scenario_v1",

                "total_scenario_records": 70,

                "input_sha256": hashes,

                "output_sha256": outputs,
            }

            (out / "report_manifest.json").write_text(
                json.dumps(manifest)
            )

            with patch.object(
                bench.report,
                "load_datasets",
                return_value=(self.datasets, hashes),
            ), patch.object(
                bench.report,
                "build_summary",
                return_value=self.summary,
            ):

                a = bench.load_snapshot(
                    root, logical, out
                )

                b = bench.load_snapshot(
                    root, logical, out
                )

                self.assertEqual(a[2], b[2])

                self.assertEqual(len(a[3]), 25)

                target = out / bench.report.PLOTS[0]

                target.write_bytes(
                    target.read_bytes() + b"x"
                )

                with self.assertRaises(ValueError):

                    bench.load_snapshot(
                        root, logical, out
                    )


if __name__ == "__main__":
    unittest.main()
