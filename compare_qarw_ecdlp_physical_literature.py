"""Contextual QARW versus published physical ECDLP resource analysis."""

import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from compare_qarw_ecdlp_literature import (
    verify_qarw_output_manifest,
)

from consolidate_ecc_ecdlp_literature import resource_level

from ecc_ecdlp_literature_physical import (
    select_physical_observations,
)


QARW_PHYSICAL_ROOT = Path(
    "benchmark_outputs/ecc_parameterized_ecdlp_physical"
)

LITERATURE_ROOT = Path(
    "benchmark_outputs/ecc_ecdlp_literature"
)

PHYSICAL_MODEL = "surface_code_serial_scenario_v1"

CONFIDENCE = 0.99

EXECUTION_METRICS = (
    "total_physical_qubits",
    "serial_runtime_s",
    "code_distance",
    "t_count",
)

RECOVERY_METRICS = (
    "physical_shots_99_percent_upper_bound",
    "physical_runtime_s_99_percent_upper_bound",
    "physical_qubit_seconds_99_percent_upper_bound",
    "physical_t_count_99_percent_upper_bound",
)

PROBABILITY_METRIC = (
    "physical_recovery_probability_lower_bound"
)

RESOURCE_METRICS = (
    *EXECUTION_METRICS,
    *RECOVERY_METRICS,
    PROBABILITY_METRIC,
)

ASSUMPTION_FIELDS = (
    "architecture",
    "architecture_variant",
    "hardware_platform",
    "error_correction_code",
    "physical_error_rate",
    "physical_error_fraction_of_threshold",
    "code_cycle_time_microseconds",
    "delay_microseconds",
    "code_distance",
    "factory_model",
    "factory_count",
    "parallelization_model",
    "reaction_time_model",
    "reference_reaction_time_microseconds",
    "abstract_reaction_time_microseconds",
    "resource_state_generation_rate",
    "runtime_semantics",
    "maximum_runtime_seconds",
    "amortization_basis",
    "result_definition",
    "recovery_probability",
    "model_failure_probability_budget",
    "batch_instance_count",
    "connectivity",
    "workload_variant",
)


def load_json(path):
    return json.loads(
        path.read_text(encoding="utf-8")
    )


def require_positive_integer(value, name):
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value <= 0
    ):
        raise ValueError(f"Invalid positive integer: {name}")

    return value


def require_finite_number(value, name, minimum=0):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < minimum
    ):
        raise ValueError(f"Invalid numerical resource: {name}")

    return value


def load_verified_physical_inputs(
    qarw_root=QARW_PHYSICAL_ROOT,
    literature_root=LITERATURE_ROOT,
):
    report_directory = qarw_root / "comparison_reports"
    literature_directory = literature_root / "consolidated"

    qarw_manifest = verify_qarw_output_manifest(
        report_directory,
        {
            "full_width_scaling.json",
            "summary_metrics.json",
            "parameterized_ecdlp_physical_report.md",
        },
    )

    literature_manifest = verify_qarw_output_manifest(
        literature_directory,
        {
            "normalized_observations.json",
            "summary_metrics.json",
        },
    )

    manifest = load_json(
        report_directory / qarw_manifest["manifest_path"]
    )

    literature = load_json(
        literature_directory / "normalized_observations.json"
    )

    return {
        "qarw_records": load_json(
            report_directory / "full_width_scaling.json"
        ),
        "qarw_reported_summary": load_json(
            report_directory / "summary_metrics.json"
        ),
        "qarw_manifest": manifest,
        "literature_records": select_physical_observations(
            literature["records"],
            resource_level,
        ),
        "verified_manifests": {
            "qarw_physical_report": qarw_manifest,
            "literature_consolidation": literature_manifest,
        },
    }


def validate_physical_record(record):
    modulus = require_positive_integer(
        record["modulus"], "modulus"
    )

    field_bits = require_positive_integer(
        record["field_bits"], "field_bits"
    )

    if modulus.bit_length() != field_bits:
        raise ValueError("Field width does not match modulus")

    require_positive_integer(
        record["full_scalar_width"],
        "full_scalar_width",
    )

    for key in (
        "total_physical_qubits",
        "code_distance",
        "t_count",
    ):
        require_positive_integer(record[key], key)

    runtime = require_finite_number(
        record["serial_runtime_s"],
        "serial_runtime_s",
    )

    if runtime <= 0:
        raise ValueError("Serial runtime must be positive")

    probability = require_finite_number(
        record[PROBABILITY_METRIC],
        PROBABILITY_METRIC,
    )

    if probability > 1:
        raise ValueError("Recovery probability exceeds one")

    available = [
        record[key] is not None
        for key in RECOVERY_METRICS
    ]

    if any(available) and not all(available):
        raise ValueError("Partially specified recovery resource bounds")

    if not any(available):
        return

    if probability <= 0:
        raise ValueError(
            "Finite recovery bounds require positive probability"
        )

    shots = require_positive_integer(
        record["physical_shots_99_percent_upper_bound"],
        "physical_shots_99_percent_upper_bound",
    )

    recovery_runtime = require_finite_number(
        record["physical_runtime_s_99_percent_upper_bound"],
        "physical_runtime_s_99_percent_upper_bound",
    )

    qubit_seconds = require_finite_number(
        record["physical_qubit_seconds_99_percent_upper_bound"],
        "physical_qubit_seconds_99_percent_upper_bound",
    )

    recovery_t_count = require_positive_integer(
        record["physical_t_count_99_percent_upper_bound"],
        "physical_t_count_99_percent_upper_bound",
    )

    if not math.isclose(
        recovery_runtime,
        runtime * shots,
        rel_tol=1e-10,
    ):
        raise ValueError("Recovery runtime accounting mismatch")

    if not math.isclose(
        qubit_seconds,
        record["total_physical_qubits"] * recovery_runtime,
        rel_tol=1e-10,
    ):
        raise ValueError("Recovery qubit-second accounting mismatch")

    if recovery_t_count != record["t_count"] * shots:
        raise ValueError("Recovery T-count accounting mismatch")


def resource_range(records, metric):
    values = [
        record[metric]
        for record in records
        if record[metric] is not None
    ]

    return {
        "minimum": min(values) if values else None,
        "median": median(values) if values else None,
        "maximum": max(values) if values else None,
        "finite_count": len(values),
        "missing_count": len(records) - len(values),
    }


def build_qarw_physical_summary(
    records,
    manifest,
    reported_summary,
):
    if manifest["model"] != PHYSICAL_MODEL:
        raise ValueError("Unsupported QARW physical resource model")

    if manifest["confidence"] != CONFIDENCE:
        raise ValueError("Unexpected physical recovery confidence")

    if not records:
        raise ValueError("No QARW physical reference records")

    identifiers = set()
    groups = defaultdict(list)

    for record in records:
        validate_physical_record(record)

        identifier = record["source_job_id"]

        if not isinstance(identifier, str) or not identifier:
            raise ValueError("Invalid physical source job identifier")

        if identifier in identifiers:
            raise ValueError("Duplicate physical source job identifier")

        identifiers.add(identifier)

        groups[
            (record["modulus"], record["field_bits"])
        ].append(record)

    expected_count = manifest["dataset_counts"][
        "full_width_scaling"
    ]

    if len(records) != expected_count:
        raise ValueError("Physical manifest record count mismatch")

    reported_group_counts = {}

    for row in reported_summary["field_scaling_summary"]:
        key = (row["modulus"], row["field_bits"])

        if key in reported_group_counts:
            raise ValueError("Duplicate reported field group")

        reported_group_counts[key] = row[
            "configuration_count"
        ]

    actual_group_counts = {
        key: len(rows)
        for key, rows in groups.items()
    }

    if actual_group_counts != reported_group_counts:
        raise ValueError("Physical field coverage mismatch")

    field_ranges = []

    for (modulus, bits), rows in sorted(groups.items()):
        field_ranges.append({
            "modulus": modulus,
            "field_bits": bits,
            "configuration_count": len(rows),
            "resource_ranges": {
                metric: resource_range(rows, metric)
                for metric in RESOURCE_METRICS
            },
        })

    return {
        "evidence_origin": "qarw_generated",
        "physical_model": manifest["model"],
        "target_recovery_confidence": manifest["confidence"],
        "field_type": "prime",
        "field_bits": sorted({
            record["field_bits"]
            for record in records
        }),
        "moduli": sorted({
            record["modulus"]
            for record in records
        }),
        "reference_configuration_count": len(records),
        "reference_selection_origin": (
            "verified_full_width_scaling_report"
        ),
        "finite_recovery_bound_count": sum(
            record[RECOVERY_METRICS[0]] is not None
            for record in records
        ),
        "scenario_counts": dict(sorted(Counter(
            record["scenario_id"]
            for record in records
        ).items())),
        "execution_resource_ranges": {
            metric: resource_range(records, metric)
            for metric in EXECUTION_METRICS
        },
        "recovery_resource_ranges": {
            metric: resource_range(records, metric)
            for metric in RECOVERY_METRICS
        },
        "recovery_probability_range": resource_range(
            records,
            PROBABILITY_METRIC,
        ),
        "field_ranges": field_ranges,
        "single_execution_scope": "modeled_serial_execution",
        "recovery_scope": "conservative_confidence_cost_bound",
        "hardware_measurements": False,
        "production_scale_extrapolation": False,
    }


def assumption_coverage(records, field):
    values = Counter()
    missing = 0
    unknown = 0

    for record in records:
        assumptions = record["observation"]["assumptions"]

        if field not in assumptions:
            missing += 1
        elif assumptions[field] is None:
            unknown += 1
        else:
            encoded = json.dumps(
                assumptions[field],
                sort_keys=True,
            )

            values[encoded] += 1

    return {
        "missing_count": missing,
        "explicitly_unknown_count": unknown,
        "reported_values": [
            {
                "value": json.loads(encoded),
                "count": count,
            }
            for encoded, count in sorted(values.items())
        ],
    }


def build_source_comparisons(literature_records, qarw):
    groups = defaultdict(list)

    for record in literature_records:
        groups[record["normalized"]["source_id"]].append(
            record
        )

    results = []

    qarw_widths = set(qarw["field_bits"])

    for source_id, rows in sorted(groups.items()):
        contexts = [
            row["observation"]["context"]
            for row in rows
        ]

        known_overlap = sum(
            context.get("field_type") == qarw["field_type"]
            and context.get("field_bits") in qarw_widths
            for context in contexts
        )

        unknown_domain = sum(
            context.get("field_type") is None
            or context.get("field_bits") is None
            for context in contexts
        )

        metrics = Counter(
            row["normalized"]["metric_id"]
            for row in rows
        )

        scopes = Counter(
            row["normalized"]["scope"]
            for row in rows
        )

        results.append({
            "source_id": source_id,
            "edition_identifiers": sorted({
                row["normalized"]["edition_identifier"]
                for row in rows
            }),
            "observation_count": len(rows),
            "scenario_count": len({
                row["normalized"]["scenario_id"]
                for row in rows
            }),
            "observation_ids": sorted(
                row["normalized"]["observation_id"]
                for row in rows
            ),
            "metric_counts": dict(sorted(metrics.items())),
            "scope_counts": dict(sorted(scopes.items())),
            "known_shared_field_domain_count": known_overlap,
            "unknown_field_domain_count": unknown_domain,
            "field_types": sorted({
                context["field_type"]
                for context in contexts
                if context.get("field_type") is not None
            }),
            "field_widths": sorted({
                context["field_bits"]
                for context in contexts
                if context.get("field_bits") is not None
            }),
            "hardware_assumption_coverage": {
                field: assumption_coverage(rows, field)
                for field in ASSUMPTION_FIELDS
            },
            "comparison_status": "contextual_only",
            "numerical_comparison_performed": False,
            "shared_physical_qubit_label": (
                "total_physical_qubits" in metrics
            ),
            "related_runtime_label": (
                "runtime_s" in metrics
            ),
            "metric_equivalence_established": False,
            "hardware_contract_equivalence_established": False,
            "recovery_semantics_equivalence_established": False,
            "limitations": [
                "Field-domain overlap alone does not establish "
                "equivalent ECDLP workloads.",
                "Published hardware and QARW serial surface-code "
                "resource models are not assumed equivalent.",
                "Single-execution, amortized and recovery-adjusted "
                "runtime semantics remain separate.",
                "No numerical QARW-to-literature ratios or "
                "cryptographic-scale extrapolations are calculated.",
            ],
        })

    return results


def build_comparison(inputs):
    qarw = build_qarw_physical_summary(
        inputs["qarw_records"],
        inputs["qarw_manifest"],
        inputs["qarw_reported_summary"],
    )

    sources = build_source_comparisons(
        inputs["literature_records"],
        qarw,
    )

    summary = {
        "qarw_reference_configuration_count": (
            qarw["reference_configuration_count"]
        ),
        "qarw_finite_recovery_bound_count": (
            qarw["finite_recovery_bound_count"]
        ),
        "literature_source_count": len(sources),
        "literature_observation_count": sum(
            row["observation_count"]
            for row in sources
        ),
        "known_shared_field_domain_count": sum(
            row["known_shared_field_domain_count"]
            for row in sources
        ),
        "unknown_field_domain_count": sum(
            row["unknown_field_domain_count"]
            for row in sources
        ),
        "source_comparison_status_counts": dict(
            sorted(Counter(
                row["comparison_status"]
                for row in sources
            ).items())
        ),
        "numerical_comparisons_calculated": 0,
        "cross_source_rankings_calculated": 0,
        "production_scale_predictions_calculated": 0,
    }

    return {
        "qarw": qarw,
        "source_comparisons": sources,
        "summary": summary,
        "verified_manifests": inputs["verified_manifests"],
    }
