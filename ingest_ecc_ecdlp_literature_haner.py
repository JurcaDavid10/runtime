"""Ingest reviewed ECDLP resource estimates from Häner et al. (2020)."""

import argparse
import hashlib

from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from ecc_ecdlp_literature_registry_v2 import DEFAULT_REGISTRY

from ecc_ecdlp_literature_metrics import ComparisonContext

from ecc_ecdlp_literature_observations import (
    DEFAULT_OBSERVATIONS,
)

from ecc_ecdlp_literature_normalization import (
    normalize_observation,
)

from ecc_ecdlp_literature_ingestion import (
    ingest_observations,
)


SOURCE_ID = "haner_2020"
EDITION_IDENTIFIER = "2001.09580v1"

SOURCE_URL = "https://arxiv.org/abs/2001.09580v1"
DOCUMENT_URL = "https://arxiv.org/pdf/2001.09580"

REVIEWED_ON = "2026-12-27"

CURVE_IDS = {
    256: "nist_p256",
    384: "nist_p384",
    521: "nist_p521",
}

OPTIMIZATION_TARGETS = {
    "low_w": "logical_qubits",
    "low_t": "t_count",
    "low_d": "circuit_depth",
}

ROW_LABELS = {
    "low_w": "Low W",
    "low_t": "Low T",
    "low_d": "Low D",
}


# Section 6, Table 1, printed page 12.
#
# Columns:
# field bits, optimization strategy, window size,
# logical qubits, Clifford count, T-count,
# T-depth, overall circuit depth.
#
# Gate counts and depths retain the published
# decimal coefficients and binary exponents.

TABLE_1_ROWS = (
    (
        256, "low_w", 19, 2124,
        ("1.32", 34),
        ("1.72", 32),
        ("1.98", 30),
        ("1.89", 32),
    ),
    (
        256, "low_t", 19, 2619,
        ("1.75", 33),
        ("1.08", 31),
        ("1.44", 29),
        ("1.85", 31),
    ),
    (
        256, "low_d", 15, 2871,
        ("1.04", 34),
        ("1.34", 32),
        ("1.12", 24),
        ("1.40", 27),
    ),
    (
        384, "low_w", 21, 3151,
        ("1.46", 36),
        ("1.51", 34),
        ("1.68", 32),
        ("1.77", 34),
    ),
    (
        384, "low_t", 19, 3901,
        ("1.05", 35),
        ("1.74", 32),
        ("1.21", 31),
        ("1.31", 33),
    ),
    (
        384, "low_d", 15, 4278,
        ("1.73", 35),
        ("1.13", 34),
        ("1.23", 25),
        ("1.48", 28),
    ),
    (
        521, "low_w", 22, 4258,
        ("1.85", 37),
        ("1.82", 35),
        ("1.99", 33),
        ("1.09", 36),
    ),
    (
        521, "low_t", 20, 5273,
        ("1.45", 35),
        ("1.00", 34),
        ("1.40", 32),
        ("1.54", 34),
    ),
    (
        521, "low_d", 15, 5789,
        ("1.10", 37),
        ("1.43", 35),
        ("1.13", 26),
        ("1.27", 29),
    ),
)


METRIC_COLUMNS = (
    ("logical_qubits", "Width / Qubits", "qubits"),
    ("clifford_count", "Gates / Cliffords", "gates"),
    ("t_count", "Gates / T", "gates"),
    ("t_depth", "Depth / T", "layers"),
    ("circuit_depth", "Depth / All gates", "layers"),
)


def reported_value(raw_value, unit, source_label):
    """Preserve the published expression and its numeric value."""

    if isinstance(raw_value, int):
        return {
            "original_text": str(raw_value),
            "source_unit_label": source_label,
            "unit": unit,
            "relation": "eq",
            "values": [str(raw_value)],
        }

    coefficient, exponent = raw_value

    numeric_value = Decimal(coefficient) * (2 ** exponent)

    return {
        "original_text": f"{coefficient} · 2^{exponent}",
        "source_unit_label": source_label,
        "unit": unit,
        "relation": "approx",
        "values": [format(numeric_value, "f")],
    }


def build_observations():
    """Construct reviewed observations from Table 1."""

    observations = []

    for row in TABLE_1_ROWS:
        bits, strategy, window_size, *values = row

        scenario_id = f"haner_2020_p{bits}_{strategy}"

        for metric, raw_value in zip(METRIC_COLUMNS, values):
            metric_id, source_label, unit = metric

            context = ComparisonContext(
                metric_id=metric_id,
                definition_id=f"haner_2020_{metric_id}",
                value_kind="estimate",
                scope="single_execution",
                workload_id="ecdlp",
                field_type="prime",
                field_bits=bits,
                curve_id=CURVE_IDS[bits],
                execution_contract_id=None,
                gate_basis_id="haner_2020_clifford_t",
            )

            observation = {
                "observation_id": (
                    f"{scenario_id}_{metric_id}"
                ),
                "source_id": SOURCE_ID,
                "edition_identifier": EDITION_IDENTIFIER,
                "scenario_id": scenario_id,

                "context": asdict(context),

                "reported_value": reported_value(
                    raw_value,
                    unit,
                    source_label,
                ),

                "evidence": {
                    "source_url": SOURCE_URL,
                    "locator": (
                        "Section 6, Table 1, page 12; "
                        f"{bits}-bit modulus; "
                        f"{ROW_LABELS[strategy]}; "
                        f"{source_label}"
                    ),
                    "document_url": DOCUMENT_URL,
                    "document_sha256": None,
                    "review_status": "source_reviewed",
                    "reviewed_on": REVIEWED_ON,
                },

                "assumptions": {
                    "optimization_target": (
                        OPTIMIZATION_TARGETS[strategy]
                    ),
                    "window_size": str(window_size),
                    "arithmetic_representation": (
                        "affine_weierstrass"
                    ),
                    "gate_basis": "clifford_t",
                    "fourier_method": "semiclassical",
                    "resource_estimation_method": (
                        "qsharp_point_addition_and_"
                        "analytical_composition"
                    ),
                    "lookup_cost_extrapolation": (
                        "yes" if window_size > 18 else "no"
                    ),
                    "recovery_probability": None,
                    "physical_error_rate": None,
                },

                "notes": [
                    (
                        "Published logical resource estimate, "
                        "not a quantum hardware measurement."
                    ),
                    (
                        "The paper composes point-addition "
                        "resource estimates into full-algorithm "
                        "resource estimates."
                    ),
                    (
                        "Lookup costs for window sizes above "
                        "18 are extrapolated by the authors."
                    ),
                    (
                        "The numeric expression preserves "
                        "reported precision and does not "
                        "establish exact gate counts."
                    ),
                    (
                        "No certified recovery probability "
                        "or repeated-execution cost is inferred."
                    ),
                ],
            }

            observations.append(observation)

    return observations


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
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

    for observation in observations:
        normalize_observation(
            observation,
            registry_path=args.registry,
        )

    result = ingest_observations(
        observations,
        destination=args.observations,
        registry_path=args.registry,
    )

    print("=" * 72)
    print("HANER 2020 LITERATURE INGESTION")
    print("=" * 72)

    print("Source:", SOURCE_ID)
    print("Edition:", EDITION_IDENTIFIER)
    print("Evidence: Section 6, Table 1, page 12")
    print("Curves:", len(CURVE_IDS))
    print("Optimization strategies:", len(OPTIMIZATION_TARGETS))
    print("Configurations:", len(TABLE_1_ROWS))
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
    print("PASS: Haner 2020 observations ingested.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
