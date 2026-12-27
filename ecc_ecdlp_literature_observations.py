"""Structured, source-linked ECDLP resource observations."""

import argparse
import hashlib
import json
import re
from dataclasses import fields
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

from ecc_ecdlp_literature_metrics import (
    METRIC_DEFINITIONS,
    ComparisonContext,
)

from ecc_ecdlp_literature_registry_v2 import (
    DEFAULT_REGISTRY,
    INPUT_DIRECTORY,
    read_json,
    reject_duplicate_json_keys,
    require,
    require_date,
    require_fields,
    require_text,
    validate_registry_v2,
)


DEFAULT_OBSERVATIONS = (
    INPUT_DIRECTORY / "observations.json"
)


DATASET_FIELDS = {
    "schema_version",
    "dataset_kind",
    "registry_sha256",
    "observations",
}


OBSERVATION_FIELDS = {
    "observation_id",
    "source_id",
    "edition_identifier",
    "scenario_id",
    "context",
    "reported_value",
    "evidence",
    "assumptions",
    "notes",
}


VALUE_FIELDS = {
    "original_text",
    "source_unit_label",
    "unit",
    "relation",
    "values",
}


EVIDENCE_FIELDS = {
    "source_url",
    "locator",
    "document_url",
    "document_sha256",
    "review_status",
    "reviewed_on",
}


CONTEXT_FIELDS = {
    field.name for field in fields(ComparisonContext)
}


RELATIONS_BY_VALUE_KIND = {
    "exact": {"eq"},
    "estimate": {"eq", "approx"},
    "upper_bound": {"lt", "le"},
    "lower_bound": {"gt", "ge"},
    "estimated_upper_bound": {"lt", "le"},
    "estimated_lower_bound": {"gt", "ge"},
    "interval": {
        "closed_interval",
        "open_interval",
        "left_closed_interval",
        "right_closed_interval",
    },
}


COMPATIBLE_UNITS = {
    "qubits": {"qubits"},
    "gates": {"gates"},
    "layers": {"layers"},
    "seconds": {
        "microseconds",
        "milliseconds",
        "seconds",
        "minutes",
        "hours",
        "days",
    },
    "results_per_second": {
        "results_per_second",
        "results_per_minute",
        "results_per_hour",
        "results_per_day",
    },
    "qubit_seconds": {
        "qubit_seconds",
        "qubit_minutes",
        "qubit_hours",
        "qubit_days",
    },
}


DECIMAL_PATTERN = (
    r"(?:\d+(?:\.\d*)?|\.\d+)"
    r"(?:[eE][+-]?\d+)?"
)


def require_identifier(value, label):
    require_text(value, label)

    require(
        re.fullmatch(r"[a-z][a-z0-9_]*", value),
        f"Invalid identifier: {label}",
    )


def parse_decimal(value):
    """Parse an explicit nonnegative decimal without float conversion."""

    require(
        isinstance(value, str)
        and re.fullmatch(DECIMAL_PATTERN, value),
        "Resource value must be a nonnegative decimal string",
    )

    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Invalid decimal resource value") from exc

    require(
        result.is_finite() and result >= 0,
        "Resource value must be finite and nonnegative",
    )

    return result


def registry_snapshot(registry_path=DEFAULT_REGISTRY):
    raw = Path(registry_path).read_bytes()

    registry = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=reject_duplicate_json_keys,
    )

    validate_registry_v2(registry)

    return (
        registry,
        hashlib.sha256(raw).hexdigest(),
    )


def build_empty_dataset(registry_path=DEFAULT_REGISTRY):
    _, registry_hash = registry_snapshot(registry_path)

    return {
        "schema_version": 1,
        "dataset_kind": "published_ecdlp_resource_observations",
        "registry_sha256": registry_hash,
        "observations": [],
    }


def validate_context(context_data):
    require_fields(
        context_data,
        CONTEXT_FIELDS,
        "comparison context",
    )

    for field in ("metric_id", "value_kind"):
        require_text(context_data[field], field)

    if context_data["scope"] is not None:
        require_text(context_data["scope"], "scope")

    require(
        context_data["value_kind"] in RELATIONS_BY_VALUE_KIND,
        "Unsupported observation value kind",
    )

    confidence = context_data["target_confidence"]

    if confidence is not None:
        require(
            type(confidence) in (int, float)
            and 0 < confidence <= 1,
            "Invalid target confidence",
        )

    return ComparisonContext(**context_data)


def validate_reported_value(reported, context):
    require_fields(
        reported,
        VALUE_FIELDS,
        "reported value",
    )

    for field in (
        "original_text",
        "source_unit_label",
        "unit",
        "relation",
    ):
        require_text(reported[field], field)

    definition = METRIC_DEFINITIONS[context.metric_id]

    require(
        reported["unit"] in COMPATIBLE_UNITS[
            definition.canonical_unit
        ],
        "Incompatible resource unit",
    )

    require(
        reported["relation"] in RELATIONS_BY_VALUE_KIND[
            context.value_kind
        ],
        "Resource relation conflicts with value kind",
    )

    values = reported["values"]

    expected_length = (
        2 if context.value_kind == "interval" else 1
    )

    require(
        isinstance(values, list)
        and len(values) == expected_length,
        "Incorrect number of resource values",
    )

    parsed = [parse_decimal(value) for value in values]

    if context.value_kind == "interval":
        require(
            parsed[0] < parsed[1],
            "Resource interval must be strictly ordered",
        )

    if (
        context.value_kind == "exact"
        and context.scope in ("component", "single_execution")
        and definition.canonical_unit in {
            "qubits", "gates", "layers"
        }
    ):
        require(
            parsed[0] == parsed[0].to_integral_value(),
            "Exact resource count must be an integer",
        )


def validate_https_url(url):
    require_text(url, "document URL")

    parsed = urlsplit(url)

    require(
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and parsed.username is None
        and parsed.password is None,
        "Invalid document HTTPS URL",
    )


def validate_evidence(evidence, source):
    require_fields(
        evidence,
        EVIDENCE_FIELDS,
        "source evidence",
    )

    require(
        evidence["source_url"] == source["edition"]["url"],
        "Evidence URL does not match registered edition",
    )

    require_text(evidence["locator"], "evidence locator")

    document_url = evidence["document_url"]
    document_hash = evidence["document_sha256"]

    if document_url is not None:
        validate_https_url(document_url)

    if document_hash is not None:
        require(
            document_url is not None,
            "Document hash requires document URL",
        )

        require(
            isinstance(document_hash, str)
            and re.fullmatch(r"[0-9a-f]{64}", document_hash),
            "Invalid document SHA-256",
        )

    status = evidence["review_status"]

    require(
        status in ("pending", "source_reviewed"),
        "Invalid evidence review status",
    )

    if status == "pending":
        require(
            evidence["reviewed_on"] is None,
            "Pending evidence must not have a review date",
        )
    else:
        reviewed_on = require_date(
            evidence["reviewed_on"],
            "evidence review date",
        )

        revision_date = source["edition"]["revision_date"]

        if revision_date is not None:
            require(
                reviewed_on >= require_date(
                    revision_date,
                    "source revision date",
                ),
                "Evidence review predates source revision",
            )


def validate_observation(observation, sources):
    require_fields(
        observation,
        OBSERVATION_FIELDS,
        "observation",
    )

    for field in (
        "observation_id",
        "source_id",
        "scenario_id",
    ):
        require_identifier(observation[field], field)

    source_id = observation["source_id"]

    require(
        source_id in sources,
        f"Unknown observation source: {source_id}",
    )

    source = sources[source_id]

    require(
        observation["edition_identifier"]
        == source["edition"]["identifier"],
        "Observation edition does not match registered source",
    )

    context = validate_context(observation["context"])

    definition = METRIC_DEFINITIONS[context.metric_id]

    require(
        definition.resource_level in source["resource_levels"],
        "Metric level is not registered for this source",
    )

    validate_reported_value(
        observation["reported_value"],
        context,
    )

    validate_evidence(
        observation["evidence"],
        source,
    )

    assumptions = observation["assumptions"]

    require(
        isinstance(assumptions, dict),
        "Assumptions must be an object",
    )

    for key, value in assumptions.items():
        require_identifier(key, "assumption identifier")

        if value is not None:
            require_text(value, key)

    for key in ("execution_count", "batch_instance_count"):
        value = assumptions.get(key)

        if value is not None:
            require(
                re.fullmatch(r"[1-9]\d*", value),
                f"Invalid positive execution count: {key}",
            )

    notes = observation["notes"]

    require(
        isinstance(notes, list),
        "Observation notes must be a list",
    )

    for note in notes:
        require_text(note, "observation note")


def validate_dataset(dataset, registry_path=DEFAULT_REGISTRY):
    require_fields(
        dataset,
        DATASET_FIELDS,
        "observation dataset",
    )

    require(
        type(dataset["schema_version"]) is int
        and dataset["schema_version"] == 1,
        "Unsupported observation schema version",
    )

    require(
        dataset["dataset_kind"]
        == "published_ecdlp_resource_observations",
        "Invalid observation dataset kind",
    )

    registry, registry_hash = registry_snapshot(registry_path)

    require(
        dataset["registry_sha256"] == registry_hash,
        "Observation registry SHA-256 mismatch",
    )

    sources = {
        source["source_id"]: source
        for source in registry["sources"]
    }

    observations = dataset["observations"]

    require(
        isinstance(observations, list),
        "Invalid observation collection",
    )

    seen_ids = set()
    seen_observations = set()

    for observation in observations:
        validate_observation(observation, sources)

        observation_id = observation["observation_id"]

        require(
            observation_id not in seen_ids,
            "Duplicate observation identifier",
        )

        seen_ids.add(observation_id)

        context = observation["context"]

        semantic_key = (
            observation["source_id"],
            observation["edition_identifier"],
            observation["scenario_id"],
            context["metric_id"],
            context["value_kind"],
            context["scope"],
        )

        require(
            semantic_key not in seen_observations,
            "Duplicate scenario resource observation",
        )

        seen_observations.add(semantic_key)


def load_observations(
    path=DEFAULT_OBSERVATIONS,
    registry_path=DEFAULT_REGISTRY,
):
    dataset = read_json(path)

    validate_dataset(dataset, registry_path)

    return dataset


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate ECDLP literature observations"
    )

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
        "--initialize",
        action="store_true",
        help="Create an empty observation dataset without overwrite",
    )

    args = parser.parse_args(argv)

    if args.initialize:
        dataset = build_empty_dataset(args.registry)
        validate_dataset(dataset, args.registry)

        with args.observations.open(
            "x", encoding="utf-8"
        ) as handle:
            json.dump(
                dataset,
                handle,
                indent=2,
                ensure_ascii=False,
            )
            handle.write("\n")

        print(f"Initialized: {args.observations}")

    dataset = load_observations(
        args.observations,
        args.registry,
    )

    observations = dataset["observations"]

    print("Schema version:", dataset["schema_version"])
    print("Registry SHA-256:", dataset["registry_sha256"])
    print("Observations:", len(observations))
    print(
        "Source-reviewed observations:",
        sum(
            item["evidence"]["review_status"] == "source_reviewed"
            for item in observations
        ),
    )
    print(
        "Pending observations:",
        sum(
            item["evidence"]["review_status"] == "pending"
            for item in observations
        ),
    )
    print(
        "Dataset SHA-256:",
        hashlib.sha256(
            args.observations.read_bytes()
        ).hexdigest(),
    )
    print("PASS: Literature observation dataset validated.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
