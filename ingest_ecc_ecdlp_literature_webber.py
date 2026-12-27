"""Ingest reviewed physical ECDLP estimates from Webber et al. (2022)."""

import argparse
import hashlib

from dataclasses import asdict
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


SOURCE_ID = "webber_2022"
EDITION_IDENTIFIER = "2108.12371v3"

SOURCE_URL = "https://arxiv.org/abs/2108.12371v3"
DOCUMENT_URL = "https://arxiv.org/pdf/2108.12371"

REVIEWED_ON = "2026-12-27"


# Directly reported numerical estimates from Section 3.2.
#
# Columns:
# scenario suffix,
# maximum runtime label,
# maximum runtime in seconds,
# physical error rate,
# original physical qubit expression,
# numeric physical qubit estimate,
# source evidence location.

SCENARIOS = (
    (
        "ten_minutes_p1e3",
        "10 minutes",
        "600",
        "1e-3",
        "1.9 billion",
        "1.9e9",
        "Section 3.2, Figure 2A discussion, page 13",
    ),
    (
        "one_hour_p1e3",
        "1 hour",
        "3600",
        "1e-3",
        "317 million",
        "317e6",
        "Section 3.2, Figure 2A discussion, page 13",
    ),
    (
        "one_day_p1e3",
        "1 day",
        "86400",
        "1e-3",
        "13 million",
        "13e6",
        "Section 3.2, Figure 2A discussion, page 13",
    ),
    (
        "one_hour_p1e4",
        "1 hour",
        "3600",
        "1e-4",
        "33 million",
        "33e6",
        "Section 3.2, Figure 2B discussion, page 14",
    ),
)


def build_observations():
    """Construct reviewed physical qubit observations."""

    observations = []

    for row in SCENARIOS:
        (
            suffix,
            runtime_label,
            runtime_seconds,
            physical_error_rate,
            original_value,
            numeric_value,
            locator,
        ) = row

        scenario_id = f"webber_2022_{suffix}"

        context = ComparisonContext(
            metric_id="total_physical_qubits",
            definition_id=(
                "webber_2022_physical_qubit_footprint"
            ),
            value_kind="estimate",
            scope="single_execution",
            workload_id="ecdlp",
            field_type="prime",
            field_bits=256,
            curve_id=None,
            execution_contract_id=None,
            gate_basis_id=(
                "webber_2022_clifford_t_autoccz"
            ),
            physical_assumption_id=scenario_id,
        )

        observation = {
            "observation_id": (
                f"{scenario_id}_total_physical_qubits"
            ),

            "source_id": SOURCE_ID,
            "edition_identifier": EDITION_IDENTIFIER,
            "scenario_id": scenario_id,

            "context": asdict(context),

            "reported_value": {
                "original_text": original_value,
                "source_unit_label": "physical qubits",
                "unit": "qubits",
                "relation": "approx",
                "values": [numeric_value],
            },

            "evidence": {
                "source_url": SOURCE_URL,
                "locator": locator,
                "document_url": DOCUMENT_URL,
                "document_sha256": None,
                "review_status": "source_reviewed",
                "reviewed_on": REVIEWED_ON,
            },

            "assumptions": {
                "maximum_runtime_label": runtime_label,
                "maximum_runtime_seconds": runtime_seconds,
                "runtime_semantics": (
                    "maximum_runtime_constraint"
                ),
                "physical_error_rate": physical_error_rate,
                "code_cycle_time_microseconds": "1",

                "reaction_time_model": (
                    "code_cycle_time / 4 + 10 microseconds"
                ),

                "abstract_reaction_time_microseconds": "10",

                "error_correction_code": "surface_code",

                "physical_noise_model": "random_pauli_error",

                "factory_model": "autoccz",

                "parallelization_model": (
                    "heuristic_autoccz_space_time_tradeoff"
                ),

                "reported_output_error": "approximately 0.06",

                "topological_error_budget": "less than 0.01",

                "distillation_error_budget": "less than 0.05",

                "logical_resource_source": "haner_2020",

                "logical_resource_reference": (
                    "haner_2020_p256_low_d"
                ),

                "input_logical_qubits": "2871",
                "input_t_count": "5.76e9",
                "input_measurement_depth": "1.88e7",

                "recovery_probability": None,
                "data_code_distance": None,
                "factory_count": None,
            },

            "notes": [
                (
                    "Published physical resource estimate "
                    "under an assumed fault-tolerant model."
                ),
                (
                    "The maximum runtime is a scenario "
                    "constraint, not a measured runtime."
                ),
                (
                    "AutoCCZ resource estimates are "
                    "heuristic and are not certified "
                    "upper bounds for arbitrary circuits."
                ),
                (
                    "The authors use rounded logical "
                    "resource inputs from the depth "
                    "optimized Haner 2020 estimates."
                ),
                (
                    "Curve-specific circuit equivalence "
                    "is not independently established."
                ),
                (
                    "The abstract states a reaction time "
                    "of 10 microseconds, while Figure 2 "
                    "specifies a code-cycle-dependent "
                    "reaction-time model."
                ),
                (
                    "The reported output error and error "
                    "budgets do not establish an ECDLP "
                    "recovery probability."
                ),
                (
                    "No executed hardware measurement, "
                    "repeated-execution cost, or physical "
                    "space-time volume is inferred."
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
    print("WEBBER 2022 PHYSICAL LITERATURE INGESTION")
    print("=" * 72)

    print("Source:", SOURCE_ID)
    print("Edition:", EDITION_IDENTIFIER)
    print("Evidence: Section 3.2, Figure 2, pages 13-14")
    print("Field width: 256 bits")
    print("Error correction: Surface code")
    print("Factory model: AutoCCZ")
    print("Physical scenarios:", len(SCENARIOS))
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
    print("PASS: Webber 2022 observations ingested.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
