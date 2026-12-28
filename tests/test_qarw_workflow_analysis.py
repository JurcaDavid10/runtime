import json

from copy import deepcopy
from dataclasses import replace

import pytest

from qiskit import QuantumCircuit

from q8s.runtime.qarw import (
    SurfaceCodeAssumptions,
    estimate_logical_resources,
    estimate_physical_scenarios,
    verify_logical_report,
    verify_physical_study,
    analyze_physical_study,
    analyze_workflow_result,
    parse_workflow_request,
    run_workflow_request,
)


def source_circuit():
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.ccx(0, 1, 2)
    circuit.t(2)

    return circuit


@pytest.fixture
def logical():
    return estimate_logical_resources(
        source_circuit()
    )


@pytest.fixture
def physical(logical):
    return estimate_physical_scenarios(
        logical,
        [
            SurfaceCodeAssumptions(
                physical_error_rate=1e-3,
                factories=1,
            ),
            SurfaceCodeAssumptions(
                physical_error_rate=1e-3,
                factories=4,
            ),
            SurfaceCodeAssumptions(
                physical_error_rate=1e-4,
                factories=4,
            ),
            SurfaceCodeAssumptions(
                physical_error_rate=1e-3,
                factories=0,
            ),
        ],
    )


def pair_at(analysis, left, right):
    return next(
        pair
        for pair in analysis["pairwise_assessments"]
        if pair["left_scenario_index"] == left
        and pair["right_scenario_index"] == right
    )


def test_verify_logical_report(logical):
    verified = verify_logical_report(
        logical.to_dict()
    )

    assert verified.resources == logical.resources

    assert verified.configuration == (
        logical.configuration
    )


def test_verify_physical_study(physical):
    verified = verify_physical_study(physical)

    assert verified.to_json() == physical.to_json()


def test_verify_serialized_physical_study(physical):
    payload = json.loads(
        physical.to_json()
    )

    verified = verify_physical_study(
        payload
    )

    assert verified.to_dict() == payload


def test_physical_coverage(physical):
    analysis = analyze_physical_study(physical)

    summary = analysis["summary"]

    assert summary["scenario_count"] == 4
    assert summary["feasible_count"] == 3
    assert summary["infeasible_count"] == 1

    assert summary["pairwise_assessment_count"] == 6

    assert summary["numerical_comparison_count"] == 2

    assert summary["comparison_status_counts"] == {
        "contextual_multiple_assumptions": 1,
        "controlled_model_contrast": 2,
        "unavailable_infeasible_scenario": 3,
    }

    assert summary["controlled_dimension_counts"] == {
        "factories": 1,
        "physical_error_rate": 1,
    }


def test_controlled_factory_contrast(physical):
    analysis = analyze_physical_study(physical)

    pair = pair_at(analysis, 0, 1)

    assert pair["status"] == (
        "controlled_model_contrast"
    )

    assert pair["comparison_dimension"] == "factories"

    assert pair["numerical_comparison_performed"] is True

    qubits = pair["metrics"]["total_physical_qubits"]

    assert qubits["left"] == 4338
    assert qubits["right"] == 13014
    assert qubits["delta"] == 8676

    assert qubits["relative_change_pct"] == (
        pytest.approx(200)
    )

    runtime = pair["metrics"]["serial_runtime_s"]

    assert runtime["delta"] == pytest.approx(
        -0.000726
    )

    assert (
        pair["actual_hardware_comparison_performed"]
        is False
    )


def test_controlled_error_rate_contrast(physical):
    analysis = analyze_physical_study(physical)

    pair = pair_at(analysis, 1, 2)

    assert pair["comparison_dimension"] == (
        "physical_error_rate"
    )

    assert pair["numerical_comparison_performed"] is True

    qubits = pair["metrics"]["total_physical_qubits"]

    assert qubits["right"] == 2646
    assert qubits["delta"] == -10368


def test_multiple_changed_assumptions(physical):
    analysis = analyze_physical_study(physical)

    pair = pair_at(analysis, 0, 2)

    assert pair["status"] == (
        "contextual_multiple_assumptions"
    )

    assert pair["changed_assumption_count"] == 2
    assert pair["comparison_dimension"] is None

    assert pair["numerical_comparison_performed"] is False

    for metric in pair["metrics"].values():
        assert metric["delta"] is None

        assert metric["relative_change_pct"] is None


def test_infeasible_scenarios_never_receive_values(physical):
    analysis = analyze_physical_study(physical)

    pairs = [
        pair
        for pair in analysis["pairwise_assessments"]
        if pair["right_scenario_index"] == 3
    ]

    assert len(pairs) == 3

    for pair in pairs:
        assert pair["status"] == (
            "unavailable_infeasible_scenario"
        )

        assert (
            pair["numerical_comparison_performed"]
            is False
        )

        assert pair["metrics"] == {}

        assert pair["right_reason_code"] == (
            "no_magic_factory"
        )


def test_zero_baseline_relative_change():
    circuit = QuantumCircuit(2)

    circuit.h(0)

    logical = estimate_logical_resources(
        circuit
    )

    study = estimate_physical_scenarios(
        logical,
        [
            SurfaceCodeAssumptions(
                factories=0,
            ),
            SurfaceCodeAssumptions(
                factories=4,
            ),
        ],
    )

    analysis = analyze_physical_study(study)

    pair = pair_at(analysis, 0, 1)

    metric = pair["metrics"][
        "factory_physical_qubits"
    ]

    assert metric["left"] == 0
    assert metric["right"] == 0
    assert metric["delta"] == 0

    assert metric["relative_change_pct"] is None

    assert metric["relative_change_status"] == (
        "undefined_zero_baseline"
    )


def test_single_scenario_no_pairs(logical):
    study = estimate_physical_scenarios(
        logical,
        [SurfaceCodeAssumptions()],
    )

    analysis = analyze_physical_study(study)

    assert analysis["summary"][
        "pairwise_assessment_count"
    ] == 0

    assert analysis["pairwise_assessments"] == []


@pytest.mark.parametrize(
    "field",
    [
        "total_physical_qubits",
        "code_distance",
        "serial_runtime_s",
        "modeled_failure_union_bound",
    ],
)
def test_modified_physical_values_rejected(
    physical,
    field,
):
    payload = physical.to_dict()

    payload["scenarios"][0]["model_result"][
        field
    ] += 1

    with pytest.raises(
        ValueError,
        match="model or identity mismatch",
    ):
        analyze_physical_study(payload)


def test_modified_scenario_id_rejected(physical):
    payload = physical.to_dict()

    payload["scenarios"][0][
        "scenario_id"
    ] = "0" * 64

    with pytest.raises(
        ValueError,
        match="model or identity mismatch",
    ):
        verify_physical_study(payload)


def test_modified_study_id_rejected(physical):
    payload = physical.to_dict()

    payload["study_id"] = "0" * 64

    with pytest.raises(
        ValueError,
        match="identity",
    ):
        verify_physical_study(payload)


def test_modified_logical_input_rejected(physical):
    payload = physical.to_dict()

    payload["logical_input"]["resources"][
        "magic_states"
    ] = 100

    with pytest.raises(
        ValueError,
        match="magic-state",
    ):
        verify_physical_study(payload)


def test_modified_logical_digest_rejected(physical):
    payload = physical.to_dict()

    payload["logical_input_sha256"] = "0" * 64

    with pytest.raises(
        ValueError,
        match="digest mismatch",
    ):
        verify_physical_study(payload)


def test_modified_summary_rejected(physical):
    payload = physical.to_dict()

    payload["summary"]["feasible_count"] = 100

    with pytest.raises(
        ValueError,
        match="summary",
    ):
        verify_physical_study(payload)


def test_modified_methodology_rejected(physical):
    payload = physical.to_dict()

    payload["methodology"][
        "physical_hardware_measured"
    ] = True

    with pytest.raises(
        ValueError,
        match="methodology mismatch",
    ):
        verify_physical_study(payload)


def test_modified_order_rejected(physical):
    payload = physical.to_dict()

    payload["scenarios"].reverse()

    with pytest.raises(ValueError):
        verify_physical_study(payload)


def test_duplicate_scenario_rejected(physical):
    payload = physical.to_dict()

    payload["scenarios"].append(
        deepcopy(payload["scenarios"][0])
    )

    with pytest.raises(
        ValueError,
        match="Duplicate",
    ):
        verify_physical_study(payload)


def test_inconsistent_logical_methodology(logical):
    payload = logical.to_dict()

    payload["methodology"][
        "execution_performed"
    ] = True

    with pytest.raises(
        ValueError,
        match="methodology mismatch",
    ):
        verify_logical_report(payload)


def test_scenario_analysis_limit(physical):
    with pytest.raises(
        ValueError,
        match="scenario limit",
    ):
        analyze_physical_study(
            physical,
            max_scenarios=2,
        )


@pytest.mark.parametrize(
    "value",
    [0, -1, True, 2.5],
)
def test_invalid_analysis_limit(
    physical,
    value,
):
    with pytest.raises(ValueError):
        analyze_physical_study(
            physical,
            max_scenarios=value,
        )


def test_analysis_determinism(physical):
    first = analyze_physical_study(
        physical
    )

    second = analyze_physical_study(
        physical.to_dict()
    )

    assert first == second

    json.dumps(
        first,
        sort_keys=True,
        allow_nan=False,
    )


def test_analysis_preserves_original_report(physical):
    original = physical.to_json()

    analysis = analyze_physical_study(
        physical
    )

    analysis["scenario_metrics"][0][
        "physical_metrics"
    ]["total_physical_qubits"] = -1

    assert physical.to_json() == original


def test_resource_only_workflow_analysis():
    request = parse_workflow_request({
        "schema_version": 1,
        "kind": "resources",
        "resources": {},
    })

    result = run_workflow_request(
        source_circuit(),
        request,
    )

    analysis = analyze_workflow_result(result)

    assert analysis["compiler_analysis"] is None
    assert analysis["physical_analysis"] is None

    assert analysis["logical_resource_report"][
        "resources"
    ]["t_count"] == 8


def test_combined_profile_analysis():
    request = parse_workflow_request({
        "schema_version": 1,
        "kind": "profile",
        "configuration": {
            "optimization_level": 0,
            "basis_gates": ["u", "cx"],
        },
        "resources": {
            "physical_scenarios": [
                {"factories": 1},
                {"factories": 4},
            ],
        },
    })

    result = run_workflow_request(
        source_circuit(),
        request,
    )

    analysis = analyze_workflow_result(result)

    assert analysis["compiler_analysis"][
        "analysis_kind"
    ] == "single_compiler_profile"

    assert analysis["logical_resource_report"][
        "resources"
    ]["t_count"] == 8

    assert analysis["physical_analysis"]["summary"][
        "numerical_comparison_count"
    ] == 1

    assert (
        analysis["cross_resource_level_comparisons_performed"]
        is False
    )


def test_combined_study_analysis():
    request = parse_workflow_request({
        "schema_version": 1,
        "kind": "study",
        "matrix": {
            "optimization_levels": [0, 1],
            "basis_gate_sets": [["u", "cx"]],
            "seeds": [42],
        },
        "resources": {
            "physical_scenarios": [
                {"factories": 1},
                {"factories": 4},
            ],
        },
    })

    result = run_workflow_request(
        source_circuit(),
        request,
    )

    analysis = analyze_workflow_result(result)

    assert analysis["compiler_analysis"]["summary"][
        "completed_count"
    ] == 2

    assert analysis["compiler_analysis"]["summary"][
        "numerical_comparison_count"
    ] == 1

    assert analysis["physical_analysis"]["summary"][
        "numerical_comparison_count"
    ] == 1


def test_workflow_logical_physical_mismatch():
    request = parse_workflow_request({
        "schema_version": 1,
        "kind": "resources",
        "resources": {
            "physical_scenarios": [{}],
        },
    })

    result = run_workflow_request(
        source_circuit(),
        request,
    )

    different = QuantumCircuit(1)

    different.t(0)

    replacement = estimate_logical_resources(
        different
    )

    malformed = replace(
        result,
        resources=replace(
            result.resources,
            logical=replacement,
        ),
    )

    with pytest.raises(
        ValueError,
        match="resource input mismatch",
    ):
        analyze_workflow_result(malformed)
