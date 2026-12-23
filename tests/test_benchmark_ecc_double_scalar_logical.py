"""Tests for guarded ECC double-scalar logical resource estimation."""

import hashlib
import json

from dataclasses import dataclass
from pathlib import Path

import pytest

import benchmark_ecc_scalar_multiplication as shared

from benchmark_memory_guard import GIB, GuardLimits

from benchmark_ecc_double_scalar_multiplication import (
    ARITHMETIC_WIDTHS,
    make_job as make_construction_job,
)

from benchmark_ecc_double_scalar_compiler import (
    reference_key,
)

from benchmark_ecc_double_scalar_logical import (
    OPERATION,
    DECOMPOSITION_METHOD,
    make_job,
    make_plan,
    validate_logical_result,
    run_logical,
)


def make_reference(job):

    total_bits = job["total_scalar_bits"]

    counts = {
        "cswap": total_bits * 11,
        "x": 10,
    }

    return {
        **make_construction_job(
            job["architecture"],
            job["k_bits"],
            job["ell_bits"],
        ),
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
        "construction_seconds": 0.1,
        "metric_extraction_seconds": 0.1,
    }


def make_result(job, reference):

    logical_qubits = reference["source_qubits"] + 3

    return {
        **reference,
        **job,
        "operation": OPERATION,
        "lowered_qubits": logical_qubits,
        "lowered_depth": 20,
        "lowered_operations": 30,
        "added_clean_ancillas": 3,
        "logical_qubits": logical_qubits,
        "t_count": 10,
        "t_depth": 5,
        "clifford_count": 5,
        "magic_states": 10,
        "gate_counts": {
            "t": 6,
            "tdg": 4,
            "h": 5,
        },
        "decomposition_method": DECOMPOSITION_METHOD,
        "construction_seconds": 0.1,
        "source_metric_seconds": 0.1,
        "lowering_seconds": 0.1,
        "lowered_metric_seconds": 0.1,
        "estimation_seconds": 0.1,
    }


def test_smoke_plan():

    jobs = make_plan("smoke")

    assert len(jobs) == 4

    assert {
        job["job_id"]
        for job in jobs
    } == {
        "baseline_k1_ell1_ccx_chain",
        "baseline_k1_ell1_rccx_chain",
        "optimized_rccx_k1_ell1_ccx_chain",
        "optimized_rccx_k1_ell1_rccx_chain",
    }


def test_scaling_plan():

    jobs = make_plan("scaling")

    assert len(jobs) == 20

    assert len({
        job["job_id"]
        for job in jobs
    }) == 20


def test_selective_plan():

    jobs = make_plan(
        "scaling",
        widths=(2, 3),
        policies=("rccx_chain",),
        architectures=("optimized_rccx",),
    )

    assert len(jobs) == 2


def test_valid_logical_result():

    job = make_plan("smoke")[0]

    reference = make_reference(job)

    validate_logical_result(
        make_result(job, reference),
        job,
        reference,
    )


@pytest.mark.parametrize(
    "key,value",
    [
        ("source_qubits", 999),
        ("source_depth", 999),
        ("source_operations", 999),
        ("source_gate_counts", {"x": 1}),
        ("qiskit_version", "incorrect"),
        ("operation", "incorrect"),
        ("decomposition_method", "incorrect"),
        ("k_bits", 5),
        ("mcx_policy", "incorrect"),
        ("logical_qubits", 999),
        ("added_clean_ancillas", 999),
        ("t_depth", 999),
        ("magic_states", 999),
        ("t_count", 999),
        ("clifford_count", 999),
        ("estimation_seconds", -1),
    ],
)
def test_invalid_logical_result(key, value):

    job = make_plan("smoke")[0]

    reference = make_reference(job)

    row = make_result(job, reference)

    row[key] = value

    with pytest.raises(ValueError):

        validate_logical_result(
            row,
            job,
            reference,
        )


@dataclass
class FakeGuardResult:

    status: str
    return_code: int
    elapsed_seconds: float
    peak_rss_bytes: int
    minimum_available_bytes: int
    reason: str


def test_guarded_logical_run(monkeypatch, tmp_path):

    plan = make_plan("smoke")

    references = {
        reference_key(job): make_reference(job)
        for job in plan
    }

    reference_path = tmp_path / "reference.json"

    reference_path.write_text(
        json.dumps(list(references.values()))
    )

    def fake_run_guarded(
        command,
        log_path,
        limits,
        cwd,
    ):

        assert command[3] == "_worker"

        job = make_job(
            command[4],
            int(command[5]),
            int(command[6]),
            command[7],
        )

        result_path = Path(command[8])

        log_path.write_text("Test logical worker\n")

        completed = job["architecture"] == "baseline"

        result_path.write_text(
            json.dumps(
                make_result(
                    job,
                    references[reference_key(job)],
                )
            )
        )

        return FakeGuardResult(
            status=(
                "completed"
                if completed
                else "aborted_memory_guard"
            ),
            return_code=0 if completed else -9,
            elapsed_seconds=0.1,
            peak_rss_bytes=1024,
            minimum_available_bytes=GIB,
            reason=(
                "" if completed else "Memory guard"
            ),
        )

    monkeypatch.setattr(
        shared,
        "run_guarded",
        fake_run_guarded,
    )

    limits = GuardLimits(
        memory_limit_bytes=6 * GIB,
        reserve_bytes=2 * GIB,
        timeout_seconds=60,
    )

    output = tmp_path / "logical"

    result = run_logical(
        plan,
        "smoke",
        output,
        reference_path,
        limits,
        120,
    )

    manifest = json.loads(
        (output / "experiment_manifest.json").read_text()
    )

    resources = json.loads(
        (output / "logical_resources.json").read_text()
    )

    assert result == 1

    assert manifest["operation"] == OPERATION

    assert manifest["stage"] == "logical"

    assert manifest["source_is_untranspiled"] is True

    assert manifest["decomposition_method"] == (
        DECOMPOSITION_METHOD
    )

    assert manifest["construction_reference_sha256"] == (
        hashlib.sha256(
            reference_path.read_bytes()
        ).hexdigest()
    )

    assert len(resources) == 2

    assert all(
        row["architecture"] == "baseline"
        for row in resources
    )

    assert sum(
        job["status"] == "aborted_memory_guard"
        for job in manifest["jobs"]
    ) == 2


def test_missing_construction_reference(tmp_path):

    plan = make_plan("smoke")

    reference_path = tmp_path / "reference.json"

    reference_path.write_text(
        json.dumps([make_reference(plan[0])])
    )

    limits = GuardLimits(
        memory_limit_bytes=6 * GIB,
        reserve_bytes=2 * GIB,
        timeout_seconds=60,
    )

    output = tmp_path / "logical"

    with pytest.raises(
        ValueError,
        match="Missing measured construction reference",
    ):

        run_logical(
            plan,
            "smoke",
            output,
            reference_path,
            limits,
            120,
        )

    assert not output.exists()
