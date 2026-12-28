"""Publish deterministic consolidated ECDLP scientific report artifacts."""

import argparse
from pathlib import Path

import matplotlib
import numpy

from consolidate_ecc_ecdlp_literature import (
    json_bytes,
    sha256_file,
)

from analyze_ecc_ecdlp_literature_physical import (
    atomic_publish,
    csv_payload,
    digest,
    publish_snapshot,
)

from ecc_ecdlp_literature_reporting import (
    build_consolidated_analysis,
    load_verified_reporting_inputs,
    render_scientific_report,
)

from ecc_ecdlp_literature_visualizations import (
    FIGURE_CAPTIONS,
    build_visualizations,
)


ROOT = Path(__file__).resolve().parent

OUTPUT_DIRECTORY = Path(
    "benchmark_outputs/ecc_ecdlp_literature/scientific_reports"
)

MANIFEST_NAME = "scientific_report_manifest.json"

SOURCE_FILES = (
    "report_ecc_ecdlp_literature.py",
    "ecc_ecdlp_literature_reporting.py",
    "ecc_ecdlp_literature_visualizations.py",
    "analyze_ecc_ecdlp_literature_physical.py",
    "compare_qarw_ecdlp_literature.py",
    "consolidate_ecc_ecdlp_literature.py",
)


def render_full_report(analysis):
    lines = [
        render_scientific_report(analysis),
        "## 8. Scientific visualizations",
        "",
    ]

    for filename, caption in FIGURE_CAPTIONS.items():
        lines.extend([
            f"### {filename.removesuffix('.png').replace('_', ' ').title()}",
            "",
            f"![{caption}]({filename})",
            "",
            caption,
            "",
        ])

    return "\n".join(lines).encode("utf-8")


def build_verified_report():
    inputs = load_verified_reporting_inputs()
    analysis = build_consolidated_analysis(inputs)

    payloads = {}

    for name, rows in sorted(analysis["datasets"].items()):
        payloads[f"{name}.json"] = json_bytes(rows)
        payloads[f"{name}.csv"] = csv_payload(rows)

    payloads["scientific_report_summary.json"] = json_bytes({
        "summary": analysis["summary"],
        "qarw_logical": analysis["qarw_logical"],
        "qarw_physical": analysis["qarw_physical"],
    })

    payloads["consolidated_scientific_report.md"] = (
        render_full_report(analysis)
    )

    visualizations = build_visualizations(analysis)

    if set(visualizations) != set(FIGURE_CAPTIONS):
        raise ValueError("Scientific visualization coverage mismatch")

    payloads.update(visualizations)

    body = {
        "schema_version": 1,
        "report_kind": "consolidated_ecdlp_literature_benchmarking",
        "summary": analysis["summary"],
        "parent_manifests": analysis["parent_manifests"],
        "source_sha256": {
            name: sha256_file(ROOT / name)
            for name in sorted(SOURCE_FILES)
        },
        "visualizations": FIGURE_CAPTIONS,
        "matplotlib_version": matplotlib.__version__,
        "numpy_version": numpy.__version__,
        "output_sha256": {
            name: digest(payload)
            for name, payload in sorted(payloads.items())
        },
    }

    manifest = {
        **body,
        "snapshot_sha256": digest(json_bytes(body)),
    }

    payloads[MANIFEST_NAME] = json_bytes(manifest)

    return payloads, manifest


def publish_report(directory, payloads, verify_only=False):
    directory = Path(directory)

    if verify_only:
        return publish_snapshot(
            directory,
            payloads,
            verify_only=True,
        )

    if directory.exists():
        extra = {
            path.name for path in directory.iterdir()
        } - set(payloads)

        if extra:
            raise ValueError(
                f"Unexpected artifacts: {sorted(extra)}"
            )

    directory.mkdir(parents=True, exist_ok=True)

    names = sorted(
        name for name in payloads
        if name != MANIFEST_NAME
    )

    names.append(MANIFEST_NAME)

    written = 0
    unchanged = 0

    for name in names:
        path = directory / name
        payload = payloads[name]

        if path.is_file() and path.read_bytes() == payload:
            unchanged += 1
        else:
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

    payloads, manifest = build_verified_report()

    publication = publish_report(
        args.output_dir,
        payloads,
        verify_only=args.verify_only,
    )

    print("=" * 70)
    print("CONSOLIDATED ECDLP SCIENTIFIC REPORT")
    print("=" * 70)

    summary = manifest["summary"]

    for key, value in summary.items():
        print(f"{key}: {value}")

    print("Analytical datasets:", len(summary["dataset_counts"]))
    print("Visualizations:", len(manifest["visualizations"]))
    print("Artifacts written:", publication["written"])
    print("Artifacts unchanged:", publication["unchanged"])
    print("Verified output artifacts:", len(payloads))
    print("Snapshot SHA-256:", manifest["snapshot_sha256"])

    print("\nPASS: Consolidated scientific reporting completed.")


if __name__ == "__main__":
    main()
