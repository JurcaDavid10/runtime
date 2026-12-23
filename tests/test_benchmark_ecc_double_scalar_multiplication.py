"""Tests for guarded ECC double-scalar construction benchmarking."""

import csv
import json

from dataclasses import dataclass
from pathlib import Path

import pytest

import benchmark_ecc_scalar_multiplication as shared

from benchmark_memory_guard import GIB, GuardLimits

from benchmark_ecc_double_scalar_multiplication import (
    ARITHMETIC_WIDTHS,
    make_job,
    make_plan,
    run_construction,
    validate_result,
)


def make_result(job):

    total_bits = job["total_scalar_bits"]

    counts = {
        "cswap": total_bits * 11,
        "x": 10,
    }

    return {
        **job,
        "field_modulus": 17,
        "curve_order": 19,
        "base_g": [5, 1],
        "base_q": [0, 6],
        "point_bits": 11,
        "qiskit_version": "test-version",
        "source_qubits": (
            ARITHMETIC_WIDTHS[job["architecture"]]
            + total_bits
        ),
        "source_depth": 10,
        "source_operations": sum(counts.values()),
        "source_gate_counts": counts,
        "construction_seconds": 0.5,
        "metric_extraction_seconds": 0.1,
    }


def test_smoke_plan():

    jobs = make_plan("smoke")

    assert len(jobs) == 2

    assert {
        job["job_id"] for job in jobs
    } == {
        "baseline_k1_ell1",
        "optimized_rccx_k1_ell1",
    }


def test_construction_plan():

    jobs = make_plan("construction")

    assert len(jobs) == 10

    assert len({
        job["job_id"] for job in jobs
    }) == 10

    assert {
        (job["k_bits"], job["ell_bits"])
        for job in jobs
    } == {
        (1, 1),
        (2, 2),
        (3, 3),
        (4, 4),
        (5, 5),
    }


def test_valid_result():

    for job in make_plan("construction"):

        validate_result(make_result(job), job)


@pytest.mark.parametrize(
    "key,value",
    [
        ("source_qubits", 999),
        ("source_depth", 999),
        ("source_operations", 999),
        ("source_gate_counts", {"x": 1}),
        ("base_q", [5, 1]),
        ("total_scalar_bits", 99),
        ("field_modulus", 19),
        ("construction_seconds", -1),
        ("metric_extraction_seconds", float("inf")),
    ],
)
def test_invalid_result(key, value):

    job = make_plan("smoke")[0]

    result = make_result(job)

    result[key] = value

    with pytest.raises(ValueError):

        validate_result(result, job)


@dataclass
class FakeGuardResult:

    status: str
    return_code: int
    elapsed_seconds: float
    peak_rss_bytes: int
    minimum_available_bytes: int
    reason: str


@pytest.mark.parametrize(
    "guard_status",
    [
        "completed",
        "aborted_memory_guard",
    ],
)
def test_guarded_construction(
    monkeypatch,
    tmp_path,
    guard_status,
):

    def fake_run_guarded(
        command,
        log_path,
        limits,
        cwd,
    ):

        assert command[3] == "_worker"

        architecture = command[4]
        k_bits = int(command[5])
        ell_bits = int(command[6])

        result_file = Path(command[7])

        log_path.write_text("Test worker log\n")

        if guard_status == "completed":

            result = make_result(
                make_job(
                    architecture,
                    k_bits,
                    ell_bits,
                )
            )

            result_file.write_text(
                json.dumps(result)
            )

        return FakeGuardResult(
            status=guard_status,
            return_code=(
                0 if guard_status == "completed" else -15
            ),
            elapsed_seconds=0.1,
            peak_rss_bytes=1024,
            minimum_available_bytes=GIB,
            reason=(
                ""
                if guard_status == "completed"
                else "Simulated memory guard"
            ),
        )

    monkeypatch.setattr(
        shared,
        "run_guarded",
        fake_run_guarded,
    )

    directory = tmp_path / "construction"

    limits = GuardLimits(
        memory_limit_bytes=6 * GIB,
        reserve_bytes=2 * GIB,
        timeout_seconds=60,
    )

    result = run_construction(
        "smoke",
        directory,
        limits,
        session_budget_seconds=120,
    )

    manifest = json.loads(
        (directory / "experiment_manifest.json").read_text()
    )

    resources = json.loads(
        (directory / "construction_resources.json").read_text()
    )

    with (
        directory / "configuration_status.csv"
    ).open() as file:

        status_rows = list(csv.DictReader(file))

    assert manifest["operation"] == (
        "ec_double_scalar_multiplication"
    )

    assert len(status_rows) == 2

    if guard_status == "completed":

        assert result == 0

        assert manifest["status"] == (
            "measurements_complete"
        )

        assert len(resources) == 2

        assert all(
            row["status"] == "measured"
            for row in status_rows
        )

    else:

        assert result == 1

        assert manifest["status"] == (
            "finished_with_unmeasured_configurations"
        )

        assert resources == []

        assert all(
            row["status"] == "aborted_memory_guard"
            for row in status_rows
        )

    # Existing experimental outputs must not be overwritten.
    with pytest.raises(FileExistsError):

        run_construction(
            "smoke",
            directory,
            limits,
            session_budget_seconds=120,
        )


def test_full_width_optimized_only_plan():

    jobs = make_plan(
        "full_width",
        architectures=("optimized_rccx",),
    )

    assert jobs == [
        make_job("optimized_rccx", 5, 5)
    ]


def test_duplicate_architectures_rejected():

    with pytest.raises(ValueError):

        make_plan(
            "full_width",
            architectures=("baseline", "baseline"),
        )
