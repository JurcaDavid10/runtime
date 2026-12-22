"""Tests for lossless compiler consolidation with memory-aborted jobs."""

import csv
import hashlib
import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

from benchmark_memory_guard import GIB, GuardLimits
from benchmark_ecc_scalar_compiler import (
    OPERATION,
    EXPECTED_BASIS,
    make_plan,
    write_json,
)
from consolidate_ecc_scalar_compiler import batch_name, consolidate


ABORTED = {
    ("baseline", 4, 2),
    ("optimized_rccx", 5, 0),
    ("baseline", 5, 2),
    ("optimized_rccx", 5, 2),
}


def fixture(root):
    plan = make_plan("scaling")
    construction = []
    groups = {}

    for job in plan:
        architecture = job["architecture"]
        bits = job["scalar_bits"]
        level = job["optimization_level"]
        groups.setdefault(batch_name(bits, level), []).append(job)
        if level == 0:
            construction.append({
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
            })

    reference = root / "construction_first" / "construction_resources.json"
    reference.parent.mkdir(parents=True)
    write_json(reference, construction)
    reference_hash = hashlib.sha256(reference.read_bytes()).hexdigest()
    construction_by_id = {row["job_id"]: row for row in construction}

    for name, jobs in groups.items():
        directory = root / name
        directory.mkdir()
        statuses = []
        resources = []

        for job in jobs:
            architecture = job["architecture"]
            bits = job["scalar_bits"]
            level = job["optimization_level"]
            job_id = job["job_id"]
            aborted = (architecture, bits, level) in ABORTED

            result_file = f"jobs/{job_id}/result.json"
            log_file = f"jobs/{job_id}/worker.log"
            (directory / log_file).parent.mkdir(parents=True)
            (directory / log_file).write_text("test worker log\n")

            statuses.append({
                **job,
                "status": "aborted_memory_guard" if aborted else "measured",
                "guard_status": "aborted_memory_guard" if aborted else "completed",
                "return_code": -9 if aborted else 0,
                "elapsed_seconds": 0.5,
                "peak_rss_bytes": 6 * GIB + 1 if aborted else GIB,
                "minimum_available_bytes": 3 * GIB,
                "effective_timeout_seconds": 1800,
                "reason": "Memory limit exceeded." if aborted else None,
                "result_file": result_file,
                "log_file": log_file,
            })
            if aborted:
                continue

            source = construction_by_id[f"{architecture}_bits{bits}"]
            scale = 100 if architecture == "baseline" else 80
            resources.append({
                **job,
                "operation": OPERATION,
                "field_modulus": 17,
                "curve_order": 19,
                "base_point": [5, 1],
                "basis_gates": list(EXPECTED_BASIS),
                "qiskit_version": "test-version",
                "source_qubits": source["source_qubits"],
                "source_depth": source["source_depth"],
                "source_operations": source["source_operations"],
                "compiled_qubits": source["source_qubits"],
                "compiled_depth": 5 * scale * bits,
                "compiled_operations": 10 * scale * bits,
                "cx_count": 4 * scale * bits,
                "u_count": 6 * scale * bits,
                "two_qubit_depth": 3 * scale * bits,
                "transpilation_seconds": 1.0,
            })
            write_json(directory / result_file, resources[-1])

        write_json(directory / "compiler_resources.json", resources)
        write_json(directory / "experiment_manifest.json", {
            "stage": "compiler",
            "operation": OPERATION,
            "basis_gates": list(EXPECTED_BASIS),
            "construction_reference_sha256": reference_hash,
            "guard_limits": asdict(GuardLimits()),
            "status": (
                "measurements_complete" if len(resources) == len(jobs)
                else "finished_with_unmeasured_configurations"
            ),
            "jobs": statuses,
        })


class TestCompilerConsolidation(unittest.TestCase):

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        fixture(self.root)
        self.output = self.root / "compiler_consolidated"

    def test_complete_matrix_preserves_aborts(self):
        summary = consolidate(self.root, self.output)
        self.assertEqual(summary["attempted_count"], 20)
        self.assertEqual(summary["measured_count"], 16)
        self.assertEqual(summary["status_counts"], {
            "measured": 16, "aborted_memory_guard": 4,
        })
        self.assertEqual(summary["comparison_counts"], {
            "matched": 7, "unmatched": 2, "unmeasured": 1,
        })
        with (self.output / "configuration_status.csv").open(newline="") as file:
            statuses = list(csv.DictReader(file))
        self.assertEqual(len(statuses), 20)
        for job in statuses:
            self.assertTrue((self.root / job["log_file"]).is_file())
            if job["status"] == "aborted_memory_guard":
                self.assertEqual(job["result_present"], "False")

        rows = json.loads((self.output / "compiler_resources.json").read_text())
        self.assertEqual(len(rows), 16)

    def test_unmatched_configurations_have_no_relative_metrics(self):
        consolidate(self.root, self.output)
        rows = json.loads((self.output / "architecture_comparison.json").read_text())
        self.assertEqual(len(rows), 10)
        for row in rows:
            change = row["rccx_change_pct_compiled_operations"]
            if row["comparison_status"] == "matched":
                self.assertEqual(change, -20.0)
            else:
                self.assertIsNone(change)

    def test_reference_hash_mismatch_is_rejected(self):
        path = self.root / "compiler_smoke_first" / "experiment_manifest.json"
        manifest = json.loads(path.read_text())
        manifest["construction_reference_sha256"] = "invalid"
        write_json(path, manifest)
        with self.assertRaisesRegex(ValueError, "reference hash mismatch"):
            consolidate(self.root, self.output)
        self.assertFalse(self.output.exists())

    def test_duplicate_job_is_rejected(self):
        path = self.root / "compiler_smoke_first" / "experiment_manifest.json"
        manifest = json.loads(path.read_text())
        manifest["jobs"].append(manifest["jobs"][0])
        write_json(path, manifest)
        with self.assertRaisesRegex(ValueError, "duplicate jobs"):
            consolidate(self.root, self.output)
        self.assertFalse(self.output.exists())

    def test_worker_result_mismatch_is_rejected(self):
        path = (
            self.root / "compiler_smoke_first" / "jobs"
            / "baseline_bits1_L0_seed42" / "result.json"
        )
        result = json.loads(path.read_text())
        result["compiled_operations"] += 1
        write_json(path, result)
        with self.assertRaisesRegex(ValueError, "worker result mismatch"):
            consolidate(self.root, self.output)
        self.assertFalse(self.output.exists())

    def test_existing_output_directory_is_protected(self):
        self.output.mkdir()
        sentinel = self.output / "untouched.txt"
        sentinel.write_text("unchanged")
        with self.assertRaises(FileExistsError):
            consolidate(self.root, self.output)
        self.assertEqual(sentinel.read_text(), "unchanged")


if __name__ == "__main__":
    unittest.main()
