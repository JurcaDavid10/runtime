"""Reporting regression tests with synthetic consolidated datasets."""

from dataclasses import asdict
import json
import math
from pathlib import Path
import shutil
import tempfile
import unittest

from benchmark_memory_guard import GIB, GuardLimits
from benchmark_ecc_scalar_multiplication import write_json
from consolidate_ecc_scalar_compiler import consolidate as consolidate_compiler
from consolidate_ecc_scalar_logical import consolidate as consolidate_logical
from test_consolidate_ecc_scalar_compiler import fixture as compiler_fixture
from test_consolidate_ecc_scalar_logical import fixture as logical_fixture
from validate_ecc_scalar_composition import compare_prediction, make_plan as component_plan
import report_ecc_scalar_multiplication as report


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fixture(root):
    root.mkdir()
    compiler_fixture(root)
    consolidate_compiler(root, root / "compiler_consolidated")
    temporary = root / "logical_fixture"
    temporary.mkdir()
    logical_fixture(temporary)
    consolidate_logical(temporary, temporary / "logical_consolidated")
    # Both pre-existing consolidation fixtures use the same synthetic source.
    source = root / "construction_first" / "construction_resources.json"
    assert source.read_bytes() == (
        temporary / "construction_first" / "construction_resources.json"
    ).read_bytes()
    shutil.copytree(temporary / "logical_consolidated", root / "logical_consolidated")
    shutil.rmtree(temporary)

    construction = read(source)
    c_jobs = [{
        **{key: row[key] for key in ("job_id", "architecture", "scalar_bits")},
        "status": "measured", "guard_status": "completed", "return_code": 0,
        "peak_rss_bytes": GIB, "elapsed_seconds": 0.5,
    } for row in construction]
    write_json(source.parent / "experiment_manifest.json", {
        "operation": report.OPERATION, "status": "measurements_complete",
        "guard_limits": asdict(GuardLimits()), "jobs": c_jobs,
    })

    logical_path = root / "logical_consolidated" / "logical_resources.json"
    logical = read(logical_path)
    directory = root / "composition_validated"
    directory.mkdir()
    components = component_plan()
    jobs = [{**job, "status": "measured", "guard_status": "completed", "return_code": 0,
             "peak_rss_bytes": GIB, "elapsed_seconds": 0.8} for job in components]
    predictions = []
    for row in logical:
        predicted = {
            **row, "component_job_id": f"{row['architecture']}_{row['mcx_policy']}",
            "component_applications": row["scalar_bits"], "constant_x_operations": 2,
        }
        predictions.append(compare_prediction(predicted, row))
    write_json(directory / "component_profiles.json", components)
    write_json(directory / "composition_predictions.json", predictions)
    write_json(directory / "experiment_manifest.json", {
        "stage": "composition", "operation": report.OPERATION,
        "construction_reference_sha256": report.sha256(source),
        "logical_reference_sha256": report.sha256(logical_path),
        "logical_manifest_sha256": report.sha256(logical_path.parent / "experiment_manifest.json"),
        "method": report.METHOD, "decomposition_method": report.DECOMPOSITION_METHOD,
        "source_is_untranspiled": True, "full_scalar_circuit_constructed": False,
        "status": "predictions_validated", "exact_prediction_count": 20,
        "predictions_compared": 20, "expected_prediction_count": 20,
        "exact_metric_count": 280, "expected_metric_count": 280,
        "jobs": jobs,
    })


class TestScalarReport(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "study"
        fixture(self.root)
        self.output = self.root / "comparison_reports"

    def test_summary_matches_coverage_and_prediction_counts(self):
        summary = report.summarize(report.load_study(self.root))
        self.assertEqual(summary["coverage"]["construction"]["measured"], 10)
        self.assertEqual(summary["coverage"]["compiler"]["measured"], 16)
        self.assertEqual(summary["coverage"]["compiler"]["status_counts"]["aborted_memory_guard"], 4)
        self.assertEqual(summary["coverage"]["logical"]["measured"], 20)
        self.assertEqual(summary["coverage"]["components"]["measured"], 4)
        self.assertEqual(summary["empirical"]["holdout_exact_metrics"], 24)
        self.assertEqual(summary["composition"]["exact_metrics"], 280)

    def test_compiler_missing_values_remain_gaps(self):
        study = report.load_study(self.root)
        rows = study["compiler"].values()
        values = report.values_for(rows, "cx_count", architecture="optimized_rccx",
                                   optimization_level=0)
        self.assertTrue(math.isnan(values[4]))
        self.assertTrue(all(value > 0 for value in values[:4]))
        matrix = report.coverage_matrix(study)
        self.assertEqual(sum(status == "aborted_memory_guard" for row in matrix for status in row), 4)

    def test_matched_comparisons_never_treat_aborts_as_zero(self):
        summary = report.summarize(report.load_study(self.root))
        levels = summary["compiler_matched_changes"]
        self.assertEqual(levels[0]["matched_widths"], [1, 2, 3, 4])
        self.assertEqual(levels[1]["matched_widths"], [1, 2, 3])
        self.assertAlmostEqual(levels[0]["mean_rccx_change_pct_cx_count"], -20.0)

    def test_duplicate_series_width_rejected(self):
        rows = [{"scalar_bits": 1, "metric": 10}, {"scalar_bits": 1, "metric": 20}]
        with self.assertRaisesRegex(ValueError, "Duplicate series width"):
            report.values_for(rows, "metric")

    def test_incompatible_reference_rejected_before_output(self):
        path = self.root / "composition_validated" / "experiment_manifest.json"
        manifest = read(path)
        manifest["logical_reference_sha256"] = "wrong"
        write_json(path, manifest)
        with self.assertRaisesRegex(ValueError, "reference mismatch"):
            report.generate(self.root, self.output)
        self.assertFalse(self.output.exists())

    def test_tampered_composition_prediction_rejected(self):
        path = self.root / "composition_validated" / "composition_predictions.json"
        rows = read(path)
        rows[0]["predicted_t_count"] += 1
        write_json(path, rows)
        with self.assertRaisesRegex(ValueError, "comparison mismatch"):
            report.load_study(self.root)

    def test_tampered_compiler_comparison_rejected(self):
        path = self.root / "compiler_consolidated" / "architecture_comparison.json"
        rows = read(path)
        rows[0]["rccx_change_pct_cx_count"] = 0
        write_json(path, rows)
        with self.assertRaisesRegex(ValueError, "Compiler comparisons differ"):
            report.load_study(self.root)

    def test_duplicate_job_rejected(self):
        path = self.root / "compiler_consolidated" / "experiment_manifest.json"
        manifest = read(path)
        manifest["jobs"].append(manifest["jobs"][0])
        write_json(path, manifest)
        with self.assertRaisesRegex(ValueError, "duplicate configuration"):
            report.load_study(self.root)

    def test_existing_output_directory_protected(self):
        self.output.mkdir()
        sentinel = self.output / "keep.txt"
        sentinel.write_text("unchanged", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            report.generate(self.root, self.output)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "unchanged")

    def test_generate_eight_figures_and_verify_hashes(self):
        summary, manifest = report.generate(self.root, self.output)
        self.assertEqual(manifest["figure_count"], 8)
        self.assertEqual(manifest["status"], "complete")
        self.assertEqual(len(manifest["input_sha256"]), 13)
        for name in report.FIGURES:
            path = self.output / name
            self.assertTrue(path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertEqual(manifest["output_sha256"][name], report.sha256(path))
        self.assertEqual(read(self.output / "summary_metrics.json"), summary)
        self.assertEqual(read(self.output / "report_manifest.json"), manifest)


if __name__ == "__main__":
    unittest.main()
