"""Lightweight tests for guarded Clifford+T scalar multiplication benchmarks."""

import contextlib
import csv
import hashlib
import io
import json
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

from benchmark_memory_guard import GIB, GuardLimits, GuardResult
import benchmark_ecc_scalar_logical as benchmark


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


def logical_result(architecture="baseline", bits=1, policy="ccx_chain"):
    source = construction_result(architecture, bits)
    qubits = source["source_qubits"] + 3
    return {
        **benchmark.make_job(architecture, bits, policy),
        "operation": benchmark.OPERATION,
        "field_modulus": 17,
        "curve_order": 19,
        "base_point": [5, 1],
        "qiskit_version": source["qiskit_version"],
        "source_qubits": source["source_qubits"],
        "source_depth": source["source_depth"],
        "source_operations": source["source_operations"],
        "source_gate_counts": source["source_gate_counts"],
        "lowered_qubits": qubits,
        "lowered_depth": 300,
        "lowered_operations": 500,
        "added_clean_ancillas": 3,
        "logical_qubits": qubits,
        "t_count": 30,
        "t_depth": 20,
        "clifford_count": 70,
        "magic_states": 30,
        "gate_counts": {"cx": 65, "h": 5, "t": 20, "tdg": 10},
        "decomposition_method": benchmark.DECOMPOSITION_METHOD,
        "construction_seconds": 0.1,
        "source_metric_seconds": 0.01,
        "lowering_seconds": 0.2,
        "lowered_metric_seconds": 0.01,
        "estimation_seconds": 0.3,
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


class TestScalarLogicalBenchmark(unittest.TestCase):

    def test_smoke_plan(self):
        plan = benchmark.make_plan("smoke")
        self.assertEqual(len(plan), 4)
        self.assertEqual({job["scalar_bits"] for job in plan}, {1})
        self.assertEqual({job["mcx_policy"] for job in plan}, set(benchmark.POLICIES))
        self.assertEqual(
            {job["architecture"] for job in plan}, set(benchmark.ARCHITECTURES),
        )

    def test_scaling_plan(self):
        plan = benchmark.make_plan("scaling")
        self.assertEqual(len(plan), 20)
        self.assertEqual(len({job["job_id"] for job in plan}), 20)
        self.assertEqual({job["scalar_bits"] for job in plan}, set(range(1, 6)))

    def test_explicit_selection_deduplicates(self):
        plan = benchmark.make_plan(
            "scaling", widths=[2, 2], policies=["rccx_chain"],
            architectures=["baseline"],
        )
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["job_id"], "baseline_bits2_rccx_chain")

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

    def test_missing_reference_does_not_start_experiment(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            reference = write_reference(directory, [construction_result()])
            output = directory / "run"
            with patch.object(benchmark, "run_guarded") as guard:
                with self.assertRaisesRegex(ValueError, "Missing measured"):
                    benchmark.run_logical(
                        benchmark.make_plan("smoke"), "smoke", output,
                        reference, GuardLimits(), 60,
                    )
            self.assertFalse(output.exists())
            guard.assert_not_called()

    def test_validate_result_rejects_source_mismatch(self):
        job = benchmark.make_plan("smoke")[0]
        reference = construction_result()
        result = logical_result()
        benchmark.validate_logical_result(result, job, reference)
        result["source_gate_counts"] = {"x": 201}
        with self.assertRaisesRegex(ValueError, "Construction reference mismatch"):
            benchmark.validate_logical_result(result, job, reference)

    def test_validate_result_rejects_ancilla_mismatch(self):
        job = benchmark.make_plan("smoke")[0]
        result = logical_result()
        result["added_clean_ancillas"] += 1
        with self.assertRaisesRegex(ValueError, "ancilla"):
            benchmark.validate_logical_result(result, job, construction_result())

    def test_validate_result_rejects_t_depth_mismatch(self):
        job = benchmark.make_plan("smoke")[0]
        result = logical_result()
        result["t_depth"] = result["t_count"] + 1
        with self.assertRaisesRegex(ValueError, "T-depth"):
            benchmark.validate_logical_result(result, job, construction_result())

    def test_validate_result_rejects_magic_state_mismatch(self):
        job = benchmark.make_plan("smoke")[0]
        result = logical_result()
        result["magic_states"] += 1
        with self.assertRaisesRegex(ValueError, "Magic-state"):
            benchmark.validate_logical_result(result, job, construction_result())

    def test_validate_result_rejects_incorrect_t_gate_counts(self):
        job = benchmark.make_plan("smoke")[0]
        result = logical_result()
        result["gate_counts"]["t"] += 1
        with self.assertRaisesRegex(ValueError, "T-count"):
            benchmark.validate_logical_result(result, job, construction_result())

    def test_worker_calls_existing_lowering_and_estimation(self):
        qiskit = ModuleType("qiskit")
        qiskit.__version__ = "test-version"
        reference = ModuleType("ecc_reference")
        reference.CURVE_ORDER = 19
        reference.GENERATOR = (5, 1)
        builders = ModuleType("ecc_scalar_multiplication")
        existing = ModuleType("benchmark_fault_tolerant")
        existing.POLICIES = benchmark.POLICIES
        source_reference = construction_result("optimized_rccx", 1)

        class FakeCircuit:
            def __init__(self, qubits, depth, size):
                self.num_qubits = qubits
                self._depth = depth
                self._size = size
            def depth(self):
                return self._depth
            def size(self):
                return self._size
            def count_ops(self):
                return {"x": self._size}

        @dataclass(frozen=True)
        class FakeResources:
            logical_qubits: int
            t_count: int
            t_depth: int
            clifford_count: int
            magic_states: int
            gate_counts: dict
            decomposition_method: str = benchmark.DECOMPOSITION_METHOD

        source = FakeCircuit(78, 100, 200)
        lowered = FakeCircuit(81, 300, 500)
        calls = []

        def fake_baseline(**kwargs):
            self.fail("Unexpected baseline builder call.")

        def fake_optimized(*, base_point, scalar_bits):
            self.assertEqual(base_point, (5, 1))
            self.assertEqual(scalar_bits, 1)
            calls.append("build")
            return source

        def fake_lower(circuit, policy):
            self.assertIs(circuit, source)
            self.assertEqual(policy, "rccx_chain")
            calls.append("lower")
            return lowered

        def fake_estimate(circuit):
            self.assertIs(circuit, lowered)
            calls.append("estimate")
            return FakeResources(
                81, 30, 20, 70, 30,
                {"cx": 65, "h": 5, "t": 20, "tdg": 10},
            )

        builders.build_ec_scalar_multiplier_17 = fake_baseline
        builders.build_optimized_ec_scalar_multiplier_17 = fake_optimized
        existing.lower_controlled_x = fake_lower
        existing.estimate_fault_tolerant_resources = fake_estimate

        modules = {
            "qiskit": qiskit,
            "ecc_reference": reference,
            "ecc_scalar_multiplication": builders,
            "benchmark_fault_tolerant": existing,
        }
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "result.json"
            with patch.dict(sys.modules, modules):
                benchmark.logical_worker("optimized_rccx", 1, "rccx_chain", path)

            result = json.loads(path.read_text())
            benchmark.validate_logical_result(
                result, benchmark.make_job("optimized_rccx", 1, "rccx_chain"),
                source_reference,
            )

        self.assertEqual(calls, ["build", "lower", "estimate"])

    def test_measured_and_aborted_jobs_are_separate(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            reference = write_reference(directory)
            output = directory / "run"

            def fake_guard(command, **kwargs):
                architecture, bits, policy, result_file = command[-4:]
                if architecture == "baseline":
                    benchmark.write_json(
                        Path(result_file),
                        logical_result(architecture, int(bits), policy),
                    )
                    return guard_result()
                return guard_result("aborted_memory_guard")

            with patch.object(benchmark, "run_guarded", side_effect=fake_guard):
                code = benchmark.run_logical(
                    benchmark.make_plan("smoke"), "smoke", output,
                    reference, GuardLimits(), 60,
                )

            self.assertEqual(code, 1)
            manifest = json.loads(
                (output / "experiment_manifest.json").read_text()
            )
            self.assertEqual(
                [job["status"] for job in manifest["jobs"]],
                ["measured", "measured", "aborted_memory_guard", "aborted_memory_guard"],
            )
            self.assertEqual(
                manifest["construction_reference_sha256"],
                hashlib.sha256(reference.read_bytes()).hexdigest(),
            )
            self.assertTrue(manifest["source_is_untranspiled"])
            with (output / "logical_resources.csv").open(newline="") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 2)

    def test_success_without_result_is_not_measured(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            reference = write_reference(directory)
            output = directory / "run"
            with patch.object(benchmark, "run_guarded", return_value=guard_result()):
                code = benchmark.run_logical(
                    benchmark.make_plan("smoke"), "smoke", output,
                    reference, GuardLimits(), 60,
                )
            self.assertEqual(code, 1)
            manifest = json.loads(
                (output / "experiment_manifest.json").read_text()
            )
            self.assertEqual(
                [job["status"] for job in manifest["jobs"]],
                ["failed_result"] * 4,
            )

    def test_existing_directory_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            reference = write_reference(directory)
            sentinel = directory / "existing.txt"
            sentinel.write_text("unchanged")
            with self.assertRaises(FileExistsError):
                benchmark.run_logical(
                    benchmark.make_plan("smoke"), "smoke", directory,
                    reference, GuardLimits(), 60,
                )
            self.assertEqual(sentinel.read_text(), "unchanged")


if __name__ == "__main__":
    unittest.main()
