"""Source resource accounting tests for complete ECC addition."""

import json

import pytest

from qiskit import QuantumCircuit

from ecc_parameterized_reference import (
    PrimeFieldCurve,
)

from ecc_parameterized_case_selection import (
    build_ec_case_selector,
)

from ecc_parameterized_point_doubling import (
    build_ec_point_doubler,
)

from ecc_parameterized_complete_addition import (
    COMPOSITIONS,
    build_complete_ec_point_adder,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)

from benchmark_ecc_parameterized_complete_addition import (
    SOURCE_LEAF_GATES,
    analyze_hierarchical_source,
    benchmark_curves,
    collect_source_resources,
    composition_comparisons,
    sha256_file,
    write_resource_artifacts,
)


def explicitly_expand_source(circuit):
    """Expand small circuits for independent accounting checks."""

    expanded = QuantumCircuit(
        circuit.num_qubits
    )

    def visit(block, mapping):
        for instruction in block.data:
            operation = instruction.operation

            positions = [
                mapping[
                    block.find_bit(qubit).index
                ]
                for qubit in instruction.qubits
            ]

            if operation.name in SOURCE_LEAF_GATES:
                expanded.append(
                    operation,
                    positions,
                )

            else:
                definition = operation.definition

                if definition is None:
                    raise ValueError(
                        f"Missing definition: {operation.name}"
                    )

                visit(
                    definition,
                    positions,
                )

    visit(
        circuit,
        list(range(circuit.num_qubits)),
    )

    return expanded


@pytest.mark.parametrize(
    "architecture",
    ARCHITECTURES,
)
@pytest.mark.parametrize(
    "composition",
    COMPOSITIONS,
)
def test_complete_hierarchical_accounting(
    architecture,
    composition,
    small_rows,
):
    curve = PrimeFieldCurve(5, 2, 1)

    circuit = build_complete_ec_point_adder(
        curve,
        architecture,
        composition=composition,
    )

    measured = (
        analyze_hierarchical_source(
            circuit
        )
    )

    expanded = explicitly_expand_source(
        circuit
    )

    assert (
        measured.operation_count
        == expanded.size()
    )

    assert (
        measured.operation_counts
        == dict(expanded.count_ops())
    )

    assert (
        measured.depth_upper_bound
        >= expanded.depth()
    )
        # Independently validate the derived complete-addition
        # resources against an explicitly constructed circuit.

    derived = next(
        row
        for row in small_rows
        if (
            row["operation"] == "complete_addition"
            and row["architecture"] == architecture
            and row["composition"] == composition
        )
    )

    assert (
        derived["operation_counts"]
        == dict(expanded.count_ops())
    )

    assert (
        derived["expanded_source_operations"]
        == expanded.size()
    )

    assert (
        derived["num_qubits"]
        == circuit.num_qubits
    )

    assert (
        derived["hierarchical_size"]
        == circuit.size()
    )

    assert derived["hierarchical_depth"] is None

    assert (
        derived["hierarchical_depth_upper_bound"]
        >= circuit.depth()
    )

    assert (
        derived["expanded_source_depth_upper_bound"]
        >= expanded.depth()
    )


@pytest.fixture(scope="module")
def small_rows():
    return collect_source_resources(
        [PrimeFieldCurve(5, 2, 1)]
    )


def test_configuration_grid(small_rows):
    assert len(benchmark_curves()) == 10

    assert len(small_rows) == 6

    comparisons = composition_comparisons(
        small_rows
    )

    assert len(comparisons) == 2

    for row in comparisons:
        assert row["qubits_saved"] == 7

        assert row["source_operations_saved"] > 0

        assert (
            row["source_operation_reduction_percent"]
            > 0
        )


@pytest.mark.parametrize(
    "architecture",
    ARCHITECTURES,
)
def test_composition_operation_accounting(
    small_rows,
    architecture,
):
    curve = PrimeFieldCurve(5, 2, 1)

    selected = {
        (
            row["operation"],
            row["composition"],
        ): row
        for row in small_rows
        if row["architecture"] == architecture
    }

    general_ops = selected[
        ("general_addition", "coordinate_kernel")
    ]["expanded_source_operations"]

    candidate = selected[
        ("complete_addition", "candidate_copy")
    ]

    controlled = selected[
        ("complete_addition", "controlled_copy")
    ]

    doubler = build_ec_point_doubler(
        curve,
        architecture,
    )

    doubler_ops = (
        analyze_hierarchical_source(
            doubler
        ).operation_count
    )

    selector_ops = (
        build_ec_case_selector(curve).size()
    )

    n = curve.field_bits

    point_bits = 2 * n + 1

    # The controlled-copy transformation replaces
    # individual gates one-for-one.

    expected_controlled = (
        general_ops
        + doubler_ops
        + 2 * selector_ops
        + 2 * point_bits
        + 2
    )

    # Candidate-copy executes both formula oracles
    # twice, with additional controlled candidate copies.

    expected_candidate = (
        2 * general_ops
        + 2 * doubler_ops
        + 2 * selector_ops
        + 2 * n
        + 3 * point_bits
        + 2
    )

    assert (
        controlled["expanded_source_operations"]
        == expected_controlled
    )

    assert (
        candidate["expanded_source_operations"]
        == expected_candidate
    )


def test_artifact_integrity_and_reproducibility(
    tmp_path,
    small_rows,
):
    manifest = write_resource_artifacts(
        small_rows,
        tmp_path,
    )

    assert manifest["configuration_count"] == 6
    assert manifest["comparison_count"] == 2
    assert manifest["schema_version"] == 2
    assert len(manifest["input_sha256"]) == 6

    paths = [
        tmp_path / "source_resources.json",
        tmp_path / "source_resources.csv",
        tmp_path / "composition_comparisons.json",
        tmp_path / "composition_comparisons.csv",
        tmp_path / "experiment_manifest.json",
    ]

    for path in paths:
        assert path.exists()

        if path.suffix == ".csv":
            assert b"\r\n" not in path.read_bytes()

    assert json.loads(
        paths[0].read_text()
    ) == small_rows

    assert json.loads(
        paths[2].read_text()
    ) == composition_comparisons(small_rows)

    for filename, expected in (
        manifest["output_sha256"].items()
    ):
        assert (
            sha256_file(tmp_path / filename)
            == expected
        )

    before = {
        path.name: sha256_file(path)
        for path in paths
    }

    write_resource_artifacts(
        small_rows,
        tmp_path,
    )

    after = {
        path.name: sha256_file(path)
        for path in paths
    }

    assert before == after
