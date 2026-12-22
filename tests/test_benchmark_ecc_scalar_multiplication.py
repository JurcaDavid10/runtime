"""Lightweight tests for the scalar multiplication benchmark controller."""

import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmark_memory_guard import GIB, GuardLimits, GuardResult

import benchmark_ecc_scalar_multiplication as benchmark


def example_result(architecture="baseline", bits=1):
    return {
        "job_id": f"{architecture}_bits{bits}",
        "architecture": architecture,
        "scalar_bits": bits,
        "field_modulus": 17,
        "curve_order": 19,
        "base_point": [5, 1],
        "qiskit_version": "test",
        "source_qubits": 75,
        "source_depth": 100,
        "source_operations": 200,
        "source_gate_counts": {"x": 200},
        "construction_seconds": 0.1,
        "metric_extraction_seconds": 0.01,
    }


def guard_result(status="completed"):
    return GuardResult(
        status=status,
        return_code=0 if status == "completed" else -9,
        elapsed_seconds=0.1,
        peak_rss_bytes=1024,
        minimum_available_bytes=4 * GIB,
        reason=None if status == "completed" else "test termination",
    )


class TestScalarBenchmark(unittest.TestCase):

    def test_smoke_plan(self):
        plan = benchmark.make_plan("smoke")
        self.assertEqual(len(plan), 2)
        self.assertEqual(
            {job["architecture"] for job in plan},
            set(benchmark.ARCHITECTURES),
        )
        self.assertEqual({job["scalar_bits"] for job in plan}, {1})

    def test_construction_plan(self):
        plan = benchmark.make_plan("construction")
        self.assertEqual(len(plan), 10)
        self.assertEqual(len({job["job_id"] for job in plan}), 10)
        self.assertEqual(
            {job["scalar_bits"] for job in plan},
            set(range(1, 6)),
        )

    def test_plan_only_does_not_run_workers(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "not-created"

            with patch.object(benchmark, "run_guarded") as guard:
                with contextlib.redirect_stdout(io.StringIO()):
                    code = benchmark.main([
                        "--profile", "construction",
                        "--plan-only",
                        "--output-dir", str(output),
                    ])

            self.assertEqual(code, 0)
            self.assertFalse(output.exists())
            guard.assert_not_called()

    def test_validate_result_rejects_mismatched_metadata(self):
        job = benchmark.make_plan("smoke")[0]
        benchmark.validate_result(example_result(), job)

        with self.assertRaises(ValueError):
            benchmark.validate_result(example_result(bits=2), job)

    def test_measured_and_aborted_jobs_are_separate(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "run"

            def fake_guard(command, **kwargs):
                architecture, bits, result_file = command[-3:]
                if architecture == "baseline":
                    benchmark.write_json(
                        Path(result_file),
                        example_result(architecture, int(bits)),
                    )
                    return guard_result()

                return guard_result("aborted_memory_guard")

            with patch.object(benchmark, "run_guarded", side_effect=fake_guard):
                code = benchmark.run_construction(
                    "smoke", output, GuardLimits(), 60,
                )

            self.assertEqual(code, 1)
            manifest = json.loads(
                (output / "experiment_manifest.json").read_text()
            )
            self.assertEqual(
                [job["status"] for job in manifest["jobs"]],
                ["measured", "aborted_memory_guard"],
            )
            self.assertEqual(
                manifest["status"],
                "finished_with_unmeasured_configurations",
            )
            with (output / "construction_resources.csv").open(newline="") as file:
                rows = list(csv.DictReader(file))

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["architecture"], "baseline")

    def test_success_without_result_is_not_measured(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "run"

            with patch.object(
                benchmark,
                "run_guarded",
                return_value=guard_result(),
            ):
                code = benchmark.run_construction(
                    "smoke", output, GuardLimits(), 60,
                )

            self.assertEqual(code, 1)
            manifest = json.loads(
                (output / "experiment_manifest.json").read_text()
            )
            self.assertEqual(
                [job["status"] for job in manifest["jobs"]],
                ["failed_result", "failed_result"],
            )

    def test_existing_directory_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            sentinel = output / "existing.txt"
            sentinel.write_text("unchanged")

            with self.assertRaises(FileExistsError):
                benchmark.run_construction(
                    "smoke", output, GuardLimits(), 60,
                )

            self.assertEqual(sentinel.read_text(), "unchanged")


if __name__ == "__main__":
    unittest.main()
