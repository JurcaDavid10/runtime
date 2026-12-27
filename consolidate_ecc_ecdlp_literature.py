"""Generate deterministic, source-linked ECDLP literature exports."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import tempfile

from collections import Counter
from pathlib import Path

from ecc_ecdlp_literature_registry_v2 import (
    DEFAULT_REGISTRY,
    load_registry_v2,
)

from ecc_ecdlp_literature_observations import (
    DEFAULT_OBSERVATIONS,
    load_observations,
)

from ecc_ecdlp_literature_normalization import normalize_observation


DEFAULT_OUTPUT = (
    Path(__file__).resolve().parent
    / "benchmark_outputs"
    / "ecc_ecdlp_literature"
    / "consolidated"
)

SCHEMA_VERSION = 1

PHYSICAL_METRICS = {
    "total_physical_qubits",
    "runtime_s",
    "result_throughput",
    "physical_qubit_seconds",
}

LOGICAL_METRICS = {
    "logical_qubits",
    "t_count",
    "toffoli_count",
    "ccz_count",
    "cnot_count",
    "clifford_count",
    "t_depth",
    "toffoli_depth",
    "circuit_depth",
}

CONTEXT_FIELDS = (
    "definition_id",
    "field_bits",
    "curve_id",
    "execution_contract_id",
    "gate_basis_id",
    "physical_assumption_id",
    "recovery_model_id",
    "target_confidence",
)

IDENTITY_FIELDS = (
    "observation_id",
    "source_id",
    "edition_identifier",
    "scenario_id",
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_bytes(value) -> bytes:
    return (
        json.dumps(
            value,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def compact_json(value) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def sorted_counts(values) -> dict:
    return dict(sorted(Counter(values).items()))


def resource_level(metric_id: str) -> str:
    if metric_id in LOGICAL_METRICS:
        return "logical"

    if metric_id in PHYSICAL_METRICS:
        return "physical"

    raise ValueError(f"Unknown metric resource level: {metric_id}")


def verify_normalized_identity(
    observation: dict,
    normalized: dict,
) -> None:
    for field in IDENTITY_FIELDS:
        if observation[field] != normalized[field]:
            raise ValueError(
                f"Normalized identity mismatch: {field}"
            )

    context = observation["context"]
    reported = observation["reported_value"]

    for field in ("metric_id", "scope", "value_kind"):
        if context[field] != normalized[field]:
            raise ValueError(
                f"Normalized context mismatch: {field}"
            )

    if reported["relation"] != normalized["relation"]:
        raise ValueError("Normalized relation mismatch")

    if reported["unit"] != normalized["original_unit"]:
        raise ValueError("Original unit mismatch")

    if (
        observation["evidence"]["review_status"]
        != normalized["evidence_review_status"]
    ):
        raise ValueError("Evidence review status mismatch")

    if len(reported["values"]) != len(normalized["values"]):
        raise ValueError("Normalized value cardinality mismatch")


def build_source_coverage(
    registry: dict,
    observations: list[dict],
) -> list[dict]:
    coverage = []

    for source in sorted(
        registry["sources"],
        key=lambda item: item["source_id"],
    ):
        source_id = source["source_id"]

        selected = [
            item
            for item in observations
            if item["source_id"] == source_id
        ]

        reviewed = sum(
            item["evidence"]["review_status"] == "source_reviewed"
            for item in selected
        )

        pending = sum(
            item["evidence"]["review_status"] == "pending"
            for item in selected
        )

        if not selected:
            status = "no_observations"
        elif pending:
            status = "contains_pending_observations"
        else:
            status = "all_admitted_observations_reviewed"

        levels = Counter(
            resource_level(item["context"]["metric_id"])
            for item in selected
        )

        coverage.append({
            "source_id": source_id,
            "title": source["title"],
            "publication_year": source["publication_year"],
            "publication_status": source["publication_status"],
            "edition": source["edition"],
            "registered_resource_levels": sorted(
                source["resource_levels"]
            ),
            "registry_quantitative_review_status": (
                source["quantitative_review_status"]
            ),
            "observation_coverage_status": status,
            "observation_count": len(selected),
            "source_reviewed_count": reviewed,
            "pending_count": pending,
            "logical_count": levels["logical"],
            "physical_count": levels["physical"],
            "metric_counts": sorted_counts(
                item["context"]["metric_id"]
                for item in selected
            ),
        })

    if sum(
        item["observation_count"]
        for item in coverage
    ) != len(observations):
        raise ValueError("Source coverage cardinality mismatch")

    return coverage


def build_summary(
    records: list[dict],
    coverage: list[dict],
) -> dict:
    observations = [
        item["observation"]
        for item in records
    ]

    normalized = [
        item["normalized"]
        for item in records
    ]

    fields = Counter(
        (
            item["context"]["field_type"],
            item["context"]["field_bits"],
        )
        for item in observations
    )

    field_width_coverage = [
        {
            "field_type": field_type,
            "field_bits": field_bits,
            "count": count,
        }
        for (field_type, field_bits), count in sorted(
            fields.items(),
            key=lambda entry: (
                str(entry[0][0]),
                entry[0][1] or 0,
            ),
        )
    ]

    source_counts = {
        item["source_id"]: item["observation_count"]
        for item in coverage
    }

    return {
        "registered_sources": len(coverage),
        "represented_sources": sum(
            count > 0
            for count in source_counts.values()
        ),
        "sources_without_observations": [
            source_id
            for source_id, count in source_counts.items()
            if count == 0
        ],
        "total_observations": len(observations),
        "normalized_observations": len(normalized),
        "source_counts": source_counts,
        "resource_level_counts": sorted_counts(
            resource_level(item["context"]["metric_id"])
            for item in observations
        ),
        "metric_counts": sorted_counts(
            item["context"]["metric_id"]
            for item in observations
        ),
        "scope_counts": sorted_counts(
            item["context"]["scope"]
            for item in observations
        ),
        "value_kind_counts": sorted_counts(
            item["context"]["value_kind"]
            for item in observations
        ),
        "relation_counts": sorted_counts(
            item["reported_value"]["relation"]
            for item in observations
        ),
        "field_type_counts": sorted_counts(
            item["context"]["field_type"] or "unspecified"
            for item in observations
        ),
        "field_width_coverage": field_width_coverage,
        "canonical_unit_counts": sorted_counts(
            item["canonical_unit"]
            for item in normalized
        ),
        "evidence_review_counts": sorted_counts(
            item["evidence"]["review_status"]
            for item in observations
        ),
        "null_context_counts": {
            field: sum(
                item["context"].get(field) is None
                for item in observations
            )
            for field in CONTEXT_FIELDS
        },
        "context_null_policy": (
            "Null values may represent unknown or "
            "inapplicable information."
        ),
        "comparison_performed": False,
    }


def build_consolidated_dataset(
    observations_path: Path = DEFAULT_OBSERVATIONS,
    registry_path: Path = DEFAULT_REGISTRY,
) -> dict:
    observations_path = Path(observations_path)
    registry_path = Path(registry_path)

    input_sha256 = {
        "registry": sha256_file(registry_path),
        "observations": sha256_file(observations_path),
    }

    registry = load_registry_v2(registry_path)

    dataset = load_observations(
        observations_path,
        registry_path=registry_path,
    )

    if dataset["registry_sha256"] != input_sha256["registry"]:
        raise ValueError("Dataset registry binding mismatch")

    observations = sorted(
        dataset["observations"],
        key=lambda item: item["observation_id"],
    )

    records = []

    for observation in observations:
        normalized = normalize_observation(
            observation,
            registry_path=registry_path,
        )

        verify_normalized_identity(
            observation,
            normalized,
        )

        records.append({
            "observation": observation,
            "normalized": normalized,
        })

    coverage = build_source_coverage(
        registry,
        observations,
    )

    summary = build_summary(records, coverage)

    if sha256_file(registry_path) != input_sha256["registry"]:
        raise ValueError("Registry changed during consolidation")

    if (
        sha256_file(observations_path)
        != input_sha256["observations"]
    ):
        raise ValueError(
            "Observation dataset changed during consolidation"
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "dataset_kind": "normalized_ecdlp_literature_observations",
        "input_sha256": input_sha256,
        "records": records,
        "source_coverage": coverage,
        "summary_metrics": summary,
    }


OBSERVATION_COLUMNS = (
    "observation_id",
    "source_id",
    "edition_identifier",
    "scenario_id",
    "resource_level",
    "metric_id",
    "field_type",
    "field_bits",
    "curve_id",
    "scope",
    "value_kind",
    "relation",
    "original_text",
    "original_unit",
    "canonical_unit",
    "reported_values_json",
    "normalized_values_json",
    "conversion_factor_json",
    "evidence_review_status",
    "source_url",
    "evidence_locator",
    "context_json",
    "reported_value_json",
    "evidence_json",
    "assumptions_json",
    "notes_json",
)


def observation_csv_row(record: dict) -> dict:
    original = record["observation"]
    normalized = record["normalized"]

    context = original["context"]
    reported = original["reported_value"]
    evidence = original["evidence"]

    return {
        **{
            field: original[field]
            for field in IDENTITY_FIELDS
        },
        "resource_level": resource_level(
            context["metric_id"]
        ),
        "metric_id": context["metric_id"],
        "field_type": context["field_type"],
        "field_bits": context["field_bits"],
        "curve_id": context["curve_id"],
        "scope": context["scope"],
        "value_kind": context["value_kind"],
        "relation": reported["relation"],
        "original_text": reported["original_text"],
        "original_unit": normalized["original_unit"],
        "canonical_unit": normalized["canonical_unit"],
        "reported_values_json": compact_json(
            reported["values"]
        ),
        "normalized_values_json": compact_json(
            normalized["values"]
        ),
        "conversion_factor_json": compact_json(
            normalized["conversion_factor"]
        ),
        "evidence_review_status": evidence["review_status"],
        "source_url": evidence["source_url"],
        "evidence_locator": evidence["locator"],
        "context_json": compact_json(context),
        "reported_value_json": compact_json(reported),
        "evidence_json": compact_json(evidence),
        "assumptions_json": compact_json(
            original["assumptions"]
        ),
        "notes_json": compact_json(original["notes"]),
    }


SOURCE_COLUMNS = (
    "source_id",
    "title",
    "publication_year",
    "publication_status",
    "edition_identifier",
    "registry_quantitative_review_status",
    "observation_coverage_status",
    "observation_count",
    "source_reviewed_count",
    "pending_count",
    "logical_count",
    "physical_count",
    "registered_resource_levels_json",
    "metric_counts_json",
)


def source_csv_row(source: dict) -> dict:
    row = {
        key: source[key]
        for key in SOURCE_COLUMNS
        if key in source
    }

    row["edition_identifier"] = (
        source["edition"]["identifier"]
    )

    row["registered_resource_levels_json"] = compact_json(
        source["registered_resource_levels"]
    )

    row["metric_counts_json"] = compact_json(
        source["metric_counts"]
    )

    return row


def csv_bytes(columns, rows) -> bytes:
    stream = io.StringIO(newline="")

    writer = csv.DictWriter(
        stream,
        fieldnames=columns,
        lineterminator="\n",
    )

    writer.writeheader()
    writer.writerows(rows)

    return stream.getvalue().encode("utf-8")


def artifact_payloads(consolidated: dict) -> dict[str, bytes]:
    common = {
        "schema_version": consolidated["schema_version"],
        "input_sha256": consolidated["input_sha256"],
    }

    records = consolidated["records"]
    coverage = consolidated["source_coverage"]

    return {
        "normalized_observations.json": json_bytes({
            **common,
            "dataset_kind": consolidated["dataset_kind"],
            "records": records,
        }),
        "normalized_observations.csv": csv_bytes(
            OBSERVATION_COLUMNS,
            (
                observation_csv_row(item)
                for item in records
            ),
        ),
        "source_coverage.json": json_bytes({
            **common,
            "sources": coverage,
        }),
        "source_coverage.csv": csv_bytes(
            SOURCE_COLUMNS,
            (
                source_csv_row(item)
                for item in coverage
            ),
        ),
        "summary_metrics.json": json_bytes({
            **common,
            **consolidated["summary_metrics"],
        }),
    }


def atomic_write(path: Path, content: bytes) -> bool:
    if path.exists() and path.read_bytes() == content:
        return False

    temporary = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=path.parent,
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(content)

        os.replace(temporary, path)

    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()

    return True


def publish_artifacts(
    output_dir: Path,
    payloads: dict[str, bytes],
    *,
    verify_only: bool = False,
) -> dict:
    output_dir = Path(output_dir)

    written = 0
    unchanged = 0

    if not verify_only:
        output_dir.mkdir(parents=True, exist_ok=True)

    for name, payload in payloads.items():
        path = output_dir / name

        if verify_only:
            if not path.is_file():
                raise ValueError(f"Missing artifact: {path}")

            if path.read_bytes() != payload:
                raise ValueError(f"Artifact mismatch: {path}")

            unchanged += 1

        elif atomic_write(path, payload):
            written += 1

        else:
            unchanged += 1

    return {
        "written": written,
        "unchanged": unchanged,
    }



MANIFEST_FILENAME = "consolidation_manifest.json"

CONSOLIDATION_ARTIFACT_NAMES = {
    "normalized_observations.json",
    "normalized_observations.csv",
    "source_coverage.json",
    "source_coverage.csv",
    "summary_metrics.json",
}

IMPLEMENTATION_FILES = (
    "consolidate_ecc_ecdlp_literature.py",
    "ecc_ecdlp_literature_registry.py",
    "ecc_ecdlp_literature_registry_v2.py",
    "ecc_ecdlp_literature_metrics.py",
    "ecc_ecdlp_literature_observations.py",
    "ecc_ecdlp_literature_normalization.py",
)


def build_consolidation_manifest(
    consolidated: dict,
    payloads: dict[str, bytes],
    *,
    registry_path: Path = DEFAULT_REGISTRY,
    observations_path: Path = DEFAULT_OBSERVATIONS,
) -> dict:
    if set(payloads) != CONSOLIDATION_ARTIFACT_NAMES:
        raise ValueError("Unexpected consolidation artifact set")

    root = Path(__file__).resolve().parent

    legacy_registry_path = (
        Path(DEFAULT_REGISTRY).with_name("sources.json")
    )

    input_sha256 = {
        "registry": sha256_file(Path(registry_path)),
        "observations": sha256_file(Path(observations_path)),
    }

    if input_sha256 != consolidated["input_sha256"]:
        raise ValueError("Consolidation inputs have changed")

    summary = consolidated["summary_metrics"]

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "manifest_kind": "ecdlp_literature_consolidation",
        "dataset_kind": consolidated["dataset_kind"],
        "input_sha256": {
            **input_sha256,
            "legacy_registry": sha256_file(legacy_registry_path),
        },
        "implementation_sha256": {
            name: sha256_file(root / name)
            for name in sorted(IMPLEMENTATION_FILES)
        },
        "output_sha256": {
            name: hashlib.sha256(payload).hexdigest()
            for name, payload in sorted(payloads.items())
        },
        "output_bytes": {
            name: len(payload)
            for name, payload in sorted(payloads.items())
        },
        "coverage": {
            "registered_sources": summary["registered_sources"],
            "represented_sources": summary["represented_sources"],
            "total_observations": summary["total_observations"],
            "normalized_observations": (
                summary["normalized_observations"]
            ),
            "resource_level_counts": summary["resource_level_counts"],
            "sources_without_observations": (
                summary["sources_without_observations"]
            ),
        },
    }

    manifest["snapshot_sha256"] = hashlib.sha256(
        json_bytes(manifest)
    ).hexdigest()

    return manifest


def build_snapshot_payloads(
    consolidated: dict,
    *,
    registry_path: Path = DEFAULT_REGISTRY,
    observations_path: Path = DEFAULT_OBSERVATIONS,
) -> dict[str, bytes]:
    payloads = artifact_payloads(consolidated)

    manifest = build_consolidation_manifest(
        consolidated,
        payloads,
        registry_path=registry_path,
        observations_path=observations_path,
    )

    # The manifest is published last.
    return {
        **payloads,
        MANIFEST_FILENAME: json_bytes(manifest),
    }


def verify_snapshot(output_dir: Path) -> dict:
    """Verify a saved snapshot without modifying its contents."""

    output_dir = Path(output_dir)

    manifest_path = output_dir / MANIFEST_FILENAME

    if not manifest_path.is_file():
        raise ValueError("Missing consolidation manifest")

    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)

    if json_bytes(manifest) != raw:
        raise ValueError("Noncanonical consolidation manifest")

    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported consolidation manifest schema")

    if manifest.get("manifest_kind") != (
        "ecdlp_literature_consolidation"
    ):
        raise ValueError("Invalid consolidation manifest kind")

    hashes = manifest["output_sha256"]
    sizes = manifest["output_bytes"]

    if set(hashes) != CONSOLIDATION_ARTIFACT_NAMES:
        raise ValueError("Unexpected manifest artifact set")

    if set(sizes) != CONSOLIDATION_ARTIFACT_NAMES:
        raise ValueError("Unexpected manifest artifact size set")

    unsigned = dict(manifest)

    expected_snapshot = unsigned.pop("snapshot_sha256")

    actual_snapshot = hashlib.sha256(
        json_bytes(unsigned)
    ).hexdigest()

    if expected_snapshot != actual_snapshot:
        raise ValueError("Snapshot SHA-256 mismatch")

    for name in sorted(CONSOLIDATION_ARTIFACT_NAMES):
        artifact = output_dir / name

        if not artifact.is_file():
            raise ValueError(f"Missing artifact: {name}")

        if sha256_file(artifact) != hashes[name]:
            raise ValueError(f"Artifact SHA-256 mismatch: {name}")

        if artifact.stat().st_size != sizes[name]:
            raise ValueError(f"Artifact size mismatch: {name}")

    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--observations",
        type=Path,
        default=DEFAULT_OBSERVATIONS,
    )

    parser.add_argument(
        "--registry",
        type=Path,
        default=DEFAULT_REGISTRY,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    parser.add_argument(
        "--verify-only",
        action="store_true",
    )

    args = parser.parse_args()

    consolidated = build_consolidated_dataset(
        args.observations,
        args.registry,
    )

    payloads = build_snapshot_payloads(
        consolidated,
        registry_path=args.registry,
        observations_path=args.observations,
    )

    result = publish_artifacts(
        args.output_dir,
        payloads,
        verify_only=args.verify_only,
    )

    manifest = verify_snapshot(args.output_dir)

    summary = consolidated["summary_metrics"]

    print("=" * 72)
    print("CONSOLIDATED ECDLP LITERATURE DATASET")
    print("=" * 72)

    print("Registered sources:", summary["registered_sources"])
    print("Represented sources:", summary["represented_sources"])
    print("Normalized observations:", summary["normalized_observations"])

    print(
        "Logical observations:",
        summary["resource_level_counts"].get("logical", 0),
    )

    print(
        "Physical observations:",
        summary["resource_level_counts"].get("physical", 0),
    )

    print(
        "Sources without observations:",
        summary["sources_without_observations"],
    )

    print("Output directory:", args.output_dir)

    print("Artifacts written:", result["written"])
    print("Artifacts unchanged:", result["unchanged"])

    print("Snapshot SHA-256:", manifest["snapshot_sha256"])
    print("Verified snapshot artifacts:", len(manifest["output_sha256"]))

    print("\nARTIFACT SHA-256")

    for name, content in payloads.items():
        print(f"{name}: {hashlib.sha256(content).hexdigest()}")

    print()
    print("PASS: Deterministic literature consolidation completed.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
