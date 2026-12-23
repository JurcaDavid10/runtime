"""Consolidate measured ECC double-scalar compiler resources."""

import argparse
import json

from pathlib import Path

from benchmark_ecc_scalar_multiplication import (
    write_json,
    write_csv,
)

from consolidate_ecc_double_scalar_construction import (
    sha256_file,
)

from benchmark_ecc_double_scalar_compiler import (
    OPERATION,
    EXPECTED_BASIS,
    DEFAULT_REFERENCE,
    RESOURCE_FIELDS,
    STATUS_FIELDS,
    make_plan,
    reference_key,
    load_construction_reference,
    validate_compiler_result,
)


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

SUMMARY_FIELDS = ATTEMPT_FIELDS + (
    "attempt_count",
)

PREDICTION_METRICS = (
    "compiled_depth",
    "compiled_operations",
    "cx_count",
    "u_count",
    "two_qubit_depth",
)


def load_json(path):

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def validate_source(
    source,
    expected_jobs,
    references,
    reference_hash,
):

    manifest = load_json(
        source / "experiment_manifest.json"
    )

    resources = load_json(
        source / "compiler_resources.json"
    )

    if manifest["operation"] != OPERATION:

        raise ValueError(
            f"Unexpected operation: {source}"
        )

    if manifest["stage"] != "compiler":

        raise ValueError(
            f"Unexpected benchmark stage: {source}"
        )

    if manifest["basis_gates"] != list(EXPECTED_BASIS):

        raise ValueError(
            f"Unexpected compiler basis: {source}"
        )

    if (
        manifest["construction_reference_sha256"]
        != reference_hash
    ):

        raise ValueError(
            f"Construction reference hash mismatch: {source}"
        )

    if manifest["status"] not in (
        "measurements_complete",
        "finished_with_unmeasured_configurations",
    ):

        raise ValueError(
            f"Incomplete compiler experiment: {source}"
        )

    rows_by_id = {
        row["job_id"]: row
        for row in resources
    }

    if len(rows_by_id) != len(resources):

        raise ValueError(
            f"Duplicate compiler resource rows: {source}"
        )

    limits = manifest["guard_limits"]

    provenance = {
        "source_run": str(source),
        "memory_limit_bytes": limits["memory_limit_bytes"],
        "reserve_bytes": limits["reserve_bytes"],
    }

    measurements = []
    attempts = []
    consumed = set()
    seen_jobs = set()

    files = [
        "experiment_manifest.json",
        "compiler_resources.json",
        "compiler_resources.csv",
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

        result_file = f"jobs/{job_id}/result.json"
        log_file = f"jobs/{job_id}/worker.log"

        if (
            job["result_file"] != result_file
            or job["log_file"] != log_file
        ):

            raise ValueError(
                f"Unexpected worker artifact path: {job_id}"
            )

        # Preserve hashes of raw artifacts, including artifacts
        # produced by workers that were subsequently aborted.
        for name in (result_file, log_file):

            if (source / name).is_file():

                files.append(name)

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

        validate_compiler_result(
            result,
            job,
            references[reference_key(job)],
        )

        worker_result = load_json(
            source / result_file
        )

        if worker_result != result:

            raise ValueError(
                f"Worker result mismatch: {job_id}"
            )

        consumed.add(job_id)

        measurements.append({
            **result,
            **provenance,
            "peak_rss_bytes": job["peak_rss_bytes"],
            "elapsed_seconds": job["elapsed_seconds"],
        })

    if consumed != set(rows_by_id):

        raise ValueError(
            f"Orphan compiler resource rows: {source}"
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


def build_l0_predictions(measurements, plan):

    indexed = {
        row["job_id"]: row
        for row in measurements
    }

    anchors = {}

    for row in measurements:

        if (
            row["optimization_level"] == 0
            and row["k_bits"] == row["ell_bits"] == 1
            and row["seed"] == 42
        ):

            anchors[row["architecture"]] = row

    predictions = []

    for job in plan:

        if job["optimization_level"] != 0:

            continue

        architecture = job["architecture"]

        if architecture not in anchors:

            raise ValueError(
                f"Missing measured L0 calibration: {architecture}"
            )

        anchor = anchors[architecture]

        width = job["k_bits"]

        if width != job["ell_bits"]:

            raise ValueError(
                "Linear model requires symmetric scalar widths."
            )

        actual = indexed.get(job["job_id"])

        if width == 1:

            prediction_kind = "calibration"

        elif actual is not None:

            prediction_kind = "held_out_validation"

        else:

            prediction_kind = "unmeasured_extrapolation"

        for metric in PREDICTION_METRICS:

            predicted = width * anchor[metric]

            measured = (
                actual[metric]
                if actual is not None
                else None
            )

            absolute_error = (
                abs(predicted - measured)
                if measured is not None
                else None
            )

            relative_error = (
                100 * absolute_error / measured
                if measured not in (None, 0)
                else None
            )

            predictions.append({
                **job,
                "metric": metric,
                "model": "width1_linear_scaling",
                "calibration_job_id": anchor["job_id"],
                "prediction_kind": prediction_kind,
                "predicted_value": predicted,
                "measured_value": measured,
                "absolute_error": absolute_error,
                "relative_error_percent": relative_error,
            })

    return predictions


def consolidate(sources, output_dir, reference_path):

    plan = make_plan("scaling")

    expected_jobs = {
        job["job_id"]: job
        for job in plan
    }

    references, reference_hash = (
        load_construction_reference(reference_path)
    )

    measurements = {}
    all_attempts = []
    source_metadata = []

    for source in sources:

        rows, attempts, metadata = validate_source(
            Path(source),
            expected_jobs,
            references,
            reference_hash,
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

    ordered_rows = [
        measurements[job["job_id"]]
        for job in plan
        if job["job_id"] in measurements
    ]

    summary = []

    for job in plan:

        job_id = job["job_id"]

        attempts = [
            attempt
            for attempt in all_attempts
            if attempt["job_id"] == job_id
        ]

        if job_id in measurements:

            selected = next(
                attempt
                for attempt in attempts
                if attempt["status"] == "measured"
            )

        elif attempts:

            selected = attempts[-1]

        else:

            selected = {
                **job,
                "status": "not_attempted_policy",
                "reason": (
                    "Deferred after observed local compiler "
                    "memory limitations."
                ),
            }

        summary.append({
            **selected,
            "attempt_count": len(attempts),
        })

    predictions = build_l0_predictions(
        ordered_rows,
        plan,
    )

    held_out = [
        row
        for row in predictions
        if row["prediction_kind"] == "held_out_validation"
    ]

    output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=False)

    write_json(
        output_dir / "compiler_resources.json",
        ordered_rows,
    )

    write_csv(
        output_dir / "compiler_resources.csv",
        ordered_rows,
        MEASUREMENT_FIELDS,
    )

    write_json(
        output_dir / "compiler_attempts.json",
        all_attempts,
    )

    write_csv(
        output_dir / "compiler_attempts.csv",
        all_attempts,
        ATTEMPT_FIELDS,
    )

    write_json(
        output_dir / "configuration_summary.json",
        summary,
    )

    write_csv(
        output_dir / "configuration_summary.csv",
        summary,
        SUMMARY_FIELDS,
    )

    write_json(
        output_dir / "compiler_l0_predictions.json",
        predictions,
    )

    write_csv(
        output_dir / "compiler_l0_predictions.csv",
        predictions,
        tuple(predictions[0]),
    )

    manifest = {
        "schema_version": 1,
        "operation": OPERATION,
        "stage": "compiler",
        "status": "validated_partial_compiler_dataset",
        "basis_gates": list(EXPECTED_BASIS),
        "construction_reference": str(reference_path),
        "construction_reference_sha256": reference_hash,
        "planned_configurations": len(plan),
        "measured_configurations": len(ordered_rows),
        "total_attempts": len(all_attempts),
        "memory_aborted_attempts": sum(
            row["status"] == "aborted_memory_guard"
            for row in all_attempts
        ),
        "deferred_configurations": sum(
            row["status"] == "not_attempted_policy"
            for row in summary
        ),
        "l0_prediction_model": {
            "method": "width1_linear_scaling",
            "calibration_width": 1,
            "held_out_metric_checks": len(held_out),
            "maximum_observed_relative_error_percent": max(
                (
                    row["relative_error_percent"]
                    for row in held_out
                    if row["relative_error_percent"] is not None
                ),
                default=None,
            ),
            "limitation": (
                "Predictions beyond measured widths are "
                "unvalidated extrapolations. No L2 predictions "
                "are generated."
            ),
        },
        "sources": source_metadata,
    }

    write_json(
        output_dir / "consolidation_manifest.json",
        manifest,
    )

    print(f"Planned configurations: {len(plan)}")
    print(f"Measured configurations: {len(ordered_rows)}")
    print(f"Total attempts preserved: {len(all_attempts)}")
    print(
        f"Deferred configurations: "
        f"{manifest['deferred_configurations']}"
    )
    maximum_error = manifest[
        "l0_prediction_model"
    ]["maximum_observed_relative_error_percent"]

    if maximum_error is None:

        print("No held-out L0 measurements available.")

    else:

        print(
            f"Maximum held-out L0 relative error: "
            f"{maximum_error:.6f}%"
        )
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
        "--reference",
        type=Path,
        default=DEFAULT_REFERENCE,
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
        args.reference,
    )


if __name__ == "__main__":

    main()
