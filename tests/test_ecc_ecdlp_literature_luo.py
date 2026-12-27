"""Verify Luo et al. 2026 literature extraction."""

from decimal import Decimal

from ecc_ecdlp_literature_normalization import normalize_observation

from ingest_ecc_ecdlp_literature_luo import (
    SOURCE_ID,
    EDITION,
    SOURCE_URL,
    DOCUMENT_URL,
    SUPERSEDED_EDITION,
    GATE_BASIS_ID,
    build_observations,
    decimal_power_of_two,
)


def test_observation_counts():
    observations = build_observations()

    assert len(observations) == 2

    assert {
        item["context"]["metric_id"]
        for item in observations
    } == {
        "logical_qubits",
        "toffoli_count",
    }

    assert len({
        item["observation_id"]
        for item in observations
    }) == 2


def test_pinned_source_evidence():
    for item in build_observations():
        assert item["source_id"] == SOURCE_ID

        assert item["edition_identifier"] == EDITION
        assert EDITION == "2607.13816v3"

        evidence = item["evidence"]

        assert evidence["source_url"] == SOURCE_URL
        assert evidence["document_url"] == DOCUMENT_URL
        assert evidence["review_status"] == "source_reviewed"

        assert evidence["reviewed_on"] == "2026-12-27"
        assert evidence["document_sha256"] is None


def test_superseded_edition_excluded():
    assert SUPERSEDED_EDITION == "2604.02311"

    for item in build_observations():
        assert item["edition_identifier"] != SUPERSEDED_EDITION

        assert (
            item["assumptions"]["superseded_preprint"]
            == SUPERSEDED_EDITION
        )


def test_logical_width_estimate():
    widths = [
        item
        for item in build_observations()
        if item["context"]["metric_id"] == "logical_qubits"
    ]

    assert len(widths) == 1

    item = widths[0]

    assert item["reported_value"]["values"] == ["835"]
    assert item["reported_value"]["unit"] == "qubits"

    assert item["context"]["value_kind"] == "estimate"
    assert item["context"]["scope"] == "single_execution"


def test_original_toffoli_estimate_preserved():
    gates = [
        item
        for item in build_observations()
        if item["context"]["metric_id"] == "toffoli_count"
    ]

    assert len(gates) == 1

    item = gates[0]

    assert (
        item["reported_value"]["original_text"]
        == "2^30.88"
    )

    assert item["reported_value"]["relation"] == "approx"

    assert Decimal(
        item["reported_value"]["values"][0]
    ) == Decimal("1.98e9")

    assert Decimal(
        decimal_power_of_two("30.88")
    ) == Decimal("1.98e9")


def test_curve_and_gate_basis():
    for item in build_observations():
        context = item["context"]

        assert context["field_type"] == "prime"
        assert context["field_bits"] == 256
        assert context["curve_id"] == "secp256k1"

        assert context["workload_id"] == "ecdlp"
        assert context["gate_basis_id"] == GATE_BASIS_ID


def test_conservative_resource_semantics():
    for item in build_observations():
        context = item["context"]
        assumptions = item["assumptions"]

        assert context["execution_contract_id"] is None
        assert context["physical_assumption_id"] is None
        assert context["recovery_model_id"] is None
        assert context["target_confidence"] is None

        assert assumptions["mid_circuit_measurements"] == "included"
        assert assumptions["classical_feed_forward"] == "included"

        assert (
            assumptions["component_counting_method"]
            == "blockwise_qiskit_compilation"
        )

        assert (
            assumptions["full_execution_counting_method"]
            == "compositional_estimation"
        )


def test_normalization_and_determinism():
    observations = build_observations()

    assert observations == build_observations()

    for item in observations:
        assert normalize_observation(item) is not None
