"""Version-two ECDLP literature source registry."""

import argparse
import hashlib
import json
import re
from datetime import date
from pathlib import Path

from ecc_ecdlp_literature_registry import (
    reject_duplicate_json_keys,
    validate_registry,
)


INPUT_DIRECTORY = (
    Path(__file__).resolve().parent
    / "research_inputs"
    / "ecdlp_literature"
)

DEFAULT_LEGACY = INPUT_DIRECTORY / "sources.json"
DEFAULT_REGISTRY = INPUT_DIRECTORY / "sources_v2.json"

DOI_PATTERN = r"10\.\d{4,9}/[^\s]+"
ARXIV_BASE_PATTERN = r"\d{4}\.\d{4,5}"
ARXIV_VERSION_PATTERN = ARXIV_BASE_PATTERN + r"v[1-9]\d*"

ROOT_FIELDS = {
    "schema_version",
    "registry_kind",
    "metadata_reviewed_on",
    "legacy_registry_sha256",
    "sources",
}

SOURCE_FIELDS = {
    "source_id",
    "title",
    "authors",
    "publication_year",
    "publication_status",
    "publication_venue",
    "publication_doi",
    "edition",
    "resource_levels",
    "study_scope",
    "quantitative_review_status",
    "superseded_arxiv_ids",
}

EDITION_FIELDS = {
    "kind",
    "identifier",
    "revision_date",
    "url",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def require_fields(value, expected, label):
    require(
        isinstance(value, dict) and set(value) == expected,
        f"Invalid fields: {label}",
    )


def require_text(value, label):
    require(
        isinstance(value, str)
        and bool(value)
        and value.strip() == value,
        f"Invalid text: {label}",
    )


def require_date(value, label):
    require_text(value, label)

    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Invalid date: {label}") from exc

    require(
        parsed.isoformat() == value,
        f"Noncanonical date: {label}",
    )

    return parsed


def require_unique_texts(value, label, allow_empty=False):
    require(isinstance(value, list), f"Invalid list: {label}")

    require(
        allow_empty or bool(value),
        f"Empty list: {label}",
    )

    for item in value:
        require_text(item, label)

    require(
        len(set(value)) == len(value),
        f"Duplicate list entry: {label}",
    )


def read_json(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=reject_duplicate_json_keys,
    )


def migrate_legacy_registry(legacy_path=DEFAULT_LEGACY):
    """Build a deterministic v2 representation of the v1 registry."""

    legacy_bytes = Path(legacy_path).read_bytes()

    legacy = json.loads(
        legacy_bytes.decode("utf-8"),
        object_pairs_hook=reject_duplicate_json_keys,
    )

    validate_registry(legacy)

    sources = []

    for source in legacy["sources"]:
        sources.append({
            "source_id": source["source_id"],
            "title": source["title"],
            "authors": source["authors"],
            "publication_year": source["publication_year"],
            "publication_status": "published",
            "publication_venue": source["publication_venue"],
            "publication_doi": source["publication_doi"],
            "edition": {
                "kind": "arxiv",
                "identifier": source["arxiv_version"],
                "revision_date": source["arxiv_revision_date"],
                "url": source["source_url"],
            },
            "resource_levels": source["resource_levels"],
            "study_scope": source["study_scope"],
            "quantitative_review_status": (
                source["quantitative_review_status"]
            ),
            "superseded_arxiv_ids": [],
        })

    return {
        "schema_version": 2,
        "registry_kind": "literature_source_metadata",
        "metadata_reviewed_on": legacy["metadata_reviewed_on"],
        "legacy_registry_sha256": (
            hashlib.sha256(legacy_bytes).hexdigest()
        ),
        "sources": sources,
    }


def validate_source(source, reviewed_on):
    require_fields(source, SOURCE_FIELDS, "source")

    for field in ("source_id", "title", "study_scope"):
        require_text(source[field], field)

    require(
        re.fullmatch(r"[a-z][a-z0-9_]*", source["source_id"]),
        "Invalid source identifier",
    )

    require_unique_texts(source["authors"], "authors")
    require_unique_texts(
        source["resource_levels"], "resource_levels"
    )

    require(
        set(source["resource_levels"]) <= {"logical", "physical"},
        "Invalid resource level",
    )

    year = source["publication_year"]

    require(
        type(year) is int and 1 <= year <= reviewed_on.year,
        "Invalid publication year",
    )

    status = source["publication_status"]
    doi = source["publication_doi"]

    require(
        status in ("published", "preprint"),
        "Invalid publication status",
    )

    if status == "published":
        require_text(source["publication_venue"], "publication_venue")
        require_text(doi, "publication_doi")

        require(
            re.fullmatch(DOI_PATTERN, doi),
            "Malformed publication DOI",
        )
    else:
        require(
            doi is None and source["publication_venue"] is None,
            "Preprint must not claim verified formal publication",
        )

    edition = source["edition"]

    require_fields(edition, EDITION_FIELDS, "edition")
    require_text(edition["identifier"], "edition.identifier")
    require_text(edition["url"], "edition.url")

    identifier = edition["identifier"]

    if edition["kind"] == "arxiv":
        require(
            re.fullmatch(ARXIV_VERSION_PATTERN, identifier),
            "Unpinned arXiv edition",
        )

        revision_date = require_date(
            edition["revision_date"], "edition.revision_date"
        )

        require(
            revision_date <= reviewed_on,
            "Future arXiv revision date",
        )

        require(
            edition["url"] == f"https://arxiv.org/abs/{identifier}",
            "Mismatched arXiv edition URL",
        )

    elif edition["kind"] == "publisher":
        require(
            status == "published",
            "Publisher edition requires publication metadata",
        )

        require(
            identifier == doi,
            "Publisher edition DOI mismatch",
        )

        require(
            edition["url"] == f"https://doi.org/{doi}",
            "Mismatched publisher edition URL",
        )

        require(
            edition["revision_date"] is None,
            "Publisher revision date must be unspecified",
        )

    else:
        raise ValueError("Invalid edition kind")

    require(
        source["quantitative_review_status"] == "pending",
        "Quantitative review not yet supported",
    )

    superseded = source["superseded_arxiv_ids"]

    require_unique_texts(
        superseded, "superseded_arxiv_ids", allow_empty=True
    )

    for identifier in superseded:
        require(
            re.fullmatch(ARXIV_BASE_PATTERN, identifier),
            "Invalid superseded arXiv identifier",
        )


def validate_registry_v2(registry, legacy_path=DEFAULT_LEGACY):
    require_fields(registry, ROOT_FIELDS, "registry")

    require(
        type(registry["schema_version"]) is int
        and registry["schema_version"] == 2,
        "Unsupported schema version",
    )

    require(
        registry["registry_kind"] == "literature_source_metadata",
        "Invalid registry kind",
    )

    reviewed_on = require_date(
        registry["metadata_reviewed_on"], "metadata_reviewed_on"
    )

    baseline = migrate_legacy_registry(legacy_path)

    require(
        registry["legacy_registry_sha256"]
        == baseline["legacy_registry_sha256"],
        "Legacy registry SHA-256 mismatch",
    )

    require(
        reviewed_on >= require_date(
            baseline["metadata_reviewed_on"], "legacy review date"
        ),
        "Registry predates legacy review",
    )

    sources = registry["sources"]

    require(
        isinstance(sources, list) and bool(sources),
        "Invalid source collection",
    )

    source_map = {}
    seen_dois = set()
    seen_arxiv = set()
    seen_superseded = set()

    for source in sources:
        validate_source(source, reviewed_on)

        source_id = source["source_id"]

        require(
            source_id not in source_map,
            "Duplicate source identifier",
        )

        source_map[source_id] = source

        doi = source["publication_doi"]

        if doi is not None:
            normalized_doi = doi.lower()

            require(
                normalized_doi not in seen_dois,
                "Duplicate publication DOI",
            )

            seen_dois.add(normalized_doi)

        edition = source["edition"]

        if edition["kind"] == "arxiv":
            base = edition["identifier"].rsplit("v", 1)[0]

            require(
                base not in seen_arxiv,
                "Duplicate arXiv work",
            )

            seen_arxiv.add(base)

        for base in source["superseded_arxiv_ids"]:
            require(
                base not in seen_superseded,
                "Duplicate superseded arXiv work",
            )

            seen_superseded.add(base)

    require(
        not seen_arxiv.intersection(seen_superseded),
        "Superseded arXiv work registered independently",
    )

    for original in baseline["sources"]:
        source_id = original["source_id"]

        require(
            source_map.get(source_id) == original,
            f"Missing or modified legacy source: {source_id}",
        )


def load_registry_v2(
    path=DEFAULT_REGISTRY,
    legacy_path=DEFAULT_LEGACY,
):
    registry = read_json(path)
    validate_registry_v2(registry, legacy_path)

    return registry


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate the extended ECDLP literature registry"
    )

    parser.add_argument(
        "--registry", type=Path, default=DEFAULT_REGISTRY
    )

    parser.add_argument(
        "--legacy", type=Path, default=DEFAULT_LEGACY
    )

    parser.add_argument(
        "--initialize",
        action="store_true",
        help="Create a migrated registry without overwriting a file",
    )

    args = parser.parse_args(argv)

    if args.initialize:
        migrated = migrate_legacy_registry(args.legacy)
        validate_registry_v2(migrated, args.legacy)

        with args.registry.open("x", encoding="utf-8") as handle:
            json.dump(
                migrated,
                handle,
                indent=2,
                ensure_ascii=False,
            )
            handle.write("\n")

        print(f"Initialized: {args.registry}")

    registry = load_registry_v2(args.registry, args.legacy)
    sources = registry["sources"]

    print("Schema version:", registry["schema_version"])
    print("Sources:", len(sources))
    print(
        "Published sources:",
        sum(s["publication_status"] == "published" for s in sources),
    )
    print(
        "Preprint sources:",
        sum(s["publication_status"] == "preprint" for s in sources),
    )
    print(
        "arXiv editions:",
        sum(s["edition"]["kind"] == "arxiv" for s in sources),
    )
    print(
        "Publisher editions:",
        sum(s["edition"]["kind"] == "publisher" for s in sources),
    )
    print("Legacy SHA-256:", registry["legacy_registry_sha256"])
    print(
        "Registry SHA-256:",
        hashlib.sha256(args.registry.read_bytes()).hexdigest(),
    )

    for source in sources:
        print(
            f"PASS: {source['source_id']} "
            f"({source['edition']['identifier']})"
        )

    print("PASS: Extended literature source registry validated.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
