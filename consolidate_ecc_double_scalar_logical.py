"""Consolidate validated ECC double-scalar logical resource measurements."""

import argparse
import csv
import hashlib
import json

from pathlib import Path

from benchmark_ecc_double_scalar_logical import (
    OUTPUT_ROOT,
    DEFAULT_REFERENCE,
    DECOMPOSITION_METHOD,
    RESOURCE_FIELDS,
    STATUS_FIELDS,
    make_plan,
    reference_key,
    load_construction_reference,
    validate_logical_result,
)

from benchmark_ecc_scalar_multiplication import (
    write_json,
    write_csv,
)


DEFAULT_SESSIONS = (
    "logical_smoke_first",
    "logical_widths2to4",
    "logical_width5_baseline",
    "logical_width5_optimized_7gib",
)

DEFAULT_OUTPUT = (
    Path(OUTPUT_ROOT) / "logical_consolidated"
)


def sha256_file(path):

    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def read_json(path):

    return json.loads(
        Path(path).read_text()
    )


def index_rows(rows):

    indexed = {}

    for row in rows:

        job_id = row["job_id"]

        if job_id in indexed:

            raise ValueError(
                f"Duplicate configuration: {job_id}"
            )

        indexed[job_id] = row

    return indexed


def read_csv(path, fields):

    with Path(path).open(newline="") as stream:

        reader = csv.DictReader(stream)

        if tuple(reader.fieldnames or ()) != tuple(fields):

            raise ValueError(
                f"Unexpected CSV schema: {path}"
            )

        return index_rows(reader)


def validate_csv_row(csv_row, json_row, fields):

    for field in fields:

        actual = csv_row[field]
        expected = json_row[field]

        if isinstance(expected, (dict, list)):

            actual = json.loads(actual)

        elif expected is None:

            expected = ""

        elif not isinstance(expected, str):

            expected = str(expected)

        if actual != expected:

            raise ValueError(
                f"CSV/JSON mismatch: "
                f"{json_row['job_id']} / {field}"
            )


def consolidate(
    sessions,
    output_dir,
    reference_path=DEFAULT_REFERENCE,
):

    sessions = [Path(path) for path in sessions]
    output_dir = Path(output_dir)
    reference_path = Path(reference_path)

    if output_dir.exists():

        raise FileExistsError(
            f"Output directory already exists: {output_dir}"
        )

    if len(set(path.resolve() for path in sessions)) != len(sessions):

        raise ValueError("Duplicate input sessions.")

    plan = make_plan("scaling")

    expected = index_rows(plan)

    references, reference_hash = (
        load_construction_reference(reference_path)
    )

    measured = {}
    statuses = {}
    input_hashes = {}
    provenance = {}

    def record_hash(path):

        input_hashes[str(path)] = sha256_file(path)

    record_hash(reference_path)

    for session in sessions:

        manifest_path = session / "experiment_manifest.json"
        resource_path = session / "logical_resources.json"
        resource_csv = session / "logical_resources.csv"
        status_csv = session / "configuration_status.csv"

        for path in (
            manifest_path,
            resource_path,
            resource_csv,
            status_csv,
        ):

            record_hash(path)

        manifest = read_json(manifest_path)

        metadata = {
            **manifest.get("metadata", {}),
            **manifest.get("manifest_metadata", {}),
            **manifest,
        }

        if metadata.get("stage") != "logical":

            raise ValueError(
                f"Unexpected benchmark stage: {session}"
            )

        if metadata.get("decomposition_method") != DECOMPOSITION_METHOD:

            raise ValueError(
                f"Decomposition mismatch: {session}"
            )

        if metadata.get("source_is_untranspiled") is not True:

            raise ValueError(
                f"Unexpected source circuit stage: {session}"
            )

        if metadata.get("construction_reference_sha256") != reference_hash:

            raise ValueError(
                f"Construction reference hash mismatch: {session}"
            )

        rows = index_rows(
            read_json(resource_path)
        )

        session_statuses = index_rows(
            manifest["jobs"]
        )

        csv_resources = read_csv(
            resource_csv,
            RESOURCE_FIELDS,
        )

        csv_statuses = read_csv(
            status_csv,
            STATUS_FIELDS,
        )

        if not (
            rows.keys()
            == session_statuses.keys()
            == csv_resources.keys()
            == csv_statuses.keys()
        ):

            raise ValueError(
                f"Inconsistent session coverage: {session}"
            )

        for job_id, row in rows.items():

            if job_id not in expected:

                raise ValueError(
                    f"Unexpected configuration: {job_id}"
                )

            if job_id in measured:

                raise ValueError(
                    f"Duplicate configuration: {job_id}"
                )

            job = expected[job_id]
            status = session_statuses[job_id]

            for field, value in job.items():

                if status.get(field) != value:

                    raise ValueError(
                        f"Status metadata mismatch: "
                        f"{job_id} / {field}"
                    )

            if (
                status["status"] != "measured"
                or status["guard_status"] != "completed"
                or status["return_code"] != 0
            ):

                raise ValueError(
                    f"Configuration not successfully measured: {job_id}"
                )

            validate_logical_result(
                row,
                job,
                references[reference_key(job)],
            )

            validate_csv_row(
                csv_resources[job_id],
                row,
                RESOURCE_FIELDS,
            )

            validate_csv_row(
                csv_statuses[job_id],
                status,
                STATUS_FIELDS,
            )

            expected_result = (
                Path("jobs") / job_id / "result.json"
            )

            expected_log = (
                Path("jobs") / job_id / "worker.log"
            )

            if Path(status["result_file"]) != expected_result:

                raise ValueError(
                    f"Unexpected result path: {job_id}"
                )

            if Path(status["log_file"]) != expected_log:

                raise ValueError(
                    f"Unexpected log path: {job_id}"
                )

            result_path = session / expected_result
            log_path = session / expected_log

            if read_json(result_path) != row:

                raise ValueError(
                    f"Worker result mismatch: {job_id}"
                )

            record_hash(result_path)
            record_hash(log_path)

            measured[job_id] = row

            statuses[job_id] = {
                **status,
                "source_session": str(session),
            }

            provenance[job_id] = {
                "session": str(session),
                "result_file": str(result_path),
                "result_sha256": sha256_file(result_path),
                "log_file": str(log_path),
            }

        print(
            f"Validated {session.name}: "
            f"{len(rows)} configurations"
        )

    missing = set(expected) - set(measured)

    if missing:

        raise ValueError(
            f"Missing configurations: {sorted(missing)}"
        )

    ordered_rows = [
        measured[job_id]
        for job_id in expected
    ]

    ordered_statuses = [
        statuses[job_id]
        for job_id in expected
    ]

    output_dir.mkdir(parents=True, exist_ok=False)

    write_json(
        output_dir / "logical_resources.json",
        ordered_rows,
    )

    write_csv(
        output_dir / "logical_resources.csv",
        ordered_rows,
        RESOURCE_FIELDS,
    )

    write_csv(
        output_dir / "configuration_status.csv",
        ordered_statuses,
        (*STATUS_FIELDS, "source_session"),
    )

    outputs = (
        "logical_resources.json",
        "logical_resources.csv",
        "configuration_status.csv",
    )

    summary = {
        "stage": "logical_consolidation",
        "operation": "ec_double_scalar_multiplication",
        "decomposition_method": DECOMPOSITION_METHOD,
        "source_is_untranspiled": True,
        "expected_configurations": len(expected),
        "measured_configurations": len(measured),
        "source_sessions": [str(path) for path in sessions],
        "construction_reference": str(reference_path),
        "construction_reference_sha256": reference_hash,
        "provenance": provenance,
        "input_sha256": input_hashes,
        "output_sha256": {
            name: sha256_file(output_dir / name)
            for name in outputs
        },
    }

    write_json(
        output_dir / "consolidation_manifest.json",
        summary,
    )

    print(
        f"Measured: {len(measured)}/{len(expected)}"
    )

    print(f"Output directory: {output_dir}")

    return summary


def main(argv=None):

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--sessions",
        nargs="+",
        type=Path,
        default=[
            Path(OUTPUT_ROOT) / name
            for name in DEFAULT_SESSIONS
        ],
    )

    parser.add_argument(
        "--reference",
        type=Path,
        default=DEFAULT_REFERENCE,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    args = parser.parse_args(argv)

    try:

        consolidate(
            args.sessions,
            args.output_dir,
            args.reference,
        )

    except (OSError, ValueError, KeyError) as exc:

        parser.error(str(exc))

    return 0


if __name__ == "__main__":

    raise SystemExit(main())
