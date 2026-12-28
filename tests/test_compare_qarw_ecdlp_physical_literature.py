from copy import deepcopy

import pytest

from compare_qarw_ecdlp_physical_literature import (
    PHYSICAL_MODEL,
    RECOVERY_METRICS,
    assumption_coverage,
    build_qarw_physical_summary,
    build_source_comparisons,
    validate_physical_record,
)


def make_record():
    return {
        "source_job_id": "test_configuration",
        "scenario_id": "test_scenario",
        "modulus": 17,
        "field_bits": 5,
        "full_scalar_width": 5,
        "total_physical_qubits": 100,
        "code_distance": 5,
        "t_count": 50,
        "serial_runtime_s": 10.0,
        "physical_recovery_probability_lower_bound": 0.9,
        "physical_shots_99_percent_upper_bound": 2,
        "physical_runtime_s_99_percent_upper_bound": 20.0,
        "physical_qubit_seconds_99_percent_upper_bound": 2000.0,
        "physical_t_count_99_percent_upper_bound": 100,
    }


def make_manifest(count=1):
    return {
        "model": PHYSICAL_MODEL,
        "confidence": 0.99,
        "dataset_counts": {
            "full_width_scaling": count,
        },
    }


def make_summary(count=1):
    return {
        "field_scaling_summary": [{
            "modulus": 17,
            "field_bits": 5,
            "configuration_count": count,
        }],
    }


def make_literature(field_bits=256):
    return {
        "normalized": {
            "source_id": "synthetic_source",
            "edition_identifier": "synthetic_edition",
            "scenario_id": "synthetic_scenario",
            "observation_id": "synthetic_runtime",
            "metric_id": "runtime_s",
            "scope": "amortized_per_result",
        },
        "observation": {
            "context": {
                "field_type": "prime",
                "field_bits": field_bits,
            },
            "assumptions": {
                "hardware_platform": "synthetic_platform",
                "recovery_probability": None,
            },
        },
    }


def make_qarw_summary():
    return build_qarw_physical_summary(
        [make_record()],
        make_manifest(),
        make_summary(),
    )


def test_physical_record_accounting():
    validate_physical_record(make_record())


def test_single_execution_and_recovery_ranges_separated():
    result = make_qarw_summary()

    assert result["execution_resource_ranges"][
        "serial_runtime_s"
    ]["maximum"] == 10.0

    assert result["recovery_resource_ranges"][
        "physical_runtime_s_99_percent_upper_bound"
    ]["maximum"] == 20.0

    assert result["target_recovery_confidence"] == 0.99


def test_unavailable_recovery_bounds_preserved():
    record = make_record()

    record[
        "physical_recovery_probability_lower_bound"
    ] = 0.0

    for metric in RECOVERY_METRICS:
        record[metric] = None

    result = build_qarw_physical_summary(
        [record],
        make_manifest(),
        make_summary(),
    )

    assert result["finite_recovery_bound_count"] == 0

    assert result["recovery_resource_ranges"][
        RECOVERY_METRICS[0]
    ]["missing_count"] == 1


def test_partial_recovery_bounds_rejected():
    record = make_record()
    record[RECOVERY_METRICS[0]] = None

    with pytest.raises(ValueError, match="Partially"):
        validate_physical_record(record)


@pytest.mark.parametrize(
    "metric,value,message",
    [
        (
            "physical_runtime_s_99_percent_upper_bound",
            21,
            "runtime accounting",
        ),
        (
            "physical_qubit_seconds_99_percent_upper_bound",
            2100,
            "qubit-second accounting",
        ),
        (
            "physical_t_count_99_percent_upper_bound",
            101,
            "T-count accounting",
        ),
    ],
)
def test_inconsistent_recovery_accounting_rejected(
    metric,
    value,
    message,
):
    record = make_record()
    record[metric] = value

    with pytest.raises(ValueError, match=message):
        validate_physical_record(record)


def test_duplicate_configuration_rejected():
    record = make_record()

    with pytest.raises(ValueError, match="Duplicate"):
        build_qarw_physical_summary(
            [record, deepcopy(record)],
            make_manifest(2),
            make_summary(2),
        )


def test_field_width_mismatch_rejected():
    record = make_record()
    record["field_bits"] = 6

    with pytest.raises(ValueError, match="Field width"):
        validate_physical_record(record)


def test_manifest_count_mismatch_rejected():
    with pytest.raises(ValueError, match="manifest record count"):
        build_qarw_physical_summary(
            [make_record()],
            make_manifest(2),
            make_summary(),
        )


def test_field_coverage_mismatch_rejected():
    with pytest.raises(ValueError, match="field coverage"):
        build_qarw_physical_summary(
            [make_record()],
            make_manifest(),
            make_summary(2),
        )


def test_unsupported_physical_model_rejected():
    manifest = make_manifest()
    manifest["model"] = "unknown_model"

    with pytest.raises(ValueError, match="Unsupported"):
        build_qarw_physical_summary(
            [make_record()],
            manifest,
            make_summary(),
        )


def test_unexpected_confidence_rejected():
    manifest = make_manifest()
    manifest["confidence"] = 0.95

    with pytest.raises(ValueError, match="confidence"):
        build_qarw_physical_summary(
            [make_record()],
            manifest,
            make_summary(),
        )


def test_nonoverlapping_field_domains():
    result = build_source_comparisons(
        [make_literature(256)],
        make_qarw_summary(),
    )[0]

    assert result["known_shared_field_domain_count"] == 0
    assert result["comparison_status"] == "contextual_only"


def test_shared_field_width_does_not_authorize_ratios():
    result = build_source_comparisons(
        [make_literature(5)],
        make_qarw_summary(),
    )[0]

    assert result["known_shared_field_domain_count"] == 1
    assert result["comparison_status"] == "contextual_only"
    assert not result["numerical_comparison_performed"]


def test_unknown_field_width_preserved():
    result = build_source_comparisons(
        [make_literature(None)],
        make_qarw_summary(),
    )[0]

    assert result["unknown_field_domain_count"] == 1


def test_runtime_semantics_are_not_assumed_equivalent():
    result = build_source_comparisons(
        [make_literature()],
        make_qarw_summary(),
    )[0]

    assert result["related_runtime_label"]
    assert not result["metric_equivalence_established"]
    assert not result["recovery_semantics_equivalence_established"]


def test_missing_assumption_distinct_from_unknown():
    record = make_literature()

    assert assumption_coverage(
        [record],
        "recovery_probability",
    )["explicitly_unknown_count"] == 1

    assert assumption_coverage(
        [record],
        "factory_model",
    )["missing_count"] == 1
