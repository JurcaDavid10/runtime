import math

import pytest

import report_ecc_double_scalar_multiplication as report


def test_missing_widths_are_nan():

    rows = [
        {
            "k_bits": 1,
            "ell_bits": 1,
            "architecture": "baseline",
            "source_depth": 100,
        },
        {
            "k_bits": 3,
            "ell_bits": 3,
            "architecture": "baseline",
            "source_depth": 300,
        },
    ]

    values = report.values_for(
        rows,
        "source_depth",
        architecture="baseline",
    )

    assert values[0] == 100
    assert math.isnan(values[1])
    assert values[2] == 300
    assert math.isnan(values[3])
    assert math.isnan(values[4])


def test_duplicate_width_rejected():

    row = {
        "k_bits": 1,
        "ell_bits": 1,
        "source_depth": 100,
    }

    with pytest.raises(ValueError):

        report.values_for(
            [row, row],
            "source_depth",
        )


def test_matched_comparisons_exclude_missing_architecture():

    baseline = {
        "architecture": "baseline",
        "k_bits": 1,
        "ell_bits": 1,
        "optimization_level": 0,
        "compiled_operations": 100,
        "compiled_depth": 100,
        "cx_count": 100,
    }

    optimized = {
        **baseline,
        "architecture": "optimized_rccx",
        "compiled_operations": 80,
        "compiled_depth": 70,
        "cx_count": 60,
    }

    unmatched = {
        **baseline,
        "k_bits": 2,
        "ell_bits": 2,
    }

    study = {
        "compiler": {
            "baseline": baseline,
            "optimized": optimized,
            "unmatched": unmatched,
        }
    }

    rows = report.matched_compiler(study)

    assert len(rows) == 1

    assert rows[0]["compiled_operations"] == -20
    assert rows[0]["compiled_depth"] == -30
    assert rows[0]["cx_count"] == -40


def test_existing_directory_protected(tmp_path):

    output = tmp_path / "report"

    output.mkdir()

    with pytest.raises(FileExistsError):

        report.generate(
            tmp_path,
            output,
        )


def test_report_manifest_hashes(tmp_path, monkeypatch):

    monkeypatch.setattr(
        report,
        "load_study",
        lambda root: {
            "input_hashes": {"input.json": "example"}
        },
    )

    monkeypatch.setattr(
        report,
        "summarize",
        lambda study: {"validated": True},
    )

    def fake_plotter(filename):

        def plot(study, output):

            (output / filename).write_bytes(
                b"synthetic figure"
            )

        return plot

    monkeypatch.setattr(
        report,
        "PLOTTERS",
        tuple(
            fake_plotter(filename)
            for filename in report.FIGURES
        ),
    )

    output = tmp_path / "report"

    summary, manifest = report.generate(
        tmp_path,
        output,
    )

    assert summary["validated"] is True
    assert manifest["figure_count"] == 8

    for filename, digest in manifest["output_sha256"].items():

        assert report.sha256(output / filename) == digest
