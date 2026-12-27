"""Cross-field physical scaling and factory resource choices."""

from collections import Counter, defaultdict
from statistics import median

from ecc_parameterized_ecdlp_physical_comparisons import (
    METRICS,
    metric_change,
    require,
)

from benchmark_ecc_parameterized_ecdlp_physical_recovery import (
    row_sha256,
)


MODULI = (5, 7, 11, 17, 31, 61, 127, 251, 257)

POLICY_FIELDS = (
    "architecture",
    "inversion_schedule",
    "composition",
    "stage_policy",
    "mcx_policy",
    "epsilon_per_rotation",
)

FACTORY_OBJECTIVES = (
    "total_physical_qubits",
    "physical_runtime_s_99_percent_upper_bound",
    "physical_qubit_seconds_99_percent_upper_bound",
)


def select_full_width(reference):

    selected = sorted(
        (
            row
            for row in reference
            if row["scenario_id"] == "magic_1e-12"
            and row["k_bits"] == row["ell_bits"]
            == row["full_scalar_width"]
        ),
        key=lambda row: row["job_id"],
    )

    coverage = Counter(
        row["modulus"]
        for row in selected
    )

    require(
        len(selected) == 432
        and set(coverage) == set(MODULI)
        and set(coverage.values()) == {48},
        "Incomplete full-width scaling coverage.",
    )

    require(
        len({
            row["job_id"]
            for row in selected
        }) == len(selected),
        "Duplicate scaling configuration IDs.",
    )

    require(
        all(
            row["recovery_status"] == "CERTIFIED"
            for row in selected
        ),
        "Uncertified full-width reference configuration.",
    )

    return selected


def scaling_points(rows):

    return [
        {
            "source_job_id": row["job_id"],
            "case_id": row["case_id"],
            "modulus": row["modulus"],
            "field_bits": row["field_bits"],
            "full_scalar_width": row["full_scalar_width"],
            "scenario_id": row["scenario_id"],
            **{
                field: row[field]
                for field in POLICY_FIELDS + METRICS
            },
        }
        for row in rows
    ]


def summarize_fields(rows):

    grouped = defaultdict(list)

    for row in rows:

        grouped[row["modulus"]].append(row)

    summaries = []

    for modulus, group in sorted(grouped.items()):

        ranges = {}

        for metric in METRICS:

            values = [
                row[metric]
                for row in group
            ]

            ranges[metric] = {
                "minimum": min(values),
                "median": median(values),
                "maximum": max(values),
            }

        summaries.append({
            "modulus": modulus,
            "field_bits": group[0]["field_bits"],
            "configuration_count": len(group),
            "resource_ranges": ranges,
        })

    return summaries


def compare_adjacent_fields(rows):

    grouped = defaultdict(dict)

    for row in rows:

        key = tuple(
            row[field]
            for field in POLICY_FIELDS
        )

        modulus = row["modulus"]

        require(
            modulus not in grouped[key],
            "Duplicate modulus in scaling group.",
        )

        grouped[key][modulus] = row

    require(
        len(grouped) == 48,
        "Incorrect policy-matched scaling coverage.",
    )

    comparisons = []

    for key, group in sorted(grouped.items()):

        require(
            set(group) == set(MODULI),
            "Incomplete policy-matched scaling group.",
        )

        policy = dict(
            zip(POLICY_FIELDS, key)
        )

        for source_modulus, target_modulus in zip(
            MODULI,
            MODULI[1:],
        ):

            source = group[source_modulus]
            target = group[target_modulus]

            comparisons.append({
                "comparison_id": row_sha256({
                    "scope": "adjacent_physical_fields",
                    "source_job_id": source["job_id"],
                    "target_job_id": target["job_id"],
                }),
                "comparison_scope": (
                    "policy_matched_cross_field"
                ),
                "source_job_id": source["job_id"],
                "target_job_id": target["job_id"],
                "source_modulus": source_modulus,
                "target_modulus": target_modulus,
                "source_field_bits": source["field_bits"],
                "target_field_bits": target["field_bits"],
                "same_field_width": (
                    source["field_bits"]
                    == target["field_bits"]
                ),
                **policy,
                "metric_changes": {
                    metric: metric_change(
                        source[metric],
                        target[metric],
                    )
                    for metric in METRICS
                },
            })

    require(
        len(comparisons) == 384,
        "Incorrect adjacent field comparison coverage.",
    )

    require(
        sum(
            row["same_field_width"]
            for row in comparisons
        ) == 96,
        "Incorrect same-width comparison coverage.",
    )

    return comparisons


def choose_factories(rows):

    grouped = defaultdict(list)

    for row in rows:

        grouped[row["logical_job_id"]].append(row)

    require(
        len(grouped) == 432,
        "Incorrect factory choice coverage.",
    )

    choices = []

    for logical_job_id, group in sorted(
        grouped.items()
    ):

        ordered = sorted(
            group,
            key=lambda row: row["factories"],
        )

        require(
            [row["factories"] for row in ordered]
            == [1, 2, 4, 8, 16, 32],
            "Incomplete factory candidate coverage.",
        )

        require(
            all(
                row["recovery_status"] == "CERTIFIED"
                for row in ordered
            ),
            "Uncertified factory candidate.",
        )

        baseline = ordered[0]

        selected = {}

        for metric in FACTORY_OBJECTIVES:

            best = min(
                row[metric]
                for row in ordered
            )

            winners = [
                row
                for row in ordered
                if row[metric] == best
            ]

            selected[metric] = {
                "minimum_value": best,
                "factory_counts": [
                    row["factories"]
                    for row in winners
                ],
                "source_job_ids": [
                    row["job_id"]
                    for row in winners
                ],
            }

        choices.append({
            "logical_job_id": logical_job_id,
            "modulus": baseline["modulus"],
            "field_bits": baseline["field_bits"],
            **{
                field: baseline[field]
                for field in POLICY_FIELDS
            },
            "candidate_count": len(ordered),
            "optimal_choices": selected,
        })

    return choices


def summarize_factory_choices(choices):

    counts = Counter()

    for row in choices:

        for metric in FACTORY_OBJECTIVES:

            selected = row["optimal_choices"][metric]

            key = (
                metric,
                tuple(selected["factory_counts"]),
            )

            counts[key] += 1

    return [
        {
            "objective": metric,
            "optimal_factory_counts": list(factories),
            "configuration_count": count,
        }
        for (metric, factories), count
        in sorted(counts.items())
    ]


def collect_scaling(datasets):

    full_width = select_full_width(
        datasets["reference_recovery"]
    )

    choices = choose_factories(
        datasets["factory_recovery"]
    )

    return {
        "full_width_scaling": scaling_points(
            full_width
        ),
        "field_scaling_summary": summarize_fields(
            full_width
        ),
        "adjacent_field_comparisons": (
            compare_adjacent_fields(full_width)
        ),
        "factory_choices": choices,
        "factory_choice_summary": (
            summarize_factory_choices(choices)
        ),
    }
