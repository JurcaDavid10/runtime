"""Independent source accounting tests for parameterized ECC scalar."""

import json
import shutil

import pytest

from ecc_parameterized_reference import PrimeFieldCurve

from ecc_parameterized_point_encoding import INFINITY

from ecc_parameterized_point_negation import (
    build_ec_point_negator,
)

from ecc_parameterized_point_translation import (
    build_ec_point_translator,
    build_controlled_ec_point_translator,
)

from ecc_parameterized_scalar_multiplication import (
    build_ec_scalar_multiplier,
)

from ecc_parameterized_hierarchical_validation import (
    expand_monomial_hierarchy,
)

from ecc_parameterized_complete_addition import COMPOSITIONS

from parameterized_modular_arithmetic import ARCHITECTURES

from benchmark_ecc_parameterized_scalar_multiplication import (
    ADDITION_DIRECTORY,
    benchmark_base_points,
    collect_source_resources,
    derive_scalar,
    load_verified_addition_resources,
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
    """Compare derived resources to explicit leaf-level counts."""

    expanded = expand_monomial_hierarchy(circuit)

    assert row["num_qubits"] == circuit.num_qubits

    assert row["hierarchical_size"] == circuit.size()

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

    if row["hierarchical_depth"] is not None:
        assert row["hierarchical_depth"] == circuit.depth()


@pytest.mark.parametrize("architecture", ARCHITECTURES)
@pytest.mark.parametrize("controlled", [False, True])
def test_negation_accounting(
    resources,
    architecture,
    controlled,
):
    datasets, _ = resources

    row = select_row(
        datasets["negation_resources"],
        modulus=5,
        architecture=architecture,
        controlled=controlled,
    )

    circuit = build_ec_point_negator(
        SMALL_CURVE,
        architecture,
        controlled=controlled,
    )

    assert_explicit_accounting(row, circuit)

    assert row["resource_scope"] == "direct_source_count"


@pytest.mark.parametrize("architecture", ARCHITECTURES)
@pytest.mark.parametrize("composition", COMPOSITIONS)
@pytest.mark.parametrize("controlled", [False, True])
def test_translation_accounting(
    resources,
    architecture,
    composition,
    controlled,
):
    datasets, _ = resources

    row = select_row(
        datasets["translation_resources"],
        modulus=5,
        architecture=architecture,
        composition=composition,
        controlled=controlled,
    )

    builder = (
        build_controlled_ec_point_translator
        if controlled
        else build_ec_point_translator
    )

    circuit = builder(
        SMALL_CURVE,
        architecture,
        "factorized",
        composition,
    )

    assert_explicit_accounting(row, circuit)

    assert row["hierarchical_depth"] is None

    assert (
        row["resource_scope"]
        == "verified_hierarchical_composition"
    )


@pytest.mark.parametrize("architecture", ARCHITECTURES)
@pytest.mark.parametrize("composition", COMPOSITIONS)
def test_scalar_accounting(
    resources,
    architecture,
    composition,
):
    datasets, _ = resources

    row = select_row(
        datasets["scalar_resources"],
        modulus=5,
        architecture=architecture,
        composition=composition,
        base_case="max_order",
        scalar_bits=2,
        stage_policy="skip_identity",
    )

    base_point = tuple(row["base_point"])

    circuit = build_ec_scalar_multiplier(
        SMALL_CURVE,
        base_point,
        scalar_bits=2,
        architecture=architecture,
        composition=composition,
        stage_policy="skip_identity",
    )

    assert_explicit_accounting(row, circuit)

    for key in (
        "encoded_addends",
        "active_stage_indices",
        "active_stages",
        "identity_stages",
        "skipped_identity_stages",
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
        datasets["scalar_resources"],
        modulus=7,
        curve_a=1,
        curve_b=0,
        architecture="exact_mcx",
        composition="controlled_copy",
        base_case="order_two",
        scalar_bits=2,
        stage_policy=stage_policy,
    )

    circuit = build_ec_scalar_multiplier(
        SPECIAL_CURVE,
        (0, 0),
        scalar_bits=2,
        architecture="exact_mcx",
        composition="controlled_copy",
        stage_policy=stage_policy,
    )

    assert_explicit_accounting(row, circuit)

    assert row["identity_stages"] == 1

    if stage_policy == "dense":
        assert row["active_stages"] == 2
        assert row["skipped_identity_stages"] == 0
    else:
        assert row["active_stages"] == 1
        assert row["skipped_identity_stages"] == 1


def test_all_identity_accounting(resources):
    datasets, _ = resources

    translation = select_row(
        datasets["translation_resources"],
        modulus=5,
        architecture="exact_mcx",
        composition="controlled_copy",
        controlled=True,
    )

    row = derive_scalar(
        SMALL_CURVE,
        translation,
        INFINITY,
        3,
        "infinity",
        "skip_identity",
    )

    circuit = build_ec_scalar_multiplier(
        SMALL_CURVE,
        INFINITY,
        scalar_bits=3,
        stage_policy="skip_identity",
    )

    assert_explicit_accounting(row, circuit)

    assert row["active_stages"] == 0
    assert row["identity_stages"] == 3
    assert row["skipped_identity_stages"] == 3
    assert row["constant_load_x_count"] == 0

    assert row["operation_counts"] == {}

    assert row["expanded_source_operations"] == 0

    assert row["expanded_source_depth_upper_bound"] == 0


def test_configuration_grid(resources):
    datasets, _ = resources

    assert len(datasets["negation_resources"]) == 8

    assert len(datasets["translation_resources"]) == 16

    scalar_rows = datasets["scalar_resources"]

    assert scalar_rows

    assert len(datasets["stage_policy_comparisons"]) == (
        len(scalar_rows) // 2
    )

    assert len(
        datasets["scalar_composition_comparisons"]
    ) == len(scalar_rows) // 2

    assert any(
        row["base_case"] == "order_two"
        for row in scalar_rows
    )

    assert any(
        row["scalar_bits"] == row["full_scalar_width"]
        for row in scalar_rows
    )

    assert {
        row["architecture"]
        for row in scalar_rows
    } == set(ARCHITECTURES)


def test_deterministic_base_selection():
    first = benchmark_base_points(SMALL_CURVE)
    second = benchmark_base_points(SMALL_CURVE)

    assert first == second

    label, base = first[0]

    assert label == "max_order"

    assert SMALL_CURVE.point_order(base) == max(
        SMALL_CURVE.point_order(point)
        for point in SMALL_CURVE.enumerate_points()
        if point is not INFINITY
    )

    assert (
        "order_two",
        (0, 0),
    ) in benchmark_base_points(SPECIAL_CURVE)


def test_stage_policy_comparisons(resources):
    datasets, _ = resources

    for row in datasets["stage_policy_comparisons"]:
        assert row["stages_saved"] >= 0

        assert row["source_operations_saved"] >= 0

        assert (
            row["source_operation_reduction_percent"]
            >= 0
        )

    selected = select_row(
        datasets["stage_policy_comparisons"],
        modulus=7,
        curve_a=1,
        curve_b=0,
        architecture="exact_mcx",
        composition="controlled_copy",
        base_case="order_two",
        scalar_bits=4,
    )

    assert selected["stages_saved"] == 3

    assert selected["source_operations_saved"] > 0


def test_composition_comparisons(resources):
    datasets, _ = resources

    rows = datasets["scalar_composition_comparisons"]

    for row in rows:
        expected = 2 * row["field_bits"] + 1

        assert row["qubits_saved"] == expected

        assert row["source_operations_saved"] >= 0


def test_verified_addition_inputs():
    rows, provenance = load_verified_addition_resources()

    assert len(rows) == 40

    assert len(provenance["previous_source_sha256"]) == 19

    assert len(provenance["input_sha256"]) == 11


def test_reject_modified_input(tmp_path):
    manifest_path = (
        ADDITION_DIRECTORY
        / "experiment_manifest.json"
    )

    manifest = json.loads(
        manifest_path.read_text()
    )

    shutil.copyfile(
        manifest_path,
        tmp_path / manifest_path.name,
    )

    for filename in manifest["output_sha256"]:
        shutil.copyfile(
            ADDITION_DIRECTORY / filename,
            tmp_path / filename,
        )

    modified_path = tmp_path / "source_resources.json"

    modified_path.write_bytes(
        modified_path.read_bytes() + b"\n"
    )

    with pytest.raises(
        ValueError,
        match="SHA-256 mismatch",
    ):
        load_verified_addition_resources(tmp_path)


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

    assert len(manifest["output_sha256"]) == 10

    assert len(manifest["input_sha256"]) == 11

    assert manifest["configuration_counts"] == {
        "negation_resources": 8,
        "translation_resources": 16,
        "scalar_resources": len(
            datasets["scalar_resources"]
        ),
    }

    for name, rows in datasets.items():
        path = tmp_path / f"{name}.json"

        assert json.loads(path.read_text()) == rows

        csv_path = tmp_path / f"{name}.csv"

        assert b"\r\n" not in csv_path.read_bytes()

    for filename, expected in (
        manifest["output_sha256"].items()
    ):
        assert sha256_file(
            tmp_path / filename
        ) == expected

    paths = sorted(tmp_path.iterdir())

    before = {
        path.name: sha256_file(path)
        for path in paths
    }

    write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    after = {
        path.name: sha256_file(path)
        for path in paths
    }

    assert before == after