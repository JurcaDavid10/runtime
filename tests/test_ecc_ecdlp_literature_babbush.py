"""Verification of Babbush et al. 2026 literature observations."""

from decimal import Decimal

from ecc_ecdlp_literature_normalization import normalize_observation

from ingest_ecc_ecdlp_literature_babbush import (
    SOURCE_ID,
    EDITION,
    SOURCE_URL,
    DOCUMENT_URL,
    PHYSICAL_ASSUMPTION_ID,
    build_observations,
    logical_observations,
    physical_observations,
)


def test_observation_counts():
    assert len(build_observations()) == 7
    assert len(logical_observations()) == 4
    assert len(physical_observations()) == 3


def test_unique_observation_ids():
    observations = build_observations()

    identifiers = {
        item["observation_id"]
        for item in observations
    }

    assert len(identifiers) == len(observations)


def test_pinned_source_evidence():
    for item in build_observations():
        assert item["source_id"] == SOURCE_ID
        assert item["edition_identifier"] == EDITION

        evidence = item["evidence"]

        assert evidence["source_url"] == SOURCE_URL
        assert evidence["document_url"] == DOCUMENT_URL
        assert evidence["review_status"] == "source_reviewed"

        assert evidence["reviewed_on"] == "2026-12-27"

        # No document hash was independently calculated.
        assert evidence["document_sha256"] is None

        assert evidence["locator"]


def test_curve_and_field_context():
    for item in build_observations():
        context = item["context"]

        assert context["field_type"] == "prime"
        assert context["field_bits"] == 256
        assert context["curve_id"] == "secp256k1"
        assert context["workload_id"] == "ecdlp"


def test_logical_width_bounds():
    widths = {
        item["scenario_id"]: item["reported_value"]
        for item in logical_observations()
        if item["context"]["metric_id"] == "logical_qubits"
    }

    assert widths["low_qubits"]["values"] == ["1200"]
    assert widths["low_gates"]["values"] == ["1450"]

    assert all(
        value["relation"] == "lt"
        for value in widths.values()
    )


def test_toffoli_bounds():
    gates = {
        item["scenario_id"]: item["reported_value"]
        for item in logical_observations()
        if item["context"]["metric_id"] == "toffoli_count"
    }

    assert gates["low_qubits"]["values"] == ["90000000"]
    assert gates["low_gates"]["values"] == ["70000000"]

    assert all(
        value["relation"] == "lt"
        for value in gates.values()
    )


def test_logical_estimates_are_not_exact_counts():
    for item in logical_observations():
        assert (
            item["context"]["value_kind"]
            == "estimated_upper_bound"
        )

        assert item["context"]["scope"] == "single_execution"

        assert item["context"]["physical_assumption_id"] is None


def test_shared_physical_footprint_not_duplicated():
    footprints = [
        item
        for item in physical_observations()
        if item["context"]["metric_id"]
        == "total_physical_qubits"
    ]

    assert len(footprints) == 1

    footprint = footprints[0]

    assert footprint["scenario_id"] == (
        "shared_superconducting_footprint"
    )

    assert footprint["reported_value"]["values"] == ["500000"]
    assert footprint["reported_value"]["relation"] == "lt"

    assert (
        footprint["context"]["value_kind"]
        == "estimated_upper_bound"
    )


def test_full_execution_runtime_estimates():
    runtimes = {
        item["scenario_id"]: item
        for item in physical_observations()
        if item["context"]["metric_id"] == "runtime_s"
    }

    assert len(runtimes) == 2

    expected = {
        "low_qubits": Decimal("23"),
        "low_gates": Decimal("18"),
    }

    for scenario, item in runtimes.items():
        reported = item["reported_value"]

        assert Decimal(reported["values"][0]) == expected[scenario]
        assert reported["unit"] == "minutes"
        assert reported["relation"] == "approx"

        assert item["context"]["value_kind"] == "estimate"
        assert item["context"]["scope"] == "single_execution"

        assert (
            item["assumptions"][
                "precomputation_excluded_from_runtime"
            ]
            == "false"
        )


def test_physical_assumptions():
    for item in physical_observations():
        assert (
            item["context"]["physical_assumption_id"]
            == PHYSICAL_ASSUMPTION_ID
        )

        assumptions = item["assumptions"]

        assert assumptions["hardware_family"] == "superconducting"
        assert assumptions["physical_error_rate"] == "0.001"
        assert assumptions["connectivity"] == "planar_degree_four"


def test_no_unsupported_recovery_certificate():
    for item in build_observations():
        context = item["context"]

        assert context["execution_contract_id"] is None
        assert context["recovery_model_id"] is None
        assert context["target_confidence"] is None


def test_all_observations_normalize():
    for item in build_observations():
        assert normalize_observation(item) is not None


def test_deterministic_extraction():
    assert build_observations() == build_observations()
