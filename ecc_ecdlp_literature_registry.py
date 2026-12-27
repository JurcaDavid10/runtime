"""Strict metadata registry for external ECDLP research sources."""

import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parent

DEFAULT_REGISTRY = (
    ROOT
    / "research_inputs"
    / "ecdlp_literature"
    / "sources.json"
)

SCHEMA_VERSION = 1

REGISTRY_KIND = "published_literature_metadata"

RESOURCE_LEVELS = frozenset({
    "logical",
    "physical",
})

REGISTRY_FIELDS = frozenset({
    "schema_version",
    "registry_kind",
    "metadata_reviewed_on",
    "sources",
})

SOURCE_FIELDS = frozenset({
    "source_id",
    "title",
    "authors",
    "publication_year",
    "publication_venue",
    "publication_doi",
    "arxiv_version",
    "arxiv_revision_date",
    "source_url",
    "resource_levels",
    "study_scope",
    "quantitative_review_status",
})

SOURCE_ID_PATTERN = re.compile(
    r"^[a-z][a-z0-9_]*$"
)

ARXIV_VERSION_PATTERN = re.compile(
    r"^\d{4}\.\d{4,5}v[1-9]\d*$"
)

DOI_PATTERN = re.compile(
    r"^10\.\d{4,9}/\S+$"
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def require_fields(value, expected, label):

    require(
        isinstance(value, dict),
        f"{label} must be an object",
    )

    actual = set(value)

    require(
        actual == expected,
        f"{label} fields mismatch: "
        f"missing={sorted(expected - actual)}, "
        f"unexpected={sorted(actual - expected)}",
    )


def require_text(value, label):

    require(
        isinstance(value, str)
        and bool(value.strip())
        and value == value.strip(),
        f"{label} must be nonempty trimmed text",
    )

    return value


def require_date(value, label):

    require_text(value, label)

    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(
            f"{label} must be an ISO date"
        ) from exc

    require(
        parsed.isoformat() == value,
        f"{label} must use YYYY-MM-DD",
    )

    return parsed


def require_unique_text_list(value, label):

    require(
        isinstance(value, list) and bool(value),
        f"{label} must be a nonempty list",
    )

    for item in value:
        require_text(item, label)

    require(
        len(value) == len(set(value)),
        f"{label} contains duplicates",
    )

    return value


def reject_duplicate_json_keys(pairs):

    result = {}

    for key, value in pairs:

        require(
            key not in result,
            f"Duplicate JSON key: {key}",
        )

        result[key] = value

    return result


def validate_registry(registry):

    require_fields(
        registry,
        REGISTRY_FIELDS,
        "Registry",
    )

    require(
        type(registry["schema_version"]) is int
        and registry["schema_version"] == SCHEMA_VERSION,
        "Unsupported registry schema version",
    )

    require(
        registry["registry_kind"] == REGISTRY_KIND,
        "Invalid registry kind",
    )

    reviewed_on = require_date(
        registry["metadata_reviewed_on"],
        "metadata_reviewed_on",
    )

    sources = registry["sources"]

    require(
        isinstance(sources, list) and bool(sources),
        "Sources must be a nonempty list",
    )

    source_ids = set()
    dois = set()
    arxiv_ids = set()

    for source in sources:

        require_fields(
            source,
            SOURCE_FIELDS,
            "Source",
        )

        source_id = require_text(
            source["source_id"],
            "source_id",
        )

        require(
            SOURCE_ID_PATTERN.fullmatch(source_id),
            f"Invalid source ID: {source_id}",
        )

        require(
            source_id not in source_ids,
            f"Duplicate source ID: {source_id}",
        )

        source_ids.add(source_id)

        for field in (
            "title",
            "publication_venue",
            "study_scope",
        ):
            require_text(
                source[field],
                f"{source_id}.{field}",
            )

        require_unique_text_list(
            source["authors"],
            f"{source_id}.authors",
        )

        year = source["publication_year"]

        require(
            type(year) is int
            and 1900 <= year <= reviewed_on.year,
            f"Invalid publication year: {source_id}",
        )

        doi = require_text(
            source["publication_doi"],
            f"{source_id}.publication_doi",
        )

        require(
            DOI_PATTERN.fullmatch(doi),
            f"Invalid publication DOI: {source_id}",
        )

        require(
            doi.lower() not in dois,
            f"Duplicate publication DOI: {doi}",
        )

        dois.add(doi.lower())

        version = require_text(
            source["arxiv_version"],
            f"{source_id}.arxiv_version",
        )

        require(
            ARXIV_VERSION_PATTERN.fullmatch(version),
            f"Unpinned or invalid arXiv version: {source_id}",
        )

        arxiv_id = version.rsplit("v", 1)[0]

        require(
            arxiv_id not in arxiv_ids,
            f"Duplicate arXiv paper: {arxiv_id}",
        )

        arxiv_ids.add(arxiv_id)

        revision_date = require_date(
            source["arxiv_revision_date"],
            f"{source_id}.arxiv_revision_date",
        )

        require(
            revision_date <= reviewed_on,
            f"Revision postdates metadata review: {source_id}",
        )

        require(
            source["source_url"]
            == f"https://arxiv.org/abs/{version}",
            f"Source URL does not match pinned revision: {source_id}",
        )

        levels = require_unique_text_list(
            source["resource_levels"],
            f"{source_id}.resource_levels",
        )

        require(
            set(levels) <= RESOURCE_LEVELS,
            f"Unsupported resource level: {source_id}",
        )

        require(
            source["quantitative_review_status"] == "pending",
            f"Unexpected quantitative review status: {source_id}",
        )

    return registry


def load_registry(path=DEFAULT_REGISTRY):

    path = Path(path)

    registry = json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=reject_duplicate_json_keys,
    )

    return validate_registry(registry)


def registry_summary(registry):

    level_counts = Counter(
        level
        for source in registry["sources"]
        for level in source["resource_levels"]
    )

    return {
        "source_count": len(registry["sources"]),
        "resource_level_counts": dict(sorted(
            level_counts.items()
        )),
        "quantitative_review_pending_count": sum(
            source["quantitative_review_status"] == "pending"
            for source in registry["sources"]
        ),
        "metadata_reviewed_on": registry["metadata_reviewed_on"],
    }


def main(argv=None):

    parser = argparse.ArgumentParser(
        description="Validate the ECDLP literature metadata registry."
    )

    parser.add_argument(
        "--registry",
        type=Path,
        default=DEFAULT_REGISTRY,
    )

    args = parser.parse_args(argv)

    try:
        registry = load_registry(args.registry)

        digest = hashlib.sha256(
            args.registry.read_bytes()
        ).hexdigest()

    except (OSError, ValueError, UnicodeError) as exc:
        parser.error(str(exc))

    summary = registry_summary(registry)

    print("Registry:", args.registry)
    print("SHA-256:", digest)
    print("Sources:", summary["source_count"])

    for level, count in summary[
        "resource_level_counts"
    ].items():

        print(f"{level.capitalize()} sources:", count)

    print(
        "Pending quantitative reviews:",
        summary["quantitative_review_pending_count"],
    )

    print(
        "Metadata reviewed on:",
        summary["metadata_reviewed_on"],
    )

    for source in registry["sources"]:

        print(
            f"PASS: {source['source_id']} "
            f"({source['arxiv_version']})"
        )

    print("PASS: Literature metadata registry validated.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
