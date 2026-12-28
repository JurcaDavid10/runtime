"""Explicit, verified publication of QARW scientific reports.

Publication preserves deterministic observation identities.
Existing runs must pass integrity verification before any
missing runs are created.

Publication assumes a single writer per report. Concurrent
publication is not an atomic transactional operation.
"""

from __future__ import annotations

import tempfile
import time

from pathlib import Path, PurePosixPath

from .mlflow_plan import prepare_mlflow_publication


PUBLICATION_KEY_TAG = "qarw.publication_key"

PLAN_SHA256_TAG = "qarw.plan_sha256"

REPORT_SHA256_TAG = "qarw.report_sha256"


def _client(tracking_uri):
    if (
        not isinstance(tracking_uri, str)
        or not tracking_uri.strip()
    ):
        raise ValueError(
            "An explicit MLflow tracking URI is required"
        )

    from mlflow.tracking import MlflowClient

    return MlflowClient(
        tracking_uri=tracking_uri
    )


def _safe_artifact_path(name):
    if not isinstance(name, str):
        raise ValueError(
            "Invalid artifact path"
        )

    path = PurePosixPath(name)

    if (
        path.is_absolute()
        or not path.parts
        or ".." in path.parts
        or "\\" in name
        or path.as_posix() != name
    ):
        raise ValueError(
            f"Unsafe artifact path: {name}"
        )

    return path


def _expected_tags(plan, spec):
    return {
        **spec["tags"],
        PLAN_SHA256_TAG: (
            plan["plan_sha256"]
        ),
        "qarw.publication_schema_version": (
            str(plan["schema_version"])
        ),
    }


def _find_existing_runs(
    client,
    experiment_id,
    plan,
):
    """Discover matching runs, including deleted runs."""

    from mlflow.entities import ViewType

    expected_keys = {
        spec["publication_key"]
        for spec in plan["runs"]
    }

    found = {}

    page_token = None
    observed_tokens = set()

    while True:
        page = client.search_runs(
            experiment_ids=[experiment_id],
            run_view_type=ViewType.ALL,
            max_results=1000,
            page_token=page_token,
        )

        for run in page:
            tags = run.data.tags

            key = tags.get(PUBLICATION_KEY_TAG)

            relevant = (
                key in expected_keys
                or tags.get(REPORT_SHA256_TAG)
                == plan["report_sha256"]
                or tags.get(PLAN_SHA256_TAG)
                == plan["plan_sha256"]
            )

            if not relevant:
                continue

            if key not in expected_keys:
                raise ValueError(
                    "Unexpected publication identity: "
                    f"{run.info.run_id}"
                )

            if key in found:
                raise ValueError(
                    f"Duplicate publication identity: {key}"
                )

            if run.info.lifecycle_stage != "active":
                raise ValueError(
                    "Publication contains a deleted run: "
                    f"{run.info.run_id}"
                )

            found[key] = run.info.run_id

        page_token = getattr(
            page,
            "token",
            None,
        )

        if not page_token:
            break

        if page_token in observed_tokens:
            raise RuntimeError(
                "Repeated MLflow pagination token"
            )

        observed_tokens.add(page_token)

    return found


def _verify_artifact_inventory(
    client,
    run_id,
    expected,
):
    expected_files = set(expected)

    expected_directories = set()

    for name in expected_files:
        path = _safe_artifact_path(name)

        for parent in path.parents:
            if parent.as_posix() != ".":
                expected_directories.add(
                    parent.as_posix()
                )

    observed_files = set()
    observed_directories = set()

    pending = [None]

    while pending:
        directory = pending.pop()

        entries = client.list_artifacts(
            run_id,
            path=directory,
        )

        for entry in entries:
            path = _safe_artifact_path(
                entry.path
            )

            name = path.as_posix()

            if path.parent.as_posix() != (
                directory or "."
            ):
                raise ValueError(
                    "Unexpected artifact hierarchy: "
                    f"{name}"
                )

            if entry.is_dir:
                if (
                    name not in expected_directories
                    or name in observed_directories
                ):
                    raise ValueError(
                        "Unexpected artifact directory: "
                        f"{name}"
                    )

                observed_directories.add(name)

                pending.append(name)

            else:
                if (
                    name not in expected_files
                    or name in observed_files
                ):
                    raise ValueError(
                        "Unexpected artifact file: "
                        f"{name}"
                    )

                observed_files.add(name)

    if observed_files != expected_files:
        missing = sorted(
            expected_files - observed_files
        )

        raise ValueError(
            f"Missing publication artifacts: {missing}"
        )


def _verify_artifacts(
    client,
    run_id,
    expected,
):
    _verify_artifact_inventory(
        client,
        run_id,
        expected,
    )

    with tempfile.TemporaryDirectory(
        prefix="qarw_mlflow_verify_"
    ) as temporary:
        root = Path(temporary).resolve()

        for name, expected_bytes in (
            expected.items()
        ):
            downloaded = Path(
                client.download_artifacts(
                    run_id,
                    name,
                    temporary,
                )
            )

            if (
                downloaded.is_symlink()
                or not downloaded.is_file()
                or not downloaded.resolve().is_relative_to(
                    root
                )
            ):
                raise ValueError(
                    "Invalid downloaded artifact: "
                    f"{name}"
                )

            if downloaded.read_bytes() != (
                expected_bytes
            ):
                raise ValueError(
                    "Publication artifact mismatch: "
                    f"{run_id}/{name}"
                )


def _verify_metrics(
    client,
    run,
    expected,
):
    observed = run.data.metrics

    if set(observed) != set(expected):
        raise ValueError(
            "Publication metric inventory mismatch"
        )

    for name, value in expected.items():
        if observed[name] != float(value):
            raise ValueError(
                f"Publication metric mismatch: {name}"
            )

        history = client.get_metric_history(
            run.info.run_id,
            name,
        )

        if (
            len(history) != 1
            or history[0].step != 0
            or history[0].value != float(value)
        ):
            raise ValueError(
                "Publication metric history mismatch: "
                f"{name}"
            )


def _verify_run(
    client,
    run_id,
    plan,
    spec,
    artifacts,
    *,
    expected_status="FINISHED",
):
    run = client.get_run(run_id)

    if run.info.lifecycle_stage != "active":
        raise ValueError(
            f"Inactive publication run: {run_id}"
        )

    if run.info.status != expected_status:
        raise ValueError(
            "Unexpected publication run status: "
            f"{run_id}: {run.info.status}"
        )

    if run.info.run_name != spec["run_name"]:
        raise ValueError(
            "Publication run name mismatch"
        )

    expected_tags = _expected_tags(
        plan,
        spec,
    )

    observed_tags = {
        name: value
        for name, value in run.data.tags.items()
        if name.startswith("qarw.")
    }

    if observed_tags != expected_tags:
        raise ValueError(
            "Publication tag mismatch"
        )

    if run.data.params != spec["params"]:
        raise ValueError(
            "Publication parameter mismatch"
        )

    _verify_metrics(
        client,
        run,
        spec["metrics"],
    )

    _verify_artifacts(
        client,
        run_id,
        artifacts,
    )


def _publish_run(
    client,
    experiment_id,
    plan,
    spec,
    artifacts,
):
    from mlflow.entities import Metric, Param

    with tempfile.TemporaryDirectory(
        prefix="qarw_mlflow_upload_"
    ) as temporary:
        root = Path(temporary)

        for name, data in artifacts.items():
            relative = _safe_artifact_path(name)

            path = root.joinpath(*relative.parts)

            path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with path.open("xb") as handle:
                handle.write(data)

        run = client.create_run(
            experiment_id=experiment_id,
            tags=_expected_tags(plan, spec),
            run_name=spec["run_name"],
        )

        run_id = run.info.run_id

        try:
            timestamp = int(time.time() * 1000)

            metrics = [
                Metric(
                    name,
                    float(value),
                    timestamp,
                    0,
                )
                for name, value in (
                    spec["metrics"].items()
                )
            ]

            parameters = [
                Param(name, value)
                for name, value in (
                    spec["params"].items()
                )
            ]

            client.log_batch(
                run_id,
                metrics=metrics,
                params=parameters,
                synchronous=True,
            )

            client.log_artifacts(
                run_id,
                str(root),
            )

            # Verify uploaded content before declaring
            # publication of this observation complete.
            _verify_run(
                client,
                run_id,
                plan,
                spec,
                artifacts,
                expected_status="RUNNING",
            )

            client.set_terminated(
                run_id,
                status="FINISHED",
            )

        except BaseException:
            try:
                client.set_terminated(
                    run_id,
                    status="FAILED",
                )

            except Exception:
                pass

            raise

    return run_id


def _active_experiment(client, name):
    experiment = client.get_experiment_by_name(
        name
    )

    if (
        experiment is not None
        and experiment.lifecycle_stage != "active"
    ):
        raise ValueError(
            "MLflow experiment is inactive"
        )

    return experiment


def _verify_existing(
    client,
    plan,
    found,
    materialized,
):
    expected = {
        spec["publication_key"]: spec
        for spec in plan["runs"]
    }

    for key, run_id in found.items():
        _verify_run(
            client,
            run_id,
            plan,
            expected[key],
            materialized[key],
        )


def _receipt(
    plan,
    experiment_id,
    found,
    created_keys,
    mode,
):
    rows = []

    for spec in plan["runs"]:
        key = spec["publication_key"]

        rows.append({
            "publication_key": key,
            "run_kind": spec["run_kind"],
            "run_id": found[key],
            "action": (
                "created"
                if key in created_keys
                else "verified"
            ),
        })

    summary = next(
        row for row in rows
        if row["run_kind"] == "report_summary"
    )

    return {
        "schema_version": 1,
        "mode": mode,
        "experiment_name": (
            plan["experiment_name"]
        ),
        "experiment_id": experiment_id,
        "report_sha256": plan["report_sha256"],
        "workflow_snapshot_sha256": (
            plan["workflow_snapshot_sha256"]
        ),
        "plan_sha256": plan["plan_sha256"],
        "created": len(created_keys),
        "skipped": len(rows) - len(created_keys),
        "verified_run_count": len(rows),
        "verified_artifact_count": sum(
            len(spec["artifacts"])
            for spec in plan["runs"]
        ),
        "verified_metric_count": sum(
            len(spec["metrics"])
            for spec in plan["runs"]
        ),
        "summary_run_id": summary["run_id"],
        "runs": rows,
    }


def publish_mlflow_plan(
    directory,
    plan,
    *,
    tracking_uri,
):
    """Explicitly publish missing verified observations."""

    # Do not connect to MLflow before verifying the
    # complete report and publication plan locally.
    plan, materialized = (
        prepare_mlflow_publication(
            directory,
            plan,
        )
    )

    client = _client(tracking_uri)

    experiment = _active_experiment(
        client,
        plan["experiment_name"],
    )

    if experiment is None:
        experiment_id = client.create_experiment(
            plan["experiment_name"]
        )

    else:
        experiment_id = experiment.experiment_id

    found = _find_existing_runs(
        client,
        experiment_id,
        plan,
    )

    expected_keys = {
        spec["publication_key"]
        for spec in plan["runs"]
    }

    summary_key = next(
        spec["publication_key"]
        for spec in plan["runs"]
        if spec["run_kind"] == "report_summary"
    )

    if (
        summary_key in found
        and set(found) != expected_keys
    ):
        raise ValueError(
            "Published summary exists but observation "
            "coverage is incomplete"
        )

    # Fail before creating any missing observations if
    # existing publication evidence is inconsistent.
    _verify_existing(
        client,
        plan,
        found,
        materialized,
    )

    created_keys = set()

    for spec in plan["runs"]:
        key = spec["publication_key"]

        if key in found:
            continue

        run_id = _publish_run(
            client,
            experiment_id,
            plan,
            spec,
            materialized[key],
        )

        found[key] = run_id

        created_keys.add(key)

    # Re-admit the complete tracking-side inventory.
    final = _find_existing_runs(
        client,
        experiment_id,
        plan,
    )

    if (
        set(final) != expected_keys
        or final != found
    ):
        raise ValueError(
            "Final publication coverage mismatch"
        )

    if created_keys:
        _verify_existing(
            client,
            plan,
            final,
            materialized,
        )

    return _receipt(
        plan,
        experiment_id,
        final,
        created_keys,
        "publish",
    )


def verify_published_mlflow_plan(
    directory,
    plan,
    *,
    tracking_uri,
):
    """Verify publication without creating or editing runs."""

    plan, materialized = (
        prepare_mlflow_publication(
            directory,
            plan,
        )
    )

    client = _client(tracking_uri)

    experiment = _active_experiment(
        client,
        plan["experiment_name"],
    )

    if experiment is None:
        raise ValueError(
            "MLflow experiment does not exist"
        )

    experiment_id = experiment.experiment_id

    found = _find_existing_runs(
        client,
        experiment_id,
        plan,
    )

    expected = {
        spec["publication_key"]
        for spec in plan["runs"]
    }

    if set(found) != expected:
        raise ValueError(
            "Incomplete publication coverage"
        )

    _verify_existing(
        client,
        plan,
        found,
        materialized,
    )

    return _receipt(
        plan,
        experiment_id,
        found,
        set(),
        "verify_only",
    )
