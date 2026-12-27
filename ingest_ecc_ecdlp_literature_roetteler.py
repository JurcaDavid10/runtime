"""Reviewed extraction from Roetteler et al. (2017), Table 2.

Source edition: arXiv:1706.06752v3.
Evidence: Section 5, Table 2, printed page 21.
"""

import argparse
from dataclasses import asdict
import hashlib
from pathlib import Path

from ecc_ecdlp_literature_ingestion import ingest_observations
from ecc_ecdlp_literature_metrics import ComparisonContext

from ecc_ecdlp_literature_normalization import (
    normalize_observation,
)

from ecc_ecdlp_literature_observations import (
    DEFAULT_OBSERVATIONS,
)

from ecc_ecdlp_literature_registry_v2 import DEFAULT_REGISTRY


SOURCE_ID = "roetteler_2017"
EDITION = "1706.06752v3"
SOURCE_URL = f"https://arxiv.org/abs/{EDITION}"

# The reviewed PDF was retrieved from the following URL.
# Its first page explicitly identifies version v3.
DOCUMENT_URL = "https://arxiv.org/pdf/1706.06752"

REVIEW_DATE = "2026-12-27"


# Table 2, ECDLP columns only.
# Scientific notation is preserved at the reported precision.
#
# field bits, qubits, Toffoli count, Toffoli depth

TABLE_2_ROWS = (
    (110, "1014", "9.44e9", "8.66e9"),
    (160, "1466", "2.97e10", "2.73e10"),
    (192, "1754", "5.30e10", "4.86e10"),
    (224, "2042", "8.43e10", "7.73e10"),
    (256, "2330", "1.26e11", "1.16e11"),
    (384, "3484", "4.52e11", "4.15e11"),
    (521, "4719", "1.14e12", "1.05e12"),
)


METRIC_METADATA = {
    "logical_qubits": {
        "unit": "qubits",
        "source_unit_label": "#Qubits",
        "value_kind": "exact",
        "relation": "eq",
        "definition_id": "roetteler_2017_logical_circuit_width",
        "gate_basis_id": None,
        "note": (
            "Reported logical circuit width, not a proven minimum."
        ),
    },
    "toffoli_count": {
        "unit": "gates",
        "source_unit_label": "#Toffoli gates",
        "value_kind": "estimate",
        "relation": "approx",
        "definition_id": "roetteler_2017_toffoli_count",
        "gate_basis_id": "roetteler_2017_toffoli_network",
        "note": (
            "Simulation-based algorithm resource estimate, "
            "preserving the reported rounded precision."
        ),
    },
    "toffoli_depth": {
        "unit": "layers",
        "source_unit_label": "Toffoli depth",
        "value_kind": "estimate",
        "relation": "approx",
        "definition_id": "roetteler_2017_toffoli_only_depth",
        "gate_basis_id": "roetteler_2017_toffoli_network",
        "note": (
            "NOT and CNOT operations do not increment the "
            "reported Toffoli-depth counters."
        ),
    },
}


def original_expression(value):
    if "e" not in value:
        return value

    coefficient, exponent = value.split("e", 1)

    return f"{coefficient} · 10^{exponent}"


def build_observation(bits, metric_id, value):
    metadata = METRIC_METADATA[metric_id]

    scenario_id = f"roetteler_2017_table2_n{bits}"

    context = ComparisonContext(
        metric_id=metric_id,
        definition_id=metadata["definition_id"],
        value_kind=metadata["value_kind"],
        scope="single_execution",
        workload_id="ecdlp",
        field_type="prime",
        field_bits=bits,

        # Table 2 identifies rows by field width.
        # Do not silently assign a named curve.
        curve_id=None,

        # Recovery probability and equivalent execution
        # contracts have not been independently established.
        execution_contract_id=None,

        gate_basis_id=metadata["gate_basis_id"],
    )

    return {
        "observation_id": f"{scenario_id}_{metric_id}",
        "source_id": SOURCE_ID,
        "edition_identifier": EDITION,
        "scenario_id": scenario_id,
        "context": asdict(context),
        "reported_value": {
            "original_text": original_expression(value),
            "source_unit_label": metadata["source_unit_label"],
            "unit": metadata["unit"],
            "relation": metadata["relation"],
            "values": [value],
        },
        "evidence": {
            "source_url": SOURCE_URL,
            "locator": (
                f"Section 5, Table 2, printed page 21; "
                f"ECDLP row {bits} bits; "
                f"column {metadata['source_unit_label']}"
            ),
            "document_url": DOCUMENT_URL,

            # The source version and content were reviewed,
            # but raw PDF bytes were not independently hashed.
            "document_sha256": None,

            "review_status": "source_reviewed",
            "reviewed_on": REVIEW_DATE,
        },
        "assumptions": {
            "curve_form": "Short Weierstrass over a prime field",
            "implementation": "F# implementation in LIQUi|>",
            "estimation_method": (
                "Logical resource estimation based on "
                "classical circuit simulation"
            ),
            "source_curve_context": (
                "Table 2 identifies observations by prime-field width"
            ),
            "recovery_probability": None,
        },
        "notes": [
            metadata["note"],
            (
                "Classical simulation duration is not included "
                "as physical quantum execution runtime."
            ),
            (
                "No QARW-generated production-scale circuit "
                "measurement is implied."
            ),
        ],
    }


def build_observations():
    observations = []

    for bits, qubits, count, depth in TABLE_2_ROWS:
        for metric_id, value in (
            ("logical_qubits", qubits),
            ("toffoli_count", count),
            ("toffoli_depth", depth),
        ):
            observations.append(
                build_observation(
                    bits,
                    metric_id,
                    value,
                )
            )

    return observations


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Ingest Roetteler et al. Table 2 observations"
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

    args = parser.parse_args(argv)

    observations = build_observations()

    # Preflight validation of exact unit normalization.
    for observation in observations:
        normalize_observation(
            observation,
            args.registry,
        )

    result = ingest_observations(
        observations,
        args.observations,
        args.registry,
    )

    print("=" * 72)
    print("ROETTELER 2017 LITERATURE INGESTION")
    print("=" * 72)
    print("Source:", SOURCE_ID)
    print("Edition:", EDITION)
    print("Evidence: Section 5, Table 2, page 21")
    print("Field widths:", len(TABLE_2_ROWS))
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
    print("PASS: Roetteler 2017 observations ingested.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
