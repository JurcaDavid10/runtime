"""Publish verified ECDLP literature research snapshots into MLflow."""

import argparse
import json
import tempfile
from pathlib import Path, PurePosixPath

from import_ecc_scalar_mlflow import (
    RunSpec,
    existing_runs,
    verify_run,
)

from import_ecc_ecdlp_mlflow import (
    publish_verified,
    verify_downloaded_artifacts,
)

from import_ecc_parameterized_ecdlp_physical_mlflow import (
    write_receipt,
)

from consolidate_ecc_ecdlp_literature import json_bytes

from analyze_ecc_ecdlp_literature_physical import digest

from ecc_ecdlp_literature_mlflow_plan import (
    EXPERIMENT_NAME,
    DEFAULT_TRACKING_URI,
    build_import_plan,
    plan_summary,
)


SUMMARY_KEY = "summary:study"

STAGES = {
    "source_coverage": "source",
    "logical_profile": "logical",
    "physical_profile": "physical",
    "snapshot_summary": "summary",
}


def validate_plan_integrity(plan):
    specs = plan["specs"]

    if len(specs) != plan["run_count"]:
        raise ValueError("Import plan run count mismatch")

    identities = {}

    for spec in specs:
        key = spec["run_key"]

        if key in identities:
            raise ValueError("Duplicate import plan run identity")

        for name, payload in spec["artifacts"].items():
            if digest(payload) != spec["artifact_sha256"].get(name):
                raise ValueError(
                    f"Import payload hash mismatch: {key}/{name}"
                )

        if set(spec["artifacts"]) != set(spec["artifact_sha256"]):
            raise ValueError("Import artifact inventory mismatch")

        identity = {
            field: spec[field]
            for field in (
                "run_key",
                "run_name",
                "run_kind",
                "params",
                "metrics",
                "tags",
                "artifact_sha256",
            )
        }

        actual = digest(json_bytes(identity))

        if actual != spec["run_plan_sha256"]:
            raise ValueError("Run plan digest mismatch")

        identities[key] = actual

    if identities != plan["run_plan_sha256"]:
        raise ValueError("Import run digest inventory mismatch")

    plan_identity = {
        "experiment_name": plan["experiment_name"],
        "snapshot_sha256": plan["snapshot_sha256"],
        "import_schema_version": plan["import_schema_version"],
        "run_plan_sha256": identities,
    }

    if digest(json_bytes(plan_identity)) != plan["plan_sha256"]:
        raise ValueError("Import plan digest mismatch")


def safe_artifact_name(name):
    path = PurePosixPath(name)

    if (
        path.is_absolute()
        or not path.parts
        or ".." in path.parts
        or "\\" in name
    ):
        raise ValueError(f"Unsafe MLflow artifact path: {name}")

    return path


def materialize_specs(plan, directory):
    """Adapt our offline plan to the shared verified RunSpec contract."""
    validate_plan_integrity(plan)

    directory = Path(directory)

    specs = []

    for row in plan["specs"]:
        kind = row["run_kind"]

        stage = STAGES[kind]

        # Preserve the shared importer's summary-run convention.
        key = (
            SUMMARY_KEY
            if kind == "snapshot_summary"
            else row["run_key"]
        )

        local_root = directory / row["run_plan_sha256"]

        artifacts = []

        for name, payload in sorted(row["artifacts"].items()):
            relative = safe_artifact_name(name)

            path = local_root.joinpath(*relative.parts)

            path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            path.write_bytes(payload)

            expected = row["artifact_sha256"][name]

            if digest(path.read_bytes()) != expected:
                raise ValueError(
                    f"Materialized artifact hash mismatch: {name}"
                )

            artifacts.append((
                path,
                relative.parent.as_posix(),
                expected,
            ))

        record = {
            "schema_version": plan["import_schema_version"],
            "snapshot_sha256": plan["snapshot_sha256"],
            "import_plan_sha256": plan["plan_sha256"],
            "original_run_key": row["run_key"],
            "publication_key": key,
            "run_kind": kind,
            "stage": stage,
            "status": "verified_evidence",
            "run_plan_sha256": row["run_plan_sha256"],
            "params": row["params"],
            "metrics": row["metrics"],
            "artifact_sha256": row["artifact_sha256"],
        }

        tags = {
            **row["tags"],
            "qarw.literature.run_plan_sha256": (
                row["run_plan_sha256"]
            ),
            "qarw.literature.plan_sha256": (
                plan["plan_sha256"]
            ),
        }

        specs.append(RunSpec(
            key=key,
            name=row["run_name"],
            stage=stage,
            status="verified_evidence",
            params=row["params"],
            metrics=row["metrics"],
            tags=tags,
            record=record,
            artifacts=tuple(artifacts),
        ))

    return specs


def verify_complete_snapshot(
    client,
    specs,
    snapshot,
    experiment_name,
):
    """Verify all existing runs and artifacts without publication."""
    experiment = client.get_experiment_by_name(
        experiment_name
    )

    if experiment is None:
        raise ValueError("Literature experiment does not exist")

    expected = {
        spec.key: spec
        for spec in specs
    }

    found = existing_runs(
        client,
        experiment.experiment_id,
        snapshot,
    )

    if set(found) != set(expected):
        missing = sorted(set(expected) - set(found))
        unexpected = sorted(set(found) - set(expected))

        raise ValueError(
            f"Incomplete snapshot coverage: "
            f"missing={missing}, unexpected={unexpected}"
        )

    rows = []

    for key, spec in expected.items():
        run = found[key]

        verify_run(
            run,
            spec,
            snapshot,
        )

        verify_downloaded_artifacts(
            client,
            run.info.run_id,
            spec,
        )

        rows.append({
            "key": key,
            "run_id": run.info.run_id,
            "action": "verified",
        })

    return {
        "experiment_id": experiment.experiment_id,
        "created": 0,
        "skipped": len(specs),
        "summary_run_id": found[SUMMARY_KEY].info.run_id,
        "verified_configuration_artifacts": len(specs),
        "verified_snapshot_artifacts": sum(
            len(spec.artifacts)
            for spec in specs
        ),
        "runs": rows,
    }


def validate_publication_result(result, specs):
    expected = {
        spec.key for spec in specs
    }

    rows = result["runs"]

    observed = {
        row["key"] for row in rows
    }

    if (
        observed != expected
        or len(rows) != len(expected)
    ):
        raise ValueError("Publication run coverage mismatch")

    if result["created"] + result["skipped"] != len(specs):
        raise ValueError("Publication run accounting mismatch")

    if not result["summary_run_id"]:
        raise ValueError("Missing summary run identifier")

    if result["verified_configuration_artifacts"] != len(specs):
        raise ValueError("Configuration artifact coverage mismatch")

    if result["verified_snapshot_artifacts"] != sum(
        len(spec.artifacts)
        for spec in specs
    ):
        raise ValueError("Published artifact coverage mismatch")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--tracking-uri",
        default=DEFAULT_TRACKING_URI,
    )

    parser.add_argument(
        "--experiment",
        default=EXPERIMENT_NAME,
    )

    parser.add_argument(
        "--receipt",
        type=Path,
    )

    mode = parser.add_mutually_exclusive_group(
        required=True
    )

    mode.add_argument("--plan-only", action="store_true")
    mode.add_argument("--publish", action="store_true")
    mode.add_argument("--verify-only", action="store_true")

    args = parser.parse_args(argv)

    if args.receipt is not None:
        if args.plan_only:
            parser.error("Receipt requires publish or verify-only mode")

        if args.receipt.exists():
            raise FileExistsError(
                f"Receipt already exists: {args.receipt}"
            )

    plan = build_import_plan()

    validate_plan_integrity(plan)

    summary = {
        **plan_summary(plan),
        "experiment_name": args.experiment,
        "tracking_uri": args.tracking_uri,
    }

    if args.plan_only:
        print(json.dumps(summary, indent=2))
        print("PASS: Verified plan; no MLflow changes.")
        return

    from mlflow.entities import Metric, Param, RunTag
    from mlflow.tracking import MlflowClient

    client = MlflowClient(
        tracking_uri=args.tracking_uri,
    )

    with tempfile.TemporaryDirectory() as temporary:
        specs = materialize_specs(
            plan,
            temporary,
        )

        if args.publish:
            result = publish_verified(
                client,
                (Metric, Param, RunTag),
                specs,
                plan["snapshot_sha256"],
                args.experiment,
            )

        else:
            result = verify_complete_snapshot(
                client,
                specs,
                plan["snapshot_sha256"],
                args.experiment,
            )

        validate_publication_result(result, specs)

    if args.receipt is not None:
        write_receipt(
            args.receipt,
            summary,
            result,
        )

    print("Experiment:", args.experiment)
    print("Experiment ID:", result["experiment_id"])
    print("Snapshot:", plan["snapshot_sha256"])
    print("Import plan:", plan["plan_sha256"])
    print("Created:", result["created"])
    print("Skipped:", result["skipped"])
    print("Summary run ID:", result["summary_run_id"])
    print(
        "Verified configuration artifacts:",
        result["verified_configuration_artifacts"],
    )
    print(
        "Verified additional artifacts:",
        result["verified_snapshot_artifacts"],
    )

    if args.receipt is not None:
        print("Receipt:", args.receipt)

    print("\nPASS: MLflow literature snapshot verified.")


if __name__ == "__main__":
    main()
