"""Importer validation and idempotency tests without an MLflow server."""

from dataclasses import dataclass
import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_report_ecc_scalar_multiplication import fixture
import report_ecc_scalar_multiplication as report
import import_ecc_scalar_mlflow as importer


@dataclass
class Metric:
    key: str
    value: float
    timestamp: int
    step: int


@dataclass
class Param:
    key: str
    value: str


@dataclass
class RunTag:
    key: str
    value: str


ENTITIES = (Metric, Param, RunTag)


class FakeClient:
    """Small in-memory implementation of the tracking client calls we use."""
    def __init__(self):
        self.experiment = None
        self.runs = {}
        self.artifacts = {}
        self.fail_artifact = False

    def get_experiment_by_name(self, name):
        return self.experiment

    def create_experiment(self, name):
        self.experiment = SimpleNamespace(experiment_id="7", name=name)
        return "7"

    def search_runs(self, experiment_ids, filter_string, max_results, page_token):
        snapshot = filter_string.split("'")[1]
        return [run for run in self.runs.values()
                if run.data.tags.get("qarw.snapshot_sha256") == snapshot]

    def create_run(self, experiment_id, tags):
        run_id = f"run-{len(self.runs)+1}"
        run = SimpleNamespace(
            info=SimpleNamespace(run_id=run_id, status="RUNNING"),
            data=SimpleNamespace(tags=dict(tags), metrics={}, params={}),
        )
        self.runs[run_id] = run
        self.artifacts[run_id] = {}
        return run

    def log_batch(self, run_id, params, metrics, tags):
        data = self.runs[run_id].data
        data.params.update({entry.key: entry.value for entry in params})
        data.metrics.update({entry.key: entry.value for entry in metrics})
        data.tags.update({entry.key: entry.value for entry in tags})

    def log_artifact(self, run_id, local_path, artifact_path):
        if self.fail_artifact:
            raise OSError("test artifact error")
        path = Path(local_path)
        self.artifacts[run_id][f"{artifact_path}/{path.name}"] = path.read_bytes()

    def list_artifacts(self, run_id, path):
        return [SimpleNamespace(path=name, is_dir=False)
                for name in self.artifacts[run_id]
                if name.rsplit("/", 1)[0] == path]

    def set_tag(self, run_id, key, value):
        self.runs[run_id].data.tags[key] = value

    def set_terminated(self, run_id, status):
        self.runs[run_id].info.status = status

    def get_run(self, run_id):
        return self.runs[run_id]


class TestScalarMLflowImporter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name) / "study"
        fixture(cls.root)
        cls.reports = cls.root / "comparison_reports"
        report.generate(cls.root, cls.reports)
        cls.study, cls.summary, cls.snapshot, cls.artifacts = importer.load_snapshot(
            cls.root, cls.reports,
        )
        cls.specs = importer.make_specs(cls.study, cls.summary, cls.snapshot, cls.artifacts)

    def publish(self, client, specs=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return importer.publish(
                client, ENTITIES, self.specs if specs is None else specs,
                self.snapshot, importer.EXPERIMENT,
            )

    def test_import_plan_contains_all_55_runs(self):
        plan = importer.plan_summary(self.specs, self.snapshot, importer.EXPERIMENT, "local")
        self.assertEqual(plan["planned_runs"], 55)
        self.assertEqual(plan["stage_counts"], {
            "construction": 10, "compiler": 20, "logical": 20, "components": 4, "summary": 1,
        })
        self.assertEqual(plan["measurement_status_counts"]["compiler"],
                         {"measured": 16, "aborted_memory_guard": 4})
        self.assertEqual(len({spec.key for spec in self.specs}), 55)

    def test_aborted_runs_only_have_guard_metrics(self):
        aborted = [spec for spec in self.specs if spec.status == "aborted_memory_guard"]
        self.assertEqual(len(aborted), 4)
        for spec in aborted:
            self.assertIn("peak_rss_gib", spec.metrics)
            self.assertIn("elapsed_seconds", spec.metrics)
            self.assertNotIn("compiled_depth", spec.metrics)
            self.assertNotIn("cx_count", spec.metrics)
            self.assertIsNone(spec.record["resource"])

    def test_logical_prediction_metrics_and_summary(self):
        logical = [spec for spec in self.specs if spec.stage == "logical"]
        self.assertEqual(len(logical), 20)
        for spec in logical:
            self.assertEqual(spec.metrics["composition_exact_metrics"], 14)
            self.assertEqual(spec.metrics["empirical_error_t_count"], 0)
            self.assertIn("t_depth", spec.metrics)
            self.assertIn("composition_prediction", spec.record)
        summary = self.specs[-1]
        self.assertEqual(summary.metrics["composition_exact_metrics"], 280)
        self.assertEqual(summary.metrics["empirical_holdout_exact_metrics"], 24)
        self.assertEqual(summary.metrics["figure_count"], 8)

    def test_first_import_then_idempotent_repeat(self):
        client = FakeClient()
        first = self.publish(client)
        self.assertEqual((first["created"], first["skipped"]), (55, 0))
        second = self.publish(client)
        self.assertEqual((second["created"], second["skipped"]), (0, 55))
        self.assertEqual(first["summary_run_id"], second["summary_run_id"])
        self.assertEqual(len(client.runs), 55)
        summary_artifacts = client.artifacts[first["summary_run_id"]]
        for name in report.FIGURES:
            self.assertIn(f"reports/{name}", summary_artifacts)
        self.assertIn("reports/report_manifest.json", summary_artifacts)
        self.assertIn("datasets/logical_consolidated/logical_resources.json", summary_artifacts)
        for run in client.runs.values():
            self.assertEqual(run.info.status, "FINISHED")

    def test_failed_import_is_not_silently_counted_as_complete(self):
        client = FakeClient()
        client.fail_artifact = True
        with self.assertRaisesRegex(OSError, "artifact error"):
            self.publish(client)
        run = next(iter(client.runs.values()))
        self.assertEqual(run.info.status, "FAILED")
        self.assertEqual(run.data.tags["qarw.import_complete"], "false")
        client.fail_artifact = False
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.publish(client)
        self.assertEqual(len(client.runs), 1)

    def test_existing_metric_mismatch_blocks_writes(self):
        client = FakeClient()
        first = self.publish(client)
        run_id = first["runs"][0]["run_id"]
        client.runs[run_id].data.metrics["source_depth"] += 1
        with self.assertRaisesRegex(ValueError, "metric mismatch"):
            self.publish(client)
        self.assertEqual(len(client.runs), 55)

    def test_missing_artifact_blocks_repeat(self):
        client = FakeClient()
        first = self.publish(client)
        del client.artifacts[first["summary_run_id"]]["reports/compiler_coverage.png"]
        with self.assertRaisesRegex(ValueError, "Missing MLflow artifacts"):
            self.publish(client)
        self.assertEqual(len(client.runs), 55)

    def test_duplicate_snapshot_key_blocks_writes(self):
        client = FakeClient()
        first = self.publish(client)
        run = client.runs[first["runs"][0]["run_id"]]
        client.create_run("7", run.data.tags)
        with self.assertRaisesRegex(ValueError, "duplicate MLflow import key"):
            self.publish(client)
        self.assertEqual(len(client.runs), 56)

    def test_tampered_figure_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            reports = Path(temp) / "reports"
            shutil.copytree(self.reports, reports)
            figure = reports / report.FIGURES[0]
            figure.write_bytes(figure.read_bytes() + b"bad")
            with self.assertRaisesRegex(ValueError, "Report hash mismatch"):
                importer.load_snapshot(self.root, reports)

    def test_plan_only_does_not_publish(self):
        with patch.object(importer, "publish") as publish:
            with contextlib.redirect_stdout(io.StringIO()) as buffer:
                rc = importer.main(["--input-root", str(self.root), "--plan-only"])
            data = json.loads(buffer.getvalue())
            self.assertEqual(rc, 0)
            self.assertEqual(data["planned_runs"], 55)
            self.assertEqual(data["snapshot_sha256"], self.snapshot)
            publish.assert_not_called()


if __name__ == "__main__":
    unittest.main()
