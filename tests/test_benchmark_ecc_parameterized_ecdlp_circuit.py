"""Independent source accounting tests for parameterized pre-Fourier ECDLP."""

import json
import shutil

import pytest

from qiskit import QuantumCircuit

from ecc_parameterized_curve_selection import (
    select_curve_case,
)

from ecc_parameterized_point_encoding import PointEncoding

from ecc_parameterized_complete_addition import COMPOSITIONS

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPProblem,
    build_parameterized_ecdlp_stages,
)

from ecc_parameterized_hierarchical_validation import (
    expand_monomial_hierarchy,
)

from parameterized_modular_arithmetic import ARCHITECTURES

from benchmark_ecc_parameterized_ecdlp_circuit import (
    DOUBLE_SCALAR_DIRECTORY,
    benchmark_width_pairs,
    collect_source_resources,
    load_verified_components,
    sha256_file,
    write_resource_artifacts,
)


SMALL_CASE = select_curve_case(5)

REFERENCE_CASE = select_curve_case(17)

LARGEST_CASE = select_curve_case(257)


@pytest.fixture(scope="module")
def resources():
    return collect_source_resources([
        SMALL_CASE,
        REFERENCE_CASE,
        LARGEST_CASE,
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


@pytest.mark.parametrize("architecture", ARCHITECTURES)
@pytest.mark.parametrize("composition", COMPOSITIONS)
def test_explicit_pre_fourier_accounting(
    resources,
    architecture,
    composition,
):
    datasets, _ = resources

    row = select_row(
        datasets["pre_fourier_resources"],
        modulus=5,
        architecture=architecture,
        composition=composition,
        k_bits=1,
        ell_bits=1,
        stage_policy="skip_identity",
    )

    problem = ParameterizedECDLPProblem(
        SMALL_CASE.curve,
        SMALL_CASE.generator,
        SMALL_CASE.public_key,
    )

    stages = build_parameterized_ecdlp_stages(
        problem,
        architecture,
        k_bits=1,
        ell_bits=1,
        composition=composition,
    )

    compact = stages.to_circuit()

    expanded_oracle = expand_monomial_hierarchy(
        stages.oracle
    )

    # Independent explicit source construction.
    #
    # Only the monomial arithmetic oracle is expanded with
    # the hierarchical validation adapter. The preparation
    # contains H gates and is retained directly.

    explicit = QuantumCircuit(
        stages.layout.total_qubits
    )

    explicit.compose(
        stages.preparation,
        inplace=True,
        copy=False,
    )

    explicit.compose(
        expanded_oracle,
        inplace=True,
        copy=False,
    )

    assert row["num_qubits"] == explicit.num_qubits

    assert (
        row["hierarchical_size"]
        == compact.size()
    )

    assert (
        row["hierarchical_depth_upper_bound"]
        >= compact.depth()
    )

    assert (
        row["expanded_source_operations"]
        == explicit.size()
    )

    assert (
        row["operation_counts"]
        == dict(explicit.count_ops())
    )

    assert (
        row["expanded_source_depth_upper_bound"]
        >= explicit.depth()
    )

    assert (
        row["oracle_operation_counts"]
        == dict(expanded_oracle.count_ops())
    )

    assert (
        row["preparation_operation_counts"]
        == dict(stages.preparation.count_ops())
    )

    assert row["preparation_depth"] == (
        stages.preparation.depth()
    )


def test_preparation_accounting(resources):
    datasets, _ = resources

    row = select_row(
        datasets["pre_fourier_resources"],
        modulus=257,
        architecture="exact_mcx",
        composition="controlled_copy",
        k_bits=9,
        ell_bits=9,
        stage_policy="skip_identity",
    )

    assert row["preparation_operation_counts"] == {
        "x": 1,
        "h": 18,
    }

    assert row["preparation_source_operations"] == 19

    assert row["preparation_depth"] == 1

    assert row["operation_counts"]["h"] == 18

    assert (
        row["expanded_source_operations"]
        == row["oracle_source_operations"] + 19
    )

    assert (
        row["expanded_source_depth_upper_bound"]
        == row["oracle_expanded_source_depth_upper_bound"] + 1
    )

    assert row["hierarchical_size"] == 20

    assert row["hierarchical_depth_upper_bound"] == 2

    assert row["fourier_processing_attached"] is False


def test_reference_public_key_constant_loads(resources):
    datasets, _ = resources

    row = select_row(
        datasets["pre_fourier_resources"],
        modulus=17,
        architecture="exact_mcx",
        composition="controlled_copy",
        k_bits=5,
        ell_bits=5,
        stage_policy="skip_identity",
    )

    case = REFERENCE_CASE

    encoding = PointEncoding(case.curve)

    assert row["generator"] == [5, 1]

    assert row["public_key"] == [0, 6]

    assert row["reference_scalar"] == 7

    assert row["encoded_g_addends"] == [
        encoding.encode(
            case.curve.scalar_mul(
                1 << bit,
                case.generator,
            )
        )
        for bit in range(5)
    ]

    assert row["encoded_q_addends"] == [
        encoding.encode(
            case.curve.scalar_mul(
                1 << bit,
                case.public_key,
            )
        )
        for bit in range(5)
    ]

    expected_loads = 2 * sum(
        value.bit_count()
        for value in (
            row["encoded_g_addends"]
            + row["encoded_q_addends"]
        )
    )

    assert row["constant_load_x_count"] == (
        expected_loads
    )


def test_binary_domain_and_extension(resources):
    datasets, _ = resources

    row = select_row(
        datasets["pre_fourier_resources"],
        modulus=5,
        architecture="exact_mcx",
        composition="controlled_copy",
        k_bits=3,
        ell_bits=3,
        stage_policy="skip_identity",
    )

    assert row["subgroup_order"] == 7

    assert row["k_domain_size"] == 8

    assert row["ell_domain_size"] == 8

    assert row["binary_domain_size"] == 64

    assert row["subgroup_domain_size"] == 49

    assert row["k_domain_covers_subgroup"] is True

    assert row["ell_domain_covers_subgroup"] is True

    assert row["binary_to_subgroup_domain_ratio"] == (
        pytest.approx(64 / 49)
    )

    extension = select_row(
        datasets["extended_width_comparisons"],
        modulus=5,
        architecture="exact_mcx",
        composition="controlled_copy",
        stage_policy="skip_identity",
    )

    assert extension["full_register_width"] == 3

    assert extension["extended_register_width"] == 4

    assert extension["full_binary_domain_size"] == 64

    assert extension["extended_binary_domain_size"] == 256

    assert extension["binary_domain_growth_factor"] == 4

    assert extension["additional_qubits"] == 2

    assert extension["additional_source_operations"] > 0


def test_prime_order_stage_policy_equivalence(resources):
    datasets, _ = resources

    # For nonzero points in odd prime-order reference
    # subgroups, powers-of-two multiples cannot become
    # infinity. Identity skipping should therefore have
    # no effect in this benchmark grid.

    for row in datasets[
        "stage_policy_comparisons"
    ]:
        assert row["stages_saved"] == 0

        assert row["source_operations_saved"] == 0

        assert (
            row["source_operation_reduction_percent"]
            == 0
        )


def test_composition_comparisons(resources):
    datasets, _ = resources

    for row in datasets[
        "composition_comparisons"
    ]:
        assert row["qubits_saved"] == (
            2 * row["field_bits"] + 1
        )

        assert row["source_operations_saved"] > 0


def test_configuration_grid(resources):
    datasets, _ = resources

    expected_count = 0

    for case in (
        SMALL_CASE,
        REFERENCE_CASE,
        LARGEST_CASE,
    ):
        problem = ParameterizedECDLPProblem(
            case.curve,
            case.generator,
            case.public_key,
        )

        expected_count += (
            len(benchmark_width_pairs(problem))
            * len(ARCHITECTURES)
            * len(COMPOSITIONS)
            * 2
        )

    rows = datasets["pre_fourier_resources"]

    assert len(rows) == expected_count

    assert len(
        datasets["composition_comparisons"]
    ) == expected_count // 2

    assert len(
        datasets["stage_policy_comparisons"]
    ) == expected_count // 2

    assert len(
        datasets["extended_width_comparisons"]
    ) == 3 * 2 * 2 * 2


def test_verified_component_inputs():
    rows, provenance = load_verified_components()

    assert len(rows) == 40

    assert len(
        provenance["previous_source_sha256"]
    ) == 26

    assert len(
        provenance["input_sha256"]
    ) == 31


def test_reject_modified_double_scalar_input(tmp_path):
    original_manifest = (
        DOUBLE_SCALAR_DIRECTORY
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
            DOUBLE_SCALAR_DIRECTORY / filename,
            tmp_path / filename,
        )

    modified = (
        tmp_path / "double_scalar_resources.json"
    )

    modified.write_bytes(
        modified.read_bytes() + b"\n"
    )

    with pytest.raises(
        ValueError,
        match="SHA-256 mismatch",
    ):
        load_verified_components(tmp_path)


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

    assert len(manifest["source_sha256"]) == 28

    assert len(manifest["input_sha256"]) == 31

    assert len(manifest["output_sha256"]) == 8

    assert "h" in manifest["source_leaf_gates"]

    assert manifest["configuration_count"] == len(
        datasets["pre_fourier_resources"]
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