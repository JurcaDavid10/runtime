"""Verify Schrottenloher 2026 literature extraction."""

from collections import Counter
from decimal import Decimal

from ecc_ecdlp_literature_normalization import normalize_observation

from ingest_ecc_ecdlp_literature_schrottenloher import (
    SOURCE_ID,
    EDITION,
    SOURCE_URL,
    DOCUMENT_URL,
    GATE_BASIS_ID,
    build_observations,
    decimal_power_of_two,
)


def test_observation_counts():
    observations = build_observations()

    assert len(observations) == 16

    assert Counter(
        item["context"]["metric_id"]
        for item in observations
    ) == {
        "logical_qubits": 8,
        "toffoli_count": 8,
    }


def test_unique_observation_ids():
    observations = build_observations()

    assert len({
        item["observation_id"]
        for item in observations
    }) == 16


def test_pinned_source_evidence():
    for item in build_observations():
        assert item["source_id"] == SOURCE_ID
        assert item["edition_identifier"] == EDITION

        evidence = item["evidence"]

        assert evidence["source_url"] == SOURCE_URL
        assert evidence["document_url"] == DOCUMENT_URL
        assert evidence["review_status"] == "source_reviewed"
        assert evidence["reviewed_on"] == "2026-12-27"
        assert evidence["document_sha256"] is None


def test_component_and_full_execution_scopes():
    observations = build_observations()

    assert Counter(
        item["context"]["scope"]
        for item in observations
    ) == {
        "component": 8,
        "single_execution": 8,
    }

    for item in observations:
        context = item["context"]

        if context["scope"] == "component":
            assert context["component_id"] == "point_addition_core"

            assert (
                item["assumptions"]["window_overhead_included"]
                == "false"
            )

        else:
            assert context["component_id"] is None

            assert (
                item["assumptions"]["window_overhead_included"]
                == "true"
            )


def test_reported_logical_widths():
    expected = {
        "secp256k1_low_qubits_point_addition": "1192",
        "secp256k1_low_gates_point_addition": "1446",
        "generic_prime_low_qubits_point_addition": "1192",
        "generic_prime_low_gates_point_addition": "1446",
        "secp256k1_low_qubits_full_ecdlp": "1208",
        "secp256k1_low_gates_full_ecdlp": "1462",
        "generic_prime_low_qubits_full_ecdlp": "1208",
        "generic_prime_low_gates_full_ecdlp": "1462",
    }

    actual = {
        item["scenario_id"]: item["reported_value"]["values"][0]
        for item in build_observations()
        if item["context"]["metric_id"] == "logical_qubits"
    }

    assert actual == expected


def test_original_gate_exponents_preserved():
    expected = {
        "secp256k1_low_qubits_point_addition": "2^21.19",
        "secp256k1_low_gates_point_addition": "2^20.83",
        "generic_prime_low_qubits_point_addition": "2^21.78",
        "generic_prime_low_gates_point_addition": "2^21.42",
        "secp256k1_low_qubits_full_ecdlp": "2^26.11",
        "secp256k1_low_gates_full_ecdlp": "2^25.78",
        "generic_prime_low_qubits_full_ecdlp": "2^26.66",
        "generic_prime_low_gates_full_ecdlp": "2^26.33",
    }

    actual = {
        item["scenario_id"]: item["reported_value"]["original_text"]
        for item in build_observations()
        if item["context"]["metric_id"] == "toffoli_count"
    }

    assert actual == expected


def test_approximate_decimal_conversion():
    expected = {
        "21.19": "2.39e6",
        "20.83": "1.86e6",
        "21.78": "3.60e6",
        "21.42": "2.81e6",
        "26.11": "7.24e7",
        "25.78": "5.76e7",
        "26.66": "1.06e8",
        "26.33": "8.44e7",
    }

    for exponent, value in expected.items():
        assert (
            Decimal(decimal_power_of_two(exponent))
            == Decimal(value)
        )


def test_combined_gate_definition_is_preserved():
    for item in build_observations():
        context = item["context"]

        assert context["gate_basis_id"] == GATE_BASIS_ID

        if context["metric_id"] == "toffoli_count":
            assert context["definition_id"] == (
                "schrottenloher_2026_reported_ccx_ccz_and_count"
            )

            assert item["reported_value"]["relation"] == "approx"

            assert (
                item["assumptions"]["reported_toffoli_definition"]
                == "ccx_ccz_and_combined"
            )


def test_conservative_curve_and_recovery_context():
    for item in build_observations():
        context = item["context"]

        assert context["field_type"] == "prime"

        if item["scenario_id"].startswith("secp256k1"):
            assert context["curve_id"] == "secp256k1"
            assert context["field_bits"] == 256

        else:
            assert context["curve_id"] is None
            assert context["field_bits"] is None

        assert context["physical_assumption_id"] is None
        assert context["execution_contract_id"] is None
        assert context["recovery_model_id"] is None
        assert context["target_confidence"] is None


def test_normalization_and_determinism():
    observations = build_observations()

    assert observations == build_observations()

    for item in observations:
        assert normalize_observation(item) is not None
