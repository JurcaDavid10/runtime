"""Validation of hierarchical point-doubling resource accounting."""

import json

import pytest

from qiskit import QuantumCircuit

from ecc_parameterized_reference import (
    PrimeFieldCurve,
)

from ecc_parameterized_point_doubling import (
    build_ec_point_doubler,
)

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
)

from benchmark_ecc_parameterized_point_doubling import (
    SOURCE_LEAF_GATES,
    analyze_hierarchical_source,
    benchmark_curves,
    collect_source_resources,
    sha256_file,
    write_resource_artifacts,
)


def explicitly_expand_source(circuit):
    """Expand only hierarchical blocks for small test circuits."""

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
def test_hierarchical_source_accounting(
    architecture,
):
    curve = PrimeFieldCurve(5, 2, 1)

    hierarchical = build_ec_point_doubler(
        curve,
        architecture,
    )

    measured = (
        analyze_hierarchical_source(
            hierarchical
        )
    )

    expanded = explicitly_expand_source(
        hierarchical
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

    assert (
        measured.operation_count
        > hierarchical.size()
    )


@pytest.fixture(scope="module")
def small_rows():
    return collect_source_resources(
        [PrimeFieldCurve(5, 2, 1)]
    )


def test_configuration_grid(small_rows):
    assert len(benchmark_curves()) == 10

    assert len(small_rows) == 4

    configurations = {
        (
            row["architecture"],
            row["inversion_schedule"],
        )
        for row in small_rows
    }

    assert configurations == {
        ("exact_mcx", "binary"),
        ("exact_mcx", "factorized"),
        ("clean_rccx", "binary"),
        ("clean_rccx", "factorized"),
    }

    for row in small_rows:
        assert row["modulus"] == 5

        assert (
            row["expanded_source_operations"]
            == sum(
                row["operation_counts"].values()
            )
        )

        assert (
            row["num_qubits"]
            == row["data_qubits"]
            + row["workspace_qubits"]
        )

        assert (
            row["inversion_stages"]
            == row["inversion_forward_squarings"]
            + row["inversion_forward_multiplications"]
        )

        assert (
            row["expanded_source_depth_upper_bound"]
            >= row["hierarchical_depth"]
        )


def test_artifact_integrity(
    tmp_path,
    small_rows,
):
    manifest = write_resource_artifacts(
        small_rows,
        tmp_path,
    )

    assert manifest["configuration_count"] == 4

    csv_path = (
        tmp_path / "source_resources.csv"
    )

    json_path = (
        tmp_path / "source_resources.json"
    )

    manifest_path = (
        tmp_path / "experiment_manifest.json"
    )

    assert b"\r\n" not in csv_path.read_bytes()

    assert json.loads(
        json_path.read_text()
    ) == small_rows

    for filename, expected in (
        manifest["output_sha256"].items()
    ):
        assert (
            sha256_file(tmp_path / filename)
            == expected
        )

    paths = [
        csv_path,
        json_path,
        manifest_path,
    ]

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


def test_unknown_source_operation():
    circuit = QuantumCircuit(1)

    circuit.h(0)

    with pytest.raises(
        ValueError,
        match="Unsupported source operation",
    ):
        analyze_hierarchical_source(
            circuit
        )