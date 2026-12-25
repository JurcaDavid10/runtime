"""Prepare integrity-checked ECDLP logical inputs for physical estimation."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path


DEFAULT_INPUT = Path(
    "benchmark_outputs/ecc_ecdlp/end_to_end_resources"
)

DEFAULT_OUTPUT = Path(
    "benchmark_outputs/ecc_ecdlp/physical_resources/logical_inputs"
)

STAGE = "ecdlp_physical_input_validation"
SOURCE_STAGE = "end_to_end_resource_composition"

IDENTITY_FIELDS = (
    "operation",
    "field_modulus",
    "curve_order",
    "base_g",
    "base_q",
    "point_bits",
)

RESOURCE_FIELDS = (
    "logical_qubits",
    "t_count",
    "t_depth_lower_bound",
    "t_depth_upper_bound",
    "clifford_count",
    "magic_states",
)

REQUIRED_FIELDS = {
    *IDENTITY_FIELDS,
    *RESOURCE_FIELDS,
    "job_id",
    "architecture",
    "k_bits",
    "ell_bits",
    "total_scalar_bits",
    "mcx_policy",
    "epsilon_per_rotation",
    "status",
    "missing_denominators",
    "count_method",
    "depth_method",
    "full_circuit_constructed",
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def validate_row(raw, manifest):
    if not isinstance(raw, dict):
        raise ValueError("Logical configuration must be an object")

    missing = REQUIRED_FIELDS - raw.keys()

    if missing:
        raise ValueError(f"Missing logical fields: {sorted(missing)}")

    job = raw["job_id"]

    def require(condition, message):
        if not condition:
            raise ValueError(f"{job}: {message}")

    require(
        isinstance(job, str) and bool(job),
        "invalid job_id",
    )

    for key in IDENTITY_FIELDS:
        require(
            raw[key] == manifest[key],
            f"source identity mismatch: {key}",
        )

    require(
        raw["architecture"] in ("baseline", "optimized_rccx"),
        "invalid architecture",
    )

    require(
        raw["mcx_policy"] in ("ccx_chain", "rccx_chain"),
        "invalid MCX policy",
    )

    require(
        all(
            type(raw[key]) is int and raw[key] > 0
            for key in (
                "k_bits",
                "ell_bits",
                "total_scalar_bits",
            )
        ),
        "invalid scalar widths",
    )

    require(
        raw["total_scalar_bits"]
        == raw["k_bits"] + raw["ell_bits"],
        "inconsistent scalar widths",
    )

    epsilon = raw["epsilon_per_rotation"]

    require(
        type(epsilon) in (float, int)
        and math.isfinite(epsilon)
        and 0 < epsilon < 1,
        "invalid rotation precision",
    )

    require(
        raw["count_method"]
        == "validated_component_composition",
        "unsupported count method",
    )

    require(
        raw["depth_method"] == "maximum_and_sum_bounds",
        "unsupported depth method",
    )

    require(
        raw["full_circuit_constructed"] is False,
        "unexpected full-circuit provenance",
    )

    denominators = raw["missing_denominators"]

    require(
        isinstance(denominators, list)
        and all(
            type(d) is int and d > 0
            for d in denominators
        ),
        "invalid missing denominators",
    )

    status = raw["status"]

    if status == "validated":
        require(
            not denominators,
            "validated row has missing denominators",
        )

        require(
            all(
                type(raw[key]) is int and raw[key] >= 0
                for key in RESOURCE_FIELDS
            ),
            "invalid validated resource counts",
        )

        require(
            raw["logical_qubits"] > 0,
            "invalid logical qubit count",
        )

        t = raw["t_count"]

        lo = raw["t_depth_lower_bound"]
        hi = raw["t_depth_upper_bound"]

        require(
            0 <= lo <= hi <= t
            and (t == 0 or lo > 0),
            "invalid T-depth bounds",
        )

        require(
            raw["magic_states"] == t,
            "inconsistent magic-state demand",
        )

        readiness = "READY"
        reason = ""

    elif status == "unmet_precision":
        require(
            bool(denominators),
            "unmet precision lacks missing denominators",
        )

        require(
            raw["t_count"] is None,
            "unmet precision contains a total T-count",
        )

        readiness = "UNAVAILABLE"
        reason = "unmet_rotation_precision"

    else:
        raise ValueError(
            f"{job}: unsupported logical status {status!r}"
        )

    row = dict(raw)

    row["logical_status"] = row.pop("status")
    row["physical_input_status"] = readiness
    row["physical_input_reason"] = reason

    return row


def load_logical_dataset(input_dir):
    input_dir = Path(input_dir)

    manifest_bytes = (
        input_dir / "experiment_manifest.json"
    ).read_bytes()

    manifest = json.loads(manifest_bytes)

    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != 1
        or manifest.get("stage") != SOURCE_STAGE
        or manifest.get("operation") != "ecdlp_mod17"
        or manifest.get("full_arithmetic_circuit_constructed")
        is not False
        or any(
            key not in manifest
            for key in IDENTITY_FIELDS
        )
    ):
        raise ValueError(
            "Unsupported ECDLP logical source manifest"
        )

    source_hashes = {
        "experiment_manifest.json": sha256(manifest_bytes)
    }

    verified = {}

    for name in (
        "logical_resources.json",
        "logical_resources.csv",
    ):
        content = (input_dir / name).read_bytes()
        digest = sha256(content)

        if (
            manifest.get("output_sha256", {}).get(name)
            != digest
        ):
            raise ValueError(f"SHA-256 mismatch: {name}")

        source_hashes[name] = digest
        verified[name] = content

    records = json.loads(
        verified["logical_resources.json"]
    )

    if not isinstance(records, list) or not records:
        raise ValueError(
            "Expected a nonempty logical resource list"
        )

    if len(records) != manifest.get("logical_configurations"):
        raise ValueError(
            "Logical configuration count mismatch"
        )

    rows = [
        validate_row(raw, manifest)
        for raw in records
    ]

    ids = [row["job_id"] for row in rows]

    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate logical job_id")

    statuses = dict(
        Counter(row["logical_status"] for row in rows)
    )

    if statuses != manifest.get("logical_status_counts"):
        raise ValueError("Logical status counts mismatch")

    return (
        sorted(rows, key=lambda row: row["job_id"]),
        source_hashes,
    )


def write_json(path, value):
    path.write_text(
        json.dumps(
            value,
            indent=2,
            allow_nan=False,
            sort_keys=True,
        ) + "\n",
        encoding="utf-8",
    )


def write_inputs(rows, source_hashes, output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / "physical_inputs.json"
    csv_path = output_dir / "physical_inputs.csv"

    write_json(json_path, rows)

    fields = list(
        dict.fromkeys(
            key for row in rows for key in row
        )
    )

    with csv_path.open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
            lineterminator="\n",
        )

        writer.writeheader()

        for row in rows:
            writer.writerow({
                key: json.dumps(
                    value,
                    sort_keys=True,
                    allow_nan=False,
                )
                if isinstance(value, (list, dict))
                else value
                for key, value in row.items()
            })

    manifest = {
        "schema_version": 1,
        "stage": STAGE,
        "source_stage": SOURCE_STAGE,
        "source_sha256": dict(source_hashes),
        "logical_configurations": len(rows),
        "logical_status_counts": dict(
            Counter(
                r["logical_status"] for r in rows
            )
        ),
        "physical_input_status_counts": dict(
            Counter(
                r["physical_input_status"] for r in rows
            )
        ),
        "output_sha256": {
            path.name: sha256(path.read_bytes())
            for path in (json_path, csv_path)
        },
        "limitations": [
            "Logical resources are validated component compositions, not a fully constructed circuit.",
            "Unmet rotation precision is retained as unavailable, not physical infeasibility.",
            "No physical resource estimation is performed in this stage.",
        ],
    }

    write_json(
        output_dir / "experiment_manifest.json",
        manifest,
    )

    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--input-dir",
        type=Path,
        default=DEFAULT_INPUT,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    args = parser.parse_args(argv)

    if args.input_dir.resolve() == args.output_dir.resolve():
        parser.error(
            "Input and output directories must differ"
        )

    try:
        rows, hashes = load_logical_dataset(args.input_dir)

        manifest = write_inputs(
            rows,
            hashes,
            args.output_dir,
        )

    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")

    print("QARW ECDLP PHYSICAL INPUT VALIDATION")
    print(f"Logical configurations: {len(rows)}")

    counts = manifest["physical_input_status_counts"]

    print(f"Ready: {counts.get('READY', 0)}")
    print(f"Unavailable: {counts.get('UNAVAILABLE', 0)}")

    print(f"Saved: {args.output_dir.resolve()}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
