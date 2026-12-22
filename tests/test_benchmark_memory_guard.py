import sys

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from benchmark_memory_guard import (
    GIB,
    GuardLimits,
    run_guarded,
)


def test_successful_worker(tmp_path):
    log_path = tmp_path / "success.log"

    result = run_guarded(
        command=[
            sys.executable,
            "-c",
            "print('worker completed')",
        ],
        log_path=log_path,
        limits=GuardLimits(
            memory_limit_bytes=GIB,
            reserve_bytes=0,
            timeout_seconds=10,
            poll_interval_seconds=0.02,
        ),
    )

    assert result.status == "completed"
    assert result.return_code == 0
    assert "worker completed" in log_path.read_text()


def test_failed_worker(tmp_path):
    result = run_guarded(
        command=[
            sys.executable,
            "-c",
            "raise SystemExit(7)",
        ],
        log_path=tmp_path / "failure.log",
        limits=GuardLimits(
            memory_limit_bytes=GIB,
            reserve_bytes=0,
            timeout_seconds=10,
        ),
    )

    assert result.status == "failed_worker"
    assert result.return_code == 7


def test_timeout_guard(tmp_path):
    result = run_guarded(
        command=[
            sys.executable,
            "-c",
            "import time; time.sleep(10)",
        ],
        log_path=tmp_path / "timeout.log",
        limits=GuardLimits(
            memory_limit_bytes=GIB,
            reserve_bytes=0,
            timeout_seconds=0.3,
            poll_interval_seconds=0.02,
        ),
    )

    assert result.status == "aborted_timeout"
    assert result.elapsed_seconds < 10
    assert result.return_code is not None
    assert result.return_code != 0


def test_memory_limit_guard(tmp_path):
    result = run_guarded(
        command=[
            sys.executable,
            "-c",
            "import time; time.sleep(10)",
        ],
        log_path=tmp_path / "memory.log",
        limits=GuardLimits(
            memory_limit_bytes=1,
            reserve_bytes=0,
            timeout_seconds=10,
            poll_interval_seconds=0.02,
        ),
    )

    assert result.status == "aborted_memory_guard"
    assert result.peak_rss_bytes > 1
    assert result.return_code is not None
    assert result.return_code != 0


def test_insufficient_system_memory(tmp_path):
    with patch(
        "benchmark_memory_guard.psutil.virtual_memory",
        return_value=SimpleNamespace(available=GIB),
    ):
        result = run_guarded(
            command=[
                sys.executable,
                "-c",
                "print('must not execute')",
            ],
            log_path=tmp_path / "reserve.log",
            limits=GuardLimits(
                reserve_bytes=2 * GIB,
            ),
        )

    assert result.status == "aborted_memory_guard"
    assert result.return_code is None
    assert result.peak_rss_bytes is None


def test_failed_to_start(tmp_path):
    result = run_guarded(
        command=[
            str(tmp_path / "nonexistent-executable"),
        ],
        log_path=tmp_path / "startup.log",
        limits=GuardLimits(
            reserve_bytes=0,
        ),
    )

    assert result.status == "failed_to_start"
    assert result.return_code is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"memory_limit_bytes": 0},
        {"reserve_bytes": -1},
        {"timeout_seconds": 0},
        {"poll_interval_seconds": 0},
    ],
)
def test_invalid_guard_limits(kwargs):
    with pytest.raises(ValueError):
        GuardLimits(**kwargs)