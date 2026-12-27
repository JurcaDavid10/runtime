"""Ingest reviewed binary-field ECDLP resources from Garn and Kan."""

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


SOURCE_ID = "garn_kan_2025"
EDITION_IDENTIFIER = "2503.02984v2"

SOURCE_URL = "https://arxiv.org/abs/2503.02984v2"
DOCUMENT_URL = "https://arxiv.org/pdf/2503.02984"

REVIEWED_ON = "2026-12-27"

FIELD_BITS = (163, 233, 283, 571)


# Table II:
# n, CNOTs, swaps, Toffolis.

TABLE_II = (
    (163, 110956, 300, 999),
    (233, 225402, 448, 1448),
    (283, 325206, 618, 1776),
    (571, 1287610, 2208, 3860),
)


# Table III:
# n, modular multiplications, CNOTs, swaps, Toffolis.

TABLE_III = (
    (163, 14, 1651326, 14765, 13986),
    (233, 16, 3761228, 55298, 23168),
    (283, 18, 6254129, 47997, 31968),
    (571, 20, 27646645, 134422, 77200),
)


# Table IV:
# n, Toffolis, qubits.

TABLE_IV = (
    (163, "7.13e4", 1963),
    (233, "1.15e5", 2803),
    (283, "1.55e5", 3403),
    (571, "3.65e5", 6859),
)


# Table V:
# n, Toffoli-optimal window, AV-optimal window,
# Toffolis, qubits.

TABLE_V = (
    (163, 13, 13, "2.05e6", 2126),
    (233, 13, 14, "4.42e6", 3036),
    (283, 15, 15, "7.09e6", 3686),
    (571, 16, 16, "3.09e7", 7430),
)


# Table VI:
# Same columns as Table V, hybrid configuration.

TABLE_VI = (
    (163, 13, 13, "1.42e6", 2126),
    (233, 14, 14, "3.65e6", 3036),
    (283, 14, 14, "5.80e6", 3686),
    (571, 15, 15, "2.78e7", 7430),
)


# Table VII:
# n, code distance, physical qubits,
# full 1us runtime (minutes),
# full 1ms runtime (days),
# hybrid 1us runtime (minutes),
# hybrid 1ms runtime (days).

TABLE_VII = (
    (163, 24, "2.45e6", "3.6", "2.5", "2.5", "1.8"),
    (233, 25, "3.79e6", "8.2", "5.7", "6.8", "4.7"),
    (283, 26, "4.98e6", "13.7", "9.5", "11.2", "7.8"),
    (571, 28, "1.16e7", "64.1", "44.5", "57.7", "40.0"),
)


# Table VIII:
# n, variant, distance,
# 1us and 10us interleaving module counts,
# 1us runtime value and unit,
# 10us runtime value and unit.

TABLE_VIII = (
    (163, "full", 22, 2058, 206,
     "10.9", "seconds", "1.8", "minutes"),

    (233, "full", 23, 3213, 322,
     "23.4", "seconds", "3.9", "minutes"),

    (283, "full", 23, 3900, 390,
     "36.7", "seconds", "6.1", "minutes"),

    (571, "full", 25, 9288, 929,
     "2.6", "minutes", "26.3", "minutes"),

    (163, "hybrid", 21, 1876, 188,
     "7.0", "seconds", "1.2", "minutes"),

    (233, "hybrid", 22, 2939, 294,
     "18.0", "seconds", "3.0", "minutes"),

    (283, "hybrid", 23, 3900, 390,
     "29.9", "seconds", "4.9", "minutes"),

    (571, "hybrid", 25, 9288, 929,
     "2.4", "minutes", "23.5", "minutes"),
)


TABLE_PAGES = {
    "II": 8,
    "III": 8,
    "IV": 9,
    "V": 9,
    "VI": 9,
    "VII": 12,
    "VIII": 12,
}


def original_expression(value):
    value = str(value)

    if "e" in value:
        coefficient, exponent = value.split("e")
        return f"{coefficient} × 10^{exponent}"

    return value


def common_assumptions(variant=None):
    return {
        "field_representation": "binary_polynomial_basis",
        "curve_identity": None,
        "workload_variant": variant,
        "classically_precomputed_bits": (
            "48" if variant == "hybrid"
            else "0" if variant == "full"
            else None
        ),
        "recovery_probability": None,
    }


def physical_assumptions(variant=None):
    assumptions = common_assumptions(variant)

    assumptions.update({
        "error_correction_code": "surface_code",
        "physical_error_rate": None,
        "physical_error_fraction_of_threshold": "0.1",
        "model_failure_probability_budget": "0.05",
        "average_runtime_adjustment": "10/9",

        "amortization_basis": (
            "source_average_successful_computation_adjustment"
        ),

        "result_definition": (
            "successful_quantum_computation_as_modelled_by_source"
        ),
    })

    return assumptions


def make_observation(
    bits,
    scenario,
    metric,
    value,
    unit,
    table,
    scope,
    assumptions,
    exact=False,
    component=None,
    physical=False,
    original_text=None,
    notes=None,
):
    scenario_id = f"garn_kan_2025_n{bits}_{scenario}"

    context = ComparisonContext(
        metric_id=metric,
        definition_id=f"garn_kan_2025_{scenario}_{metric}",
        value_kind="exact" if exact else "estimate",
        scope=scope,
        workload_id="ecdlp",
        field_type="binary",
        field_bits=bits,
        curve_id=None,
        execution_contract_id=None,
        gate_basis_id="garn_kan_2025_clifford_toffoli",
        component_id=component,
        physical_assumption_id=(
            scenario_id if physical else None
        ),
    )

    return {
        "observation_id": f"{scenario_id}_{metric}",
        "source_id": SOURCE_ID,
        "edition_identifier": EDITION_IDENTIFIER,
        "scenario_id": scenario_id,

        "context": asdict(context),

        "reported_value": {
            "original_text": (
                original_text
                if original_text is not None
                else original_expression(value)
            ),
            "source_unit_label": {
                "logical_qubits": "logical qubits",
                "cnot_count": "CNOT gates",
                "toffoli_count": "Toffoli gates",
                "total_physical_qubits": "physical qubits",
                "runtime_s": "average runtime",
            }[metric],
            "unit": unit,
            "relation": "eq" if exact else "approx",
            "values": [str(value)],
        },

        "evidence": {
            "source_url": SOURCE_URL,
            "locator": (
                f"Section IV, Table {table}, "
                f"page {TABLE_PAGES[table]}; "
                f"n={bits}; {scenario}; {metric}"
            ),
            "document_url": DOCUMENT_URL,
            "document_sha256": None,
            "review_status": "source_reviewed",
            "reviewed_on": REVIEWED_ON,
        },

        "assumptions": dict(assumptions),

        "notes": notes or [
            (
                "Published binary-field resource observation. "
                "Prime-field equivalence is not inferred."
            ),
        ],
    }


def build_logical_observations():
    observations = []

    for bits, cnots, swaps, toffolis in TABLE_II:
        assumptions = common_assumptions()

        assumptions.update({
            "arithmetic_method": "crt_modular_multiplication",
            "reported_swap_count": str(swaps),
        })

        for metric, value in (
            ("cnot_count", cnots),
            ("toffoli_count", toffolis),
        ):
            observations.append(
                make_observation(
                    bits,
                    "modular_multiplication",
                    metric,
                    value,
                    "gates",
                    "II",
                    "component",
                    assumptions,
                    exact=True,
                    component="binary_modular_multiplication",
                )
            )

    for bits, mults, cnots, swaps, toffolis in TABLE_III:
        assumptions = common_assumptions()

        assumptions.update({
            "arithmetic_method": "fermat_little_theorem_inversion",
            "reported_swap_count": str(swaps),
            "modular_multiplication_count": str(mults),
        })

        for metric, value in (
            ("cnot_count", cnots),
            ("toffoli_count", toffolis),
        ):
            observations.append(
                make_observation(
                    bits,
                    "modular_inversion",
                    metric,
                    value,
                    "gates",
                    "III",
                    "component",
                    assumptions,
                    exact=True,
                    component="binary_modular_inversion",
                )
            )

    for bits, toffolis, qubits in TABLE_IV:
        assumptions = common_assumptions()

        assumptions["exceptional_cases"] = "included"

        for metric, value, unit, exact in (
            ("toffoli_count", toffolis, "gates", False),
            ("logical_qubits", qubits, "qubits", True),
        ):
            observations.append(
                make_observation(
                    bits,
                    "complete_point_addition",
                    metric,
                    value,
                    unit,
                    "IV",
                    "component",
                    assumptions,
                    exact=exact,
                    component="binary_ec_point_addition",
                )
            )

    for table, variant, rows in (
        ("V", "full", TABLE_V),
        ("VI", "hybrid", TABLE_VI),
    ):
        for bits, window_t, window_av, toffolis, qubits in rows:
            assumptions = common_assumptions(variant)

            assumptions.update({
                "toffoli_optimal_window": str(window_t),
                "active_volume_optimal_window": str(window_av),
                "quantum_stage": "two_round_phase_estimation",
            })

            for metric, value, unit, exact in (
                ("toffoli_count", toffolis, "gates", False),
                ("logical_qubits", qubits, "qubits", True),
            ):
                observations.append(
                    make_observation(
                        bits,
                        f"phase_estimation_{variant}",
                        metric,
                        value,
                        unit,
                        table,
                        "single_execution",
                        assumptions,
                        exact=exact,
                        notes=[
                            (
                                "Resources for the phase estimation "
                                "circuit reported in the source."
                            ),
                            (
                                "The hybrid variant is distinct "
                                "from the full quantum variant."
                            ),
                            (
                                "End-to-end recovery costs are "
                                "not inferred."
                            ),
                        ],
                    )
                )

    return observations


def build_physical_observations():
    observations = []

    for row in TABLE_VII:
        (
            bits, distance, qubits,
            full_fast, full_slow,
            hybrid_fast, hybrid_slow,
        ) = row

        assumptions = physical_assumptions()

        assumptions.update({
            "architecture": "baseline",
            "hardware_platform": "matter_based",
            "code_distance": str(distance),
            "footprint_semantics": "shared_table_vii_device_size",
        })

        observations.append(
            make_observation(
                bits,
                "matter_device_footprint",
                "total_physical_qubits",
                qubits,
                "qubits",
                "VII",
                "single_execution",
                assumptions,
                physical=True,
            )
        )

        for variant, fast, slow in (
            ("full", full_fast, full_slow),
            ("hybrid", hybrid_fast, hybrid_slow),
        ):
            for hardware, cycle, value, unit in (
                (
                    "superconducting", "1",
                    fast, "minutes",
                ),
                (
                    "trapped_ion_or_neutral_atom", "1000",
                    slow, "days",
                ),
            ):
                assumptions = physical_assumptions(variant)

                assumptions.update({
                    "architecture": "baseline",
                    "hardware_platform": hardware,
                    "code_cycle_time_microseconds": cycle,
                    "code_distance": str(distance),
                    "shared_table_vii_physical_qubits": qubits,
                })

                observations.append(
                    make_observation(
                        bits,
                        f"matter_{variant}_{hardware}",
                        "runtime_s",
                        value,
                        unit,
                        "VII",
                        "amortized_per_result",
                        assumptions,
                        physical=True,
                        original_text=f"{value} {unit}",
                        notes=[
                            (
                                "Conditional average successful "
                                "quantum computation duration."
                            ),
                            (
                                "The shared Table VII device "
                                "footprint is recorded separately."
                            ),
                            (
                                "No independent recovery "
                                "certificate is inferred."
                            ),
                        ],
                    )
                )

    for row in TABLE_VIII:
        (
            bits, variant, distance,
            im_fast, im_slow,
            fast, fast_unit,
            slow, slow_unit,
        ) = row

        for delay, modules, value, unit in (
            ("1", im_fast, fast, fast_unit),
            ("10", im_slow, slow, slow_unit),
        ):
            assumptions = physical_assumptions(variant)

            assumptions.update({
                "architecture": "active_volume",
                "hardware_platform": "photonic",
                "code_distance": str(distance),
                "delay_microseconds": delay,
                "interleaving_module_count": str(modules),
                "generation_rate_per_module": "1 GHz",
            })

            observations.append(
                make_observation(
                    bits,
                    f"photonic_{variant}_{delay}us",
                    "runtime_s",
                    value,
                    unit,
                    "VIII",
                    "amortized_per_result",
                    assumptions,
                    physical=True,
                    original_text=f"{value} {unit}",
                    notes=[
                        (
                            "Photonic footprint is expressed "
                            "in interleaving modules."
                        ),
                        (
                            "No conversion from interleaving "
                            "modules to physical qubits "
                            "is performed."
                        ),
                        (
                            "Published conditional average "
                            "runtime, not hardware measurement."
                        ),
                    ],
                )
            )

    return observations


def build_observations():
    return (
        build_logical_observations()
        + build_physical_observations()
    )


def main(argv=None):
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
    print("GARN AND KAN 2025 BINARY ECDLP INGESTION")
    print("=" * 72)

    print("Source:", SOURCE_ID)
    print("Edition:", EDITION_IDENTIFIER)
    print("Field type: binary")
    print("Field widths:", len(FIELD_BITS))
    print("Evidence: Section IV, Tables II-VIII")
    print("Logical observations:", len(build_logical_observations()))
    print("Physical observations:", len(build_physical_observations()))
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
    print("PASS: Garn and Kan 2025 observations ingested.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
