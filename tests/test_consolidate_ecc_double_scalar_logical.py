import json

import pytest

import consolidate_ecc_double_scalar_logical as module


@pytest.fixture
def dataset(tmp_path, monkeypatch):

    reference = tmp_path / "reference.json"
    reference.write_text("{}")

    reference_hash = module.sha256_file(reference)

    plan = module.make_plan("scaling")

    references = {
        module.reference_key(job): {}
        for job in plan
    }

    monkeypatch.setattr(
        module,
        "load_construction_reference",
        lambda path: (references, reference_hash),
    )

    monkeypatch.setattr(
        module,
        "validate_logical_result",
        lambda row, job, reference: None,
    )

    def make_session(name, jobs):

        directory = tmp_path / name
        directory.mkdir()

        rows = []
        statuses = []

        for job in jobs:

            job_id = job["job_id"]

            row = {
                field: 0
                for field in module.RESOURCE_FIELDS
            }

            row.update(job)

            row["source_gate_counts"] = {"x": 1}
            row["gate_counts"] = {"t": 1}

            result_file = f"jobs/{job_id}/result.json"
            log_file = f"jobs/{job_id}/worker.log"

            result = directory / result_file
            result.parent.mkdir(parents=True)

            module.write_json(result, row)

            (directory / log_file).write_text(
                "Synthetic worker completed."
            )

            status = {
                field: 0
                for field in module.STATUS_FIELDS
            }

            status.update(job)

            status.update(
                status="measured",
                guard_status="completed",
                return_code=0,
                reason="",
                result_file=result_file,
                log_file=log_file,
            )

            rows.append(row)
            statuses.append(status)

        module.write_json(
            directory / "logical_resources.json",
            rows,
        )

        module.write_csv(
            directory / "logical_resources.csv",
            rows,
            module.RESOURCE_FIELDS,
        )

        module.write_csv(
            directory / "configuration_status.csv",
            statuses,
            module.STATUS_FIELDS,
        )

        module.write_json(
            directory / "experiment_manifest.json",
            {
                "stage": "logical",
                "source_is_untranspiled": True,
                "decomposition_method": (
                    module.DECOMPOSITION_METHOD
                ),
                "construction_reference_sha256": (
                    reference_hash
                ),
                "jobs": statuses,
            },
        )

        return directory

    return {
        "plan": plan,
        "reference": reference,
        "make_session": make_session,
        "output": tmp_path / "consolidated",
    }


def run(dataset, sessions):

    return module.consolidate(
        sessions,
        dataset["output"],
        dataset["reference"],
    )


def test_complete_dataset(dataset):

    plan = dataset["plan"]

    first = dataset["make_session"](
        "first", plan[:10]
    )

    second = dataset["make_session"](
        "second", plan[10:]
    )

    manifest = run(dataset, [first, second])

    assert manifest["expected_configurations"] == 20
    assert manifest["measured_configurations"] == 20
    assert len(manifest["provenance"]) == 20

    for name, digest in manifest["output_sha256"].items():

        assert module.sha256_file(
            dataset["output"] / name
        ) == digest


def test_missing_configuration(dataset):

    session = dataset["make_session"](
        "incomplete",
        dataset["plan"][:-1],
    )

    with pytest.raises(
        ValueError,
        match="Missing configurations",
    ):

        run(dataset, [session])

    assert not dataset["output"].exists()


def test_duplicate_configuration(dataset):

    session = dataset["make_session"](
        "complete",
        dataset["plan"],
    )

    duplicate = dataset["make_session"](
        "duplicate",
        dataset["plan"][:1],
    )

    with pytest.raises(
        ValueError,
        match="Duplicate configuration",
    ):

        run(dataset, [session, duplicate])


def test_modified_worker_result(dataset):

    session = dataset["make_session"](
        "complete",
        dataset["plan"],
    )

    job_id = dataset["plan"][0]["job_id"]

    result = (
        session / "jobs" / job_id / "result.json"
    )

    row = json.loads(result.read_text())
    row["t_count"] = 999

    module.write_json(result, row)

    with pytest.raises(
        ValueError,
        match="Worker result mismatch",
    ):

        run(dataset, [session])


def test_modified_reference_hash(dataset):

    session = dataset["make_session"](
        "complete",
        dataset["plan"],
    )

    path = session / "experiment_manifest.json"

    manifest = json.loads(path.read_text())

    manifest["construction_reference_sha256"] = (
        "invalid_hash"
    )

    module.write_json(path, manifest)

    with pytest.raises(
        ValueError,
        match="Construction reference hash mismatch",
    ):

        run(dataset, [session])


def test_existing_output_directory(dataset):

    dataset["output"].mkdir()

    session = dataset["make_session"](
        "complete",
        dataset["plan"],
    )

    with pytest.raises(FileExistsError):

        run(dataset, [session])
