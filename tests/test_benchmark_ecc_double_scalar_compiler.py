"""Tests for guarded ECC double-scalar compiler benchmarking."""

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
    OPERATION,
    make_plan,
    make_job,
    reference_key,
    load_construction_reference,
    validate_compiler_result,
    run_compiler,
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

    return {
        **reference,
        **job,
        "operation": OPERATION,
        "basis_gates": ["u", "cx"],
        "compiled_qubits": reference["source_qubits"],
        "compiled_depth": 50,
        "compiled_operations": 100,
        "cx_count": 40,
        "u_count": 60,
        "two_qubit_depth": 30,
        "transpilation_seconds": 0.5,
    }


def test_smoke_plan():

    jobs = make_plan("smoke")

    assert len(jobs) == 2

    assert {
        job["job_id"]
        for job in jobs
    } == {
        "baseline_k1_ell1_L0_seed42",
        "optimized_rccx_k1_ell1_L0_seed42",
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
        widths=(2,),
        levels=(0, 2),
        seeds=(42, 101),
        architectures=("baseline",),
    )

    assert len(jobs) == 4


def test_construction_reference(tmp_path):

    rows = [
        make_reference(job)
        for job in make_plan("smoke")
    ]

    path = tmp_path / "reference.json"

    path.write_text(json.dumps(rows))

    references, digest = load_construction_reference(
        path
    )

    assert len(references) == 2

    assert digest == hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

    path.write_text(
        json.dumps(rows + rows)
    )

    with pytest.raises(
        ValueError,
        match="Duplicate construction reference",
    ):

        load_construction_reference(path)


def test_valid_compiler_result():

    job = make_plan("smoke")[0]

    reference = make_reference(job)

    validate_compiler_result(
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
        ("qiskit_version", "incorrect"),
        ("operation", "incorrect"),
        ("basis_gates", ["h", "cx"]),
        ("k_bits", 5),
        ("total_scalar_bits", 10),
        ("compiled_operations", 999),
        ("two_qubit_depth", 999),
        ("transpilation_seconds", -1),
    ],
)
def test_invalid_compiler_result(key, value):

    job = make_plan("smoke")[0]

    reference = make_reference(job)

    row = make_result(job, reference)

    row[key] = value

    with pytest.raises(ValueError):

        validate_compiler_result(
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


def test_guarded_compiler_run(monkeypatch, tmp_path):

    plan = make_plan("smoke")

    reference_path = tmp_path / "reference.json"

    references = {
        reference_key(job): make_reference(job)
        for job in plan
    }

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
            int(command[7]),
            int(command[8]),
        )

        result_path = Path(command[9])

        log_path.write_text("Test compiler worker\n")

        completed = job["architecture"] == "baseline"

        # Write a result even for the aborted worker,
        # ensuring the controller respects guard status.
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

    output = tmp_path / "compiler"

    limits = GuardLimits(
        memory_limit_bytes=6 * GIB,
        reserve_bytes=2 * GIB,
        timeout_seconds=60,
    )

    result = run_compiler(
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
        (output / "compiler_resources.json").read_text()
    )

    assert result == 1

    assert manifest["operation"] == OPERATION

    assert manifest["stage"] == "compiler"

    assert manifest["basis_gates"] == ["u", "cx"]

    assert manifest["construction_reference_sha256"] == (
        hashlib.sha256(
            reference_path.read_bytes()
        ).hexdigest()
    )

    assert len(resources) == 1

    assert resources[0]["architecture"] == "baseline"

    assert manifest["jobs"][1]["status"] == (
        "aborted_memory_guard"
    )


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

    output = tmp_path / "compiler"

    with pytest.raises(
        ValueError,
        match="Missing measured construction reference",
    ):

        run_compiler(
            plan,
            "smoke",
            output,
            reference_path,
            limits,
            120,
        )

    assert not output.exists()
