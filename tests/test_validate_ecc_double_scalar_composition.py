import pytest

from validate_ecc_scalar_composition import (
    new_transfer,
    add_event,
    compare_prediction,
    METRICS,
)

from validate_ecc_double_scalar_composition import (
    IDS,
    predict_pair,
    predict_configurations,
)


@pytest.fixture
def component_data():

    component = {
        "job_id": "baseline_ccx_chain",
        "architecture": "baseline",
        "mcx_policy": "ccx_chain",
        "arithmetic_width": 2,
        "addend_offset": 0,
        "point_bits": 2,
        "added_clean_ancillas": 1,
        "encoded_addends": [1, 2, 1, 1, 1],
        "encoded_addends_q": [3, 0, 1, 1, 1],
        "source_operations": 1,
        "lowered_operations": 2,
        "t_count": 1,
        "clifford_count": 1,
        "magic_states": 1,
        "source_gate_counts": {"cx": 1},
        "gate_counts": {"cx": 1, "t": 1},
    }

    source = new_transfer(3)
    lowered = new_transfer(4)
    t_matrix = new_transfer(4)

    add_event(source, (0, 2), 1)

    add_event(lowered, (0, 2), 1)
    add_event(lowered, (0, 3), 1)

    add_event(t_matrix, (0, 2), 1)

    return component, source, lowered, t_matrix


def test_asymmetric_widths(component_data):

    row = predict_pair(*component_data, 2, 1)

    assert row["job_id"] == "baseline_k2_ell1_ccx_chain"

    assert row["k_bits"] == 2
    assert row["ell_bits"] == 1
    assert row["total_scalar_bits"] == 3

    assert row["component_applications"] == 3
    assert row["constant_x_operations"] == 8

    assert row["source_qubits"] == 5
    assert row["logical_qubits"] == 6

    assert row["source_operations"] == 11
    assert row["lowered_operations"] == 14

    assert row["t_count"] == 3
    assert row["t_depth"] == 3

    assert row["source_depth"] == 7
    assert row["lowered_depth"] == 10

    assert row["clifford_count"] == 11

    assert row["source_gate_counts"] == {
        "cx": 3,
        "x": 8,
    }


def test_symmetric_configuration_coverage(component_data):

    rows = predict_configurations(*component_data)

    assert [
        (row["k_bits"], row["ell_bits"])
        for row in rows
    ] == [
        (width, width)
        for width in range(1, 6)
    ]

    assert rows[-1]["component_applications"] == 10


@pytest.mark.parametrize(
    "widths",
    [(0, 1), (1, 0), (6, 1), (1, 6), (1.5, 1)],
)
def test_invalid_widths(component_data, widths):

    with pytest.raises(ValueError):

        predict_pair(
            *component_data,
            *widths,
        )


def test_exact_comparison(component_data):

    prediction = predict_pair(
        *component_data,
        2,
        2,
    )

    comparison = compare_prediction(
        prediction,
        dict(prediction),
        ids=IDS,
    )

    assert comparison["prediction_status"] == "exact_match"
    assert comparison["matched_metric_count"] == len(METRICS)


def test_comparison_detects_mismatch(component_data):

    prediction = predict_pair(
        *component_data,
        2,
        2,
    )

    measured = dict(prediction)
    measured["t_depth"] += 1

    comparison = compare_prediction(
        prediction,
        measured,
        ids=IDS,
    )

    assert comparison["prediction_status"] == "mismatch"
    assert comparison["error_t_depth"] == 1
    assert comparison["matched_metric_count"] == len(METRICS) - 1


def test_comparison_rejects_configuration_mismatch(component_data):

    prediction = predict_pair(
        *component_data,
        2,
        2,
    )

    measured = dict(prediction)
    measured["ell_bits"] = 3

    with pytest.raises(ValueError):

        compare_prediction(
            prediction,
            measured,
            ids=IDS,
        )
