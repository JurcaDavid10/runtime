import csv
import hashlib
import json

from copy import deepcopy
from dataclasses import replace

import pytest

from qiskit import QuantumCircuit, qpy

from q8s.runtime.qarw import (
    build_scientific_report_artifacts,
    export_scientific_report,
    verify_scientific_report,
    load_workflow_snapshot,
)

from q8s.runtime.qarw.physical_resources import (
    _digest,
)

from q8s.runtime.qarw import cli


def create_snapshot(
    root,
    *,
    kind="study",
    resources=True,
    physical=True,
):
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.ccx(0, 1, 2)
    circuit.t(2)

    source = root / "circuit.qpy"
    config = root / "request.json"
    output = root / "result.json"

    request = {
        "schema_version": 1,
        "kind": kind,
    }

    if kind == "profile":
        request["configuration"] = {}

    elif kind == "study":
        request["matrix"] = {
            "optimization_levels": [0, 2],
            "basis_gate_sets": [["u", "cx"]],
            "seeds": [42],
        }

    if kind == "resources" or resources:
        request["resources"] = {}

        if physical:
            request["resources"][
                "physical_scenarios"
            ] = [
                {"factories": 1},
                {"factories": 4},
                {
                    "factories": 4,
                    "physical_error_rate": 1e-4,
                },
                {"factories": 0},
            ]

    with source.open("wb") as handle:
        qpy.dump(circuit, handle)

    config.write_text(
        json.dumps(request),
        encoding="utf-8",
    )

    assert cli.main([
        kind,
        "--circuit", str(source),
        "--config", str(config),
        "--output", str(output),
    ]) == 0

    return (
        load_workflow_snapshot(
            output,
            source_path=source,
        ),
        source,
    )


@pytest.fixture(scope="module")
def source_snapshot(tmp_path_factory):
    root = tmp_path_factory.mktemp(
        "report_snapshot"
    )

    return create_snapshot(root)


def test_combined_artifact_coverage(source_snapshot):
    snapshot, _ = source_snapshot

    artifacts = build_scientific_report_artifacts(
        snapshot
    )

    assert set(artifacts) == {
        "workflow_result.json",
        "workflow_analysis.json",
        "snapshot_verification.json",
        "summary.json",
        "scientific_report.md",
        "compiler_runs.csv",
        "compiler_comparisons.csv",
        "logical_resources.csv",
        "logical_gate_counts.csv",
        "physical_scenarios.csv",
        "physical_comparisons.csv",
    }


def test_resource_only_artifacts(tmp_path):
    snapshot, _ = create_snapshot(
        tmp_path,
        kind="resources",
        physical=False,
    )

    artifacts = build_scientific_report_artifacts(
        snapshot
    )

    assert "logical_resources.csv" in artifacts
    assert "logical_gate_counts.csv" in artifacts

    assert "physical_scenarios.csv" not in artifacts
    assert "compiler_runs.csv" not in artifacts


def test_compiler_only_artifacts(tmp_path):
    snapshot, _ = create_snapshot(
        tmp_path,
        kind="profile",
        resources=False,
    )

    artifacts = build_scientific_report_artifacts(
        snapshot
    )

    assert "compiler_runs.csv" in artifacts

    assert "logical_resources.csv" not in artifacts
    assert "physical_scenarios.csv" not in artifacts


def test_json_report_preserves_source_data(
    source_snapshot,
):
    snapshot, _ = source_snapshot

    artifacts = build_scientific_report_artifacts(
        snapshot
    )

    assert json.loads(
        artifacts["workflow_result.json"]
    ) == snapshot.payload

    assert json.loads(
        artifacts["workflow_analysis.json"]
    ) == snapshot.analysis


def test_summary_preserves_resource_coverage(
    source_snapshot,
):
    snapshot, _ = source_snapshot

    artifacts = build_scientific_report_artifacts(
        snapshot
    )

    summary = json.loads(
        artifacts["summary.json"]
    )

    assert summary["compiler_summary"][
        "completed_count"
    ] == 2

    assert summary["logical_summary"][
        "t_count"
    ] == 8

    assert summary["physical_summary"][
        "scenario_count"
    ] == 4

    assert summary["physical_summary"][
        "infeasible_count"
    ] == 1


def test_compiler_csv_coverage(source_snapshot):
    snapshot, _ = source_snapshot

    artifacts = build_scientific_report_artifacts(
        snapshot
    )

    rows = list(csv.DictReader(
        artifacts[
            "compiler_runs.csv"
        ].decode().splitlines()
    ))

    assert len(rows) == 2

    assert all(
        row["status"] == "completed"
        for row in rows
    )


def test_physical_csv_preserves_infeasibility(
    source_snapshot,
):
    snapshot, _ = source_snapshot

    artifacts = build_scientific_report_artifacts(
        snapshot
    )

    rows = list(csv.DictReader(
        artifacts[
            "physical_scenarios.csv"
        ].decode().splitlines()
    ))

    assert len(rows) == 4

    assert rows[3]["status"] == "INFEASIBLE"

    assert rows[3]["reason_code"] == (
        "no_magic_factory"
    )

    assert rows[3]["total_physical_qubits"] == ""
    assert rows[3]["serial_runtime_s"] == ""


def test_physical_comparison_csv_policy(
    source_snapshot,
):
    snapshot, _ = source_snapshot

    artifacts = build_scientific_report_artifacts(
        snapshot
    )

    rows = list(csv.DictReader(
        artifacts[
            "physical_comparisons.csv"
        ].decode().splitlines()
    ))

    contextual = [
        row
        for row in rows
        if row["status"]
        == "contextual_multiple_assumptions"
    ]

    assert contextual

    assert all(
        row["delta"] == ""
        and row["relative_change_pct"] == ""
        for row in contextual
    )

    infeasible = [
        row
        for row in rows
        if row["status"]
        == "unavailable_infeasible_scenario"
    ]

    assert len(infeasible) == 3

    assert all(
        row["metric"] == ""
        and row["left"] == ""
        and row["right"] == ""
        for row in infeasible
    )


def test_scientific_report_scope(source_snapshot):
    snapshot, _ = source_snapshot

    artifacts = build_scientific_report_artifacts(
        snapshot
    )

    report = artifacts[
        "scientific_report.md"
    ].decode()

    assert snapshot.snapshot_sha256 in report

    assert "no_magic_factory" in report
    assert "4338" in report
    assert "13014" in report

    assert "conditional serial" in report

    assert "INFEASIBLE" in report


def test_deterministic_artifact_generation(
    source_snapshot,
):
    snapshot, _ = source_snapshot

    first = build_scientific_report_artifacts(
        snapshot
    )

    second = build_scientific_report_artifacts(
        snapshot
    )

    assert first == second


def test_export_and_verify(
    source_snapshot,
    tmp_path,
):
    snapshot, source = source_snapshot

    directory = tmp_path / "report"

    bundle = export_scientific_report(
        snapshot,
        directory,
    )

    assert bundle.artifact_count == 11

    verified = verify_scientific_report(
        directory,
        source_path=source,
    )

    assert verified.source_file_reverified is True

    assert bundle.report_sha256 == (
        verified.report_sha256
    )

    assert bundle.snapshot_sha256 == (
        snapshot.snapshot_sha256
    )


def test_artifact_manifest_hashes(
    source_snapshot,
    tmp_path,
):
    snapshot, _ = source_snapshot

    bundle = export_scientific_report(
        snapshot,
        tmp_path / "report",
    )

    for name, record in bundle.manifest[
        "artifacts"
    ].items():
        data = (
            bundle.directory / name
        ).read_bytes()

        assert record["sha256"] == (
            hashlib.sha256(data).hexdigest()
        )

        assert record["byte_count"] == len(data)


def test_identical_bundle_identity(
    source_snapshot,
    tmp_path,
):
    snapshot, _ = source_snapshot

    first = export_scientific_report(
        snapshot,
        tmp_path / "first",
    )

    second = export_scientific_report(
        snapshot,
        tmp_path / "second",
    )

    assert first.manifest == second.manifest

    for name in first.manifest["artifacts"]:
        assert (
            first.directory / name
        ).read_bytes() == (
            second.directory / name
        ).read_bytes()


def test_existing_directory_not_overwritten(
    source_snapshot,
    tmp_path,
):
    snapshot, _ = source_snapshot

    directory = tmp_path / "report"
    directory.mkdir()

    sentinel = directory / "sentinel.txt"

    sentinel.write_text("preserve")

    with pytest.raises(FileExistsError):
        export_scientific_report(
            snapshot,
            directory,
        )

    assert sentinel.read_text() == "preserve"


def test_modified_artifact_rejected(
    source_snapshot,
    tmp_path,
):
    snapshot, _ = source_snapshot

    bundle = export_scientific_report(
        snapshot,
        tmp_path / "report",
    )

    path = bundle.directory / "summary.json"

    path.write_text("{}")

    with pytest.raises(
        ValueError,
        match="artifact hash mismatch",
    ):
        verify_scientific_report(
            bundle.directory
        )


def test_rehashed_modified_report_rejected(
    source_snapshot,
    tmp_path,
):
    snapshot, _ = source_snapshot

    bundle = export_scientific_report(
        snapshot,
        tmp_path / "report",
    )

    name = "scientific_report.md"

    data = b"Modified report\n"

    (bundle.directory / name).write_bytes(data)

    manifest = bundle.manifest

    manifest["artifacts"][name] = {
        "sha256": hashlib.sha256(data).hexdigest(),
        "byte_count": len(data),
    }

    body = deepcopy(manifest)

    del body["report_sha256"]

    manifest["report_sha256"] = _digest(body)

    (bundle.directory / "report_manifest.json").write_text(
        json.dumps(manifest)
    )

    with pytest.raises(
        ValueError,
        match="content mismatch",
    ):
        verify_scientific_report(
            bundle.directory
        )


def test_unexpected_artifact_rejected(
    source_snapshot,
    tmp_path,
):
    snapshot, _ = source_snapshot

    bundle = export_scientific_report(
        snapshot,
        tmp_path / "report",
    )

    (bundle.directory / "unexpected.json").write_text(
        "{}"
    )

    with pytest.raises(
        ValueError,
        match="coverage mismatch",
    ):
        verify_scientific_report(
            bundle.directory
        )


def test_missing_artifact_rejected(
    source_snapshot,
    tmp_path,
):
    snapshot, _ = source_snapshot

    bundle = export_scientific_report(
        snapshot,
        tmp_path / "report",
    )

    (bundle.directory / "summary.json").unlink()

    with pytest.raises(
        ValueError,
        match="coverage mismatch",
    ):
        verify_scientific_report(
            bundle.directory
        )


def test_symlink_artifact_rejected(
    source_snapshot,
    tmp_path,
):
    snapshot, _ = source_snapshot

    bundle = export_scientific_report(
        snapshot,
        tmp_path / "report",
    )

    path = bundle.directory / "summary.json"

    external = tmp_path / "external.json"

    external.write_bytes(
        path.read_bytes()
    )

    path.unlink()

    path.symlink_to(external)

    with pytest.raises(
        ValueError,
        match="Invalid report artifact",
    ):
        verify_scientific_report(
            bundle.directory
        )


def test_path_traversal_manifest_rejected(
    source_snapshot,
    tmp_path,
):
    snapshot, _ = source_snapshot

    bundle = export_scientific_report(
        snapshot,
        tmp_path / "report",
    )

    manifest = bundle.manifest

    manifest["artifacts"]["../external.json"] = {
        "sha256": "0" * 64,
        "byte_count": 0,
    }

    (bundle.directory / "report_manifest.json").write_text(
        json.dumps(manifest)
    )

    with pytest.raises(
        ValueError,
        match="Unsafe report artifact name",
    ):
        verify_scientific_report(
            bundle.directory
        )


def test_manifest_identity_tampering(
    source_snapshot,
    tmp_path,
):
    snapshot, _ = source_snapshot

    bundle = export_scientific_report(
        snapshot,
        tmp_path / "report",
    )

    manifest = bundle.manifest

    manifest["report_sha256"] = "0" * 64

    (bundle.directory / "report_manifest.json").write_text(
        json.dumps(manifest)
    )

    with pytest.raises(
        ValueError,
        match="manifest identity mismatch",
    ):
        verify_scientific_report(
            bundle.directory
        )


def test_invalid_snapshot_identity_rejected(
    source_snapshot,
):
    snapshot, _ = source_snapshot

    malformed = replace(
        snapshot,
        snapshot_sha256="0" * 64,
    )

    with pytest.raises(
        ValueError,
        match="snapshot identity mismatch",
    ):
        build_scientific_report_artifacts(
            malformed
        )
