"""Reproducible physical ECDLP literature benchmarking artifacts."""

import argparse
import csv
import hashlib
import io
import json
import math
import os
import tempfile
from fractions import Fraction
from pathlib import Path

from consolidate_ecc_ecdlp_literature import (
    json_bytes,
    sha256_file,
)

from compare_qarw_ecdlp_literature import (
    verify_qarw_output_manifest,
)

from compare_qarw_ecdlp_physical_literature import (
    build_comparison,
    load_verified_physical_inputs,
)

from ecc_ecdlp_literature_physical import (
    build_physical_profiles,
    build_physical_pairwise_analysis,
    build_physical_summary,
)


ROOT = Path(__file__).resolve().parent

OUTPUT_DIRECTORY = Path(
    "benchmark_outputs/ecc_ecdlp_literature/physical_comparison"
)

LOGICAL_DIRECTORY = Path(
    "benchmark_outputs/ecc_ecdlp_literature/qarw_comparison"
)

MANIFEST_NAME = "physical_comparison_manifest.json"

SOURCE_FILES = (
    "analyze_ecc_ecdlp_literature_physical.py",
    "ecc_ecdlp_literature_physical.py",
    "compare_qarw_ecdlp_physical_literature.py",
    "compare_qarw_ecdlp_literature.py",
    "consolidate_ecc_ecdlp_literature.py",
    "ecc_ecdlp_literature_metrics.py",
    "ecc_ecdlp_literature_observations.py",
    "ecc_ecdlp_literature_normalization.py",
)


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def csv_value(value):
    if isinstance(value, (dict, list, bool)) or value is None:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
        )

    return value


def csv_payload(rows, excluded_fields=()):
    columns = sorted({
        key
        for row in rows
        for key in row
        if key not in excluded_fields
    })

    stream = io.StringIO(newline="")

    writer = csv.DictWriter(
        stream,
        fieldnames=columns,
        lineterminator="\n",
    )

    writer.writeheader()

    for row in rows:
        writer.writerow({
            key: csv_value(row.get(key))
            for key in columns
        })

    return stream.getvalue().encode("utf-8")


def validate_confidence_accounting(records, confidence):
    """Check declared repeated-execution confidence arithmetic."""
    target_log_failure = math.log1p(-confidence)

    verified = 0

    for record in records:
        probability = record[
            "physical_recovery_probability_lower_bound"
        ]

        shots = record[
            "physical_shots_99_percent_upper_bound"
        ]

        if shots is None:
            continue

        if probability <= 0 or probability > 1:
            raise ValueError(
                "Invalid recovery probability for finite shot bound"
            )

        if probability < 1:
            log_failure = shots * math.log1p(-probability)

            if log_failure > target_log_failure + 1e-12:
                raise ValueError(
                    "Recovery shot bound fails confidence accounting"
                )

        verified += 1

    return verified


def format_number(value):
    if value is None:
        return "Unavailable"

    return f"{value:,.6g}"


def render_report(
    physical_summary,
    comparison,
    contrasts,
    records,
):
    qarw = comparison["qarw"]

    observations = {
        row["normalized"]["observation_id"]: row
        for row in records
    }

    lines = [
        "# Physical ECDLP Literature Benchmarking",
        "",
        "## Scope and evidence",
        "",
        "This analysis compares published physical resource estimates "
        "with independently developed QARW reference resource models.",
        "",
        "The QARW results describe toy prime-field workloads under a "
        "serial surface-code scenario. They are modeled resource "
        "estimates, not physical hardware measurements.",
        "",
        "## Published physical resource coverage",
        "",
        "| Source | Observations | Scenarios | Comparison status |",
        "|---|---:|---:|---|",
    ]

    for row in comparison["source_comparisons"]:
        lines.append(
            f"| {row['source_id']} "
            f"| {row['observation_count']} "
            f"| {row['scenario_count']} "
            f"| {row['comparison_status']} |"
        )

    lines.extend([
        "",
        "## Physical comparison restrictions",
        "",
        f"- Physical observations: "
        f"{physical_summary['physical_observation_count']}",
        f"- Physical profiles: "
        f"{physical_summary['physical_profile_count']}",
        f"- Same-metric pairwise assessments: "
        f"{physical_summary['pairwise_assessment_count']}",
        f"- Authorized within-source numerical contrasts: "
        f"{physical_summary['numerical_comparison_count']}",
        "- Cross-source rankings: none.",
        "- Production-scale extrapolations: none.",
        "",
        "## Controlled published hardware contrasts",
        "",
        "Ratios below describe reported approximate point estimates "
        "under explicitly matched source-specific inputs. "
        "They are not exact physical measurements.",
        "",
        "| Changed dimension | Left reported value | "
        "Right reported value | Right/left ratio |",
        "|---|---:|---:|---:|",
    ])

    for row in contrasts:
        left = observations[row["left_observation_id"]]
        right = observations[row["right_observation_id"]]

        ratio_data = row["right_over_left_reported_ratio"]

        ratio = Fraction(
            int(ratio_data["numerator"]),
            int(ratio_data["denominator"]),
        )

        left_value = left["observation"][
            "reported_value"
        ]["original_text"]

        right_value = right["observation"][
            "reported_value"
        ]["original_text"]

        lines.append(
            f"| {row['comparison_dimension']} "
            f"| {left_value} "
            f"| {right_value} "
            f"| {float(ratio):.6g} |"
        )

    lines.extend([
        "",
        "## QARW physical reference dataset",
        "",
        f"- Model: `{qarw['physical_model']}`.",
        f"- Full-width reference configurations: "
        f"{qarw['reference_configuration_count']}.",
        f"- Finite recovery cost bounds: "
        f"{qarw['finite_recovery_bound_count']}.",
        f"- Recovery confidence target: "
        f"{qarw['target_recovery_confidence']:.0%}.",
        f"- Field widths: {qarw['field_bits']}.",
        f"- Reference scenarios: {qarw['scenario_counts']}.",
        "",
        "### Single modeled execution",
        "",
        "| Resource | Minimum | Median | Maximum |",
        "|---|---:|---:|---:|",
    ])

    for metric, values in qarw[
        "execution_resource_ranges"
    ].items():
        lines.append(
            f"| `{metric}` "
            f"| {format_number(values['minimum'])} "
            f"| {format_number(values['median'])} "
            f"| {format_number(values['maximum'])} |"
        )

    lines.extend([
        "",
        "### Conservative recovery cost bounds",
        "",
        "| Resource | Minimum | Median | Maximum |",
        "|---|---:|---:|---:|",
    ])

    for metric, values in qarw[
        "recovery_resource_ranges"
    ].items():
        lines.append(
            f"| `{metric}` "
            f"| {format_number(values['minimum'])} "
            f"| {format_number(values['median'])} "
            f"| {format_number(values['maximum'])} |"
        )

    lines.extend([
        "",
        "The recovery bounds are conditional on the adopted "
        "probability and repeated-execution model.",
        "",
        "## Methodological conclusions",
        "",
        "QARW and the published literature use different workload "
        "domains, hardware models, scheduling assumptions and "
        "recovery semantics.",
        "",
        "Single-execution runtime, amortized runtime, maximum "
        "runtime constraints and confidence-adjusted recovery "
        "costs must not be interpreted interchangeably.",
        "",
        "All QARW-to-literature source comparisons remain contextual. "
        "The analysis establishes methodological relevance without "
        "claiming reproduction of cryptographic-scale attack costs.",
        "",
    ])

    return "\n".join(lines).encode("utf-8")


def build_verified_snapshot():
    inputs = load_verified_physical_inputs()

    comparison = build_comparison(inputs)

    records = inputs["literature_records"]

    profiles = build_physical_profiles(records)
    pairs = build_physical_pairwise_analysis(records)

    contrasts = [
        row for row in pairs
        if row["numerical_comparison_performed"]
    ]

    physical_summary = build_physical_summary(
        records,
        profiles,
        pairs,
    )

    confidence_checks = validate_confidence_accounting(
        inputs["qarw_records"],
        comparison["qarw"]["target_recovery_confidence"],
    )

    if confidence_checks != comparison["qarw"][
        "finite_recovery_bound_count"
    ]:
        raise ValueError("Recovery confidence coverage mismatch")

    summary = {
        "physical_literature": physical_summary,
        "qarw_comparison": comparison["summary"],
        "verified_recovery_confidence_records": confidence_checks,
    }

    datasets = {
        "physical_profiles": profiles,
        "physical_pairwise_assessments": pairs,
        "controlled_physical_contrasts": contrasts,
        "qarw_physical_source_comparisons": (
            comparison["source_comparisons"]
        ),
    }

    payloads = {}

    for name, rows in sorted(datasets.items()):
        payloads[f"{name}.json"] = json_bytes(rows)

        excluded = (
            ("observations",)
            if name == "physical_profiles"
            else ()
        )

        payloads[f"{name}.csv"] = csv_payload(
            rows,
            excluded_fields=excluded,
        )

    payloads["qarw_physical_summary.json"] = json_bytes(
        comparison["qarw"]
    )

    payloads["physical_comparison_summary.json"] = json_bytes(
        summary
    )

    payloads["physical_literature_report.md"] = render_report(
        physical_summary,
        comparison,
        contrasts,
        records,
    )

    logical_manifest = verify_qarw_output_manifest(
        LOGICAL_DIRECTORY,
        {
            "comparison_summary.json",
            "methodology_comparison.json",
        },
    )

    manifest_body = {
        "schema_version": 1,
        "dataset_kind": "ecdlp_physical_literature_comparison",
        "dataset_counts": {
            name: len(rows)
            for name, rows in sorted(datasets.items())
        },
        "summary": summary,
        "source_sha256": {
            filename: sha256_file(ROOT / filename)
            for filename in sorted(SOURCE_FILES)
        },
        "parent_manifests": {
            **inputs["verified_manifests"],
            "qarw_logical_literature_comparison": logical_manifest,
        },
        "output_sha256": {
            filename: digest(payload)
            for filename, payload in sorted(payloads.items())
        },
    }

    manifest = {
        **manifest_body,
        "snapshot_sha256": digest(
            json_bytes(manifest_body)
        ),
    }

    payloads[MANIFEST_NAME] = json_bytes(manifest)

    return payloads, manifest


def atomic_publish(path, payload):
    temporary = None

    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent,
            prefix=".physical-artifact-",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(payload)

        os.replace(temporary, path)

    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def publish_snapshot(directory, payloads, verify_only=False):
    directory = Path(directory)

    if directory.exists():
        unexpected = {
            path.name
            for path in directory.iterdir()
        } - set(payloads)

        if unexpected:
            raise ValueError(
                f"Unexpected artifacts: {sorted(unexpected)}"
            )

    if verify_only:
        for name, payload in sorted(payloads.items()):
            path = directory / name

            if (
                not path.is_file()
                or path.read_bytes() != payload
            ):
                raise ValueError(
                    f"Artifact mismatch: {name}"
                )

        return {
            "written": 0,
            "unchanged": len(payloads),
        }

    directory.mkdir(parents=True, exist_ok=True)

    written = 0
    unchanged = 0

    # Publish the manifest last.
    names = sorted(
        name for name in payloads
        if name != MANIFEST_NAME
    )

    if MANIFEST_NAME in payloads:
        names.append(MANIFEST_NAME)

    for name in names:
        path = directory / name
        payload = payloads[name]

        if (
            path.is_file()
            and path.read_bytes() == payload
        ):
            unchanged += 1
            continue

        atomic_publish(path, payload)
        written += 1

    return {
        "written": written,
        "unchanged": unchanged,
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIRECTORY,
    )

    parser.add_argument(
        "--verify-only",
        action="store_true",
    )

    args = parser.parse_args()

    payloads, manifest = build_verified_snapshot()

    publication = publish_snapshot(
        args.output_dir,
        payloads,
        verify_only=args.verify_only,
    )

    print("=" * 70)
    print("ECDLP PHYSICAL LITERATURE BENCHMARKING")
    print("=" * 70)

    print(json.dumps(manifest["summary"], indent=2))

    print("Artifacts written:", publication["written"])
    print("Artifacts unchanged:", publication["unchanged"])
    print("Verified output artifacts:", len(payloads))
    print("Snapshot SHA-256:", manifest["snapshot_sha256"])
    print("\nPASS: Physical literature benchmarking completed.")


if __name__ == "__main__":
    main()
