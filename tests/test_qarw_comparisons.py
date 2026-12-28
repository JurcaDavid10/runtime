"""Tests for controlled compiler profiling comparisons."""

import json

from copy import deepcopy
from dataclasses import replace

import pytest

from qiskit import QuantumCircuit

from q8s.runtime.qarw import (
    CompilationConfig,
    CouplingTopology,
    analyze_profiling_study,
    build_compilation_matrix,
    profile_configurations,
)


def make_circuit():
    circuit = QuantumCircuit(3)

    circuit.h(0)
    circuit.cx(0, 2)
    circuit.cx(0, 2)
    circuit.cx(2, 1)

    return circuit


def make_topology():
    return CouplingTopology(
        num_qubits=3,
        edges=(
            (0, 1),
            (1, 0),
            (1, 2),
            (2, 1),
        ),
    )


@pytest.fixture(scope="module")
def study():
    return profile_configurations(
        make_circuit(),
        build_compilation_matrix(
            optimization_levels=(0, 3),
            basis_gate_sets=(
                ("u", "cx"),
                ("rz", "sx", "x", "cx"),
            ),
            topologies=(
                None,
                make_topology(),
            ),
            seeds=(42, 101),
        ),
    )


@pytest.fixture(scope="module")
def analysis(study):
    return analyze_profiling_study(study)


def test_analysis_coverage(analysis):
    summary = analysis["summary"]

    assert summary["configuration_count"] == 16
    assert summary["completed_count"] == 16
    assert summary["failed_count"] == 0
    assert summary["seed_group_count"] == 8

    assert summary["matched_comparison_count"] == 24

    assert summary["comparison_dimension_counts"] == {
        "basis_gates": 8,
        "optimization_level": 8,
        "topology": 8,
    }

    assert summary["numerical_comparison_count"] == 16

    assert summary["comparison_status_counts"] == {
        "basis_contextual_only": 8,
        "controlled_structural": 16,
    }


def test_comparison_changes_exactly_one_dimension(
    analysis,
):
    configurations = {
        row["configuration_id"]: row["configuration"]
        for row in analysis["run_metrics"]
    }

    for comparison in analysis[
        "matched_comparisons"
    ]:
        left = configurations[
            comparison["left_configuration_id"]
        ]

        right = configurations[
            comparison["right_configuration_id"]
        ]

        changed = [
            key for key in left
            if left[key] != right[key]
        ]

        assert changed == [
            comparison["comparison_dimension"]
        ]


def test_structural_comparison_arithmetic(
    analysis,
):
    for comparison in analysis[
        "matched_comparisons"
    ]:
        if not comparison[
            "numerical_comparison_performed"
        ]:
            continue

        for metric in comparison["metrics"].values():
            assert metric["delta"] == (
                metric["right"] - metric["left"]
            )

            if metric["left"] == 0:
                assert metric[
                    "relative_change_pct"
                ] is None

            else:
                assert metric[
                    "relative_change_pct"
                ] == pytest.approx(
                    100 * metric["delta"]
                    / metric["left"]
                )


def test_basis_comparisons_remain_contextual(
    analysis,
):
    pairs = [
        pair
        for pair in analysis["matched_comparisons"]
        if pair["comparison_dimension"] == "basis_gates"
    ]

    assert len(pairs) == 8

    for pair in pairs:
        assert pair["status"] == "basis_contextual_only"

        assert not pair[
            "numerical_comparison_performed"
        ]

        for metric in pair["metrics"].values():
            assert metric["delta"] is None

            assert metric[
                "relative_change_pct"
            ] is None


def test_zero_baseline_never_divided():
    circuit = QuantumCircuit(1)
    circuit.h(0)

    study = profile_configurations(
        circuit,
        build_compilation_matrix(
            optimization_levels=(0, 1)
        ),
    )

    analysis = analyze_profiling_study(study)

    metric = analysis["matched_comparisons"][0][
        "metrics"
    ]["cx_count"]

    assert metric["left"] == 0
    assert metric["right"] == 0
    assert metric["delta"] == 0
    assert metric["relative_change_pct"] is None


def test_seed_statistics(analysis):
    assert len(analysis["seed_groups"]) == 8

    for group in analysis["seed_groups"]:
        assert group["seed_values"] == [42, 101]

        assert group["completed_seed_count"] == 2

        assert group["failed_seed_count"] == 0

        assert group[
            "observed_structural_stability"
        ] in ("stable", "variable")

        for statistic in group[
            "structural_statistics"
        ].values():
            assert statistic["sample_count"] == 2

            assert statistic["minimum"] <= (
                statistic["mean"]
            ) <= statistic["maximum"]

            assert statistic[
                "population_stddev"
            ] >= 0


def test_timing_statistics_remain_separate(
    analysis,
):
    assert analysis["summary"][
        "timing_comparison_count"
    ] == 0

    for pair in analysis["matched_comparisons"]:
        assert pair[
            "timing_comparison_performed"
        ] is False

        assert "compilation_wall_time_s" not in (
            pair["metrics"]
        )

    for group in analysis["seed_groups"]:
        assert "compilation_wall_time_s" in (
            group["observed_timing_statistics"]
        )


def test_unseeded_comparison():
    study = profile_configurations(
        make_circuit(),
        build_compilation_matrix(
            optimization_levels=(0, 3),
            seeds=(None,),
        ),
    )

    analysis = analyze_profiling_study(study)

    assert analysis["summary"][
        "numerical_comparison_count"
    ] == 0

    pair = analysis["matched_comparisons"][0]

    assert pair["status"] == (
        "unseeded_contextual_only"
    )

    for group in analysis["seed_groups"]:
        assert group["unseeded_count"] == 1

        assert group["completed_seed_count"] == 0

        assert group[
            "observed_structural_stability"
        ] == "insufficient_seed_coverage"


def test_failed_configuration_comparison():
    good = CompilationConfig()

    bad = CompilationConfig(
        topology=CouplingTopology(
            2,
            ((0, 1),),
        )
    )

    study = profile_configurations(
        make_circuit(),
        [good, bad],
        on_error="record",
    )

    analysis = analyze_profiling_study(study)

    assert analysis["summary"][
        "failed_count"
    ] == 1

    pair = analysis["matched_comparisons"][0]

    assert pair["status"] == (
        "unavailable_failed_run"
    )

    assert pair["metrics"] == {}

    assert not pair[
        "numerical_comparison_performed"
    ]


def test_no_comparison_when_two_dimensions_change():
    study = profile_configurations(
        make_circuit(),
        [
            CompilationConfig(
                optimization_level=0,
                seed_transpiler=42,
            ),
            CompilationConfig(
                optimization_level=3,
                seed_transpiler=101,
            ),
        ],
    )

    analysis = analyze_profiling_study(study)

    assert analysis[
        "matched_comparisons"
    ] == []


def test_tampered_plan_rejected(study):
    tampered = replace(
        study,
        configuration_plan_sha256="invalid",
    )

    with pytest.raises(
        ValueError,
        match="plan identity",
    ):
        analyze_profiling_study(tampered)


def test_tampered_configuration_id_rejected(study):
    runs = deepcopy(study.runs)

    runs[0]["configuration_id"] = "invalid"

    tampered = replace(study, runs=runs)

    with pytest.raises(
        ValueError,
        match="Configuration identity",
    ):
        analyze_profiling_study(tampered)


def test_tampered_profile_configuration_rejected(
    study,
):
    runs = deepcopy(study.runs)

    runs[0]["profile"]["configuration"][
        "optimization_level"
    ] = 2

    tampered = replace(study, runs=runs)

    with pytest.raises(
        ValueError,
        match="Profile configuration mismatch",
    ):
        analyze_profiling_study(tampered)


def test_invalid_resource_value_rejected(study):
    runs = deepcopy(study.runs)

    runs[0]["profile"]["output_metrics"][
        "depth"
    ] = -1

    tampered = replace(study, runs=runs)

    with pytest.raises(
        ValueError,
        match="Invalid structural metric",
    ):
        analyze_profiling_study(tampered)


def test_analysis_does_not_mutate_study(study):
    before = study.to_dict()

    analyze_profiling_study(study)

    assert study.to_dict() == before


def test_analysis_reproducibility(study):
    first = analyze_profiling_study(study)
    second = analyze_profiling_study(study)

    assert first == second


def test_analysis_json_serialization(analysis):
    serialized = json.dumps(
        analysis,
        allow_nan=False,
    )

    assert json.loads(serialized) == analysis
