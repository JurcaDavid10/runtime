from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

import psutil


GIB = 1024 ** 3


@dataclass(frozen=True)
class GuardLimits:
    memory_limit_bytes: int = 6 * GIB
    reserve_bytes: int = 2 * GIB
    timeout_seconds: float = 1800.0
    poll_interval_seconds: float = 0.1

    def __post_init__(self):
        if self.memory_limit_bytes <= 0:
            raise ValueError("Memory limit must be positive.")

        if self.reserve_bytes < 0:
            raise ValueError("Memory reserve cannot be negative.")

        if self.timeout_seconds <= 0:
            raise ValueError("Timeout must be positive.")

        if self.poll_interval_seconds <= 0:
            raise ValueError("Polling interval must be positive.")


@dataclass(frozen=True)
class GuardResult:
    status: str
    return_code: Optional[int]
    elapsed_seconds: float
    peak_rss_bytes: Optional[int]
    minimum_available_bytes: int
    reason: Optional[str] = None


def _process_tree_rss(pid: int) -> int:
    """
    Return the combined observed RSS of a worker and its descendants.
    """
    try:
        root = psutil.Process(pid)
        processes = [root, *root.children(recursive=True)]
    except psutil.NoSuchProcess:
        return 0

    total = 0

    for process in processes:
        try:
            total += process.memory_info().rss
        except psutil.NoSuchProcess:
            continue

    return total


def _stop_process_tree(process: subprocess.Popen) -> None:
    """
    Stop an isolated worker and its descendant processes.
    """
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    else:
        try:
            root = psutil.Process(process.pid)

            for child in root.children(recursive=True):
                try:
                    child.kill()
                except psutil.NoSuchProcess:
                    pass

            root.kill()

        except psutil.NoSuchProcess:
            pass

    process.wait()


def run_guarded(
    command: Sequence[str],
    log_path: Path,
    limits: Optional[GuardLimits] = None,
    cwd: Optional[Path] = None,
) -> GuardResult:
    """
    Execute a benchmark worker in an isolated subprocess.

    The worker is stopped if its observed memory usage exceeds
    the configured limit, available system memory drops below
    the configured reserve, or execution exceeds the timeout.
    """
    limits = limits or GuardLimits()

    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    started = time.monotonic()

    available = psutil.virtual_memory().available
    minimum_available = available
    peak_rss = None

    process = None
    status = "failed_worker"
    reason = None
    return_code = None

    with log_path.open("w", encoding="utf-8") as log_file:

        if available < limits.reserve_bytes:
            reason = (
                "Insufficient available system memory "
                "before starting worker."
            )

            log_file.write(reason + "\n")

            return GuardResult(
                status="aborted_memory_guard",
                return_code=None,
                elapsed_seconds=time.monotonic() - started,
                peak_rss_bytes=None,
                minimum_available_bytes=minimum_available,
                reason=reason,
            )

        try:
            process = subprocess.Popen(
                list(command),
                cwd=cwd,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                start_new_session=(os.name == "posix"),
            )

        except OSError as exc:
            return GuardResult(
                status="failed_to_start",
                return_code=None,
                elapsed_seconds=time.monotonic() - started,
                peak_rss_bytes=None,
                minimum_available_bytes=minimum_available,
                reason=str(exc),
            )

        try:
            while True:
                return_code = process.poll()

                if return_code is not None:
                    if return_code == 0:
                        status = "completed"
                    else:
                        status = "failed_worker"
                        reason = (
                            f"Worker exited with code {return_code}."
                        )

                    break

                elapsed = time.monotonic() - started

                rss = _process_tree_rss(process.pid)

                peak_rss = max(peak_rss or 0, rss)

                available = psutil.virtual_memory().available

                minimum_available = min(
                    minimum_available,
                    available,
                )

                if rss > limits.memory_limit_bytes:
                    status = "aborted_memory_guard"
                    reason = (
                        f"Worker RSS exceeded memory limit: "
                        f"{rss / GIB:.3f} GiB > "
                        f"{limits.memory_limit_bytes / GIB:.3f} GiB."
                    )
                    break

                if available < limits.reserve_bytes:
                    status = "aborted_memory_guard"
                    reason = (
                        "Available system memory dropped "
                        "below the configured reserve."
                    )
                    break

                if elapsed >= limits.timeout_seconds:
                    status = "aborted_timeout"
                    reason = (
                        f"Worker exceeded timeout of "
                        f"{limits.timeout_seconds} seconds."
                    )
                    break

                time.sleep(
                    min(
                        limits.poll_interval_seconds,
                        limits.timeout_seconds - elapsed,
                    )
                )

        except psutil.Error as exc:
            status = "failed_monitor"
            reason = str(exc)

        finally:
            if (
                status.startswith("aborted_")
                or status == "failed_monitor"
                or process.poll() is None
            ):
                _stop_process_tree(process)

            return_code = process.returncode

    return GuardResult(
        status=status,
        return_code=return_code,
        elapsed_seconds=time.monotonic() - started,
        peak_rss_bytes=peak_rss,
        minimum_available_bytes=minimum_available,
        reason=reason,
    )