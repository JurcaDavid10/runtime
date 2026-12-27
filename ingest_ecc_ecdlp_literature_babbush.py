"""Ingest reviewed aggregate resource estimates from Babbush et al. 2026."""

from __future__ import annotations

import argparse
import hashlib
from dataclasses import asdict
from pathlib import Path

from ecc_ecdlp_literature_registry_v2 import DEFAULT_REGISTRY

from ecc_ecdlp_literature_metrics import ComparisonContext

from ecc_ecdlp_literature_observations import DEFAULT_OBSERVATIONS

from ecc_ecdlp_literature_normalization import normalize_observation

from ecc_ecdlp_literature_ingestion import ingest_observations


SOURCE_ID = "babbush_2026"
EDITION = "2603.28846v2"

SOURCE_URL = f"https://arxiv.org/abs/{EDITION}"
DOCUMENT_URL = f"https://arxiv.org/pdf/{EDITION}"

REVIEWED_ON = "2026-12-27"

FIELD_BITS = 256
CURVE_ID = "secp256k1"

PHYSICAL_ASSUMPTION_ID = "babbush_2026_superconducting_surface_code"

VARIANTS = (
    {
        "scenario_id": "low_qubits",
        "logical_qubits_bound": "1200",
        "toffoli_count_bound": "90000000",
        "runtime_minutes": "23",
        "runtime_original_text": "23 minutes",
    },
    {
        "scenario_id": "low_gates",
        "logical_qubits_bound": "1450",
        "toffoli_count_bound": "70000000",
        "runtime_minutes": "18",
        "runtime_original_text": "18 minutes",
    },
)


def build_observation(
    *,
    scenario_id: str,
    metric_id: str,
    definition_id: str,
    value_kind: str,
    relation: str,
    value: str,
    original_text: str,
    unit: str,
    source_unit_label: str,
    locator: str,
    assumptions: dict,
    notes: list[str],
    physical: bool = False,
) -> dict:
    """Construct a source-attributed observation without inferred equivalence."""

    context = ComparisonContext(
        metric_id=metric_id,
        definition_id=definition_id,
        value_kind=value_kind,
        scope="single_execution",
        workload_id="ecdlp",
        field_type="prime",
        field_bits=FIELD_BITS,
        curve_id=CURVE_ID,
        execution_contract_id=None,
        gate_basis_id=(
            None
            if physical
            else "babbush_2026_reported_toffoli_basis"
        ),
        component_id=None,
        physical_assumption_id=(
            PHYSICAL_ASSUMPTION_ID
            if physical
            else None
        ),
        recovery_model_id=None,
        target_confidence=None,
    )

    return {
        "observation_id": (
            f"{SOURCE_ID}_{scenario_id}_{metric_id}"
        ),
        "source_id": SOURCE_ID,
        "edition_identifier": EDITION,
        "scenario_id": scenario_id,
        "context": asdict(context),
        "reported_value": {
            "original_text": original_text,
            "source_unit_label": source_unit_label,
            "unit": unit,
            "relation": relation,
            "values": [value],
        },
        "evidence": {
            "source_url": SOURCE_URL,
            "locator": locator,
            "document_url": DOCUMENT_URL,
            "document_sha256": None,
            "review_status": "source_reviewed",
            "reviewed_on": REVIEWED_ON,
        },
        "assumptions": dict(assumptions),
        "notes": list(notes),
    }


def logical_observations() -> list[dict]:
    observations = []

    for variant in VARIANTS:
        scenario = variant["scenario_id"]

        assumptions = {
            "architecture_variant": scenario,
            "group_order_bits": "256",
            "resource_scope": "single_ecdlp_instance",
            "state_reuse_included": "false",
            "cross_instance_division_batching_included": "false",
            "circuit_disclosure": "implementation_withheld",
            "verification_basis": (
                "author_reported_zero_knowledge_verification"
                "_of_point_addition"
            ),
        }

        notes = [
            "The strict inequality is taken from the revised abstract.",
            "Section III.B presents rounded resource thresholds.",
            "The full ECDLP resource estimate is not an independently "
            "executed or verified QARW circuit.",
            "The source concerns a single ECDLP instance, not a "
            "certified end-to-end recovery probability.",
        ]

        observations.append(
            build_observation(
                scenario_id=scenario,
                metric_id="logical_qubits",
                definition_id="babbush_2026_logical_circuit_width",
                value_kind="estimated_upper_bound",
                relation="lt",
                value=variant["logical_qubits_bound"],
                original_text=(
                    "<" + variant["logical_qubits_bound"]
                ),
                unit="qubits",
                source_unit_label="logical qubits",
                locator=(
                    "Abstract, p. 1; Section III.B, p. 7; "
                    "Figure 1, p. 8."
                ),
                assumptions=assumptions,
                notes=notes,
            )
        )

        observations.append(
            build_observation(
                scenario_id=scenario,
                metric_id="toffoli_count",
                definition_id="babbush_2026_reported_toffoli_count",
                value_kind="estimated_upper_bound",
                relation="lt",
                value=variant["toffoli_count_bound"],
                original_text=(
                    "<90 million"
                    if scenario == "low_qubits"
                    else "<70 million"
                ),
                unit="gates",
                source_unit_label="Toffoli gates",
                locator=(
                    "Abstract, p. 1; Section III.B, p. 7; "
                    "Figure 1, p. 8."
                ),
                assumptions=assumptions,
                notes=notes,
            )
        )

    return observations


def physical_observations() -> list[dict]:
    observations = []

    hardware_assumptions = {
        "hardware_family": "superconducting",
        "physical_error_rate": "0.001",
        "connectivity": "planar_degree_four",
        "error_correction": "surface_code_variants",
        "logical_storage": "dense_surface_code_yokes",
        "resource_scope": "single_ecdlp_instance",
    }

    observations.append(
        build_observation(
            scenario_id="shared_superconducting_footprint",
            metric_id="total_physical_qubits",
            definition_id="babbush_2026_physical_device_footprint",
            value_kind="estimated_upper_bound",
            relation="lt",
            value="500000",
            original_text="fewer than half a million",
            unit="qubits",
            source_unit_label="physical qubits",
            locator="Abstract, p. 1; Section III.B, pp. 7-8.",
            assumptions={
                **hardware_assumptions,
                "architecture_variant": "shared_two_variant_estimate",
            },
            notes=[
                "Shared physical resource projection reported "
                "for the two logical circuit variants.",
                "Not a separately resolved physical footprint "
                "for each variant.",
                "Not an experimentally measured hardware footprint.",
            ],
            physical=True,
        )
    )

    for variant in VARIANTS:
        scenario = variant["scenario_id"]

        observations.append(
            build_observation(
                scenario_id=scenario,
                metric_id="runtime_s",
                definition_id="babbush_2026_full_execution_runtime",
                value_kind="estimate",
                relation="approx",
                value=variant["runtime_minutes"],
                original_text=variant["runtime_original_text"],
                unit="minutes",
                source_unit_label="minutes",
                locator="Section III.B, p. 8.",
                assumptions={
                    **hardware_assumptions,
                    "architecture_variant": scenario,
                    "runtime_model": "reaction_limited",
                    "precomputation_excluded_from_runtime": "false",
                },
                notes=[
                    "Author-reported rounded full-execution estimate.",
                    "Distinct from latency estimates that assume "
                    "a precomputed initial state.",
                    "No end-to-end recovery-confidence certificate "
                    "is established by this observation.",
                    "Not an experimentally measured execution time.",
                ],
                physical=True,
            )
        )

    return observations


def build_observations() -> list[dict]:
    return logical_observations() + physical_observations()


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

    args = parser.parse_args()

    observations = build_observations()

    for item in observations:
        normalize_observation(
            item,
            registry_path=args.registry,
        )

    result = ingest_observations(
        observations,
        destination=args.observations,
        registry_path=args.registry,
    )

    print("=" * 72)
    print("BABBUSH 2026 LITERATURE INGESTION")
    print("=" * 72)

    print("Source:", SOURCE_ID)
    print("Edition:", EDITION)
    print("Curve:", CURVE_ID)
    print("Logical variants:", len(VARIANTS))
    print("Logical observations:", len(logical_observations()))
    print("Physical observations:", len(physical_observations()))
    print("Reviewed observations:", len(observations))

    print("Added:", result["added"])
    print("Skipped:", result["skipped"])
    print("Total observations:", result["total"])

    print(
        "Dataset SHA-256:",
        hashlib.sha256(
            args.observations.read_bytes()
        ).hexdigest(),
    )

    print()
    print("PASS: Babbush 2026 observations ingested.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
