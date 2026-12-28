"""Consolidated scientific reporting for ECDLP literature benchmarking."""

import json
import math
from collections import Counter
from pathlib import Path

from compare_qarw_ecdlp_literature import (
    verify_qarw_output_manifest,
)

from consolidate_ecc_ecdlp_literature import resource_level


LITERATURE_ROOT = Path(
    "benchmark_outputs/ecc_ecdlp_literature"
)

PARENT_ARTIFACTS = {
    "consolidated": {
        "normalized_observations.json",
        "source_coverage.json",
        "summary_metrics.json",
    },
    "logical_comparability": {
        "comparability_summary.json",
        "pairwise_assessments.json",
    },
    "logical_tradeoffs": {
        "tradeoff_summary.json",
        "resource_profiles.json",
        "variant_comparisons.json",
    },
    "qarw_comparison": {
        "comparison_summary.json",
        "methodology_comparison.json",
    },
    "physical_comparison": {
        "physical_profiles.json",
        "physical_pairwise_assessments.json",
        "controlled_physical_contrasts.json",
        "physical_comparison_summary.json",
        "qarw_physical_source_comparisons.json",
        "qarw_physical_summary.json",
    },
}


def load_json(path):
    return json.loads(
        path.read_text(encoding="utf-8")
    )


def load_verified_reporting_inputs(root=LITERATURE_ROOT):
    root = Path(root)

    manifests = {
        directory: verify_qarw_output_manifest(
            root / directory,
            required_names,
        )
        for directory, required_names
        in sorted(PARENT_ARTIFACTS.items())
    }

    def read(directory, filename):
        return load_json(root / directory / filename)

    return {
        "observations": read(
            "consolidated", "normalized_observations.json"
        )["records"],
        "source_coverage": read(
            "consolidated", "source_coverage.json"
        )["sources"],
        "logical_pairs": read(
            "logical_comparability", "pairwise_assessments.json"
        )["pairs"],
        "logical_comparability_summary": read(
            "logical_comparability", "comparability_summary.json"
        ),
        "logical_profiles": read(
            "logical_tradeoffs", "resource_profiles.json"
        )["profiles"],
        "logical_variants": read(
            "logical_tradeoffs", "variant_comparisons.json"
        )["comparisons"],
        "logical_tradeoff_summary": read(
            "logical_tradeoffs", "tradeoff_summary.json"
        )["summary"],
        "qarw_logical_comparison": read(
            "qarw_comparison", "comparison_summary.json"
        ),
        "physical_profiles": read(
            "physical_comparison", "physical_profiles.json"
        ),
        "physical_pairs": read(
            "physical_comparison",
            "physical_pairwise_assessments.json",
        ),
        "controlled_physical_contrasts": read(
            "physical_comparison",
            "controlled_physical_contrasts.json",
        ),
        "physical_summary": read(
            "physical_comparison",
            "physical_comparison_summary.json",
        ),
        "qarw_physical_sources": read(
            "physical_comparison",
            "qarw_physical_source_comparisons.json",
        ),
        "qarw_physical": read(
            "physical_comparison",
            "qarw_physical_summary.json",
        ),
        "parent_manifests": manifests,
    }


def observation_index(records):
    index = {}

    for record in records:
        identifier = record["normalized"]["observation_id"]

        if identifier in index:
            raise ValueError("Duplicate observation identifier")

        index[identifier] = record

    return index


def validate_profile_coverage(profiles, expected, record_key):
    seen = set()

    for profile in profiles:
        rows = profile[record_key]

        if profile["observation_count"] != len(rows):
            raise ValueError("Profile observation count mismatch")

        for record in rows:
            identifier = record["normalized"]["observation_id"]

            if identifier in seen:
                raise ValueError("Duplicate profile observation")

            if expected.get(identifier) != record:
                raise ValueError("Profile observation mismatch")

            seen.add(identifier)

    if seen != set(expected):
        raise ValueError("Incomplete profile observation coverage")


def pair_identifiers(pair, logical):
    if logical:
        return (
            pair["left"]["observation_id"],
            pair["right"]["observation_id"],
        )

    return (
        pair["left_observation_id"],
        pair["right_observation_id"],
    )


def validate_pair_coverage(
    pairs,
    expected,
    declared_statuses,
    logical,
):
    seen = set()
    statuses = Counter()

    metric_counts = Counter(
        row["normalized"]["metric_id"]
        for row in expected.values()
    )

    for pair in pairs:
        left, right = pair_identifiers(pair, logical)

        if left == right or left not in expected or right not in expected:
            raise ValueError("Invalid pair observation identifiers")

        key = frozenset((left, right))

        if key in seen:
            raise ValueError("Duplicate pair assessment")

        seen.add(key)

        left_metric = expected[left]["normalized"]["metric_id"]
        right_metric = expected[right]["normalized"]["metric_id"]

        if left_metric != right_metric or pair["metric_id"] != left_metric:
            raise ValueError("Pair metric mismatch")

        statuses[pair["status"]] += 1

    expected_count = sum(
        math.comb(count, 2)
        for count in metric_counts.values()
    )

    if len(seen) != expected_count:
        raise ValueError("Incomplete same-metric pair coverage")

    nonzero_statuses = {
        status: count
        for status, count in declared_statuses.items()
        if count
    }

    if dict(statuses) != nonzero_statuses:
        raise ValueError("Pair status count mismatch")


def validate_source_coverage(sources, records):
    counts = Counter()

    for row in records:
        normalized = row["normalized"]

        counts[
            (
                normalized["source_id"],
                resource_level(normalized["metric_id"]),
            )
        ] += 1

    registered = set()

    for source in sources:
        identifier = source["source_id"]

        if identifier in registered:
            raise ValueError("Duplicate registered source")

        registered.add(identifier)

        logical = counts[(identifier, "logical")]
        physical = counts[(identifier, "physical")]

        if (
            source["logical_count"] != logical
            or source["physical_count"] != physical
            or source["observation_count"] != logical + physical
        ):
            raise ValueError("Source coverage mismatch")

    if any(
        identifier not in registered
        for identifier, _ in counts
    ):
        raise ValueError("Observation source is not registered")


def reported_resource(record):
    normalized = record["normalized"]
    observation = record["observation"]
    context = observation["context"]

    return {
        "observation_id": normalized["observation_id"],
        "source_id": normalized["source_id"],
        "edition_identifier": normalized["edition_identifier"],
        "scenario_id": normalized["scenario_id"],
        "metric_id": normalized["metric_id"],
        "scope": normalized["scope"],
        "field_type": context.get("field_type"),
        "field_bits": context.get("field_bits"),
        "curve_id": context.get("curve_id"),
        "definition_id": context.get("definition_id"),
        "canonical_unit": normalized["canonical_unit"],
        "relation": normalized["relation"],
        "value_kind": normalized["value_kind"],
        "reported_value": observation[
            "reported_value"
        ]["original_text"],
        "normalized_values": normalized["values"],
        "evidence": observation["evidence"],
    }


def build_logical_resource_rows(profiles):
    rows = []

    for profile in profiles:
        for record in profile["records"]:
            rows.append({
                **reported_resource(record),
                "profile_id": profile["profile_id"],
                "execution_equivalence_established": (
                    profile["execution_equivalence_established"]
                ),
            })

    return sorted(
        rows,
        key=lambda row: row["observation_id"],
    )


def build_variant_evidence(variants, logical_pairs, index):
    pair_index = {
        pair["pair_id"]: pair
        for pair in logical_pairs
    }

    if len(pair_index) != len(logical_pairs):
        raise ValueError("Duplicate logical pair identifier")

    rows = []

    for variant in variants:
        if (
            variant["numerical_comparison_performed"]
            or variant["dominance_assessment_performed"]
        ):
            raise ValueError("Unexpected logical numerical claim")

        for assessment in variant["metric_assessments"]:
            pair = pair_index[assessment["pair_id"]]

            left = assessment["left_observation_id"]
            right = assessment["right_observation_id"]

            if set(pair_identifiers(pair, True)) != {left, right}:
                raise ValueError("Variant pair reference mismatch")

            if (
                pair["status"] != assessment["status"]
                or pair["metric_id"] != assessment["metric_id"]
            ):
                raise ValueError("Variant pair semantics mismatch")

            rows.append({
                "variant_pair_id": variant["variant_pair_id"],
                "source_id": variant["source_id"],
                "field_type": variant["field_type"],
                "field_bits": variant["field_bits"],
                "scope": variant["scope"],
                "metric_id": assessment["metric_id"],
                "status": assessment["status"],
                "left": reported_resource(index[left]),
                "right": reported_resource(index[right]),
                "restriction_reasons": assessment["reasons"],
                "numerical_comparison_performed": False,
            })

    return sorted(
        rows,
        key=lambda row: (
            row["source_id"],
            row["variant_pair_id"],
            row["metric_id"],
        ),
    )


def build_controlled_contrast_rows(contrasts, index):
    rows = []

    for contrast in contrasts:
        left = index[contrast["left_observation_id"]]
        right = index[contrast["right_observation_id"]]

        if (
            left["normalized"]["source_id"]
            != right["normalized"]["source_id"]
        ):
            raise ValueError("Cross-source numerical contrast")

        rows.append({
            "source_id": left["normalized"]["source_id"],
            "comparison_dimension": contrast[
                "comparison_dimension"
            ],
            "left": reported_resource(left),
            "right": reported_resource(right),
            "left_assumptions": left["observation"]["assumptions"],
            "right_assumptions": right["observation"]["assumptions"],
            "right_over_left_reported_ratio": contrast[
                "right_over_left_reported_ratio"
            ],
            "restriction": contrast["restriction"],
        })

    return rows


def build_field_domain_coverage(records, qarw_physical):
    counts = Counter()

    for record in records:
        normalized = record["normalized"]
        context = record["observation"]["context"]

        counts[(
            "published_literature",
            normalized["source_id"],
            resource_level(normalized["metric_id"]),
            context.get("field_type"),
            context.get("field_bits"),
            "observations",
        )] += 1

    for row in qarw_physical["field_ranges"]:
        counts[(
            "qarw_generated",
            "qarw_reference",
            "physical",
            "prime",
            row["field_bits"],
            "reference_configurations",
        )] += row["configuration_count"]

    rows = []

    for key, count in sorted(
        counts.items(),
        key=lambda item: tuple(
            str(value) for value in item[0]
        ),
    ):
        origin, source, level, field, bits, unit = key

        rows.append({
            "evidence_origin": origin,
            "source_id": source,
            "resource_level": level,
            "field_type": field,
            "field_bits": bits,
            "count_unit": unit,
            "count": count,
        })

    return rows


def build_hardware_coverage(source_comparisons):
    rows = []

    for source in source_comparisons:
        total = source["observation_count"]

        for field, coverage in sorted(
            source["hardware_assumption_coverage"].items()
        ):
            reported = sum(
                row["count"]
                for row in coverage["reported_values"]
            )

            missing = coverage["missing_count"]
            unknown = coverage["explicitly_unknown_count"]

            if reported + missing + unknown != total:
                raise ValueError("Hardware assumption coverage mismatch")

            rows.append({
                "source_id": source["source_id"],
                "assumption": field,
                "observation_count": total,
                "reported_count": reported,
                "missing_count": missing,
                "explicitly_unknown_count": unknown,
                "reported_values": coverage["reported_values"],
            })

    return rows


def build_consolidated_analysis(inputs):
    index = observation_index(inputs["observations"])

    logical = {
        key: row
        for key, row in index.items()
        if resource_level(row["normalized"]["metric_id"]) == "logical"
    }

    physical = {
        key: row
        for key, row in index.items()
        if resource_level(row["normalized"]["metric_id"]) == "physical"
    }

    if len(logical) + len(physical) != len(index):
        raise ValueError("Unclassified literature observations")

    validate_source_coverage(
        inputs["source_coverage"],
        inputs["observations"],
    )

    validate_profile_coverage(
        inputs["logical_profiles"],
        logical,
        "records",
    )

    validate_profile_coverage(
        inputs["physical_profiles"],
        physical,
        "observations",
    )

    logical_summary = inputs["logical_comparability_summary"]

    physical_summary = inputs["physical_summary"][
        "physical_literature"
    ]

    validate_pair_coverage(
        inputs["logical_pairs"],
        logical,
        logical_summary["status_counts"],
        True,
    )

    validate_pair_coverage(
        inputs["physical_pairs"],
        physical,
        physical_summary["comparison_status_counts"],
        False,
    )

    authorized = [
        pair for pair in inputs["physical_pairs"]
        if pair["numerical_comparison_performed"]
    ]

    if authorized != inputs["controlled_physical_contrasts"]:
        raise ValueError("Controlled physical contrast coverage mismatch")

    variants = build_variant_evidence(
        inputs["logical_variants"],
        inputs["logical_pairs"],
        logical,
    )

    tradeoffs = inputs["logical_tradeoff_summary"]

    if len(variants) != tradeoffs["variant_metric_assessment_count"]:
        raise ValueError("Logical variant assessment coverage mismatch")

    qarw_logical = inputs["qarw_logical_comparison"]["qarw"]
    qarw_physical = inputs["qarw_physical"]

    if (
        qarw_logical["full_width_configuration_count"]
        != qarw_physical["reference_configuration_count"]
    ):
        raise ValueError("QARW full-width reference coverage mismatch")

    datasets = {
        "scientific_source_coverage": sorted(
            inputs["source_coverage"],
            key=lambda row: row["source_id"],
        ),
        "scientific_field_domain_coverage": (
            build_field_domain_coverage(
                inputs["observations"],
                qarw_physical,
            )
        ),
        "logical_reported_resources": build_logical_resource_rows(
            inputs["logical_profiles"]
        ),
        "logical_variant_evidence": variants,
        "controlled_hardware_evidence": (
            build_controlled_contrast_rows(
                authorized,
                physical,
            )
        ),
        "hardware_assumption_coverage": build_hardware_coverage(
            inputs["qarw_physical_sources"]
        ),
        "qarw_reference_field_ranges": qarw_physical["field_ranges"],
    }

    summary = {
        "registered_literature_sources": len(
            inputs["source_coverage"]
        ),
        "represented_literature_sources": len({
            row["normalized"]["source_id"]
            for row in index.values()
        }),
        "total_literature_observations": len(index),
        "logical_observations": len(logical),
        "physical_observations": len(physical),
        "logical_profile_count": len(inputs["logical_profiles"]),
        "physical_profile_count": len(inputs["physical_profiles"]),
        "logical_pairwise_assessment_count": len(
            inputs["logical_pairs"]
        ),
        "physical_pairwise_assessment_count": len(
            inputs["physical_pairs"]
        ),
        "logical_pair_status_counts": logical_summary["status_counts"],
        "physical_pair_status_counts": physical_summary[
            "comparison_status_counts"
        ],
        "logical_variant_pair_count": len(inputs["logical_variants"]),
        "logical_variant_metric_assessment_count": len(variants),
        "logical_variant_status_counts": tradeoffs[
            "variant_metric_status_counts"
        ],
        "controlled_physical_contrast_count": len(authorized),
        "qarw_logical_configuration_count": qarw_logical[
            "configuration_count"
        ],
        "qarw_logical_finite_bound_count": qarw_logical[
            "finite_conservative_bound_count"
        ],
        "qarw_full_width_reference_count": qarw_physical[
            "reference_configuration_count"
        ],
        "qarw_physical_finite_bound_count": qarw_physical[
            "finite_recovery_bound_count"
        ],
        "qarw_logical_source_comparison_status_counts": (
            inputs["qarw_logical_comparison"]["summary"][
                "source_comparison_status_counts"
            ]
        ),
        "qarw_physical_source_comparison_status_counts": (
            inputs["physical_summary"]["qarw_comparison"][
                "source_comparison_status_counts"
            ]
        ),
        "cross_source_rankings_calculated": 0,
        "production_scale_predictions_calculated": 0,
        "dataset_counts": {
            name: len(rows)
            for name, rows in sorted(datasets.items())
        },
    }

    return {
        "summary": summary,
        "datasets": datasets,
        "qarw_logical": qarw_logical,
        "qarw_physical": qarw_physical,
        "parent_manifests": inputs["parent_manifests"],
    }


def render_scientific_report(analysis):
    summary = analysis["summary"]
    datasets = analysis["datasets"]

    logical = analysis["qarw_logical"]
    physical = analysis["qarw_physical"]

    lines = [
        "# Consolidated ECDLP Literature Benchmarking",
        "",
        "## 1. Research scope",
        "",
        "This report integrates source-reviewed published ECDLP "
        "resource observations with independently developed QARW "
        "logical and physical reference resource models.",
        "",
        "The comparison distinguishes methodological relevance from "
        "numerical equivalence. QARW reference workloads are not "
        "production elliptic curves.",
        "",
        "## 2. Research coverage",
        "",
        "| Measurement | Count |",
        "|---|---:|",
    ]

    coverage_keys = (
        "registered_literature_sources",
        "represented_literature_sources",
        "total_literature_observations",
        "logical_observations",
        "physical_observations",
        "logical_profile_count",
        "physical_profile_count",
        "logical_pairwise_assessment_count",
        "physical_pairwise_assessment_count",
        "logical_variant_pair_count",
        "logical_variant_metric_assessment_count",
        "controlled_physical_contrast_count",
    )

    for key in coverage_keys:
        label = key.replace("_", " ").capitalize()

        lines.append(f"| {label} | {summary[key]:,} |")

    lines.extend([
        "",
        "### Published source coverage",
        "",
        "| Source | Logical | Physical | Total | Evidence coverage |",
        "|---|---:|---:|---:|---|",
    ])

    for row in datasets["scientific_source_coverage"]:
        lines.append(
            f"| {row['source_id']} "
            f"| {row['logical_count']} "
            f"| {row['physical_count']} "
            f"| {row['observation_count']} "
            f"| {row['observation_coverage_status']} |"
        )

    lines.extend([
        "",
        "Registered sources without admitted quantitative observations "
        "are retained in the source coverage inventory.",
        "",
        "## 3. Logical resource observations and architecture variants",
        "",
        f"The logical analysis contains "
        f"{summary['logical_pairwise_assessment_count']} same-metric "
        "pairwise assessments.",
        "",
        "All logical variant metric assessments remain descriptive "
        "and contextual. No numerical improvement ratios or dominance "
        "claims are inferred from incomplete execution contracts.",
        "",
        "The logical variant evidence dataset retains individual "
        "reported values, normalized relations, source editions, "
        "scenario identifiers and pairwise restriction reasons.",
        "",
        "## 4. Physical resource and hardware comparisons",
        "",
        "The physical analysis preserves distinctions between "
        "single-execution, batch and amortized resource scopes.",
        "",
        "Only explicitly authorized source-specific contrasts may "
        "produce descriptive numerical ratios.",
        "",
        "| Changed dimension | Left constraint | Right constraint "
        "| Left reported qubits | Right reported qubits | Ratio |",
        "|---|---|---|---:|---:|---:|",
    ])

    for row in datasets["controlled_hardware_evidence"]:
        left = row["left_assumptions"]
        right = row["right_assumptions"]

        dimension = row["comparison_dimension"]

        if dimension == "maximum_runtime_constraint":
            left_condition = left["maximum_runtime_label"]
            right_condition = right["maximum_runtime_label"]
        else:
            left_condition = left["physical_error_rate"]
            right_condition = right["physical_error_rate"]

        ratio_data = row["right_over_left_reported_ratio"]

        ratio = (
            int(ratio_data["numerator"])
            / int(ratio_data["denominator"])
        )

        lines.append(
            f"| {dimension} "
            f"| {left_condition} "
            f"| {right_condition} "
            f"| {row['left']['reported_value']} "
            f"| {row['right']['reported_value']} "
            f"| {ratio:.6g} |"
        )

    lines.extend([
        "",
        "These are ratios of approximate published estimates, "
        "not independently reproduced hardware measurements.",
        "",
        "## 5. QARW logical reference model",
        "",
        f"- Logical configurations: "
        f"{logical['configuration_count']:,}.",
        f"- Full-width configurations: "
        f"{logical['full_width_configuration_count']}.",
        f"- Finite conservative logical recovery bounds: "
        f"{logical['finite_conservative_bound_count']:,}.",
        f"- Prime-field widths: {logical['field_bits']}.",
        "",
        "| Resource | Minimum | Maximum |",
        "|---|---:|---:|",
    ])

    for metric, values in logical["resource_ranges"].items():
        lines.append(
            f"| `{metric}` "
            f"| {values['minimum']:,} "
            f"| {values['maximum']:,} |"
        )

    lines.extend([
        "",
        "## 6. QARW physical reference model",
        "",
        f"- Physical model: `{physical['physical_model']}`.",
        f"- Full-width physical reference configurations: "
        f"{physical['reference_configuration_count']}.",
        f"- Finite recovery resource bounds: "
        f"{physical['finite_recovery_bound_count']}.",
        f"- Target recovery confidence: "
        f"{physical['target_recovery_confidence']:.0%}.",
        "",
        "| Resource | Minimum | Median | Maximum |",
        "|---|---:|---:|---:|",
    ])

    for ranges in (
        physical["execution_resource_ranges"],
        physical["recovery_resource_ranges"],
    ):
        for metric, values in ranges.items():
            formatted = [
                "Unavailable" if values[key] is None
                else f"{values[key]:,.6g}"
                for key in ("minimum", "median", "maximum")
            ]

            lines.append(
                f"| `{metric}` | "
                + " | ".join(formatted)
                + " |"
            )

    lines.extend([
        "",
        "The physical reference dataset corresponds to the selected "
        "full-width QARW cohort. Logical and physical counts must not "
        "be summed as independent workload configurations.",
        "",
        "## 7. Methodological conclusions and limitations",
        "",
        "- Published observations and QARW reference results "
        "have different workload and resource semantics.",
        "- Unknown execution contracts prohibit unsupported "
        "numerical logical resource comparisons.",
        "- Hardware assumptions and recovery models are preserved "
        "rather than silently harmonized.",
        "- Single execution, amortized runtime and recovery-adjusted "
        "cost bounds remain separate.",
        "- Recovery cost bounds are conditional on the adopted "
        "probability model.",
        "- No cross-source performance ranking is established.",
        "- No production-scale extrapolation is performed.",
        "- QARW results are not measurements of deployed quantum "
        "hardware or practical cryptographic attack costs.",
        "",
        "The scientific contribution is an independently developed "
        "and reproducible resource-analysis framework with explicit "
        "comparison semantics, traceable published evidence and "
        "conservative validation restrictions.",
        "",
    ])

    return "\n".join(lines)
