"""Regression tests for the reproducible QARW case studies."""

import json
from pathlib import Path

import pytest

from qiskit import QuantumCircuit, qpy

from examples.qarw_case_studies.run import (
    run_case_studies,
    sha256,
)

from examples.qarw_case_studies.quantum_arithmetic.exact_mcx_synthesis import (
    prepare_exact_mcx_circuit,
)

from examples.qarw_case_studies.quantum_arithmetic.generate_workloads import (
    verify_preparation,
)

from examples.qarw_case_studies.elliptic_curve.generate_workload import (
    build_workload,
    verify_workload,
)


EXAMPLES = (
    Path(__file__).resolve().parents[1]
    / "examples"
    / "qarw_case_studies"
)


EXPECTED_LOGICAL = {
    "generic": (5, 9, 4, 17),
    "arithmetic_exact_ccx_chain": (19, 3010, 1514, 3588),
    "arithmetic_clean_rccx": (19, 1990, 1194, 2568),
    "elliptic_curve": (18, 263, 156, 371),
}


def read_json(path):
    return json.loads(
        path.read_text(encoding="utf-8")
    )


def load_circuit(path):
    with path.open("rb") as handle:
        circuits = qpy.load(handle)

    assert len(circuits) == 1

    return circuits[0]


def test_matched_study_configurations():
    reference = (
        EXAMPLES / "generic_circuit/study.json"
    ).read_bytes()

    for name in ("quantum_arithmetic", "elliptic_curve"):
        assert (
            EXAMPLES / name / "study.json"
        ).read_bytes() == reference


@pytest.mark.parametrize("controls", range(3, 9))
def test_exact_mcx_preparation(controls):
    source = QuantumCircuit(controls + 1)

    source.mcx(
        list(range(controls)),
        controls,
    )

    prepared = prepare_exact_mcx_circuit(source)

    assert prepared.num_qubits == (
        source.num_qubits + controls - 2
    )

    assert dict(prepared.count_ops()) == {
        "ccx": 2 * controls - 3,
    }

    assert verify_preparation(
        source,
        prepared,
    ) == 1 << source.num_qubits


def test_reusable_synthesis_workspace():
    source = QuantumCircuit(6)

    source.mcx([0, 1, 2], 5)
    source.mcx([0, 1, 2, 3, 4], 5)

    prepared = prepare_exact_mcx_circuit(source)

    assert prepared.num_qubits == 9

    assert prepared.count_ops()["ccx"] == 10

    assert verify_preparation(
        source,
        prepared,
    ) == 64


def test_unsupported_preparation_operation():
    source = QuantumCircuit(1)
    source.h(0)

    with pytest.raises(
        ValueError,
        match="Unexpected source gate",
    ):
        prepare_exact_mcx_circuit(source)


def test_preparation_rejects_classical_bits():
    source = QuantumCircuit(1, 1)

    with pytest.raises(ValueError):
        prepare_exact_mcx_circuit(source)


@pytest.fixture(scope="module")
def reproduced_case_studies(tmp_path_factory):
    directory = (
        tmp_path_factory.mktemp("qarw_case_studies")
        / "results"
    )

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv(
            "MLFLOW_TRACKING_URI",
            "http://127.0.0.1:1",
        )

        summary = run_case_studies(
            directory,
            selection="all",
            figures=False,
        )

    return directory, summary


def test_complete_offline_reproduction(
    reproduced_case_studies,
):
    directory, summary = reproduced_case_studies

    assert directory.is_dir()

    assert summary["workflow_count"] == 4

    assert summary[
        "completed_compiler_configurations"
    ] == 32

    assert summary["planned_mlflow_runs"] == 56

    assert summary[
        "mlflow_publication_performed"
    ] is False

    assert summary["include_figures"] is False

    assert read_json(
        directory / "case_studies_summary.json"
    ) == summary


@pytest.mark.parametrize(
    "case_name",
    list(EXPECTED_LOGICAL),
)
def test_reproduced_workload_resources(
    reproduced_case_studies,
    case_name,
):
    directory, summary = reproduced_case_studies

    case = next(
        item for item in summary["cases"]
        if item["case"] == case_name
    )

    logical = case["logical_summary"]

    observed = (
        logical["logical_qubits"],
        logical["t_count"],
        logical["t_depth"],
        logical["clifford_count"],
    )

    assert observed == EXPECTED_LOGICAL[case_name]

    assert logical["magic_states"] == logical["t_count"]

    assert case[
        "compiler_summary"
    ]["completed_count"] == 8

    assert case[
        "compiler_summary"
    ]["failed_count"] == 0

    assert case[
        "physical_summary"
    ]["scenario_count"] == 4

    assert case[
        "physical_summary"
    ]["feasible_count"] == 3

    assert case[
        "physical_summary"
    ]["infeasible_count"] == 1

    assert case["planned_runs"] == 14

    report_dir = directory / case["report_directory"]

    verification = read_json(
        report_dir.parent / "verification.json"
    )

    plan = read_json(
        report_dir.parent / "publication_plan.json"
    )

    assert verification["status"] == "verified"

    assert verification[
        "result"
    ]["source_file_reverified"]

    assert plan["tracking_accessed"] is False

    assert plan[
        "result"
    ]["report_sha256"] == case["report_sha256"]

    assert plan[
        "result"
    ]["plan_sha256"] == case["plan_sha256"]


def test_serialized_exact_arithmetic_preparation(
    reproduced_case_studies,
):
    directory, _ = reproduced_case_studies

    directory = (
        directory / "quantum_arithmetic/exact_ccx_chain"
    )

    source_path = directory / "source_workload.qpy"
    prepared_path = directory / "workload.qpy"

    metadata = read_json(directory / "preparation.json")

    source = load_circuit(source_path)
    prepared = load_circuit(prepared_path)

    assert metadata["source_sha256"] == sha256(source_path)

    assert metadata["workload_sha256"] == sha256(
        prepared_path
    )

    assert source.num_qubits == 13
    assert prepared.num_qubits == 19

    assert verify_preparation(
        source,
        prepared,
    ) == 8192


def test_unchanged_arithmetic_qpy_identity(
    reproduced_case_studies,
):
    directory, _ = reproduced_case_studies

    directory = (
        directory / "quantum_arithmetic/clean_rccx"
    )

    source = directory / "source_workload.qpy"
    workload = directory / "workload.qpy"

    metadata = read_json(directory / "preparation.json")

    assert source.read_bytes() == workload.read_bytes()

    assert metadata["source_sha256"] == sha256(source)

    assert metadata["workload_sha256"] == sha256(workload)

    assert metadata[
        "external_exact_preparation_performed"
    ] is False


def test_serialized_ecc_correctness(
    reproduced_case_studies,
):
    directory, _ = reproduced_case_studies

    workload = (
        directory / "elliptic_curve/workload.qpy"
    )

    circuit = load_circuit(workload)

    curve, encoding, layout, _ = build_workload()

    assert verify_workload(
        curve,
        encoding,
        layout,
        circuit,
    ) == 38


def test_existing_output_directory_rejected(tmp_path):
    with pytest.raises(FileExistsError):
        run_case_studies(
            tmp_path,
            selection="generic",
            figures=False,
        )


def test_invalid_case_selection(tmp_path):
    destination = tmp_path / "invalid"

    with pytest.raises(
        ValueError,
        match="Unsupported case study selection",
    ):
        run_case_studies(
            destination,
            selection="invalid",
            figures=False,
        )

    assert not destination.exists()
