import json

import pytest

from ecc_parameterized_ecdlp_rotation_synthesis import (
    DENOMINATORS,
    EPSILONS,
    required_denominators,
    rotation_multiplicities,
    evaluate_candidate,
    validate_candidate,
    build_calibration,
    precision_selections,
    select_candidate,
    qft_width_profile,
    width_profiles,
    write_calibration_artifacts,
    load_verified_rotation_library,
    sha256_file,
)


@pytest.fixture(scope="module")
def candidates():
    return build_calibration()


@pytest.mark.parametrize(
    "width,expected",
    [
        (1, ()),
        (5, (4, 8, 16, 32)),
        (10, DENOMINATORS),
    ],
)
def test_required_denominators(width, expected):
    assert required_denominators(width) == expected


@pytest.mark.parametrize(
    "width",
    [0, 11, True, 2.5],
)
def test_invalid_widths(width):
    with pytest.raises(ValueError):
        required_denominators(width)


def test_rotation_multiplicities():
    assert sum(
        rotation_multiplicities(10).values()
    ) == 135

    assert rotation_multiplicities(10)[4] == 27
    assert rotation_multiplicities(10)[1024] == 3


def test_exact_t_candidate():
    row = evaluate_candidate(
        4,
        ["t"],
        "exact_t_gate",
        None,
        "test",
    )

    assert row["t_count"] == 1
    assert row["clifford_count"] == 0
    assert row["operator_error"] < 1e-12


def test_identity_approximation():
    row = evaluate_candidate(
        1024,
        [],
        "identity_approximation",
        None,
        "test",
    )

    assert row["t_count"] == 0
    assert row["gate_count"] == 0

    assert 1e-3 < row["operator_error"] < 1e-2


def test_unsupported_gate():
    with pytest.raises(ValueError):
        evaluate_candidate(
            4,
            ["rx"],
            "invalid",
            None,
            "test",
        )


def test_reject_modified_candidate():
    row = evaluate_candidate(
        4,
        ["t"],
        "exact_t_gate",
        None,
        "test",
    )

    row["t_count"] = 2

    with pytest.raises(
        ValueError,
        match="Rotation resource mismatch",
    ):
        validate_candidate(row)


def test_candidate_library_coverage(candidates):
    assert len(candidates) == 58

    assert len({
        row["candidate_id"]
        for row in candidates
    }) == 58

    assert sum(
        row["origin"] == "historical"
        for row in candidates
    ) == 16

    assert sum(
        row["origin"] == "identity"
        for row in candidates
    ) == 9

    assert sum(
        row["recursion_degree"] == 5
        for row in candidates
    ) == 8


def test_precision_selection_coverage(candidates):
    selections = precision_selections(candidates)

    assert len(selections) == 27

    assert all(
        row["status"] == "precision_verified"
        for row in selections
    )

    assert all(
        row["operator_error"]
        <= row["epsilon_per_rotation"]
        for row in selections
    )


def test_minimum_t_selection(candidates):
    for epsilon in EPSILONS:
        for denominator in DENOMINATORS:
            row = select_candidate(
                candidates,
                denominator,
                epsilon,
            )

            minimum = min(
                candidate["t_count"]
                for candidate in candidates
                if (
                    candidate["denominator"]
                    == denominator
                    and candidate["operator_error"] <= epsilon
                )
            )

            assert row["t_count"] == minimum


@pytest.mark.parametrize(
    "epsilon,expected_t,expected_error",
    [
        (1e-2, 88710, 0.9169027088575958),
        (1e-3, 574290, 0.13580960413060966),
        (1e-4, 2875026, 0.0033232057179162357),
    ],
)
def test_full_width_qft_resources(
    candidates,
    epsilon,
    expected_t,
    expected_error,
):
    profile = qft_width_profile(
        candidates,
        10,
        epsilon,
    )

    assert profile["status"] == "complete"

    assert profile["rotation_count"] == 135

    assert (
        2 * profile["inverse_qft_t_count"]
        == expected_t
    )

    assert (
        2 * profile["rotation_error_bound"]
        == pytest.approx(
            expected_error,
            abs=1e-9,
        )
    )


def test_parameterized_width_profiles(candidates):
    profiles = width_profiles(candidates)

    assert len(profiles) == 30

    assert all(
        row["status"] == "complete"
        for row in profiles
    )

    assert all(
        row["inverse_qft_t_count"] == 0
        for row in profiles
        if row["width"] == 1
    )


def test_artifact_integrity_and_reproducibility(
    tmp_path,
    candidates,
):
    manifest = write_calibration_artifacts(
        candidates,
        tmp_path,
    )

    assert manifest["configuration_counts"] == {
        "rotation_candidates": 58,
        "precision_selections": 27,
        "qft_width_resources": 30,
    }

    assert manifest["precision_verified_count"] == 27
    assert manifest["complete_width_profile_count"] == 30

    assert len(manifest["output_sha256"]) == 6

    for filename, expected in (
        manifest["output_sha256"].items()
    ):
        assert sha256_file(
            tmp_path / filename
        ) == expected

    loaded, loaded_manifest = (
        load_verified_rotation_library(tmp_path)
    )

    assert loaded == candidates
    assert loaded_manifest == manifest

    repeated = write_calibration_artifacts(
        candidates,
        tmp_path,
    )

    assert repeated == manifest

    assert json.loads(
        (tmp_path / "experiment_manifest.json").read_text()
    ) == manifest
