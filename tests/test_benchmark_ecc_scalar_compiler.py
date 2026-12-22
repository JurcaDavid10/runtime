"""Lightweight tests for guarded scalar multiplication compilation."""

import contextlib
import csv
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

from benchmark_memory_guard import GIB, GuardLimits, GuardResult
import benchmark_ecc_scalar_compiler as benchmark


def construction_result(architecture="baseline", bits=1):
    return {
        "job_id": f"{architecture}_bits{bits}",
        "architecture": architecture,
        "scalar_bits": bits,
        "field_modulus": 17,
        "curve_order": 19,
        "base_point": [5, 1],
        "qiskit_version": "test-version",
        "source_qubits": (74 if architecture == "baseline" else 77) + bits,
        "source_depth": 100 * bits,
        "source_operations": 200 * bits,
        "source_gate_counts": {"x": 200 * bits},
        "construction_seconds": 0.1,
        "metric_extraction_seconds": 0.01,
    }


def compiler_result(architecture="baseline", bits=1, level=0, seed=42):
    reference = construction_result(architecture, bits)
    return {
        **benchmark.make_job(architecture, bits, level, seed),
        "operation": benchmark.OPERATION,
        "field_modulus": 17,
        "curve_order": 19,
        "base_point": [5, 1],
        "basis_gates": ["u", "cx"],
        "qiskit_version": reference["qiskit_version"],
        "source_qubits": reference["source_qubits"],
        "source_depth": reference["source_depth"],
        "source_operations": reference["source_operations"],
        "compiled_qubits": reference["source_qubits"],
        "compiled_depth": 500,
        "compiled_operations": 1000,
        "cx_count": 400,
        "u_count": 600,
        "two_qubit_depth": 300,
        "transpilation_seconds": 0.2,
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


def write_reference(directory, rows=None):
    if rows is None:
        rows = [construction_result(arch) for arch in benchmark.ARCHITECTURES]
    reference = directory / "construction_resources.json"
    benchmark.write_json(reference, rows)
    return reference


class TestScalarCompilerBenchmark(unittest.TestCase):

    def test_smoke_plan(self):
        plan = benchmark.make_plan("smoke")
        self.assertEqual(len(plan), 2)
        self.assertEqual({job["scalar_bits"] for job in plan}, {1})
        self.assertEqual({job["optimization_level"] for job in plan}, {0})
        self.assertEqual({job["seed"] for job in plan}, {42})
        self.assertEqual(
            {job["architecture"] for job in plan},
            set(benchmark.ARCHITECTURES),
        )

    def test_scaling_plan(self):
        plan = benchmark.make_plan("scaling")
        self.assertEqual(len(plan), 20)
        self.assertEqual(len({job["job_id"] for job in plan}), 20)
        self.assertEqual({job["scalar_bits"] for job in plan}, set(range(1, 6)))
        self.assertEqual({job["optimization_level"] for job in plan}, {0, 2})

    def test_explicit_selection_deduplicates(self):
        plan = benchmark.make_plan(
            "scaling", widths=[2, 2], levels=[3],
            seeds=[42, 99, 42], architectures=["baseline"],
        )
        self.assertEqual(len(plan), 2)
        self.assertEqual(
            [job["job_id"] for job in plan],
            ["baseline_bits2_L3_seed42", "baseline_bits2_L3_seed99"],
        )

    def test_plan_only_does_not_read_reference_or_spawn(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "not-created"
            with patch.object(benchmark, "run_guarded") as guard:
                with patch.object(benchmark, "load_construction_reference") as read:
                    with contextlib.redirect_stdout(io.StringIO()):
                        code = benchmark.main([
                            "--profile", "smoke", "--plan-only",
                            "--output-dir", str(output),
                        ])

            self.assertEqual(code, 0)
            self.assertFalse(output.exists())
            guard.assert_not_called()
            read.assert_not_called()

    def test_reference_hash_and_duplicate_detection(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            path = write_reference(directory)

            rows, digest = benchmark.load_construction_reference(path)
            self.assertEqual(len(rows), 2)
            self.assertEqual(digest, hashlib.sha256(path.read_bytes()).hexdigest())

            write_reference(directory, [construction_result()] * 2)
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                benchmark.load_construction_reference(path)

    def test_missing_reference_does_not_start_experiment(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            reference = write_reference(directory, [construction_result()])
            output = directory / "run"

            with patch.object(benchmark, "run_guarded") as guard:
                with self.assertRaisesRegex(ValueError, "Missing measured"):
                    benchmark.run_compiler(
                        benchmark.make_plan("smoke"), "smoke", output,
                        reference, GuardLimits(), 60,
                    )

            self.assertFalse(output.exists())
            guard.assert_not_called()

    def test_validate_result_rejects_source_mismatch(self):
        job = benchmark.make_plan("smoke")[0]
        reference = construction_result()
        result = compiler_result()

        benchmark.validate_compiler_result(result, job, reference)
        result["source_depth"] += 1
        with self.assertRaisesRegex(ValueError, "Construction reference mismatch"):
            benchmark.validate_compiler_result(result, job, reference)

    def test_validate_result_rejects_invalid_compiled_counts(self):
        job = benchmark.make_plan("smoke")[0]
        result = compiler_result()
        result["cx_count"] += 1
        with self.assertRaisesRegex(ValueError, "gate counts"):
            benchmark.validate_compiler_result(result, job, construction_result())

    def test_worker_calls_existing_compiler_helper(self):
        qiskit = ModuleType("qiskit")
        qiskit.__version__ = "test-version"
        reference = ModuleType("ecc_reference")
        reference.CURVE_ORDER = 19
        reference.GENERATOR = (5, 1)
        builders = ModuleType("ecc_scalar_multiplication")
        existing = ModuleType("benchmark_cryptographic_arithmetic")
        existing.BASIS_GATES = ["u", "cx"]

        def fake_baseline(*, base_point, scalar_bits):
            self.assertEqual(base_point, (5, 1))
            self.assertEqual(scalar_bits, 1)
            return "source-circuit"

        def fake_optimized(**kwargs):
            self.fail("Unexpected optimized builder call.")

        def fake_helper(operation, architecture, builder, optimization_level, seed):
            self.assertEqual(operation, benchmark.OPERATION)
            self.assertEqual(architecture, "baseline")
            self.assertEqual(optimization_level, 0)
            self.assertEqual(seed, 42)
            self.assertEqual(builder(), "source-circuit")

            result = compiler_result()
            helper_fields = (
                "operation", "architecture", "optimization_level", "seed",
                "source_qubits", "source_depth", "source_operations",
                "compiled_qubits", "compiled_depth", "compiled_operations",
                "cx_count", "u_count", "two_qubit_depth", "transpilation_seconds",
            )
            return {key: result[key] for key in helper_fields}

        builders.build_ec_scalar_multiplier_17 = fake_baseline
        builders.build_optimized_ec_scalar_multiplier_17 = fake_optimized
        existing.benchmark_circuit = fake_helper

        modules = {
            "qiskit": qiskit,
            "ecc_reference": reference,
            "ecc_scalar_multiplication": builders,
            "benchmark_cryptographic_arithmetic": existing,
        }
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "result.json"

            with patch.dict(sys.modules, modules):
                benchmark.compiler_worker("baseline", 1, 0, 42, path)

            result = json.loads(path.read_text())
            benchmark.validate_compiler_result(
                result, benchmark.make_plan("smoke")[0], construction_result(),
            )

    def test_measured_and_aborted_jobs_are_separate(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            reference = write_reference(directory)
            output = directory / "run"

            def fake_guard(command, **kwargs):
                architecture, bits, level, seed, result_file = command[-5:]
                if architecture == "baseline":
                    benchmark.write_json(
                        Path(result_file),
                        compiler_result(architecture, int(bits), int(level), int(seed)),
                    )
                    return guard_result()
                return guard_result("aborted_memory_guard")

            with patch.object(benchmark, "run_guarded", side_effect=fake_guard):
                code = benchmark.run_compiler(
                    benchmark.make_plan("smoke"), "smoke", output,
                    reference, GuardLimits(), 60,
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
                manifest["construction_reference_sha256"],
                hashlib.sha256(reference.read_bytes()).hexdigest(),
            )
            self.assertEqual(
                manifest["status"], "finished_with_unmeasured_configurations",
            )
            with (output / "compiler_resources.csv").open(newline="") as file:
                rows = list(csv.DictReader(file))

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["architecture"], "baseline")

    def test_success_without_result_is_not_measured(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            reference = write_reference(directory)
            output = directory / "run"

            with patch.object(benchmark, "run_guarded", return_value=guard_result()):
                code = benchmark.run_compiler(
                    benchmark.make_plan("smoke"), "smoke", output,
                    reference, GuardLimits(), 60,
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
            directory = Path(temporary)
            reference = write_reference(directory)
            sentinel = directory / "existing.txt"
            sentinel.write_text("unchanged")

            with self.assertRaises(FileExistsError):
                benchmark.run_compiler(
                    benchmark.make_plan("smoke"), "smoke", directory,
                    reference, GuardLimits(), 60,
                )

            self.assertEqual(sentinel.read_text(), "unchanged")


if __name__ == "__main__":
    unittest.main()
