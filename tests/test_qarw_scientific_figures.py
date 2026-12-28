import hashlib
import json
import struct

from pathlib import Path

import pytest

from qiskit import QuantumCircuit, qpy

from q8s.runtime.qarw import (
    build_scientific_figures,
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
    kind="study",
    *,
    scenarios=True,
):
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.ccx(0, 1, 2)
    circuit.t(2)

    source = root / "circuit.qpy"
    config_path = root / "request.json"
    output = root / "result.json"

    request = {
        "schema_version": 1,
        "kind": kind,
        "resources": {},
    }

    if kind == "study":
        request["matrix"] = {
            "optimization_levels": [0, 2],
            "basis_gate_sets": [["u", "cx"]],
            "seeds": [42],
        }

    if scenarios:
        request["resources"][
            "physical_scenarios"
        ] = [
            {
                "factories": 1,
                "physical_error_rate": 1e-3,
            },
            {
                "factories": 4,
                "physical_error_rate": 1e-3,
            },
            {
                "factories": 4,
                "physical_error_rate": 1e-4,
            },
            {
                "factories": 0,
                "physical_error_rate": 1e-3,
            },
        ]

    with source.open("wb") as handle:
        qpy.dump(circuit, handle)

    config_path.write_text(
        json.dumps(request),
        encoding="utf-8",
    )

    assert cli.main([
        kind,
        "--circuit", str(source),
        "--config", str(config_path),
        "--output", str(output),
    ]) == 0

    return load_workflow_snapshot(
        output,
        source_path=source,
    )


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    return create_snapshot(
        tmp_path_factory.mktemp(
            "figure_snapshot"
        )
    )


@pytest.fixture(scope="module")
def figures(snapshot):
    return build_scientific_figures(
        snapshot
    )


def test_combined_figure_coverage(figures):
    assert set(figures) == {
        "compiler_structural_profile.png",
        "compiler_controlled_contrasts.png",
        "logical_resource_profile.png",
        "physical_resource_scenarios.png",
        "physical_comparison_coverage.png",
        "physical_controlled_contrasts.png",
        "figure_metadata.json",
    }


def test_valid_png_artifacts(figures):
    images = [
        data
        for name, data in figures.items()
        if name.endswith(".png")
    ]

    assert len(images) == 6

    for data in images:
        assert data.startswith(
            b"\x89PNG\r\n\x1a\n"
        )

        width, height = struct.unpack(
            ">II",
            data[16:24],
        )

        assert width > 400
        assert height > 300


def test_figure_metadata_coverage(figures):
    metadata = json.loads(
        figures["figure_metadata.json"]
    )

    assert metadata["figure_count"] == 6

    assert metadata["rendering_backend"] == "Agg"

    assert metadata["figures"][
        "physical_resource_scenarios.png"
    ]["total_observation_count"] == 4

    assert metadata["figures"][
        "physical_controlled_contrasts.png"
    ]["total_observation_count"] == 2

    assert metadata["figures"][
        "physical_comparison_coverage.png"
    ]["total_observation_count"] == 6


def test_no_unsupported_comparison_claims(figures):
    metadata = json.loads(
        figures["figure_metadata.json"]
    )

    assert (
        metadata["hardware_measurements_visualized"]
        is False
    )

    assert (
        metadata["compiler_timing_improvement_visualized"]
        is False
    )


def test_figure_generation_deterministic(
    snapshot,
    figures,
):
    assert build_scientific_figures(
        snapshot
    ) == figures


def test_logical_only_figure_coverage(tmp_path):
    snapshot = create_snapshot(
        tmp_path,
        kind="resources",
        scenarios=False,
    )

    figures = build_scientific_figures(
        snapshot
    )

    assert set(figures) == {
        "logical_resource_profile.png",
        "figure_metadata.json",
    }


def test_physical_only_figure_coverage(tmp_path):
    snapshot = create_snapshot(
        tmp_path,
        kind="resources",
    )

    figures = build_scientific_figures(
        snapshot
    )

    assert set(figures) == {
        "logical_resource_profile.png",
        "physical_resource_scenarios.png",
        "physical_comparison_coverage.png",
        "physical_controlled_contrasts.png",
        "figure_metadata.json",
    }


def test_text_only_default_preserved(snapshot):
    artifacts = build_scientific_report_artifacts(
        snapshot
    )

    assert len(artifacts) == 11

    assert not any(
        name.endswith(".png")
        for name in artifacts
    )


def test_figures_included_in_report(snapshot):
    artifacts = build_scientific_report_artifacts(
        snapshot,
        include_figures=True,
    )

    assert len(artifacts) == 18

    report = artifacts[
        "scientific_report.md"
    ].decode()

    assert "## Scientific figures" in report

    assert "physical_controlled_contrasts.png" in (
        report
    )


def test_figure_report_manifest(
    snapshot,
    tmp_path,
):
    bundle = export_scientific_report(
        snapshot,
        tmp_path / "report",
        include_figures=True,
    )

    assert bundle.artifact_count == 18

    assert bundle.manifest[
        "include_figures"
    ] is True

    assert bundle.manifest["artifacts"][
        "logical_resource_profile.png"
    ]["byte_count"] > 0

    verified = verify_scientific_report(
        bundle.directory
    )

    assert verified.report_sha256 == (
        bundle.report_sha256
    )


def test_figure_report_identity_deterministic(
    snapshot,
    tmp_path,
):
    first = export_scientific_report(
        snapshot,
        tmp_path / "first",
        include_figures=True,
    )

    second = export_scientific_report(
        snapshot,
        tmp_path / "second",
        include_figures=True,
    )

    assert first.manifest == second.manifest

    assert first.report_sha256 == second.report_sha256


def test_modified_figure_rejected(
    snapshot,
    tmp_path,
):
    bundle = export_scientific_report(
        snapshot,
        tmp_path / "report",
        include_figures=True,
    )

    path = (
        bundle.directory
        / "logical_resource_profile.png"
    )

    path.write_bytes(b"modified figure")

    with pytest.raises(
        ValueError,
        match="artifact hash mismatch",
    ):
        verify_scientific_report(
            bundle.directory
        )


def test_rehashed_modified_figure_rejected(
    snapshot,
    tmp_path,
):
    bundle = export_scientific_report(
        snapshot,
        tmp_path / "report",
        include_figures=True,
    )

    name = "logical_resource_profile.png"

    data = b"modified figure"

    (bundle.directory / name).write_bytes(data)

    manifest = bundle.manifest

    manifest["artifacts"][name] = {
        "sha256": hashlib.sha256(data).hexdigest(),
        "byte_count": len(data),
    }

    body = dict(manifest)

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


@pytest.mark.parametrize(
    "value",
    [None, 1, "true"],
)
def test_invalid_figure_flag(snapshot, value):
    with pytest.raises(
        ValueError,
        match="must be a boolean",
    ):
        build_scientific_report_artifacts(
            snapshot,
            include_figures=value,
        )


def test_profile_panels_reserve_unavailable_row_space(
    monkeypatch,
):
    import pytest
    import q8s.runtime.qarw.scientific_figures as figures

    captured = []

    def capture_figure(figure):
        captured.append(figure)
        return b"captured"

    monkeypatch.setattr(
        figures,
        "_png_bytes",
        capture_figure,
    )

    rows = [
        {
            "label": "S1",
            "metrics": None,
        },
        {
            "label": "S2",
            "metrics": {
                "qubits": 100,
                "runtime": 0.001,
            },
        },
        {
            "label": "S3",
            "metrics": None,
        },
    ]

    image, count = figures._profile_panels(
        rows,
        [
            ("qubits", "Physical qubits"),
            ("runtime", "Runtime (s)"),
        ],
        row_label=lambda row: row["label"],
        metric_key="metrics",
        unavailable_label="Infeasible",
        title="Profile row padding test",
    )

    assert image == b"captured"
    assert count == 3
    assert len(captured) == 1

    figure = captured[0]

    try:
        for axis in figure.axes:
            assert axis.get_ylim() == pytest.approx(
                (2.5, -0.5)
            )

            unavailable = [
                artist
                for artist in axis.texts
                if artist.get_text() == "Infeasible"
            ]

            assert len(unavailable) == 2

            assert {
                artist.get_position()[1]
                for artist in unavailable
            } == {0, 2}

            assert len(axis.collections) == 1

    finally:
        figure.clear()


def test_contrast_panels_distinguish_zero_and_undefined(
    monkeypatch,
):
    import pytest
    import q8s.runtime.qarw.scientific_figures as figures

    captured = []

    def capture_figure(figure):
        captured.append(figure)
        return b"captured"

    monkeypatch.setattr(
        figures,
        "_png_bytes",
        capture_figure,
    )

    pairs = [
        {
            "label": "Zero change",
            "metrics": {
                "depth": {
                    "relative_change_pct": 0,
                },
            },
        },
        {
            "label": "Undefined change",
            "metrics": {
                "depth": {
                    "relative_change_pct": None,
                },
            },
        },
        {
            "label": "Numerical change",
            "metrics": {
                "depth": {
                    "relative_change_pct": -25,
                },
            },
        },
    ]

    image, count = figures._contrast_panels(
        pairs,
        [
            ("depth", "Depth change (%)"),
        ],
        row_label=lambda pair: pair["label"],
        title="Contrast rendering test",
    )

    assert image == b"captured"
    assert count == 3
    assert len(captured) == 1

    figure = captured[0]

    try:
        axis = figure.axes[0]

        assert axis.get_ylim() == pytest.approx(
            (2.5, -0.5)
        )

        labels = {
            artist.get_text()
            for artist in axis.texts
        }

        assert "0%" in labels
        assert "Undefined baseline" in labels

        assert len(axis.collections) == 1

        offsets = (
            axis.collections[0]
            .get_offsets()
            .tolist()
        )

        assert offsets == [[0.0, 0.0]]

        assert len(axis.patches) == 1

        assert axis.patches[0].get_width() == (
            pytest.approx(-25)
        )

    finally:
        figure.clear()
