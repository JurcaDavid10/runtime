"""Validated, idempotent ingestion of literature observations."""

from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from ecc_ecdlp_literature_observations import (
    DEFAULT_OBSERVATIONS,
    load_observations,
    validate_dataset,
)

from ecc_ecdlp_literature_registry_v2 import (
    DEFAULT_REGISTRY,
    require,
)


def merge_observations(
    dataset,
    incoming,
    registry_path=DEFAULT_REGISTRY,
):
    """Merge a reviewed observation batch without modifying its inputs."""

    validate_dataset(dataset, registry_path)

    require(
        isinstance(incoming, list),
        "Incoming observations must be a list",
    )

    merged = deepcopy(dataset)

    existing = {
        item["observation_id"]: item
        for item in merged["observations"]
    }

    batch_ids = set()
    added = 0
    skipped = 0

    for observation in incoming:
        require(
            isinstance(observation, dict)
            and isinstance(observation.get("observation_id"), str),
            "Incoming observation requires an identifier",
        )

        observation_id = observation["observation_id"]

        require(
            observation_id not in batch_ids,
            f"Duplicate incoming observation: {observation_id}",
        )

        batch_ids.add(observation_id)

        if observation_id in existing:
            require(
                existing[observation_id] == observation,
                f"Conflicting observation: {observation_id}",
            )

            skipped += 1
            continue

        copied = deepcopy(observation)

        merged["observations"].append(copied)
        existing[observation_id] = copied

        added += 1

    validate_dataset(merged, registry_path)

    return merged, added, skipped


def ingest_observations(
    incoming,
    destination=DEFAULT_OBSERVATIONS,
    registry_path=DEFAULT_REGISTRY,
):
    """Validate a batch and atomically update the observation dataset."""

    destination = Path(destination)

    dataset = load_observations(
        destination,
        registry_path,
    )

    merged, added, skipped = merge_observations(
        dataset,
        incoming,
        registry_path,
    )

    if added:
        temporary_path = None

        try:
            with NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=destination.parent,
                suffix=".tmp",
                delete=False,
            ) as handle:
                temporary_path = Path(handle.name)

                json.dump(
                    merged,
                    handle,
                    indent=2,
                    ensure_ascii=False,
                )
                handle.write("\n")

            validate_dataset(
                json.loads(
                    temporary_path.read_text(encoding="utf-8")
                ),
                registry_path,
            )

            os.replace(temporary_path, destination)

        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    verified = load_observations(
        destination,
        registry_path,
    )

    require(
        verified == merged,
        "Persisted observation dataset verification failed",
    )

    return {
        "added": added,
        "skipped": skipped,
        "total": len(verified["observations"]),
    }
