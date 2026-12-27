"""Ingest reviewed aggregate resource estimates from Luo et al. 2026."""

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


SOURCE_ID = "luo_2026"
EDITION = "2607.13816v3"

SOURCE_URL = f"https://arxiv.org/abs/{EDITION}"
DOCUMENT_URL = "https://arxiv.org/pdf/2607.13816"

SUPERSEDED_EDITION = "2604.02311"

REVIEWED_ON = "2026-12-27"

SCENARIO_ID = "secp256k1_space_optimized"

GATE_BASIS_ID = "luo_2026_ccx_cx_x"

LOGICAL_QUBITS = "835"
TOFFOLI_EXPONENT = "30.88"


def decimal_power_of_two(exponent: str) -> str:
    """Represent a rounded base-two exponent approximately in decimal."""

    with localcontext() as context:
        context.prec = 40

        value = Decimal(2) ** Decimal(exponent)

        return format(value, ".3g")


def make_observation(
    metric_id: str,
    original_text: str,
    value: str,
) -> dict:
    is_width = metric_id == "logical_qubits"

    context = ComparisonContext(
        metric_id=metric_id,
        definition_id=(
            "luo_2026_reported_logical_width"
            if is_width
            else "luo_2026_reported_full_ecdlp_toffoli_count"
        ),
        value_kind="estimate",
        scope="single_execution",
        workload_id="ecdlp",
        field_type="prime",
        field_bits=256,
        curve_id="secp256k1",
        execution_contract_id=None,
        gate_basis_id=GATE_BASIS_ID,
        component_id=None,
        physical_assumption_id=None,
        recovery_model_id=None,
        target_confidence=None,
    )

    assumptions = {
        "architecture_variant": "space_optimized",
        "arithmetic_coordinate_system": "affine",
        "mid_circuit_measurements": "included",
        "classical_feed_forward": "included",
        "fourier_transform": "semiclassical",
        "component_counting_method": "blockwise_qiskit_compilation",
        "full_execution_counting_method": "compositional_estimation",
        "superseded_preprint": SUPERSEDED_EDITION,
        "independent_qarw_verification": "false",
    }

    notes = [
        "Original author estimates from Table 2.",
        "The pinned edition supersedes arXiv:2604.02311.",
        "The source reports blockwise compilation of arithmetic "
        "components rather than direct expansion of a complete "
        "cryptographic-scale ECDLP circuit.",
        "Not independently reproduced by QARW.",
        "No physical execution or certified recovery confidence "
        "is established by this observation.",
    ]

    if not is_width:
        assumptions["numeric_representation"] = (
            "rounded_base_two_exponent"
        )

        assumptions["decimal_conversion_precision"] = (
            "three_significant_digits"
        )

        notes.append(
            "The original base-two exponent is preserved. "
            "The decimal representation is approximate."
        )

    return {
        "observation_id": (
            f"{SOURCE_ID}_{SCENARIO_ID}_{metric_id}"
        ),
        "source_id": SOURCE_ID,
        "edition_identifier": EDITION,
        "scenario_id": SCENARIO_ID,
        "context": asdict(context),
        "reported_value": {
            "original_text": original_text,
            "source_unit_label": (
                "logical qubits"
                if is_width
                else "Toffoli gates"
            ),
            "unit": "qubits" if is_width else "gates",
            "relation": "eq" if is_width else "approx",
            "values": [value],
        },
        "evidence": {
            "source_url": SOURCE_URL,
            "locator": (
                "Table 2, p. 5, This work row; "
                "Sections 6.1, 6.3 and 6.4."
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
    return [
        make_observation(
            "logical_qubits",
            LOGICAL_QUBITS,
            LOGICAL_QUBITS,
        ),
        make_observation(
            "toffoli_count",
            f"2^{TOFFOLI_EXPONENT}",
            decimal_power_of_two(TOFFOLI_EXPONENT),
        ),
    ]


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
    print("LUO 2026 LITERATURE INGESTION")
    print("=" * 72)

    print("Source:", SOURCE_ID)
    print("Edition:", EDITION)
    print("Superseded preprint:", SUPERSEDED_EDITION)
    print("Curve: secp256k1")
    print("Logical qubits:", LOGICAL_QUBITS)

    print(
        "Reported Toffoli estimate:",
        f"2^{TOFFOLI_EXPONENT}",
    )

    print(
        "Approximate decimal Toffoli estimate:",
        decimal_power_of_two(TOFFOLI_EXPONENT),
    )

    print("Logical observations:", len(observations))
    print("Physical observations: 0")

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
    print("PASS: Luo 2026 observations ingested.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
