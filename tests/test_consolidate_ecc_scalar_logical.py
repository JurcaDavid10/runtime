"""Tests for guarded logical results, comparisons, and fixed holdout predictions."""

import csv
import hashlib
import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

from benchmark_memory_guard import GIB, GuardLimits
from benchmark_ecc_scalar_logical import (
    ARCHITECTURES, DECOMPOSITION_METHOD, OPERATION, make_plan, write_json,
)
from consolidate_ecc_scalar_logical import batch_name, consolidate


# Independent fixture values from the expected one-bit measurements.
SLOPES = {
    ("baseline", "ccx_chain"): (1841385, 942815),
    ("baseline", "rccx_chain"): (1217193, 753704),
    ("optimized_rccx", "ccx_chain"): (1440489, 788929),
    ("optimized_rccx", "rccx_chain"): (1217193, 728413),
}


def fixture(root):
    plan = make_plan("scaling")
    construction = []
    groups = {}
    for bits in range(1, 6):
        for architecture in ARCHITECTURES:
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
    for job in plan:
        groups.setdefault(batch_name(job["scalar_bits"]), []).append(job)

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
            arch = job["architecture"]
            bits = job["scalar_bits"]
            policy = job["mcx_policy"]
            job_id = job["job_id"]
            result_file = f"jobs/{job_id}/result.json"
            log_file = f"jobs/{job_id}/worker.log"
            (directory / log_file).parent.mkdir(parents=True)
            (directory / log_file).write_text("test worker log\n", encoding="utf-8")
            statuses.append({
                **job,
                "status": "measured",
                "guard_status": "completed",
                "return_code": 0,
                "elapsed_seconds": 1.0,
                "peak_rss_bytes": GIB,
                "minimum_available_bytes": 3 * GIB,
                "effective_timeout_seconds": 1800,
                "reason": None,
                "result_file": result_file,
                "log_file": log_file,
            })
            src = construction_by_id[f"{arch}_bits{bits}"]
            t_slope, depth_slope = SLOPES[arch, policy]
            t_count = t_slope * bits
            clifford_count = 2 * t_count
            qubits = src["source_qubits"] + 3
            resources.append({
                **job,
                "operation": OPERATION,
                "field_modulus": src["field_modulus"],
                "curve_order": src["curve_order"],
                "base_point": src["base_point"],
                "qiskit_version": src["qiskit_version"],
                "source_qubits": src["source_qubits"],
                "source_depth": src["source_depth"],
                "source_operations": src["source_operations"],
                "source_gate_counts": src["source_gate_counts"],
                "lowered_qubits": qubits,
                "lowered_depth": 300 * bits,
                "lowered_operations": 500 * bits,
                "added_clean_ancillas": 3,
                "logical_qubits": qubits,
                "t_count": t_count,
                "t_depth": depth_slope * bits,
                "clifford_count": clifford_count,
                "magic_states": t_count,
                "gate_counts": {"cx": clifford_count, "t": t_count},
                "decomposition_method": DECOMPOSITION_METHOD,
                "construction_seconds": 0.1,
                "source_metric_seconds": 0.01,
                "lowering_seconds": 0.2,
                "lowered_metric_seconds": 0.01,
                "estimation_seconds": 0.3,
            })
            write_json(directory / result_file, resources[-1])
        write_json(directory / "logical_resources.json", resources)
        write_json(directory / "experiment_manifest.json", {
            "stage": "logical",
            "operation": OPERATION,
            "decomposition_method": DECOMPOSITION_METHOD,
            "source_is_untranspiled": True,
            "construction_reference_sha256": reference_hash,
            "guard_limits": asdict(GuardLimits()),
            "status": "measurements_complete",
            "jobs": statuses,
        })


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class TestLogicalConsolidation(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        fixture(self.root)
        self.output = self.root / "logical_consolidated"
        self.batch = self.root / "logical_bits5"
        self.manifest_path = self.batch / "experiment_manifest.json"
        self.resources_path = self.batch / "logical_resources.json"

    def test_complete_matrix_and_exact_predictions(self):
        summary = consolidate(self.root, self.output)
        self.assertEqual(summary["attempted_count"], 20)
        self.assertEqual(summary["measured_count"], 20)
        self.assertEqual(summary["architecture_comparison_counts"], {"matched": 10})
        self.assertEqual(summary["policy_comparison_counts"], {"matched": 10})
        model = summary["prediction_model"]
        self.assertEqual(model["configuration_counts"], {"exact_match": 20})
        self.assertEqual(model["holdout_configuration_counts"], {"exact_match": 8})
        self.assertEqual(model["holdout_exact_metric_count"], 24)
        self.assertEqual(model["holdout_metric_count"], 24)
        predictions = read_json(self.output / "scaling_prediction_validation.json")
        self.assertEqual(len(predictions), 20)
        self.assertEqual(
            sum(row["model_subset"] == "holdout" for row in predictions), 8
        )
        self.assertEqual(len(read_json(self.output / "logical_resources.json")), 20)
        with (self.output / "configuration_status.csv").open(newline="") as file:
            statuses = list(csv.DictReader(file))
        self.assertEqual(len(statuses), 20)
        for job in statuses:
            self.assertTrue((self.root / job["log_file"]).is_file())
            self.assertTrue((self.root / job["result_file"]).is_file())
            self.assertEqual(job["result_present"], "True")
            self.assertEqual(len(job["source_manifest_sha256"]), 64)

    def test_architecture_and_policy_comparisons(self):
        consolidate(self.root, self.output)
        arch = read_json(self.output / "architecture_comparison.json")
        policies = read_json(self.output / "policy_comparison.json")
        self.assertEqual(len(arch), 10)
        self.assertEqual(len(policies), 10)
        row = next(r for r in arch if r["scalar_bits"] == 5
                   and r["mcx_policy"] == "rccx_chain")
        self.assertEqual(row["rccx_change_pct_t_count"], 0)
        self.assertLess(row["rccx_change_pct_t_depth"], 0)
        self.assertEqual(row["rccx_logical_qubits"] - row["baseline_logical_qubits"], 3)
        row = next(r for r in policies if r["scalar_bits"] == 5
                   and r["architecture"] == "baseline")
        self.assertAlmostEqual(row["rccx_chain_change_pct_t_count"], -33.898, places=2)

    def abort_last_job(self, status):
        manifest = read_json(self.manifest_path)
        job = manifest["jobs"][-1]
        job.update(status=status, guard_status=status, return_code=-9, reason="test abort")
        manifest["status"] = "finished_with_unmeasured_configurations"
        write_json(self.manifest_path, manifest)
        rows = read_json(self.resources_path)
        rows = [row for row in rows if row["job_id"] != job["job_id"]]
        write_json(self.resources_path, rows)
        (self.batch / job["result_file"]).unlink()
        return job["job_id"]

    def test_memory_abort_preserved(self):
        job_id = self.abort_last_job("aborted_memory_guard")
        summary = consolidate(self.root, self.output)
        self.assertEqual(summary["measured_count"], 19)
        self.assertEqual(summary["status_counts"], {"measured": 19, "aborted_memory_guard": 1})
        self.assertEqual(summary["architecture_comparison_counts"], {"matched": 9, "unmatched": 1})
        self.assertEqual(summary["policy_comparison_counts"], {"matched": 9, "unmatched": 1})
        self.assertEqual(summary["prediction_model"]["holdout_exact_metric_count"], 21)
        prediction = next(r for r in read_json(
            self.output / "scaling_prediction_validation.json") if r["job_id"] == job_id)
        self.assertEqual(prediction["prediction_status"], "unmeasured")
        self.assertIsNone(prediction["measured_t_count"])
        self.assertIsNone(prediction["error_t_count"])
        row = next(r for r in read_json(self.output / "architecture_comparison.json")
                   if r["comparison_status"] == "unmatched")
        self.assertIsNone(row["rccx_change_pct_t_count"])
        self.assertIsNone(row["rccx_peak_rss_bytes"])

    def test_timeout_preserved(self):
        self.abort_last_job("aborted_timeout")
        summary = consolidate(self.root, self.output)
        self.assertEqual(summary["status_counts"]["aborted_timeout"], 1)

    def test_holdout_mismatch_is_reported_not_refit(self):
        rows = read_json(self.resources_path)
        rows[-1]["t_depth"] += 1
        write_json(self.resources_path, rows)
        write_json(self.batch / "jobs" / rows[-1]["job_id"] / "result.json", rows[-1])
        summary = consolidate(self.root, self.output)
        model = summary["prediction_model"]
        self.assertEqual(model["holdout_configuration_counts"], {"exact_match": 7, "mismatch": 1})
        self.assertEqual(model["holdout_exact_metric_count"], 23)
        predictions = read_json(self.output / "scaling_prediction_validation.json")
        self.assertEqual(predictions[-1]["error_t_depth"], 1)
        self.assertEqual(predictions[-1]["predicted_t_depth"], 3642065)

    def reject_manifest_change(self, key, value, message):
        manifest = read_json(self.manifest_path)
        manifest[key] = value
        write_json(self.manifest_path, manifest)
        with self.assertRaisesRegex(ValueError, message):
            consolidate(self.root, self.output)
        self.assertFalse(self.output.exists())

    def test_reference_hash_mismatch(self):
        self.reject_manifest_change("construction_reference_sha256", "bad", "reference hash mismatch")

    def test_wrong_decomposition(self):
        self.reject_manifest_change("decomposition_method", "other", "incompatible experiment metadata")

    def test_transpiled_source_rejected(self):
        self.reject_manifest_change("source_is_untranspiled", False, "incompatible experiment metadata")

    def test_unfinalized_manifest_rejected(self):
        self.reject_manifest_change("status", "running", "not finalized")

    def test_guard_limit_mismatch(self):
        self.reject_manifest_change("guard_limits", {}, "inconsistent guard limits")

    def test_duplicate_job_rejected(self):
        jobs = read_json(self.manifest_path)["jobs"]
        self.reject_manifest_change("jobs", jobs + [jobs[0]], "duplicate jobs")

    def test_duplicate_resource_rejected(self):
        rows = read_json(self.resources_path)
        write_json(self.resources_path, rows + [rows[0]])
        with self.assertRaisesRegex(ValueError, "duplicate resource"):
            consolidate(self.root, self.output)
        self.assertFalse(self.output.exists())

    def test_worker_result_mismatch_rejected(self):
        row = read_json(self.resources_path)[0]
        row["t_depth"] += 1
        write_json(self.batch / "jobs" / row["job_id"] / "result.json", row)
        with self.assertRaisesRegex(ValueError, "worker result mismatch"):
            consolidate(self.root, self.output)
        self.assertFalse(self.output.exists())

    def test_source_reference_mismatch_rejected(self):
        rows = read_json(self.resources_path)
        rows[0]["source_depth"] += 1
        write_json(self.resources_path, rows)
        write_json(self.batch / "jobs" / rows[0]["job_id"] / "result.json", rows[0])
        with self.assertRaisesRegex(ValueError, "Construction reference mismatch"):
            consolidate(self.root, self.output)
        self.assertFalse(self.output.exists())

    def test_missing_log_rejected(self):
        job = read_json(self.manifest_path)["jobs"][0]
        (self.batch / job["log_file"]).unlink()
        with self.assertRaisesRegex(ValueError, "missing worker log"):
            consolidate(self.root, self.output)
        self.assertFalse(self.output.exists())

    def test_existing_output_directory_protected(self):
        self.output.mkdir()
        sentinel = self.output / "untouched.txt"
        sentinel.write_text("unchanged", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            consolidate(self.root, self.output)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "unchanged")


if __name__ == "__main__":
    unittest.main()
