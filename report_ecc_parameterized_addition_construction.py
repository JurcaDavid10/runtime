"""Verified comparison of original and compact ECC construction."""

import csv
import hashlib
import json

from collections import Counter
from pathlib import Path

from benchmark_ecc_parameterized_complete_addition import (
    composition_comparisons,
    load_verified_prior_resources,
)

from ecc_parameterized_addition_guarded import (
    row_digest,
)


ROOT = Path(__file__).resolve().parent

BASE = (
    ROOT / "benchmark_outputs" /
    "ecc_parameterized_complete_addition"
)

ORIGINAL = BASE / "source_legacy" / "guarded_run"

COMPACT = BASE / "source"

OUTPUT = BASE / "construction_comparison"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_file(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def read_json(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8")
    )


def write_json(path, value):
    path.write_text(
        json.dumps(
            value,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )


def identifier(row):
    return (
        f"p{row['modulus']}_"
        f"a{row['curve_a']}_"
        f"b{row['curve_b']}_"
        f"{row['architecture']}_"
        f"{row['inversion_schedule']}"
    )


def main():
    old_study_path = ORIGINAL / "study.json"

    new_study_path = (
        COMPACT / "guarded_run" / "study.json"
    )

    manifest_path = COMPACT / "experiment_manifest.json"

    old_study = read_json(old_study_path)
    new_study = read_json(new_study_path)
    manifest = read_json(manifest_path)

    require(
        old_study["jobs"] == new_study["jobs"],
        "Configuration grid mismatch",
    )

    require(
        len(new_study["jobs"]) == 20,
        "Expected 20 worker configurations",
    )

    for field in (
        "python_version",
        "qiskit_version",
        "input_sha256",
    ):
        require(
            old_study[field] == new_study[field],
            f"Study provenance mismatch: {field}",
        )

    prior = load_verified_prior_resources()

    require(
        manifest["input_sha256"]
        == new_study["input_sha256"]
        == prior["input_sha256"],
        "Prior dataset provenance mismatch",
    )

    old_hashes = old_study["source_sha256"]
    new_hashes = new_study["source_sha256"]

    require(
        set(old_hashes) == set(new_hashes),
        "Source file grid mismatch",
    )

    changed = {
        name
        for name in old_hashes
        if old_hashes[name] != new_hashes[name]
    }

    require(
        changed == {
            "ecc_parameterized_point_addition.py"
        },
        "Unexpected construction source changes",
    )

    archived_source = (
        ORIGINAL /
        "original_ecc_parameterized_point_addition.py"
    )

    require(
        sha256_file(archived_source)
        == old_hashes["ecc_parameterized_point_addition.py"],
        "Original source archive integrity failure",
    )

    require(
        manifest["source_sha256"] == new_hashes,
        "Final benchmark source provenance mismatch",
    )

    for name, expected in new_hashes.items():
        require(
            sha256_file(ROOT / name) == expected,
            f"Current source integrity failure: {name}",
        )

    inputs = [
        old_study_path,
        new_study_path,
        manifest_path,
        archived_source,
    ]

    for name, expected in manifest["output_sha256"].items():
        path = COMPACT / name

        require(
            sha256_file(path) == expected,
            f"Benchmark artifact integrity failure: {name}",
        )

        inputs.append(path)

    resources = read_json(
        COMPACT / "source_resources.json"
    )

    comparisons = read_json(
        COMPACT / "composition_comparisons.json"
    )

    require(
        len(resources) == manifest["configuration_count"] == 60,
        "Incomplete resource dataset",
    )

    require(
        len(comparisons) == manifest["comparison_count"] == 20,
        "Incomplete composition comparisons",
    )

    require(
        comparisons == composition_comparisons(resources),
        "Composition comparison mismatch",
    )

    general_rows = {
        identifier(row): row
        for row in resources
        if row["operation"] == "general_addition"
    }

    require(
        set(general_rows) == set(new_study["jobs"]),
        "General addition resource grid mismatch",
    )

    rows = []

    for job in new_study["jobs"]:
        old_path = (
            ORIGINAL / "jobs" /
            job / "checkpoint.json"
        )

        new_path = (
            COMPACT / "guarded_run" /
            "jobs" / job / "checkpoint.json"
        )

        new = read_json(new_path)

        inputs.append(new_path)

        require(
            new["status"] == "completed",
            f"Incomplete compact worker: {job}",
        )

        require(
            row_digest(new["row"]) == new["row_sha256"],
            f"Compact checkpoint integrity failure: {job}",
        )

        require(
            new["row"] == general_rows[job],
            f"Resource dataset mismatch: {job}",
        )

        if old_path.exists():
            old = read_json(old_path)
            inputs.append(old_path)
        else:
            old = {"status": "not_started"}

        paired = old["status"] == "completed"

        if paired:
            require(
                row_digest(old["row"]) == old["row_sha256"],
                f"Original checkpoint integrity failure: {job}",
            )

            require(
                old["row"] == new["row"],
                f"Quantum resource difference: {job}",
            )

        old_guard = old.get("guard", {})
        new_guard = new["guard"]

        old_peak = old_guard.get("peak_rss_bytes")
        new_peak = new_guard["peak_rss_bytes"]

        old_time = old_guard.get("elapsed_seconds")
        new_time = new_guard["elapsed_seconds"]

        resource = new["row"]

        rows.append({
            "job_id": job,
            "modulus": resource["modulus"],
            "curve_a": resource["curve_a"],
            "curve_b": resource["curve_b"],
            "architecture": resource["architecture"],
            "inversion_schedule": resource["inversion_schedule"],
            "original_status": old["status"],
            "compact_status": new["status"],
            "resource_record_equal": True if paired else None,
            "original_row_sha256": old.get("row_sha256"),
            "compact_row_sha256": new["row_sha256"],
            "original_elapsed_seconds": old_time,
            "compact_elapsed_seconds": new_time,
            "original_peak_rss_bytes": old_peak,
            "compact_peak_rss_bytes": new_peak,
            "memory_reduction_percent": (
                round(
                    100 * (old_peak - new_peak) / old_peak,
                    6,
                )
                if paired and old_peak and new_peak is not None
                else None
            ),
            "runtime_speedup": (
                round(old_time / new_time, 6)
                if paired and old_time is not None and new_time
                else None
            ),
            "original_reason": old.get("reason"),
        })

    paired_rows = [
        row for row in rows
        if row["resource_record_equal"] is True
    ]

    require(
        len(paired_rows) == 17,
        "Expected 17 verified paired measurements",
    )

    status_counts = dict(Counter(
        row["original_status"]
        for row in rows
    ))

    require(
        status_counts == {
            "completed": 17,
            "aborted_memory_guard": 1,
            "not_started": 2,
        },
        "Unexpected original worker status distribution",
    )

    reductions = [
        row["source_operation_reduction_percent"]
        for row in comparisons
    ]

    qubit_savings = [
        row["qubits_saved"]
        for row in comparisons
    ]

    summary = {
        "original_worker_status_counts": status_counts,
        "compact_completed_workers": len(rows),
        "verified_identical_resource_records": len(paired_rows),
        "resource_configuration_count": len(resources),
        "composition_comparison_count": len(comparisons),
        "compact_total_worker_seconds": sum(
            row["compact_elapsed_seconds"]
            for row in rows
        ),
        "compact_max_observed_peak_rss_bytes": max(
            row["compact_peak_rss_bytes"]
            for row in rows
            if row["compact_peak_rss_bytes"] is not None
        ),
        "source_operation_reduction_percent_range": [
            min(reductions),
            max(reductions),
        ],
        "qubits_saved_range": [
            min(qubit_savings),
            max(qubit_savings),
        ],
    }

    OUTPUT.mkdir(parents=True, exist_ok=True)

    json_path = OUTPUT / "construction_comparisons.json"

    csv_path = OUTPUT / "construction_comparisons.csv"

    summary_path = OUTPUT / "construction_summary.json"

    write_json(json_path, rows)

    write_json(summary_path, summary)

    with csv_path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(rows[0]),
            lineterminator="\n",
        )

        writer.writeheader()
        writer.writerows(rows)

    report_manifest = {
        "schema_version": 1,
        "experiment": "ecc_parameterized_addition_construction",
        "configuration_count": len(rows),
        "paired_comparison_count": len(paired_rows),
        "source_sha256": {
            Path(__file__).name: sha256_file(__file__),
        },
        "input_sha256": {
            str(path.relative_to(ROOT)): sha256_file(path)
            for path in sorted(set(inputs))
        },
        "output_sha256": {
            path.name: sha256_file(path)
            for path in (
                json_path,
                csv_path,
                summary_path,
            )
        },
        "limitations": [
            "Single observed execution per recorded worker",
            "Worker runtime includes measurement overhead",
            "Peak RSS is sampled by the memory guard",
            "Original and compact guard limits may differ",
            "Aborted workers are not completed performance measurements",
            "No speedup calculated for incomplete original workers",
            "Classical construction metrics are not quantum resources",
            "Source resource counts exclude Clifford-T decomposition",
        ],
    }

    write_json(
        OUTPUT / "construction_manifest.json",
        report_manifest,
    )

    print(json.dumps(summary, indent=2))

    print(
        f"PASS: {len(paired_rows)}/17 "
        "identical quantum resource records"
    )

    print(
        f"PASS: {len(rows)}/20 "
        "compact worker measurements"
    )

    print("Output:", OUTPUT)


if __name__ == "__main__":
    main()