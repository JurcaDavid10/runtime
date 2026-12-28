from copy import deepcopy

import pytest

from ecc_ecdlp_literature_mlflow_plan import build_import_plan

from import_ecc_ecdlp_literature_mlflow import (
    SUMMARY_KEY,
    materialize_specs,
    safe_artifact_name,
    validate_plan_integrity,
    validate_publication_result,
    verify_complete_snapshot,
)

from import_ecc_ecdlp_mlflow import publish_verified


@pytest.fixture(scope="module")
def plan():
    return build_import_plan()


@pytest.fixture(scope="module")
def specs(plan, tmp_path_factory):
    directory = tmp_path_factory.mktemp(
        "literature_run_specs"
    )

    return materialize_specs(plan, directory)


def test_plan_integrity(plan):
    validate_plan_integrity(plan)


def test_tampered_metric_rejected(plan):
    modified = dict(plan)

    row = deepcopy(plan["specs"][0])

    row["metrics"]["observation_count"] = 999

    modified["specs"] = [
        row,
        *plan["specs"][1:],
    ]

    with pytest.raises(ValueError, match="Run plan digest"):
        validate_plan_integrity(modified)


def test_artifact_path_traversal_rejected():
    with pytest.raises(ValueError, match="Unsafe"):
        safe_artifact_name("../outside.json")


def test_shared_spec_coverage(specs):
    assert len(specs) == 118

    assert len({
        spec.key for spec in specs
    }) == 118

    assert sum(
        len(spec.artifacts)
        for spec in specs
    ) == 176


def test_summary_run_contract(specs):
    summary = next(
        spec for spec in specs
        if spec.key == SUMMARY_KEY
    )

    assert summary.stage == "summary"
    assert len(summary.artifacts) == 59

    assert summary.record["original_run_key"] == (
        "snapshot_summary"
    )


def test_materialized_artifact_paths(specs):
    for spec in specs:
        for path, directory, expected in spec.artifacts:
            assert path.is_file()
            assert len(expected) == 64
            assert directory


def test_isolated_mlflow_publication_idempotence(
    specs,
    plan,
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("MLFLOW_ALLOW_FILE_STORE", "true")

    from mlflow.entities import Metric, Param, RunTag
    from mlflow.tracking import MlflowClient

    tracking = tmp_path / "isolated_mlflow_store"
    tracking.mkdir()

    client = MlflowClient(
        tracking_uri=tracking.as_uri()
    )

    entity_types = (Metric, Param, RunTag)

    source = next(
        spec for spec in specs
        if spec.stage == "source"
    )

    summary = next(
        spec for spec in specs
        if spec.key == SUMMARY_KEY
    )

    subset = [source, summary]

    experiment = "isolated_literature_import_test"

    first = publish_verified(
        client,
        entity_types,
        subset,
        plan["snapshot_sha256"],
        experiment,
    )

    assert first["created"] == 2
    assert first["skipped"] == 0

    validate_publication_result(first, subset)

    repeated = publish_verified(
        client,
        entity_types,
        subset,
        plan["snapshot_sha256"],
        experiment,
    )

    assert repeated["created"] == 0
    assert repeated["skipped"] == 2

    assert first["summary_run_id"] == repeated["summary_run_id"]

    verified = verify_complete_snapshot(
        client,
        subset,
        plan["snapshot_sha256"],
        experiment,
    )

    validate_publication_result(verified, subset)

    assert verified["summary_run_id"] == first["summary_run_id"]

    assert len(client.search_runs([
        first["experiment_id"],
    ])) == 2


def test_verify_missing_experiment_is_read_only(
    specs,
    plan,
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("MLFLOW_ALLOW_FILE_STORE", "true")

    from mlflow.tracking import MlflowClient

    tracking = tmp_path / "empty_mlflow_store"
    tracking.mkdir()

    client = MlflowClient(
        tracking_uri=tracking.as_uri()
    )

    with pytest.raises(ValueError, match="does not exist"):
        verify_complete_snapshot(
            client,
            specs,
            plan["snapshot_sha256"],
            "missing_experiment",
        )

    assert client.get_experiment_by_name(
        "missing_experiment"
    ) is None
