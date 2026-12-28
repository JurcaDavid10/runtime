import hashlib
import json

from copy import deepcopy

import pytest

from qiskit import QuantumCircuit, qpy

from q8s.runtime.qarw import (
    build_mlflow_publication_plan,
    verify_mlflow_publication_plan,
    prepare_mlflow_publication,
    summarize_mlflow_publication_plan,
    load_workflow_snapshot,
    export_scientific_report,
)

from q8s.runtime.qarw.cli import main

from q8s.runtime.qarw.mlflow_plan import (
    _digest,
    _project_metrics,
    MAX_SAFE_METRIC_INTEGER,
)


def make_report(
    directory,
    *,
    kind="study",
    include_resources=True,
    include_figures=False,
    on_error="raise",
    expected_exit=0,
):
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.ccx(0, 1, 2)
    circuit.t(2)

    source = directory / "workload.qpy"

    with source.open("wb") as handle:
        qpy.dump(circuit, handle)

    configurations = [
        {
            "optimization_level": level,
            "basis_gates": ["u", "cx"],
            "seed_transpiler": seed,
        }
        for level in (0, 2)
        for seed in (42, 101)
    ]

    request = {
        "schema_version": 1,
        "kind": kind,
    }

    if kind == "profile":
        request["configuration"] = (
            configurations[0]
        )

    elif kind == "study":
        request["configurations"] = (
            configurations
        )

        request["on_error"] = on_error

    if include_resources:
        request["resources"] = {
            "logical": {
                "max_decomposition_levels": 32,
            },
            "physical_scenarios": [
                {"factories": 1},
                {"factories": 4},
                {
                    "factories": 4,
                    "physical_error_rate": 0.0001,
                },
                {"factories": 0},
            ],
        }

    configuration = directory / "request.json"

    configuration.write_text(
        json.dumps(request),
        encoding="utf-8",
    )

    result = directory / "result.json"

    status = main([
        kind,
        "--circuit", str(source),
        "--config", str(configuration),
        "--output", str(result),
    ])

    assert status == expected_exit

    snapshot = load_workflow_snapshot(
        result,
        source_path=source,
    )

    bundle = export_scientific_report(
        snapshot,
        directory / "report",
        include_figures=include_figures,
    )

    return bundle.directory


@pytest.fixture
def report(tmp_path):
    return make_report(tmp_path)


def test_deterministic_plan(report):
    first = build_mlflow_publication_plan(report)

    second = build_mlflow_publication_plan(report)

    assert first == second

    body = dict(first)

    expected_digest = body.pop("plan_sha256")

    assert _digest(body) == expected_digest

    assert verify_mlflow_publication_plan(
        report,
        first,
    ) == first


def test_combined_plan_coverage(report):
    plan = build_mlflow_publication_plan(report)

    summary = summarize_mlflow_publication_plan(
        plan
    )

    assert summary["run_count"] == 10

    assert summary["run_kind_counts"] == {
        "compiler_configuration": 4,
        "logical_profile": 1,
        "physical_scenario": 4,
        "report_summary": 1,
    }

    assert summary["report_artifact_count"] == 11

    assert summary["report_file_count"] == 12

    assert summary["total_run_artifact_count"] == 32

    keys = [
        run["publication_key"]
        for run in plan["runs"]
    ]

    assert len(set(keys)) == 10


def test_exact_observation_preservation(report):
    plan = build_mlflow_publication_plan(report)

    payload = json.loads(
        (report / "workflow_result.json").read_text()
    )

    analysis = json.loads(
        (report / "workflow_analysis.json").read_text()
    )

    for run in plan["runs"]:
        observation = run["artifacts"][
            "observation.json"
        ]["data"]

        if run["run_kind"] == "compiler_configuration":
            index = observation["analysis"][
                "configuration_index"
            ]

            assert observation["run"] == (
                payload["result"]["runs"][index]
            )

        elif run["run_kind"] == "logical_profile":
            assert observation == (
                analysis["logical_resource_report"]
            )

        elif run["run_kind"] == "physical_scenario":
            index = observation["analysis"][
                "scenario_index"
            ]

            assert observation["scenario"] == (
                payload["resources"]["physical"][
                    "scenarios"
                ][index]
            )


def test_metric_semantics(report):
    plan = build_mlflow_publication_plan(report)

    logical = next(
        run for run in plan["runs"]
        if run["run_kind"] == "logical_profile"
    )

    assert logical["metrics"] == {
        "logical.logical_qubits": 3,
        "logical.t_count": 8,
        "logical.t_depth": 5,
        "logical.clifford_count": 9,
        "logical.magic_states": 8,
    }

    infeasible = next(
        run for run in plan["runs"]
        if run["result_status"] == "INFEASIBLE"
    )

    assert infeasible["metrics"] == {}

    observation = infeasible["artifacts"][
        "observation.json"
    ]["data"]

    assert observation["scenario"]["reason_code"] == (
        "no_magic_factory"
    )

    assert observation["analysis"][
        "physical_metrics"
    ] is None


def test_metric_precision_policy():
    metrics, omitted = _project_metrics({
        "safe": MAX_SAFE_METRIC_INTEGER,
        "large": MAX_SAFE_METRIC_INTEGER + 2,
        "finite": 0.125,
        "zero": 0,
        "missing": None,
        "boolean": True,
        "infinite": float("inf"),
        "nan": float("nan"),
    })

    assert metrics == {
        "safe": MAX_SAFE_METRIC_INTEGER,
        "finite": 0.125,
        "zero": 0,
    }

    assert omitted["large"] == (
        "integer_precision_limit"
    )

    assert set(omitted) == {
        "large",
        "missing",
        "boolean",
        "infinite",
        "nan",
    }


def test_artifact_materialization(report):
    plan = build_mlflow_publication_plan(report)

    verified, artifacts = prepare_mlflow_publication(
        report,
        plan,
    )

    assert verified == plan

    for run in plan["runs"]:
        materialized = artifacts[
            run["publication_key"]
        ]

        assert set(materialized) == set(
            run["artifacts"]
        )

        for name, data in materialized.items():
            expected = run["artifacts"][name]

            assert hashlib.sha256(
                data
            ).hexdigest() == expected["sha256"]

            assert len(data) == (
                expected["byte_count"]
            )

    summary_run = plan["runs"][-1]

    assert summary_run["run_kind"] == "report_summary"

    summary_artifacts = artifacts[
        summary_run["publication_key"]
    ]

    for name, data in summary_artifacts.items():
        if name.startswith("report/"):
            filename = name.removeprefix(
                "report/"
            )

            assert data == (
                report / filename
            ).read_bytes()


def test_experiment_identity_isolation(report):
    first = build_mlflow_publication_plan(
        report,
        "QARW-Test-A",
    )

    second = build_mlflow_publication_plan(
        report,
        "QARW-Test-B",
    )

    assert first["report_sha256"] == (
        second["report_sha256"]
    )

    assert first["plan_sha256"] != (
        second["plan_sha256"]
    )

    assert {
        run["publication_key"]
        for run in first["runs"]
    }.isdisjoint({
        run["publication_key"]
        for run in second["runs"]
    })


@pytest.mark.parametrize(
    "name",
    [
        "",
        " ",
        None,
        "bad\nname",
        "x" * 201,
    ],
)
def test_invalid_experiment_name(report, name):
    with pytest.raises(
        ValueError,
        match="Invalid MLflow experiment name",
    ):
        build_mlflow_publication_plan(
            report,
            name,
        )


def test_report_tampering_rejected(report):
    path = report / "summary.json"

    path.write_bytes(
        path.read_bytes() + b"\n"
    )

    with pytest.raises(ValueError):
        build_mlflow_publication_plan(report)


@pytest.mark.parametrize(
    "modification",
    ["metric", "path", "tag"],
)
def test_rehashed_plan_tampering_rejected(
    report,
    modification,
):
    original = build_mlflow_publication_plan(
        report
    )

    altered = deepcopy(original)

    run = altered["runs"][0]

    if modification == "metric":
        run["metrics"]["compiler.depth"] = 999

    elif modification == "path":
        run["artifacts"]["../escape.json"] = (
            run["artifacts"].pop(
                "observation.json"
            )
        )

    else:
        run["tags"]["qarw.result_status"] = (
            "unexpected"
        )

    altered.pop("plan_sha256")

    altered["plan_sha256"] = _digest(altered)

    with pytest.raises(
        ValueError,
        match="does not match verified report",
    ):
        prepare_mlflow_publication(
            report,
            altered,
        )


@pytest.mark.parametrize(
    "kind,resources,expected_runs",
    [
        ("profile", False, 2),
        ("resources", True, 6),
        ("study", False, 5),
    ],
)
def test_optional_workflow_kinds(
    tmp_path,
    kind,
    resources,
    expected_runs,
):
    report = make_report(
        tmp_path,
        kind=kind,
        include_resources=resources,
    )

    plan = build_mlflow_publication_plan(report)

    summary = summarize_mlflow_publication_plan(
        plan
    )

    assert summary["run_count"] == expected_runs

    assert plan["runs"][-1]["run_kind"] == (
        "report_summary"
    )


def test_failed_compiler_observations_preserved(
    tmp_path,
    monkeypatch,
):
    import q8s.runtime.qarw.study as study

    original = study.profile_circuit

    def selective_failure(circuit, configuration):
        if configuration.optimization_level == 2:
            raise RuntimeError(
                "Deliberate compiler failure"
            )

        return original(
            circuit,
            configuration,
        )

    monkeypatch.setattr(
        study,
        "profile_circuit",
        selective_failure,
    )

    report = make_report(
        tmp_path,
        on_error="record",
        expected_exit=3,
    )

    plan = build_mlflow_publication_plan(report)

    failed = [
        run
        for run in plan["runs"]
        if run["run_kind"]
        == "compiler_configuration"
        and run["result_status"] == "failed"
    ]

    assert len(failed) == 2

    for run in failed:
        assert run["metrics"] == {}

        observation = run["artifacts"][
            "observation.json"
        ]["data"]

        assert observation["run"]["profile"] is None

        assert observation["run"]["error"]["type"] == (
            "RuntimeError"
        )


def test_figure_report_publication_coverage(tmp_path):
    report = make_report(
        tmp_path,
        include_figures=True,
    )

    plan = build_mlflow_publication_plan(report)

    summary = summarize_mlflow_publication_plan(
        plan
    )

    assert summary["run_count"] == 10
    assert summary["report_artifact_count"] == 18
    assert summary["report_file_count"] == 19

    assert summary["total_run_artifact_count"] == 39

    assert sum(
        name.endswith(".png")
        for name in plan["report_files"]
    ) == 6


def test_planning_is_read_only(report):
    before = {
        path.name: path.read_bytes()
        for path in report.iterdir()
    }

    plan = build_mlflow_publication_plan(report)

    prepare_mlflow_publication(
        report,
        plan,
    )

    after = {
        path.name: path.read_bytes()
        for path in report.iterdir()
    }

    assert before == after
