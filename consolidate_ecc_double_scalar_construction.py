"""Consolidate and validate ECC double-scalar construction experiments."""

import argparse
import hashlib
import json

from pathlib import Path

from benchmark_ecc_scalar_multiplication import (
    write_json,
    write_csv,
)

from benchmark_ecc_double_scalar_multiplication import (
    RESOURCE_FIELDS,
    STATUS_FIELDS,
    make_plan,
    validate_result,
)

from ecc_reference import (
    GENERATOR,
    PUBLIC_KEY,
    scalar_mul,
)

from ecc_point_encoding import encode_point


PROVENANCE_FIELDS = (
    "source_run",
    "memory_limit_bytes",
    "reserve_bytes",
)

MEASUREMENT_FIELDS = RESOURCE_FIELDS + (
    "peak_rss_bytes",
    "elapsed_seconds",
) + PROVENANCE_FIELDS

ATTEMPT_FIELDS = STATUS_FIELDS + PROVENANCE_FIELDS


def load_json(path):

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def sha256_file(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def validate_source(source, expected_jobs):

    manifest = load_json(
        source / "experiment_manifest.json"
    )

    resources = load_json(
        source / "construction_resources.json"
    )

    if manifest["operation"] != (
        "ec_double_scalar_multiplication"
    ):

        raise ValueError(f"Unexpected operation: {source}")

    if manifest["status"] not in (
        "measurements_complete",
        "finished_with_unmeasured_configurations",
    ):

        raise ValueError(f"Incomplete experiment: {source}")

    rows_by_id = {
        row["job_id"]: row
        for row in resources
    }

    if len(rows_by_id) != len(resources):

        raise ValueError(
            f"Duplicate resource rows: {source}"
        )

    limits = manifest["guard_limits"]

    provenance = {
        "source_run": str(source),
        "memory_limit_bytes": limits["memory_limit_bytes"],
        "reserve_bytes": limits["reserve_bytes"],
    }

    attempts = []
    measurements = []
    consumed = set()
    seen_jobs = set()

    files = [
        "experiment_manifest.json",
        "construction_resources.json",
        "construction_resources.csv",
        "configuration_status.csv",
    ]

    for job in manifest["jobs"]:

        job_id = job["job_id"]

        if job_id in seen_jobs:

            raise ValueError(
                f"Duplicate job in manifest: {job_id}"
            )

        seen_jobs.add(job_id)

        if job_id not in expected_jobs:

            raise ValueError(
                f"Unexpected configuration: {job_id}"
            )

        for key, value in expected_jobs[job_id].items():

            if job[key] != value:

                raise ValueError(
                    f"Job metadata mismatch: {job_id}, {key}"
                )

        attempts.append({
            **job,
            **provenance,
        })

        if job["status"] != "measured":

            if job_id in rows_by_id:

                raise ValueError(
                    f"Unmeasured job has resource data: {job_id}"
                )

            continue

        if (
            job["guard_status"] != "completed"
            or job["return_code"] != 0
        ):

            raise ValueError(
                f"Invalid measured job status: {job_id}"
            )

        result = rows_by_id[job_id]

        validate_result(result, job)

        result_file = f"jobs/{job_id}/result.json"

        if job["result_file"] != result_file:

            raise ValueError(
                f"Unexpected result path: {job_id}"
            )

        worker_result = load_json(
            source / result_file
        )

        if worker_result != result:

            raise ValueError(
                f"Worker result mismatch: {job_id}"
            )

        files.append(result_file)

        consumed.add(job_id)

        measurements.append({
            **result,
            **provenance,
            "peak_rss_bytes": job["peak_rss_bytes"],
            "elapsed_seconds": job["elapsed_seconds"],
        })

    if consumed != set(rows_by_id):

        raise ValueError(
            f"Orphan resource rows: {source}"
        )

    metadata = {
        "source_run": str(source),
        "status": manifest["status"],
        "guard_limits": limits,
        "attempts": len(attempts),
        "measurements": len(measurements),
        "file_sha256": {
            name: sha256_file(source / name)
            for name in files
        },
    }

    return measurements, attempts, metadata


def constant_loading_gates(k_bits, ell_bits):

    addends = [
        scalar_mul(1 << bit, base)
        for base, width in (
            (GENERATOR, k_bits),
            (PUBLIC_KEY, ell_bits),
        )
        for bit in range(width)
    ]

    return 2 * sum(
        int(encode_point(point)).bit_count()
        for point in addends
    )


def validate_composition(rows):

    anchors = {}

    for row in rows:

        if row["k_bits"] == row["ell_bits"] == 1:

            counts = dict(row["source_gate_counts"])

            overhead = constant_loading_gates(1, 1)

            counts["x"] -= overhead

            if any(
                count < 0 or count % 2
                for count in counts.values()
            ):

                raise ValueError(
                    "Cannot extract translator gate histogram."
                )

            anchors[row["architecture"]] = {
                name: count // 2
                for name, count in counts.items()
                if count
            }

    predictions = []

    for row in rows:

        architecture = row["architecture"]

        translator = anchors[architecture]

        translations = row["total_scalar_bits"]

        overhead = constant_loading_gates(
            row["k_bits"],
            row["ell_bits"],
        )

        predicted_counts = {
            name: count * translations
            for name, count in translator.items()
        }

        predicted_counts["x"] = (
            predicted_counts.get("x", 0) + overhead
        )

        predicted_operations = sum(
            predicted_counts.values()
        )

        histogram_match = (
            predicted_counts == row["source_gate_counts"]
        )

        if (
            not histogram_match
            or predicted_operations != row["source_operations"]
        ):

            raise ValueError(
                f"Composition mismatch: {row['job_id']}"
            )

        predictions.append({
            "job_id": row["job_id"],
            "architecture": architecture,
            "k_bits": row["k_bits"],
            "ell_bits": row["ell_bits"],
            "translation_count": translations,
            "translator_source_operations": sum(
                translator.values()
            ),
            "constant_loading_gates": overhead,
            "predicted_source_operations": predicted_operations,
            "measured_source_operations": row["source_operations"],
            "absolute_error": 0,
            "gate_histogram_match": histogram_match,
            "is_calibration": translations == 2,
        })

    return predictions


def consolidate(sources, output_dir):

    expected_jobs = {
        job["job_id"]: job
        for job in make_plan("construction")
    }

    measurements = {}
    all_attempts = []
    source_metadata = []

    for source in sources:

        rows, attempts, metadata = validate_source(
            Path(source),
            expected_jobs,
        )

        for row in rows:

            job_id = row["job_id"]

            if job_id in measurements:

                raise ValueError(
                    f"Duplicate successful measurement: {job_id}"
                )

            measurements[job_id] = row

        all_attempts.extend(attempts)

        source_metadata.append(metadata)

    if set(measurements) != set(expected_jobs):

        missing = set(expected_jobs) - set(measurements)

        raise ValueError(
            f"Missing measurements: {sorted(missing)}"
        )

    ordered_rows = [
        measurements[job_id]
        for job_id in expected_jobs
    ]

    predictions = validate_composition(
        ordered_rows
    )

    output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=False)

    write_json(
        output_dir / "construction_resources.json",
        ordered_rows,
    )

    write_csv(
        output_dir / "construction_resources.csv",
        ordered_rows,
        MEASUREMENT_FIELDS,
    )

    write_json(
        output_dir / "construction_attempts.json",
        all_attempts,
    )

    write_csv(
        output_dir / "construction_attempts.csv",
        all_attempts,
        ATTEMPT_FIELDS,
    )

    write_json(
        output_dir / "construction_predictions.json",
        predictions,
    )

    write_csv(
        output_dir / "construction_predictions.csv",
        predictions,
        tuple(predictions[0]),
    )

    manifest = {
        "schema_version": 1,
        "operation": "ec_double_scalar_multiplication",
        "status": "validated",
        "unique_configurations": len(ordered_rows),
        "total_attempts": len(all_attempts),
        "validated_gate_histograms": len(predictions),
        "calibration_configurations": sum(
            row["is_calibration"]
            for row in predictions
        ),
        "sources": source_metadata,
    }

    write_json(
        output_dir / "consolidation_manifest.json",
        manifest,
    )

    print(f"Unique measurements: {len(ordered_rows)}")
    print(f"Total attempts preserved: {len(all_attempts)}")
    print(f"Exact gate histogram matches: {len(predictions)}")
    print(f"Output directory: {output_dir}")


def main():

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--input-dir",
        action="append",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
    )

    args = parser.parse_args()

    consolidate(
        args.input_dir,
        args.output_dir,
    )


if __name__ == "__main__":

    main()
