"""Integration tests for guarded ECC addition measurements."""

import pytest

import ecc_parameterized_addition_guarded as guarded

from benchmark_memory_guard import (
    GIB,
    GuardResult,
)


def test_guarded_failure_resume_and_integrity(
    tmp_path,
    monkeypatch,
):
    curves = tuple(
        curve
        for curve in guarded.benchmark.benchmark_curves()
        if curve.p == 5
    )

    assert len(curves) == 1

    settings = {
        "memory_limit_gib": 4.0,
        "reserve_gib": 2.0,
        "job_timeout_seconds": 120.0,
        "session_budget_seconds": 300.0,
    }

    original_guard = guarded.run_guarded

    first_attempt = []

    def interrupted_guard(
        command,
        log_path,
        limits=None,
        cwd=None,
    ):
        first_attempt.append(log_path.parent.name)

        if len(first_attempt) == 2:
            return GuardResult(
                status="aborted_timeout",
                return_code=-9,
                elapsed_seconds=1.0,
                peak_rss_bytes=1024,
                minimum_available_bytes=4 * GIB,
                reason="Simulated worker timeout",
            )

        return original_guard(
            command,
            log_path,
            limits=limits,
            cwd=cwd,
        )

    monkeypatch.setattr(
        guarded,
        "run_guarded",
        interrupted_guard,
    )

    with pytest.raises(
        guarded.IncompleteStudy,
        match="aborted_timeout",
    ):
        guarded.run_guarded_source_resources(
            curves,
            ("factorized",),
            tmp_path,
            **settings,
        )

    assert len(first_attempt) == 2

    jobs = tmp_path / "guarded_run" / "jobs"

    first_checkpoint = (
        jobs / first_attempt[0] / "checkpoint.json"
    )

    second_checkpoint = (
        jobs / first_attempt[1] / "checkpoint.json"
    )

    assert (
        guarded.read_json(first_checkpoint)["status"]
        == "completed"
    )

    assert (
        guarded.read_json(second_checkpoint)["status"]
        == "aborted_timeout"
    )

    retry_attempts = []

    def resumed_guard(
        command,
        log_path,
        limits=None,
        cwd=None,
    ):
        retry_attempts.append(log_path.parent.name)

        return original_guard(
            command,
            log_path,
            limits=limits,
            cwd=cwd,
        )

    monkeypatch.setattr(
        guarded,
        "run_guarded",
        resumed_guard,
    )

    rows = guarded.run_guarded_source_resources(
        curves,
        ("factorized",),
        tmp_path,
        **settings,
    )

    assert len(rows) == 6

    assert retry_attempts == [first_attempt[1]]

    assert (
        guarded.read_json(second_checkpoint)["status"]
        == "completed"
    )

    repeated = guarded.run_guarded_source_resources(
        curves,
        ("factorized",),
        tmp_path,
        **settings,
    )

    assert repeated == rows

    assert retry_attempts == [first_attempt[1]]

    different_curves = tuple(
        curve
        for curve in guarded.benchmark.benchmark_curves()
        if curve.p in (5, 17)
    )

    assert len(different_curves) > len(curves)

    with pytest.raises(
        ValueError,
        match="Checkpoint provenance mismatch",
    ):
        guarded.run_guarded_source_resources(
            different_curves,
            ("factorized",),
            tmp_path,
            **settings,
        )

    corrupted = guarded.read_json(first_checkpoint)

    corrupted["row"]["expanded_source_operations"] += 1

    guarded.write_atomic(
        first_checkpoint,
        corrupted,
    )

    with pytest.raises(
        ValueError,
        match="Checkpoint integrity failure",
    ):
        guarded.run_guarded_source_resources(
            curves,
            ("factorized",),
            tmp_path,
            **settings,
        )