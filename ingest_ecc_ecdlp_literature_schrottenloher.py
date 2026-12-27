"""Ingest reviewed aggregate Schrottenloher 2026 resource estimates."""

from __future__ import annotations

import argparse
import hashlib

from dataclasses import asdict
from decimal import Decimal, localcontext
from pathlib import Path

from ecc_ecdlp_literature_registry_v2 import DEFAULT_REGISTRY

from ecc_ecdlp_literature_metrics import ComparisonContext

from ecc_ecdlp_literature_observations import DEFAULT_OBSERVATIONS

from ecc_ecdlp_literature_normalization import normalize_observation

from ecc_ecdlp_literature_ingestion import ingest_observations


SOURCE_ID = "schrottenloher_2026"
EDITION = "2606.02235v1"

SOURCE_URL = f"https://arxiv.org/abs/{EDITION}"
DOCUMENT_URL = "https://arxiv.org/pdf/2606.02235"

REVIEWED_ON = "2026-12-27"

GATE_BASIS_ID = "schrottenloher_2026_ccx_ccz_and"


# Tables 1 and 2: original author configurations only.
#
# Fields:
# scenario, curve, point-addition width, gate exponent,
# full-instance width, full-instance gate exponent.

CONFIGURATIONS = (
    (
        "secp256k1_low_qubits",
        "secp256k1",
        1192,
        "21.19",
        1208,
        "26.11",
    ),
    (
        "secp256k1_low_gates",
        "secp256k1",
        1446,
        "20.83",
        1462,
        "25.78",
    ),
    (
        "generic_prime_low_qubits",
        None,
        1192,
        "21.78",
        1208,
        "26.66",
    ),
    (
        "generic_prime_low_gates",
        None,
        1446,
        "21.42",
        1462,
        "26.33",
    ),
)


def decimal_power_of_two(exponent: str) -> str:
    """Convert a rounded exponent to an approximate decimal value."""

    with localcontext() as context:
        context.prec = 40

        value = Decimal(2) ** Decimal(exponent)

        return format(value, ".3g")


def make_observation(
    *,
    scenario: str,
    curve_id: str | None,
    component: bool,
    metric_id: str,
    value: str,
    original_text: str,
) -> dict:
    stage = "point_addition" if component else "full_ecdlp"

    scenario_id = f"{scenario}_{stage}"

    is_width = metric_id == "logical_qubits"

    context = ComparisonContext(
        metric_id=metric_id,
        definition_id=(
            "schrottenloher_2026_logical_width"
            if is_width
            else "schrottenloher_2026_reported_ccx_ccz_and_count"
        ),
        value_kind="estimate",
        scope=(
            "component"
            if component
            else "single_execution"
        ),
        workload_id="ecdlp",
        field_type="prime",
        field_bits=256 if curve_id == "secp256k1" else None,
        curve_id=curve_id,
        execution_contract_id=None,
        gate_basis_id=GATE_BASIS_ID,
        component_id=(
            "point_addition_core"
            if component
            else None
        ),
        physical_assumption_id=None,
        recovery_model_id=None,
        target_confidence=None,
    )

    assumptions = {
        "architecture_variant": scenario,
        "resource_stage": stage,
        "field_family": (
            "secp256k1"
            if curve_id == "secp256k1"
            else "generic_prime_field"
        ),
        "reported_toffoli_definition": "ccx_ccz_and_combined",
        "independent_qarw_verification": "false",
    }

    if component:
        assumptions["window_overhead_included"] = "false"
    else:
        assumptions["window_overhead_included"] = "true"
        assumptions["execution_count"] = "1"

    notes = [
        "Author-reported logical resource estimate.",
        "The reported Toffoli metric combines CCX, CCZ "
        "and AND operations.",
        "Not independently reproduced by QARW.",
        "No physical resource or certified recovery "
        "probability interpretation is asserted.",
    ]

    if component:
        notes.append(
            "Table 1 excludes additional windowing overhead."
        )
    else:
        notes.append(
            "Table 2 reports estimated whole-instance "
            "resources including windowing overhead."
        )

    if not is_width:
        assumptions["numeric_representation"] = (
            "rounded_base_two_exponent"
        )

        assumptions["decimal_conversion_precision"] = (
            "three_significant_digits"
        )

        notes.append(
            "The original base-two exponent is preserved. "
            "Its decimal representation is approximate."
        )

    if curve_id is None:
        notes.append(
            "Generic prime-field row. No specific curve or "
            "explicit field width is assigned to this row."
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
            "source_unit_label": (
                "qubits"
                if is_width
                else "Toffolis (CCX, CCZ and AND)"
            ),
            "unit": "qubits" if is_width else "gates",
            "relation": "eq" if is_width else "approx",
            "values": [value],
        },
        "evidence": {
            "source_url": SOURCE_URL,
            "locator": (
                "Table 1, p. 3, original author rows."
                if component
                else "Table 2, p. 4, original author rows."
            ),
            "document_url": DOCUMENT_URL,
            "document_sha256": None,
            "review_status": "source_reviewed",
            "reviewed_on": REVIEWED_ON,
        },
        "assumptions": assumptions,
        "notes": notes,
    }


def build_observations() -> list[dict]:
    observations = []

    for (
        scenario,
        curve_id,
        component_width,
        component_exponent,
        full_width,
        full_exponent,
    ) in CONFIGURATIONS:

        stages = (
            (True, component_width, component_exponent),
            (False, full_width, full_exponent),
        )

        for component, width, exponent in stages:
            observations.append(
                make_observation(
                    scenario=scenario,
                    curve_id=curve_id,
                    component=component,
                    metric_id="logical_qubits",
                    value=str(width),
                    original_text=str(width),
                )
            )

            observations.append(
                make_observation(
                    scenario=scenario,
                    curve_id=curve_id,
                    component=component,
                    metric_id="toffoli_count",
                    value=decimal_power_of_two(exponent),
                    original_text=f"2^{exponent}",
                )
            )

    return observations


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
    print("SCHROTTENLOHER 2026 LITERATURE INGESTION")
    print("=" * 72)

    print("Source:", SOURCE_ID)
    print("Edition:", EDITION)
    print("Circuit configurations:", len(CONFIGURATIONS))

    print(
        "Component observations:",
        sum(
            item["context"]["scope"] == "component"
            for item in observations
        ),
    )

    print(
        "Full ECDLP observations:",
        sum(
            item["context"]["scope"] == "single_execution"
            for item in observations
        ),
    )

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
    print("PASS: Schrottenloher 2026 observations ingested.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
