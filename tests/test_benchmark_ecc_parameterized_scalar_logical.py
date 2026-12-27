import csv
import json

from collections import Counter

import pytest

from benchmark_ecc_parameterized_scalar_logical import (
    DATASETS,
    POLICIES,
    collect_resources,
    load_verified_inputs,
    make_job_id,
    verify_source_counts,
    write_resource_artifacts,
    sha256_file,
)

from ecc_parameterized_gate_accounting import (
    analyze_arity_hierarchy,
    collapse_operation_counts,
    counts_from_records,
)

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_scalar_multiplication import (
    build_fixed_addend_accumulator,
)

from ecc_parameterized_scalar_logical_accounting import (
    derive_scalar_counts,
)


@pytest.fixture(scope="module")
def small_study():
    return collect_resources(
        curve_keys={(5, 2, 1)},
        verify_small=True,
    )


def test_configuration_coverage(small_study):
    datasets, _ = small_study

    arity = datasets["arity_resources"]
    logical = datasets["logical_resources"]

    assert len(arity) == 124
    assert len(logical) == 248

    assert Counter(
        row["operation"] for row in arity
    ) == {
        "point_negation": 4,
        "point_translation": 8,
        "scalar_multiplication": 40,
        "double_scalar_multiplication": 72,
    }

    assert Counter(
        row["operation"] for row in logical
    ) == {
        "point_negation": 8,
        "point_translation": 16,
        "scalar_multiplication": 80,
        "double_scalar_multiplication": 144,
    }


def test_source_arity_accounting(small_study):
    datasets, _ = small_study

    for row in datasets["arity_resources"]:
        counts = counts_from_records(
            row["signature_counts"]
        )

        assert sum(counts.values()) == (
            row["source_operations"]
        )

        assert dict(
            collapse_operation_counts(counts)
        ) == row["source_operation_counts"]

        assert row["maximum_controls"] == max(
            (signature.num_controls for signature in counts),
            default=0,
        )

        assert row["previous_source_counts_verified"]

        assert len(row["source_row_sha256"]) == 64


def test_logical_policy_coverage(small_study):
    datasets, _ = small_study

    arity = {
        row["job_id"]: row
        for row in datasets["arity_resources"]
    }

    logical = datasets["logical_resources"]

    assert len(arity) == 124

    assert len({
        row["job_id"] for row in logical
    }) == 248

    policies = {}

    for row in logical:
        parent = arity[row["arity_job_id"]]

        assert (
            row["source_qubits"]
            == parent["source_qubits"]
        )

        assert (
            row["source_operations"]
            == parent["source_operations"]
        )

        policies.setdefault(
            row["arity_job_id"],
            set(),
        ).add(row["mcx_policy"])

    assert set(policies) == set(arity)

    assert all(
        values == set(POLICIES)
        for values in policies.values()
    )


def test_logical_resource_invariants(small_study):
    datasets, _ = small_study

    for row in datasets["logical_resources"]:
        gates = row["gate_counts"]

        assert row["t_count"] == (
            gates.get("t", 0)
            + gates.get("tdg", 0)
        )

        assert row["magic_states"] == row["t_count"]

        assert row["clifford_count"] == sum(
            count
            for name, count in gates.items()
            if name not in ("t", "tdg")
        )

        assert (
            row["logical_qubits"]
            == row["source_qubits"]
            + row["lowering_extra_qubits"]
        )

        assert (
            0
            <= row["t_depth_lower_bound"]
            <= row["t_depth_upper_bound"]
            <= row["t_count"]
        )

        assert row["t_depth"] is None
        assert row["status"] == "estimated"


def test_direct_arity_coverage(small_study):
    datasets, _ = small_study

    direct = Counter(
        row["operation"]
        for row in datasets["arity_resources"]
        if row["direct_arity_verified"]
    )

    assert direct == {
        "point_negation": 4,
        "point_translation": 8,
        "scalar_multiplication": 8,
        "double_scalar_multiplication": 8,
    }

    assert sum(direct.values()) == 28


def test_scalar_workspace_and_stage_accounting(
    small_study,
):
    datasets, _ = small_study

    for row in datasets["arity_resources"]:
        operation = row["operation"]

        if operation == "scalar_multiplication":
            width = row["scalar_bits"]

        elif operation == "double_scalar_multiplication":
            width = row["k_bits"] + row["ell_bits"]

            assert width == row["total_scalar_bits"]

            assert row["source_qubits"] == (
                row["arithmetic_width"] + width
            )

            assert row["workspace_qubits_saved"] == (
                row["separate_workspace_num_qubits"]
                - row["source_qubits"]
            )

        else:
            continue

        assert (
            row["active_stages"]
            + row["skipped_identity_stages"]
            == width
        )

        assert (
            row["identity_stages"]
            >= row["skipped_identity_stages"]
        )

        assert row["constant_load_x_count"] % 2 == 0


def test_reject_modified_source_counts(small_study):
    datasets, _ = small_study

    inputs, _, _ = load_verified_inputs()

    original = inputs["negation"][0]

    arity = next(
        row for row in datasets["arity_resources"]
        if row["job_id"] == make_job_id(original)
    )

    counts = counts_from_records(
        arity["signature_counts"]
    )

    modified = dict(original)

    modified["operation_counts"] = dict(
        original["operation_counts"]
    )

    modified["operation_counts"]["x"] += 1

    with pytest.raises(
        ValueError,
        match="Source histogram mismatch",
    ):
        verify_source_counts(
            counts,
            modified,
        )


@pytest.mark.parametrize(
    "stage_policy",
    ["dense", "skip_identity"],
)
def test_direct_identity_stage_accounting(
    small_study,
    stage_policy,
):
    datasets, _ = small_study

    translator = next(
        row
        for row in datasets["arity_resources"]
        if (
            row["operation"] == "point_translation"
            and row["controlled"]
            and row["architecture"] == "exact_mcx"
            and row["composition"] == "controlled_copy"
        )
    )

    translation_counts = counts_from_records(
        translator["signature_counts"]
    )

    curve = PrimeFieldCurve(5, 2, 1)

    encoding = PointEncoding(curve)

    identity_encoding = encoding.encode(INFINITY)

    active = int(stage_policy == "dense")

    loads = (
        2 * identity_encoding.bit_count() * active
    )

    expected = derive_scalar_counts(
        translation_counts,
        active,
        loads,
    )

    circuit = build_fixed_addend_accumulator(
        curve,
        (INFINITY,),
        architecture="exact_mcx",
        composition="controlled_copy",
        stage_policy=stage_policy,
    )

    actual = Counter(
        analyze_arity_hierarchy(
            circuit
        ).signature_counts
    )

    assert actual == expected

    if stage_policy == "skip_identity":
        assert not actual


def test_artifact_integrity_and_reproducibility(
    tmp_path,
    small_study,
):
    datasets, provenance = small_study

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    assert manifest["configuration_counts"] == {
        "arity_resources": 124,
        "logical_resources": 248,
    }

    assert manifest["direct_arity_check_count"] == 28

    assert len(manifest["output_sha256"]) == 4

    for name, expected in (
        manifest["output_sha256"].items()
    ):
        path = tmp_path / name

        assert path.is_file()
        assert sha256_file(path) == expected

        if path.suffix == ".csv":
            assert b"\r\n" not in path.read_bytes()

    for name in DATASETS:
        json_rows = json.loads(
            (tmp_path / f"{name}.json").read_text()
        )

        assert json_rows == datasets[name]

        with (tmp_path / f"{name}.csv").open(
            newline=""
        ) as handle:
            csv_rows = list(csv.DictReader(handle))

        assert len(csv_rows) == len(json_rows)

    repeated = write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    assert repeated == manifest

    assert json.loads(
        (tmp_path / "experiment_manifest.json").read_text()
    ) == manifest
