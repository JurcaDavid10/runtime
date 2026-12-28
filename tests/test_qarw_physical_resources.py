import json

from dataclasses import replace

import pytest

from qiskit import QuantumCircuit

from q8s.runtime.qarw import (
    SurfaceCodeAssumptions,
    PhysicalResourceResult,
    PhysicalResourceStudyResult,
    estimate_logical_resources,
    estimate_physical_resources,
    estimate_physical_scenarios,
)

from q8s.runtime.qprov.surface_code_resources import (
    evaluate_surface_code_scenario,
)


@pytest.fixture
def logical():
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.ccx(0, 1, 2)
    circuit.t(2)

    return estimate_logical_resources(circuit)


def test_default_physical_scenario(logical):
    result = estimate_physical_resources(logical)

    assert isinstance(
        result,
        PhysicalResourceResult,
    )

    assert result.status == "OK"

    assert result.assumptions == (
        SurfaceCodeAssumptions()
    )

    assert len(result.scenario_id) == 64
    assert len(result.logical_input_sha256) == 64


def test_exact_legacy_model_equivalence(logical):
    assumptions = SurfaceCodeAssumptions(
        physical_error_rate=1e-3,
        factories=4,
    )

    result = estimate_physical_resources(
        logical,
        assumptions,
    )

    resources = logical.resources

    expected = evaluate_surface_code_scenario(
        logical_qubits=resources.logical_qubits,
        t_count=resources.t_count,
        t_depth_lower_bound=resources.t_depth,
        t_depth_upper_bound=resources.t_depth,
        clifford_count=resources.clifford_count,
        assumptions=assumptions,
    )

    assert result.model_result == expected


def test_physical_patch_accounting(logical):
    result = estimate_physical_resources(
        logical,
    ).model_result

    distance = result["code_distance"]

    assert result["total_patches"] == (
        result["data_patches"]
        + result["factory_reserved_patches"]
        + result["buffer_patches"]
    )

    assert result["physical_qubits_per_patch"] == (
        2 * distance**2 - 1
    )

    assert result["total_physical_qubits"] == (
        result["data_physical_qubits"]
        + result["factory_physical_qubits"]
        + result["buffer_physical_qubits"]
    )


def test_physical_runtime_accounting(logical):
    result = estimate_physical_resources(
        logical,
    ).model_result

    assert result["total_cycles"] == (
        result["gate_cycles"]
        + result["factory_cycles"]
    )

    assert result["serial_runtime_s"] == pytest.approx(
        result["total_cycles"]
        * result["cycle_time_us"]
        * 1e-6
    )


def test_failure_budget_preserved(logical):
    result = estimate_physical_resources(
        logical,
    ).model_result

    assert result["modeled_failure_union_bound"] == (
        result["patch_failure_union_term"]
        + result["magic_failure_union_term"]
    )

    assert (
        result["modeled_failure_union_bound"]
        <= result["failure_budget"]
    )


def test_logical_depth_preserved(logical):
    result = estimate_physical_resources(
        logical,
    ).model_result

    assert result["t_depth_lower_bound"] == (
        logical.resources.t_depth
    )

    assert result["t_depth_upper_bound"] == (
        logical.resources.t_depth
    )

    assert result[
        "idealized_t_layer_time_lower_bound_s"
    ] == result[
        "idealized_t_layer_time_upper_bound_s"
    ]


@pytest.mark.parametrize(
    "kwargs,reason_code",
    [
        (
            {"factories": 0},
            "no_magic_factory",
        ),
        (
            {"residual_magic_error": 0.002},
            "magic_budget_exhausted",
        ),
        (
            {"max_distance": 3},
            "distance_limit_exceeded",
        ),
    ],
)
def test_infeasible_scenario_diagnostics(
    logical,
    kwargs,
    reason_code,
):
    result = estimate_physical_resources(
        logical,
        SurfaceCodeAssumptions(**kwargs),
    )

    assert result.status == "INFEASIBLE"

    assert result.model_result["reason_code"] == (
        reason_code
    )

    assert result.model_result["reason"]

    assert "total_physical_qubits" not in (
        result.model_result
    )

    assert "serial_runtime_s" not in (
        result.model_result
    )


def test_clifford_only_no_factory_required():
    circuit = QuantumCircuit(2)

    circuit.h(0)
    circuit.cx(0, 1)

    logical = estimate_logical_resources(circuit)

    result = estimate_physical_resources(
        logical,
        SurfaceCodeAssumptions(
            factories=0,
        ),
    ).model_result

    assert result["status"] == "OK"
    assert result["active_factories"] == 0
    assert result["factory_batches"] == 0
    assert result["factory_cycles"] == 0
    assert result["buffer_patches"] == 0

    assert (
        result["residual_magic_error_ceiling_exclusive"]
        is None
    )


def test_empty_allocated_circuit():
    logical = estimate_logical_resources(
        QuantumCircuit(2)
    )

    result = estimate_physical_resources(
        logical,
    ).model_result

    assert result["status"] == "OK"
    assert result["total_cycles"] == 0
    assert result["serial_runtime_s"] == 0
    assert result["active_factories"] == 0
    assert result["total_physical_qubits"] > 0


def test_invalid_logical_input():
    with pytest.raises(
        TypeError,
        match="LogicalResourceResult",
    ):
        estimate_physical_resources({})


def test_invalid_assumptions_type(logical):
    with pytest.raises(
        TypeError,
        match="SurfaceCodeAssumptions",
    ):
        estimate_physical_resources(
            logical,
            {"factories": 4},
        )


@pytest.mark.parametrize(
    "changes,match",
    [
        (
            {"logical_qubits": 0},
            "qubit count",
        ),
        (
            {"t_count": -1},
            "Invalid logical resource value",
        ),
        (
            {"magic_states": 100},
            "magic-state",
        ),
        (
            {"t_depth": 0},
            "T-depth",
        ),
        (
            {"t_depth": 100},
            "T-depth",
        ),
        (
            {"t_depth": 1},
            "T-depth",
        ),
        (
            {"clifford_count": 100},
            "Clifford count",
        ),
        (
            {"gate_counts": {"unsupported": 1}},
            "primitive gate counts",
        ),
        (
            {"gate_counts": {"t": 1}},
            "T-count",
        ),
        (
            {"decomposition_method": "unknown"},
            "decomposition method",
        ),
    ],
)
def test_inconsistent_logical_resources(
    logical,
    changes,
    match,
):
    malformed = replace(
        logical,
        resources=replace(
            logical.resources,
            **changes,
        ),
    )

    with pytest.raises(
        ValueError,
        match=match,
    ):
        estimate_physical_resources(malformed)


def test_inconsistent_logical_input_metrics(logical):
    malformed = replace(
        logical,
        input_metrics={
            **logical.input_metrics,
            "num_qubits": 100,
        },
    )

    with pytest.raises(
        ValueError,
        match="does not match input metrics",
    ):
        estimate_physical_resources(malformed)


def test_mixed_feasible_and_infeasible_study(logical):
    study = estimate_physical_scenarios(
        logical,
        [
            SurfaceCodeAssumptions(factories=4),
            SurfaceCodeAssumptions(factories=0),
            SurfaceCodeAssumptions(factories=1),
        ],
    )

    assert isinstance(
        study,
        PhysicalResourceStudyResult,
    )

    assert study.summary == {
        "scenario_count": 3,
        "feasible_count": 2,
        "infeasible_count": 1,
    }

    assert [
        scenario.status
        for scenario in study.scenarios
    ] == [
        "OK",
        "INFEASIBLE",
        "OK",
    ]


def test_study_preserves_order(logical):
    assumptions = [
        SurfaceCodeAssumptions(factories=4),
        SurfaceCodeAssumptions(factories=1),
    ]

    first = estimate_physical_scenarios(
        logical,
        assumptions,
    )

    second = estimate_physical_scenarios(
        logical,
        list(reversed(assumptions)),
    )

    assert first.study_id != second.study_id

    assert first.scenarios[0].scenario_id == (
        second.scenarios[1].scenario_id
    )


def test_duplicate_scenarios_rejected(logical):
    with pytest.raises(
        ValueError,
        match="Duplicate",
    ):
        estimate_physical_scenarios(
            logical,
            [
                SurfaceCodeAssumptions(),
                SurfaceCodeAssumptions(),
            ],
        )


def test_numeric_equivalent_duplicates_rejected(logical):
    with pytest.raises(
        ValueError,
        match="Duplicate",
    ):
        estimate_physical_scenarios(
            logical,
            [
                SurfaceCodeAssumptions(
                    cycle_time_us=1,
                    residual_magic_error=0.0,
                ),
                SurfaceCodeAssumptions(
                    cycle_time_us=1.0,
                    residual_magic_error=-0.0,
                ),
            ],
        )


def test_empty_scenario_list_rejected(logical):
    with pytest.raises(
        ValueError,
        match="At least one",
    ):
        estimate_physical_scenarios(
            logical,
            [],
        )


def test_scenario_count_limit(logical):
    with pytest.raises(
        ValueError,
        match="scenario limit",
    ):
        estimate_physical_scenarios(
            logical,
            [
                SurfaceCodeAssumptions(factories=1),
                SurfaceCodeAssumptions(factories=4),
            ],
            max_scenarios=1,
        )


@pytest.mark.parametrize(
    "value",
    [0, -1, True, 2.5, None],
)
def test_invalid_scenario_count_limit(
    logical,
    value,
):
    with pytest.raises(ValueError):
        estimate_physical_scenarios(
            logical,
            [SurfaceCodeAssumptions()],
            max_scenarios=value,
        )


def test_nonfinite_model_result_rejected(logical):
    with pytest.raises(
        ValueError,
        match="nonfinite|numerical range",
    ):
        estimate_physical_resources(
            logical,
            SurfaceCodeAssumptions(
                cycle_time_us=1e308,
            ),
        )


def test_logical_input_provenance(logical):
    first = estimate_physical_resources(
        logical,
        SurfaceCodeAssumptions(factories=1),
    )

    second = estimate_physical_resources(
        logical,
        SurfaceCodeAssumptions(factories=4),
    )

    assert first.logical_input_sha256 == (
        second.logical_input_sha256
    )

    assert first.scenario_id != second.scenario_id

    assert first.logical_input == logical.to_dict()


def test_resource_report_changes_scenario_identity(logical):
    circuit = QuantumCircuit(1)

    circuit.t(0)

    different = estimate_logical_resources(
        circuit,
    )

    first = estimate_physical_resources(logical)
    second = estimate_physical_resources(different)

    assert first.logical_input_sha256 != (
        second.logical_input_sha256
    )

    assert first.scenario_id != second.scenario_id


def test_result_schema_and_methodology(logical):
    result = estimate_physical_resources(
        logical,
    ).to_dict()

    assert result["schema_version"] == 1
    assert result["resource_level"] == "physical"
    assert result["status"] == "OK"

    methodology = result["methodology"]

    assert methodology["model_id"] == (
        "surface_code_serial_scenario_v1"
    )

    assert (
        methodology["physical_hardware_measured"]
        is False
    )

    assert methodology["execution_performed"] is False

    assert (
        methodology["routed_schedule_established"]
        is False
    )


def test_deterministic_physical_serialization(logical):
    first = estimate_physical_resources(logical)
    second = estimate_physical_resources(logical)

    assert first.to_json() == second.to_json()

    assert json.loads(first.to_json()) == (
        first.to_dict()
    )


def test_deterministic_study_serialization(logical):
    assumptions = [
        SurfaceCodeAssumptions(factories=1),
        SurfaceCodeAssumptions(factories=4),
        SurfaceCodeAssumptions(factories=0),
    ]

    first = estimate_physical_scenarios(
        logical,
        assumptions,
    )

    second = estimate_physical_scenarios(
        logical,
        assumptions,
    )

    assert first.to_json() == second.to_json()

    assert json.loads(first.to_json()) == (
        first.to_dict()
    )


def test_physical_result_preserves_logical_snapshot(logical):
    result = estimate_physical_resources(logical)

    original = result.to_json()

    exported = result.model_result

    exported["total_physical_qubits"] = -1

    source = result.logical_input

    source["resources"]["t_count"] = -1

    assert result.to_json() == original

    assert result.model_result[
        "total_physical_qubits"
    ] > 0
