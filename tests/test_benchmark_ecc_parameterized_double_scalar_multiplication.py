"""Independent source accounting tests for ECC double-scalar multiplication."""

import json
import shutil

import pytest

from qiskit import QuantumCircuit

from ecc_parameterized_reference import (
    INFINITY,
    PrimeFieldCurve,
)

from ecc_parameterized_point_encoding import PointEncoding

from ecc_parameterized_complete_addition import COMPOSITIONS

from ecc_parameterized_scalar_multiplication import (
    ScalarMultiplicationLayout,
    build_ec_scalar_multiplier,
)

from ecc_parameterized_double_scalar_multiplication import (
    build_ec_double_scalar_multiplier,
)

from ecc_parameterized_hierarchical_validation import (
    expand_monomial_hierarchy,
)

from parameterized_modular_arithmetic import ARCHITECTURES

from benchmark_ecc_parameterized_double_scalar_multiplication import (
    SCALAR_DIRECTORY,
    benchmark_base_pairs,
    benchmark_width_pairs,
    collect_source_resources,
    derive_double_scalar,
    load_verified_translation_resources,
    sha256_file,
    write_resource_artifacts,
)


SMALL_CURVE = PrimeFieldCurve(5, 2, 1)

SPECIAL_CURVE = PrimeFieldCurve(7, 1, 0)


@pytest.fixture(scope="module")
def resources():
    return collect_source_resources([
        SMALL_CURVE,
        SPECIAL_CURVE,
    ])


@pytest.fixture(scope="module")
def translations():
    indexed, _ = load_verified_translation_resources()

    return indexed


def select_row(rows, **criteria):
    matching = [
        row
        for row in rows
        if all(
            row[key] == value
            for key, value in criteria.items()
        )
    ]

    assert len(matching) == 1

    return matching[0]


def assert_explicit_accounting(row, circuit):
    expanded = expand_monomial_hierarchy(
        circuit
    )

    assert row["num_qubits"] == circuit.num_qubits

    assert (
        row["hierarchical_size"]
        == circuit.size()
    )

    assert (
        row["hierarchical_depth_upper_bound"]
        >= circuit.depth()
    )

    assert (
        row["expanded_source_operations"]
        == expanded.size()
    )

    assert (
        row["operation_counts"]
        == dict(expanded.count_ops())
    )

    assert (
        row["expanded_source_depth_upper_bound"]
        >= expanded.depth()
    )


@pytest.mark.parametrize("architecture", ARCHITECTURES)
@pytest.mark.parametrize("composition", COMPOSITIONS)
def test_double_scalar_accounting(
    resources,
    architecture,
    composition,
):
    datasets, _ = resources

    row = select_row(
        datasets["double_scalar_resources"],
        modulus=5,
        architecture=architecture,
        composition=composition,
        base_case="same_subgroup",
        k_bits=1,
        ell_bits=1,
        stage_policy="skip_identity",
    )

    circuit = build_ec_double_scalar_multiplier(
        SMALL_CURVE,
        tuple(row["base_g"]),
        tuple(row["base_q"]),
        k_bits=1,
        ell_bits=1,
        architecture=architecture,
        composition=composition,
        stage_policy="skip_identity",
    )

    assert_explicit_accounting(
        row,
        circuit,
    )

    for key in (
        "encoded_g_addends",
        "encoded_q_addends",
        "active_stage_indices",
        "k_active_stage_indices",
        "ell_active_stage_indices",
        "active_stages",
        "identity_stages",
        "skipped_identity_stages",
        "k_constant_load_x_count",
        "ell_constant_load_x_count",
        "constant_load_x_count",
    ):
        assert row[key] == circuit.metadata[key]


@pytest.mark.parametrize(
    "stage_policy",
    ["dense", "skip_identity"],
)
def test_identity_stage_accounting(
    resources,
    stage_policy,
):
    datasets, _ = resources

    row = select_row(
        datasets["double_scalar_resources"],
        modulus=7,
        curve_a=1,
        curve_b=0,
        architecture="exact_mcx",
        composition="controlled_copy",
        base_case="order_two_infinity",
        k_bits=2,
        ell_bits=1,
        stage_policy=stage_policy,
    )

    circuit = build_ec_double_scalar_multiplier(
        SPECIAL_CURVE,
        (0, 0),
        INFINITY,
        k_bits=2,
        ell_bits=1,
        stage_policy=stage_policy,
    )

    assert_explicit_accounting(
        row,
        circuit,
    )

    assert row["identity_stages"] == 2

    if stage_policy == "dense":
        assert row["active_stages"] == 3
        assert row["skipped_identity_stages"] == 0
    else:
        assert row["active_stages"] == 1
        assert row["skipped_identity_stages"] == 2


def test_all_identity_accounting(translations):
    translation = translations[
        (5, 2, 1, "exact_mcx", "factorized", "controlled_copy")
    ]

    row = derive_double_scalar(
        SMALL_CURVE,
        translation,
        INFINITY,
        INFINITY,
        2,
        3,
        "all_identity",
        "skip_identity",
    )

    circuit = build_ec_double_scalar_multiplier(
        SMALL_CURVE,
        INFINITY,
        INFINITY,
        k_bits=2,
        ell_bits=3,
    )

    assert_explicit_accounting(
        row,
        circuit,
    )

    assert row["active_stages"] == 0

    assert row["identity_stages"] == 5

    assert row["skipped_identity_stages"] == 5

    assert row["operation_counts"] == {}

    assert row["expanded_source_operations"] == 0

    assert row["expanded_source_depth_upper_bound"] == 0


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_separate_workspace_baseline(
    translations,
    architecture,
):
    """Construct an independent separate-workspace baseline."""

    translation = translations[
        (
            5,
            2,
            1,
            architecture,
            "factorized",
            "controlled_copy",
        )
    ]

    base_g = (0, 1)

    base_q = SMALL_CURVE.scalar_mul(
        2,
        base_g,
    )

    k_bits = 1

    ell_bits = 2

    row = derive_double_scalar(
        SMALL_CURVE,
        translation,
        base_g,
        base_q,
        k_bits,
        ell_bits,
        "separate_workspace_validation",
        "skip_identity",
    )

    encoding = PointEncoding(
        SMALL_CURVE
    )

    k_layout = ScalarMultiplicationLayout(
        encoding,
        k_bits,
        architecture,
    )

    ell_layout = ScalarMultiplicationLayout(
        encoding,
        ell_bits,
        architecture,
    )

    arithmetic_width = k_layout.arithmetic_width

    point_bits = k_layout.point_bits

    assert k_layout.accumulator_offset == 0

    assert ell_layout.accumulator_offset == 0

    assert (
        arithmetic_width
        == ell_layout.arithmetic_width
    )

    # Retain one common accumulator while explicitly
    # allocating separate temporary workspaces.

    separate_arithmetic_width = (
        2 * arithmetic_width - point_bits
    )

    separate_width = (
        separate_arithmetic_width
        + k_bits
        + ell_bits
    )

    baseline = QuantumCircuit(
        separate_width
    )

    k_circuit = build_ec_scalar_multiplier(
        SMALL_CURVE,
        base_g,
        k_bits,
        architecture,
    )

    ell_circuit = build_ec_scalar_multiplier(
        SMALL_CURVE,
        base_q,
        ell_bits,
        architecture,
    )

    k_mapping = (
        list(range(arithmetic_width))
        + list(range(
            separate_arithmetic_width,
            separate_arithmetic_width + k_bits,
        ))
    )

    ell_mapping = (
        list(range(point_bits))
        + list(range(
            arithmetic_width,
            separate_arithmetic_width,
        ))
        + list(range(
            separate_arithmetic_width + k_bits,
            separate_width,
        ))
    )

    baseline.compose(
        k_circuit,
        qubits=k_mapping,
        inplace=True,
        copy=False,
    )

    baseline.compose(
        ell_circuit,
        qubits=ell_mapping,
        inplace=True,
        copy=False,
    )

    expanded = expand_monomial_hierarchy(
        baseline
    )

    assert baseline.num_qubits == (
        row["separate_workspace_num_qubits"]
    )

    assert (
        baseline.num_qubits - row["num_qubits"]
        == row["workspace_qubits_saved"]
    )

    assert (
        row["operation_counts"]
        == dict(expanded.count_ops())
    )

    assert row["expanded_source_operations"] == (
        expanded.size()
    )


def test_deterministic_base_pairs():
    first = benchmark_base_pairs(
        SMALL_CURVE
    )

    second = benchmark_base_pairs(
        SMALL_CURVE
    )

    assert first == second

    pair = first[0]

    assert pair["base_case"] == "same_subgroup"

    assert SMALL_CURVE.scalar_mul(
        pair["known_multiplier"],
        pair["base_g"],
    ) == pair["base_q"]

    assert SMALL_CURVE.point_order(
        pair["base_g"]
    ) == SMALL_CURVE.point_order(
        pair["base_q"]
    )

    special = benchmark_base_pairs(
        SPECIAL_CURVE
    )

    assert {
        pair["base_case"]
        for pair in special
    } == {
        "same_subgroup",
        "mixed_order",
        "order_two_infinity",
    }


def test_configuration_grid(resources):
    datasets, _ = resources

    expected_count = 0

    for curve in (
        SMALL_CURVE,
        SPECIAL_CURVE,
    ):
        for pair in benchmark_base_pairs(curve):
            expected_count += (
                len(
                    benchmark_width_pairs(
                        curve,
                        pair["base_g"],
                        pair["base_q"],
                    )
                )
                * len(ARCHITECTURES)
                * len(COMPOSITIONS)
                * 2
            )

    rows = datasets["double_scalar_resources"]

    assert len(rows) == expected_count

    assert len(
        datasets["stage_policy_comparisons"]
    ) == expected_count // 2

    assert len(
        datasets["double_scalar_composition_comparisons"]
    ) == expected_count // 2

    assert len(
        datasets["workspace_comparisons"]
    ) == expected_count

    assert any(
        row["k_bits"] != row["ell_bits"]
        for row in rows
    )

    assert any(
        row["k_bits"] == row["full_k_width"]
        and row["ell_bits"] == row["full_ell_width"]
        for row in rows
    )


def test_optimization_comparisons(resources):
    datasets, _ = resources

    for row in datasets["stage_policy_comparisons"]:
        assert row["stages_saved"] >= 0

        assert row["source_operations_saved"] >= 0

    selected = select_row(
        datasets["stage_policy_comparisons"],
        modulus=7,
        curve_a=1,
        curve_b=0,
        architecture="exact_mcx",
        composition="controlled_copy",
        base_case="order_two_infinity",
        k_bits=8,
        ell_bits=8,
    )

    assert selected["stages_saved"] == 15

    assert selected[
        "source_operation_reduction_percent"
    ] > 90

    for row in datasets[
        "double_scalar_composition_comparisons"
    ]:
        assert row["qubits_saved"] == (
            2 * row["field_bits"] + 1
        )

        assert row["source_operations_saved"] >= 0

    for row in datasets["workspace_comparisons"]:
        assert row["qubits_saved"] > 0

        assert (
            row["shared_workspace_source_operations"]
            == row["separate_workspace_source_operations"]
        )


def test_verified_translation_inputs():
    rows, provenance = (
        load_verified_translation_resources()
    )

    assert len(rows) == 40

    assert len(
        provenance["previous_source_sha256"]
    ) == 24

    assert len(
        provenance["input_sha256"]
    ) == 22


def test_reject_modified_translation_input(tmp_path):
    original_manifest = (
        SCALAR_DIRECTORY
        / "experiment_manifest.json"
    )

    manifest = json.loads(
        original_manifest.read_text()
    )

    shutil.copyfile(
        original_manifest,
        tmp_path / original_manifest.name,
    )

    for filename in manifest["output_sha256"]:
        shutil.copyfile(
            SCALAR_DIRECTORY / filename,
            tmp_path / filename,
        )

    modified = (
        tmp_path / "translation_resources.json"
    )

    modified.write_bytes(
        modified.read_bytes() + b"\n"
    )

    with pytest.raises(
        ValueError,
        match="SHA-256 mismatch",
    ):
        load_verified_translation_resources(
            tmp_path
        )


def test_artifact_integrity_and_reproducibility(
    resources,
    tmp_path,
):
    datasets, provenance = resources

    manifest = write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    assert manifest["schema_version"] == 1

    assert len(manifest["source_sha256"]) == 26

    assert len(manifest["input_sha256"]) == 22

    assert len(manifest["output_sha256"]) == 8

    assert manifest["configuration_count"] == len(
        datasets["double_scalar_resources"]
    )

    for name, rows in datasets.items():
        path = tmp_path / f"{name}.json"

        assert json.loads(
            path.read_text()
        ) == rows

        csv_path = tmp_path / f"{name}.csv"

        assert b"\r\n" not in csv_path.read_bytes()

    for filename, expected in (
        manifest["output_sha256"].items()
    ):
        assert sha256_file(
            tmp_path / filename
        ) == expected

    before = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
    }

    write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    after = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
    }

    assert before == after