"""Ingest reviewed ECDLP resource estimates from Litinski (2023)."""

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


SOURCE_ID = "litinski_2023"
EDITION_IDENTIFIER = "2306.08585v1"

SOURCE_URL = "https://arxiv.org/abs/2306.08585v1"
DOCUMENT_URL = "https://arxiv.org/pdf/2306.08585"

REVIEWED_ON = "2026-12-27"


ARCHITECTURES = {
    "baseline": {
        "logical_qubits": "6000",
        "memory_qubits": "3000",
        "instances": "1",
        "code_distance": "28",
        "connectivity": "two_dimensional_local",
        "batch_policy": "one_result_at_a_time",
    },
    "active_single": {
        "logical_qubits": "6000",
        "memory_qubits": "3000",
        "instances": "1",
        "code_distance": "24",
        "connectivity": "logarithmic_nonlocal",
        "batch_policy": "one_result_at_a_time",
    },
    "active_parallel4": {
        "logical_qubits": "24000",
        "memory_qubits": "12000",
        "instances": "4",
        "code_distance": "24",
        "connectivity": "logarithmic_nonlocal",
        "batch_policy": "four_parallel_results",
    },
}


# Figure 1, page 2.
#
# Columns:
# architecture, hardware, code cycle in microseconds,
# time per result, time unit,
# physical qubit expression, physical qubit value,
# resource-state generation rate,
# potentially reaction limited (asterisk in Figure 1).

HARDWARE_ROWS = (
    (
        "baseline", "superconducting", "1",
        "3.8", "hours",
        "9.4 million", "9.4e6",
        None, False,
    ),
    (
        "baseline", "trapped_ions", "1000",
        "160", "days",
        "9.4 million", "9.4e6",
        None, False,
    ),
    (
        "active_single", "superconducting", "1",
        "58", "seconds",
        "6.9 million", "6.9e6",
        None, True,
    ),
    (
        "active_single", "trapped_ions", "1000",
        "16", "hours",
        "6.9 million", "6.9e6",
        None, False,
    ),
    (
        "active_single", "photonic", "1",
        "58", "seconds",
        None, None,
        "3.5 THz", True,
    ),
    (
        "active_single", "photonic", "10",
        "9.7", "minutes",
        None, None,
        "350 GHz", True,
    ),
    (
        "active_single", "photonic", "100",
        "1.6", "hours",
        None, None,
        "35 GHz", False,
    ),
    (
        "active_single", "photonic", "1000",
        "16", "hours",
        None, None,
        "3.5 GHz", False,
    ),
    (
        "active_parallel4", "superconducting", "1",
        "8.3", "seconds",
        "28 million", "28e6",
        None, True,
    ),
    (
        "active_parallel4", "trapped_ions", "1000",
        "2.3", "hours",
        "28 million", "28e6",
        None, False,
    ),
    (
        "active_parallel4", "photonic", "1",
        "8.3", "seconds",
        None, None,
        "14 THz", True,
    ),
    (
        "active_parallel4", "photonic", "10",
        "1.4", "minutes",
        None, None,
        "1.4 THz", True,
    ),
    (
        "active_parallel4", "photonic", "100",
        "14", "minutes",
        None, None,
        "140 GHz", False,
    ),
    (
        "active_parallel4", "photonic", "1000",
        "2.3", "hours",
        None, None,
        "14 GHz", False,
    ),
)


DEFINITION_IDS = {
    "logical_qubits": (
        "litinski_2023_total_logical_device_capacity"
    ),
    "toffoli_count": (
        "litinski_2023_unadjusted_toffoli_count_per_key"
    ),
    "total_physical_qubits": (
        "litinski_2023_physical_device_footprint"
    ),
    "runtime_s": (
        "litinski_2023_average_quantum_time_per_key"
    ),
}


def common_assumptions(architecture):
    config = ARCHITECTURES[architecture]

    return {
        "architecture": architecture,
        "connectivity": config["connectivity"],
        "batch_instance_count": config["instances"],
        "batch_execution_policy": config["batch_policy"],

        "logical_memory_qubits": config["memory_qubits"],
        "total_logical_device_qubits": config["logical_qubits"],

        "result_definition": (
            "one_valid_ecdlp_key_as_modelled_by_source"
        ),

        "classical_computation": (
            "hybrid_quantum_classical_algorithm"
        ),

        "recovery_probability": None,
    }


def make_observation(
    scenario_id,
    metric_id,
    scope,
    original_text,
    numeric_value,
    unit,
    source_label,
    locator,
    assumptions,
    notes,
    relation="approx",
    physical_assumption_id=None,
):
    context = ComparisonContext(
        metric_id=metric_id,
        definition_id=DEFINITION_IDS[metric_id],
        value_kind="estimate",
        scope=scope,
        workload_id="ecdlp",
        field_type="prime",
        field_bits=256,
        curve_id=None,
        execution_contract_id=None,
        gate_basis_id="litinski_2023_toffoli_resource_model",
        physical_assumption_id=physical_assumption_id,
    )

    return {
        "observation_id": f"{scenario_id}_{metric_id}",
        "source_id": SOURCE_ID,
        "edition_identifier": EDITION_IDENTIFIER,
        "scenario_id": scenario_id,

        "context": asdict(context),

        "reported_value": {
            "original_text": original_text,
            "source_unit_label": source_label,
            "unit": unit,
            "relation": relation,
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

        "assumptions": assumptions,

        "notes": notes,
    }


def build_logical_observations():
    observations = []

    for architecture, config in ARCHITECTURES.items():
        scenario_id = f"litinski_2023_{architecture}_logical"

        observations.append(
            make_observation(
                scenario_id=scenario_id,
                metric_id="logical_qubits",
                scope="batch_execution",
                original_text=config["logical_qubits"],
                numeric_value=config["logical_qubits"],
                unit="qubits",
                source_label="logical device qubits",
                locator=(
                    "Figure 1, page 2; Figure 2, page 3; "
                    f"{architecture} architecture"
                ),
                assumptions=common_assumptions(architecture),
                notes=[
                    (
                        "Total logical device capacity, "
                        "including memory and additional "
                        "logical resources."
                    ),
                    (
                        "This is not the logical width of "
                        "an independently constructed circuit."
                    ),
                    (
                        "The author uses an estimated "
                        "logical memory requirement."
                    ),
                ],
                relation="eq",
            )
        )

    assumptions = common_assumptions("baseline")

    assumptions["amortization_basis"] = (
        "reported_gate_count_per_key_before_runtime_adjustment"
    )

    assumptions["runtime_overhead_factor"] = "10/9"

    observations.append(
        make_observation(
            scenario_id="litinski_2023_baseline_logical",
            metric_id="toffoli_count",
            scope="amortized_per_result",
            original_text="109 million",
            numeric_value="109e6",
            unit="gates",
            source_label="Toffoli gates per key",
            locator="Section 2.1, page 10",
            assumptions=assumptions,
            notes=[
                (
                    "Published base Toffoli count per key."
                ),
                (
                    "The separately described 10/9 "
                    "runtime overhead adjustment is "
                    "not applied to this stored value."
                ),
                (
                    "Amortized resource estimate rather "
                    "than an independently counted full "
                    "single-execution circuit."
                ),
            ],
        )
    )

    return observations


def build_physical_observations():
    observations = []

    for row in HARDWARE_ROWS:
        (
            architecture,
            hardware,
            cycle_us,
            duration,
            duration_unit,
            qubit_expression,
            qubit_value,
            rsg_rate,
            reaction_limited,
        ) = row

        config = ARCHITECTURES[architecture]

        scenario_id = (
            f"litinski_2023_{architecture}_"
            f"{hardware}_{cycle_us}us"
        )

        assumptions = common_assumptions(architecture)

        assumptions.update({
            "hardware_platform": hardware,

            "code_cycle_time_microseconds": cycle_us,

            "error_correction_code": "surface_code",

            "code_distance": config["code_distance"],

            "physical_error_rate": None,

            "physical_error_fraction_of_threshold": "0.1",

            "resource_state_generation_rate": rsg_rate,

            "runtime_overhead_factor": "10/9",

            "reference_reaction_time_microseconds": "10",

            "figure_reaction_limit_flag": (
                "asterisk"
                if reaction_limited
                else "not_marked"
            ),

            "amortization_basis": (
                "average_quantum_time_per_result_with_state_reuse"
            ),

            "runtime_semantics": (
                "amortized_quantum_time_per_result"
            ),
        })

        locator = (
            "Figure 1, page 2; "
            f"{architecture}; {hardware}; "
            f"{cycle_us} microsecond code cycle"
        )

        if qubit_value is not None:
            observations.append(
                make_observation(
                    scenario_id=scenario_id,
                    metric_id="total_physical_qubits",
                    scope="batch_execution",
                    original_text=qubit_expression,
                    numeric_value=qubit_value,
                    unit="qubits",
                    source_label="physical device qubits",
                    locator=locator,
                    assumptions=dict(assumptions),
                    physical_assumption_id=scenario_id,
                    notes=[
                        (
                            "Total device footprint for the "
                            "reported number of simultaneous "
                            "algorithm instances."
                        ),
                        (
                            "Physical qubits are not divided "
                            "by the number of results."
                        ),
                        (
                            "Conditional surface-code "
                            "resource estimate."
                        ),
                    ],
                )
            )

        notes = [
            (
                "Reported average quantum computation "
                "time per result, not initial-result "
                "latency or measured hardware runtime."
            ),
            (
                "Classical computation costs are not "
                "included as an end-to-end wall-clock "
                "estimate in this observation."
            ),
            (
                "The physical error assumption is 10% "
                "of the surface-code threshold, not an "
                "absolute physical error rate of 0.1."
            ),
        ]

        if reaction_limited:
            notes.append(
                (
                    "Marked potentially reaction-limited "
                    "in Figure 1. Additional reaction-time "
                    "or depth improvements may be required."
                )
            )

        if architecture == "active_parallel4":
            notes.append(
                (
                    "The reported duration is amortized "
                    "over four results generated in "
                    "parallel groups."
                )
            )

        if hardware == "photonic":
            notes.append(
                (
                    "Resource-state generation rate is "
                    "retained as hardware metadata without "
                    "conversion into a physical qubit count."
                )
            )

        observations.append(
            make_observation(
                scenario_id=scenario_id,
                metric_id="runtime_s",
                scope="amortized_per_result",
                original_text=f"{duration} {duration_unit}",
                numeric_value=duration,
                unit=duration_unit,
                source_label="time per 256-bit key",
                locator=locator,
                assumptions=dict(assumptions),
                physical_assumption_id=scenario_id,
                notes=notes,
            )
        )

    return observations


def build_observations():
    return (
        build_logical_observations()
        + build_physical_observations()
    )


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
    print("LITINSKI 2023 LITERATURE INGESTION")
    print("=" * 72)

    print("Source:", SOURCE_ID)
    print("Edition:", EDITION_IDENTIFIER)
    print("Evidence: Figures 1-2, Sections 2.1-2.3")
    print("Architecture configurations:", len(ARCHITECTURES))
    print("Hardware configurations:", len(HARDWARE_ROWS))

    print(
        "Logical observations:",
        len(build_logical_observations()),
    )

    print(
        "Physical observations:",
        len(build_physical_observations()),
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
    print("PASS: Litinski 2023 observations ingested.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
