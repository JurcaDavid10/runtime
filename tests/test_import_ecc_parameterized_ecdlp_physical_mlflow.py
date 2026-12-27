import csv
import json
import tempfile
import unittest
from pathlib import Path

from import_ecc_parameterized_ecdlp_physical_mlflow import (
    DEFAULT_ROOT,
    MODEL,
    RECOVERY_SOURCES,
    STATUSES,
    STAGES,
    load_snapshot,
    make_groups,
    make_specs,
    collect_snapshot_artifacts,
    write_receipt,
    sha256_file,
)


class TestSnapshotValidation(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.repo = Path(self.temp.name)
        self.root = self.repo / DEFAULT_ROOT

        source = self.repo / "source.py"
        source.write_text("# provenance\n")

        self.provenance = {
            "source.py": sha256_file(source)
        }

        physical = {}
        recovery = {}

        for i, (name, source_name) in enumerate(
            RECOVERY_SOURCES.items()
        ):
            physical[source_name] = [
                {"job_id": f"p{i}"}
            ]

            recovery[name] = [
                {
                    "job_id": f"r{i}",
                    "source_physical_job_id": f"p{i}",
                    "scenario_id": "s1",
                    "modulus": 17,
                    "architecture": "baseline",
                    "recovery_status": STATUSES[i],
                    "physical_status": (
                        "INFEASIBLE"
                        if STATUSES[i] == "PHYSICALLY_INFEASIBLE"
                        else "OK"
                    ),
                    "field_bits": 5,
                    "physical_error_rate": 0.001,
                    "cycle_time_us": 1.0,
                    "factories": 1,
                    "residual_magic_error": 1e-12,
                    "failure_budget": 0.01,
                    "confidence": 0.99,
                }
            ]

        source_counts = {
            name: len(rows)
            for name, rows in recovery.items()
        }

        for stage, datasets in STAGES.items():
            directory = self.root / stage
            directory.mkdir(parents=True)

            data = {
                name: recovery.get(
                    name,
                    physical.get(name, []),
                )
                for name in datasets
            }

            outputs = {}

            for name, rows in data.items():
                jp = directory / f"{name}.json"
                cp = directory / f"{name}.csv"

                jp.write_text(json.dumps(rows))

                with cp.open("w", newline="") as handle:
                    writer = csv.DictWriter(
                        handle,
                        fieldnames=(
                            list(rows[0])
                            if rows
                            else ["job_id"]
                        ),
                    )

                    writer.writeheader()
                    writer.writerows(rows)

                outputs.update({
                    path.name: sha256_file(path)
                    for path in (jp, cp)
                })

            manifest = {
                "model": MODEL,
                "input_sha256": self.provenance,
                "source_sha256": self.provenance,
                "output_sha256": outputs,
                "dataset_counts": {
                    name: len(rows)
                    for name, rows in data.items()
                },
            }

            filename = "experiment_manifest.json"

            if stage == "comparison_reports":
                filename = "report_manifest.json"

                manifest.update(
                    source_dataset_counts=source_counts,
                    analytical_record_count=0,
                )

                summary = directory / "summary_metrics.json"

                summary.write_text(
                    json.dumps({
                        "source_dataset_counts": source_counts,
                        "source_configuration_count": 3,
                        "analytical_record_count": 0,
                        "recovery_status_counts":
                            dict.fromkeys(STATUSES, 1),
                    })
                )

                outputs[summary.name] = sha256_file(summary)

            (directory / filename).write_text(
                json.dumps(manifest)
            )

    def test_valid_snapshot_and_deterministic_group_plan(self):
        snapshot = load_snapshot(self.repo)
        groups = make_groups(snapshot)

        self.assertEqual(len(groups), 3)

        self.assertEqual(
            sum(
                group.metrics["configuration_count"]
                for group in groups
            ),
            3,
        )

        self.assertEqual(
            len({group.group_id for group in groups}),
            3,
        )

        self.assertEqual(
            snapshot.snapshot_id,
            load_snapshot(self.repo).snapshot_id,
        )

        self.assertEqual(
            [group.group_id for group in groups],
            [
                group.group_id
                for group in make_groups(
                    load_snapshot(self.repo)
                )
            ],
        )

    def test_tampered_output_rejected(self):
        path = (
            self.root
            / "integrated_recovery/reference_recovery.json"
        )

        path.write_text("[]")

        with self.assertRaisesRegex(
            ValueError, "Hash mismatch"
        ):
            load_snapshot(self.repo)

    def test_tampered_source_rejected(self):
        (self.repo / "source.py").write_text(
            "# changed\n"
        )

        with self.assertRaisesRegex(
            ValueError, "Hash mismatch"
        ):
            load_snapshot(self.repo)

    def test_rehashed_wrong_count_rejected(self):
        path = (
            self.root
            / "integrated_recovery/experiment_manifest.json"
        )

        manifest = json.loads(path.read_text())
        manifest["dataset_counts"]["reference_recovery"] += 1

        path.write_text(json.dumps(manifest))

        with self.assertRaisesRegex(
            ValueError, "Dataset count mismatch"
        ):
            load_snapshot(self.repo)

    def test_rehashed_wrong_source_link_rejected(self):
        directory = self.root / "integrated_recovery"
        path = directory / "reference_recovery.json"

        rows = json.loads(path.read_text())
        rows[0]["source_physical_job_id"] = "missing"

        path.write_text(json.dumps(rows))

        manifest_path = directory / "experiment_manifest.json"
        manifest = json.loads(manifest_path.read_text())

        manifest["output_sha256"][path.name] = sha256_file(path)

        manifest_path.write_text(json.dumps(manifest))

        with self.assertRaisesRegex(
            ValueError, "Physical source coverage mismatch"
        ):
            load_snapshot(self.repo)

    def test_invalid_group_dimension_rejected(self):
        snapshot = load_snapshot(self.repo)

        snapshot.recovery_rows["reference_recovery"][0][
            "modulus"
        ] = None

        with self.assertRaisesRegex(
            ValueError, "group dimensions"
        ):
            make_groups(snapshot)



    def test_run_specs_and_exact_artifact_coverage(self):
        snapshot = load_snapshot(self.repo)
        groups = make_groups(snapshot)

        specs = make_specs(
            snapshot,
            groups,
            self.repo,
        )

        self.assertEqual(len(specs), 4)

        summary = specs[-1]

        self.assertEqual(summary.key, "summary:study")

        self.assertEqual(
            summary.metrics["configuration_count"],
            3,
        )

        self.assertEqual(
            sum(
                len(spec.record["rows"])
                for spec in specs[:-1]
            ),
            3,
        )

        self.assertEqual(
            len(summary.artifacts),
            sum(
                len(manifest["output_sha256"]) + 1
                for manifest in snapshot.manifests.values()
            ),
        )

        self.assertEqual(
            len({
                (target, path.name)
                for path, target, _ in summary.artifacts
            }),
            len(summary.artifacts),
        )

    def test_artifact_changed_after_snapshot_rejected(self):
        snapshot = load_snapshot(self.repo)

        path = (
            self.root
            / "integrated_recovery/reference_recovery.json"
        )

        path.write_text("[]")

        with self.assertRaisesRegex(
            ValueError,
            "Artifact changed",
        ):
            collect_snapshot_artifacts(
                snapshot,
                self.repo,
            )

    def test_publish_and_repeat_import_is_idempotent(self):
        from mlflow.tracking import MlflowClient
        from mlflow.entities import Metric, Param, RunTag
        from import_ecc_ecdlp_mlflow import publish_verified

        database = self.repo / "mlflow_test.db"
        tracking_uri = f"sqlite:///{database}"

        client = MlflowClient(
            tracking_uri=tracking_uri
        )

        experiment = "QARW-Test-Parameterized-Physical"

        experiment_id = client.create_experiment(
            experiment,
            artifact_location=(
                self.repo / "mlflow_artifacts"
            ).as_uri(),
        )

        snapshot = load_snapshot(self.repo)

        specs = make_specs(
            snapshot,
            make_groups(snapshot),
            self.repo,
        )

        first = publish_verified(
            client,
            (Metric, Param, RunTag),
            specs,
            snapshot.snapshot_id,
            experiment,
        )

        self.assertEqual(first["created"], 4)
        self.assertEqual(first["skipped"], 0)

        self.assertEqual(
            first["verified_configuration_artifacts"],
            4,
        )

        self.assertEqual(
            first["verified_snapshot_artifacts"],
            len(specs[-1].artifacts),
        )

        second = publish_verified(
            client,
            (Metric, Param, RunTag),
            specs,
            snapshot.snapshot_id,
            experiment,
        )

        self.assertEqual(second["created"], 0)
        self.assertEqual(second["skipped"], 4)

        self.assertEqual(
            first["summary_run_id"],
            second["summary_run_id"],
        )

        self.assertEqual(
            len(client.search_runs([experiment_id])),
            4,
        )



    def test_receipt_json_and_no_overwrite(self):
        path = self.repo / "receipts/test_receipt.json"

        plan = {"planned_runs": 4}

        result = {
            "created": 4,
            "skipped": 0,
        }

        write_receipt(path, plan, result)

        original = path.read_bytes()

        self.assertEqual(
            json.loads(original),
            {
                **plan,
                **result,
            },
        )

        self.assertTrue(original.endswith(b"\n"))

        with self.assertRaises(FileExistsError):
            write_receipt(path, plan, result)

        self.assertEqual(
            path.read_bytes(),
            original,
        )


if __name__ == "__main__":
    unittest.main()
