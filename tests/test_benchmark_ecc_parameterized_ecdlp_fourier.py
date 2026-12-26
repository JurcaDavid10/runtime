"""Tests for integrated ECDLP resource and recovery benchmarks."""

import shutil

from collections import Counter

import pytest

from ecc_parameterized_curve_selection import (
    select_curve_case,
)

from ecc_parameterized_ecdlp_circuit import (
    ParameterizedECDLPProblem,
)

from ecc_parameterized_ecdlp_sampling import (
    build_parameterized_ecdlp_measured_program,
)

from benchmark_ecc_parameterized_ecdlp_fourier import (
    DATASETS,
    PRE_FOURIER_DIRECTORY,
    collect_resources,
    load_verified_pre_fourier_resources,
    sha256_file,
    read_json,
    write_resource_artifacts,
)


@pytest.fixture(scope="module")
def resources():
    return collect_resources(
        moduli=(5,)
    )


def test_verified_pre_fourier_inputs():
    rows, provenance = (
        load_verified_pre_fourier_resources()
    )

    assert len(rows) == 688

    assert len(
        provenance["input_sha256"]
    ) == 40

    assert (
        "ecc_parameterized_ecdlp_recovery.py"
        in provenance["source_sha256"]
    )

    assert (
        "ecc_parameterized_ecdlp_sampling.py"
        in provenance["source_sha256"]
    )


def test_configuration_grid(resources):
    datasets, _ = resources

    expected = {
        "fourier_recovery_resources": 10,
        "measured_circuit_resources": 72,
        "extended_width_tradeoffs": 8,
        "sampling_runs": 40,
        "sampling_summary": 8,
        "composite_policy_resources": 6,
    }

    assert set(datasets) == set(DATASETS)

    assert {
        name: len(rows)
        for name, rows in datasets.items()
    } == expected


def test_measured_resource_accounting(resources):
    datasets, _ = resources

    for row in datasets[
        "measured_circuit_resources"
    ]:

        k = row["k_bits"]

        ell = row["ell_bits"]

        assert row["num_clbits"] == k + ell

        assert row[
            "measurement_source_operations"
        ] == k + ell

        assert row[
            "fourier_additional_qubits"
        ] == 0

        assert row[
            "measurement_additional_qubits"
        ] == 0

        assert row["unitary_source_operations"] == (
            row["pre_fourier_source_operations"]
            + row["fourier_source_operations"]
        )

        assert row["measured_source_operations"] == (
            row["unitary_source_operations"]
            + k
            + ell
        )

        assert sum(
            row[
                "measured_operation_counts"
            ].values()
        ) == row["measured_source_operations"]

        assert row[
            "measured_source_depth_upper_bound"
        ] == (
            row["pre_fourier_depth_upper_bound"]
            + row["fourier_depth"]
            + 1
        )

        probability = row[
            "verified_candidate_probability"
        ]

        if probability > 0.0:

            assert row[
                "expected_source_operations_until_verified"
            ] == pytest.approx(
                row["measured_source_operations"]
                / probability
            )

            assert row[
                "source_operations_for_99_percent"
            ] == (
                row["measured_source_operations"]
                * row["minimum_shots_99_percent"]
            )


def test_explicit_measured_circuit_accounting(
    resources,
):
    datasets, _ = resources

    row = next(
        row
        for row in datasets[
            "measured_circuit_resources"
        ]
        if row["architecture"] == "exact_mcx"
        and row["composition"] == "controlled_copy"
        and row["stage_policy"] == "skip_identity"
        and row["k_bits"] == 1
        and row["ell_bits"] == 1
    )

    case = select_curve_case(5)

    problem = ParameterizedECDLPProblem(
        curve=case.curve,
        generator=case.generator,
        public_key=case.public_key,
    )

    program = (
        build_parameterized_ecdlp_measured_program(
            problem,
            k_bits=1,
            ell_bits=1,
        )
    )

    circuit = program.to_circuit()

    leaves = {
        "x",
        "cx",
        "ccx",
        "mcx",
        "rccx",
        "rccx_dg",
        "h",
        "cp",
        "swap",
        "measure",
    }

    counts = Counter()

    def visit(block):
        for instruction in block.data:

            operation = instruction.operation

            if operation.name in leaves:
                counts[operation.name] += 1
            else:
                assert operation.definition is not None

                visit(operation.definition)

    visit(circuit)

    assert dict(counts) == (
        row["measured_operation_counts"]
    )

    assert sum(counts.values()) == (
        row["measured_source_operations"]
    )

    assert circuit.num_qubits == row["num_qubits"]

    assert circuit.num_clbits == row["num_clbits"]

    assert circuit.size() == (
        row["compact_measured_size"]
    )

    assert circuit.depth() <= (
        row["measured_source_depth_upper_bound"]
    )


def test_extended_width_tradeoffs(resources):
    datasets, _ = resources

    rows = datasets[
        "extended_width_tradeoffs"
    ]

    assert len(rows) == 8

    for row in rows:

        assert row["qubits_added"] == 2

        assert row[
            "full_verified_probability"
        ] == pytest.approx(
            0.53602654,
            abs=1e-8,
        )

        assert row[
            "extended_verified_probability"
        ] == pytest.approx(
            0.67898240,
            abs=1e-8,
        )

        assert row[
            "verified_probability_improvement_pp"
        ] > 0

        assert row[
            "full_minimum_shots_99_percent"
        ] == 6

        assert row[
            "extended_minimum_shots_99_percent"
        ] == 5


def test_sampling_records_and_summary(resources):
    datasets, _ = resources

    runs = datasets[
        "sampling_runs"
    ]

    assert len(runs) == 40

    for row in runs:
        assert (
            row["verified_count"]
            + row["rejected_count"]
            + row["uninformative_count"]
            + row["inconsistent_count"]
            + row["noninvertible_count"]
        ) == row["shots"]

        if row["recovered"]:

            assert row["recovered_scalar"] == (
                row["reference_scalar"]
            )

    summaries = datasets[
        "sampling_summary"
    ]

    assert len(summaries) == 8

    for row in summaries:
        assert row["seed_count"] == 5

        assert row["total_shots"] == (
            row["shots"] * 5
        )

        if row["shots"] >= 10:
            assert row["successful_runs"] == 5


def test_composite_policy_comparison(resources):
    datasets, _ = resources

    selected = {
        row["recovery_policy"]: row
        for row in datasets[
            "composite_policy_resources"
        ]
        if row["domain_kind"] == (
            "exact_subgroup_binary"
        )
    }

    restricted = selected["unit_only"]

    generalized = selected[
        "solve_congruence"
    ]

    assert restricted[
        "verified_candidate_probability"
    ] == pytest.approx(0.5)

    assert generalized[
        "verified_candidate_probability"
    ] == pytest.approx(0.875)

    assert generalized[
        "expected_verifications_per_sample"
    ] > restricted[
        "expected_verifications_per_sample"
    ]


def test_reject_modified_pre_fourier_artifact(
    tmp_path,
):
    directory = tmp_path / "source"

    shutil.copytree(
        PRE_FOURIER_DIRECTORY,
        directory,
    )

    path = directory / (
        "pre_fourier_resources.json"
    )

    with path.open("ab") as handle:
        handle.write(b"\n")

    with pytest.raises(
        ValueError,
        match="SHA-256 mismatch",
    ):
        load_verified_pre_fourier_resources(
            directory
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

    assert len(
        manifest["output_sha256"]
    ) == 12

    assert len(
        manifest["input_sha256"]
    ) == 40

    for name in DATASETS:

        assert read_json(
            tmp_path / f"{name}.json"
        ) == datasets[name]

    for filename, expected in manifest[
        "output_sha256"
    ].items():

        path = tmp_path / filename

        assert sha256_file(path) == expected

        if filename.endswith(".csv"):

            assert b"\r\n" not in (
                path.read_bytes()
            )

    before = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
        if path.is_file()
    }

    write_resource_artifacts(
        datasets,
        provenance,
        tmp_path,
    )

    after = {
        path.name: sha256_file(path)
        for path in tmp_path.iterdir()
        if path.is_file()
    }

    assert before == after