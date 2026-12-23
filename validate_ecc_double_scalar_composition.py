"""Independently predict ECC double-scalar logical resources."""

import argparse
import json
import math
import sys

from pathlib import Path

from benchmark_memory_guard import GIB, GuardLimits

from benchmark_ecc_scalar_multiplication import (
    run_construction_plan,
    write_json,
    write_csv,
)

from benchmark_ecc_double_scalar_logical import (
    OUTPUT_ROOT,
    DEFAULT_REFERENCE,
    OPERATION,
    DECOMPOSITION_METHOD,
    make_job,
    make_plan as make_logical_plan,
    load_construction_reference,
    reference_key,
    validate_logical_result,
)

from consolidate_ecc_double_scalar_logical import (
    sha256_file,
)

from validate_ecc_scalar_composition import (
    WIDTHS,
    METHOD,
    METRICS,
    IDS as SCALAR_IDS,
    COMPONENT_FIELDS as SCALAR_COMPONENT_FIELDS,
    PREDICTION_FIELDS as SCALAR_PREDICTION_FIELDS,
    STATUS_FIELDS,
    make_plan as make_component_plan,
    build_component_profile,
    predict_prefixes,
    compare_prediction,
    validate_metrics,
)


DEFAULT_LOGICAL = (
    Path(OUTPUT_ROOT)
    / "logical_consolidated"
    / "logical_resources.json"
)

DEFAULT_OUTPUT = (
    Path(OUTPUT_ROOT) / "composition_validated"
)

IDS = (
    "job_id",
    "architecture",
    "k_bits",
    "ell_bits",
    "total_scalar_bits",
    "mcx_policy",
)

COMPONENT_FIELDS = SCALAR_COMPONENT_FIELDS + (
    "base_g",
    "base_q",
    "addends_q",
    "encoded_addends_q",
)

PREDICTION_FIELDS = IDS + tuple(
    field
    for field in SCALAR_PREDICTION_FIELDS
    if field not in SCALAR_IDS
)


def predict_pair(
    component,
    source_matrix,
    lowered_matrix,
    t_matrix,
    k_bits,
    ell_bits,
):
    """Propagate dependencies through the exact G-then-Q schedule."""

    if (
        type(k_bits) is not int
        or type(ell_bits) is not int
        or k_bits not in WIDTHS
        or ell_bits not in WIDTHS
    ):

        raise ValueError("Invalid scalar register width.")

    g_encodings = component["encoded_addends"]
    q_encodings = component["encoded_addends_q"]

    if len(g_encodings) < k_bits or len(q_encodings) < ell_bits:

        raise ValueError("Insufficient precomputed addends.")

    scheduled = {
        **component,
        "encoded_addends": (
            g_encodings[:k_bits]
            + q_encodings[:ell_bits]
        ),
    }

    prediction = predict_prefixes(
        scheduled,
        source_matrix,
        lowered_matrix,
        t_matrix,
    )[-1]

    prediction.pop("scalar_bits")

    prediction.update(
        make_job(
            component["architecture"],
            k_bits,
            ell_bits,
            component["mcx_policy"],
        )
    )

    return prediction


def predict_configurations(
    component,
    source_matrix,
    lowered_matrix,
    t_matrix,
):

    return [
        predict_pair(
            component,
            source_matrix,
            lowered_matrix,
            t_matrix,
            width,
            width,
        )
        for width in WIDTHS
    ]


def component_worker(architecture, policy, result_file):

    from ecc_reference import GENERATOR, PUBLIC_KEY

    from ecc_point_encoding import encode_point

    from ecc_scalar_multiplication import precompute_addends

    component, source_matrix, lowered_matrix, t_matrix = (
        build_component_profile(architecture, policy)
    )

    q_addends = precompute_addends(
        PUBLIC_KEY,
        max(WIDTHS),
    )

    component.update(
        base_g=list(GENERATOR),
        base_q=list(PUBLIC_KEY),
        addends_q=[
            list(point) if point is not None else None
            for point in q_addends
        ],
        encoded_addends_q=[
            encode_point(point)
            for point in q_addends
        ],
    )

    predictions = predict_configurations(
        component,
        source_matrix,
        lowered_matrix,
        t_matrix,
    )

    write_json(
        result_file,
        {
            "job_id": component["job_id"],
            "architecture": architecture,
            "mcx_policy": policy,
            "component": component,
            "predictions": predictions,
        },
    )

    print(
        f"Standalone component T={component['t_count']}, "
        f"T-depth={component['t_depth']}; "
        f"predicted {len(predictions)} configurations.",
        flush=True,
    )


def load_logical_reference(path, construction_path):

    path = Path(path)

    construction, construction_hash = (
        load_construction_reference(construction_path)
    )

    manifest_path = (
        path.parent / "consolidation_manifest.json"
    )

    manifest = json.loads(
        manifest_path.read_text()
    )

    plan = {
        job["job_id"]: job
        for job in make_logical_plan("scaling")
    }

    expected_count = len(plan)

    if (
        manifest.get("stage") != "logical_consolidation"
        or manifest.get("operation") != OPERATION
        or manifest.get("decomposition_method") != DECOMPOSITION_METHOD
        or manifest.get("source_is_untranspiled") is not True
        or manifest.get("expected_configurations") != expected_count
        or manifest.get("measured_configurations") != expected_count
        or manifest.get("construction_reference_sha256") != construction_hash
    ):

        raise ValueError("Invalid logical reference manifest.")

    expected_files = {
        "logical_resources.json",
        "logical_resources.csv",
        "configuration_status.csv",
    }

    hashes = manifest["output_sha256"]

    if set(hashes) != expected_files:

        raise ValueError("Unexpected logical output hash set.")

    for filename, digest in hashes.items():

        if sha256_file(path.parent / filename) != digest:

            raise ValueError(
                f"Logical reference hash mismatch: {filename}"
            )

    if sha256_file(path) != hashes["logical_resources.json"]:

        raise ValueError("Incorrect logical reference file.")

    rows = json.loads(path.read_text())

    if not isinstance(rows, list) or len(rows) != expected_count:

        raise ValueError("Incomplete logical reference dataset.")

    indexed = {}

    for row in rows:

        job_id = row["job_id"]

        if job_id not in plan or job_id in indexed:

            raise ValueError(
                f"Unexpected or duplicate reference: {job_id}"
            )

        job = plan[job_id]

        validate_logical_result(
            row,
            job,
            construction[reference_key(job)],
        )

        indexed[job_id] = row

    return indexed, {
        "logical_reference_sha256": sha256_file(path),
        "logical_manifest_sha256": sha256_file(manifest_path),
        "construction_reference_sha256": construction_hash,
    }


def validate_worker_result(result, job, references):

    from ecc_reference import GENERATOR, PUBLIC_KEY

    from ecc_point_encoding import encode_point

    from ecc_scalar_multiplication import precompute_addends

    component = result["component"]

    validate_metrics(component)

    for field in ("job_id", "architecture", "mcx_policy"):

        if (
            result[field] != job[field]
            or component[field] != job[field]
        ):

            raise ValueError(
                f"Component metadata mismatch: {field}"
            )

    if (
        component["method"] != METHOD
        or component["decomposition_method"] != DECOMPOSITION_METHOD
    ):

        raise ValueError("Unexpected component prediction method.")

    for base_field, encoding_field, base in (
        ("base_g", "encoded_addends", GENERATOR),
        ("base_q", "encoded_addends_q", PUBLIC_KEY),
    ):

        expected_encodings = [
            encode_point(point)
            for point in precompute_addends(base, max(WIDTHS))
        ]

        if (
            component[base_field] != list(base)
            or component[encoding_field] != expected_encodings
        ):

            raise ValueError(
                f"Component addend mismatch: {base_field}"
            )

    predictions = result["predictions"]

    if [
        (row["k_bits"], row["ell_bits"])
        for row in predictions
    ] != [
        (width, width) for width in WIDTHS
    ]:

        raise ValueError("Missing or duplicate prediction widths.")

    comparisons = []

    for row in predictions:

        expected_job = make_job(
            job["architecture"],
            row["k_bits"],
            row["ell_bits"],
            job["mcx_policy"],
        )

        if any(
            row[key] != value
            for key, value in expected_job.items()
        ):

            raise ValueError("Prediction metadata mismatch.")

        if (
            row["component_job_id"] != job["job_id"]
            or row["component_applications"]
            != row["total_scalar_bits"]
        ):

            raise ValueError("Invalid composition metadata.")

        expected_x = 2 * sum(
            value.bit_count()
            for value in (
                component["encoded_addends"][:row["k_bits"]]
                + component["encoded_addends_q"][:row["ell_bits"]]
            )
        )

        if row["constant_x_operations"] != expected_x:

            raise ValueError("Incorrect constant loading overhead.")

        measured = references[row["job_id"]]

        for field in (
            "field_modulus",
            "curve_order",
            "qiskit_version",
            "point_bits",
            "base_g",
            "base_q",
        ):

            if component[field] != measured[field]:

                raise ValueError(
                    f"Component/reference mismatch: {field}"
                )

        comparisons.append(
            compare_prediction(
                row,
                measured,
                ids=IDS,
            )
        )

    return component, comparisons


def run_experiment(
    directory,
    reference,
    construction_reference,
    limits,
    budget,
):

    directory = Path(directory)

    if directory.exists():

        raise FileExistsError(
            f"Output directory already exists: {directory}"
        )

    references, hashes = load_logical_reference(
        reference,
        construction_reference,
    )

    plan = make_component_plan()

    expected_predictions = len(plan) * len(WIDTHS)

    validated = {}

    def validate_worker(result, job):

        validated[job["job_id"]] = validate_worker_result(
            result,
            job,
            references,
        )

    def save_progress(output, manifest, rows):

        profiles = []
        comparisons = []

        for result in rows:

            component, predictions = validated[
                result["job_id"]
            ]

            profiles.append(component)
            comparisons.extend(predictions)

        matched = sum(
            row["prediction_status"] == "exact_match"
            for row in comparisons
        )

        manifest.update(
            component_count=len(profiles),
            expected_component_count=len(plan),
            predictions_compared=len(comparisons),
            expected_prediction_count=expected_predictions,
            exact_prediction_count=matched,
            exact_metric_count=sum(
                row["matched_metric_count"]
                for row in comparisons
            ),
            expected_metric_count=(
                expected_predictions * len(METRICS)
            ),
            prediction_validation_status=(
                "predictions_validated"
                if matched == expected_predictions
                else "finished_with_mismatches"
                if len(comparisons) == expected_predictions
                else "incomplete"
            ),
        )

        write_json(
            output / "component_profiles.json",
            profiles,
        )

        write_csv(
            output / "component_profiles.csv",
            profiles,
            COMPONENT_FIELDS,
        )

        write_json(
            output / "composition_predictions.json",
            comparisons,
        )

        write_csv(
            output / "composition_predictions.csv",
            comparisons,
            PREDICTION_FIELDS,
        )

        write_csv(
            output / "configuration_status.csv",
            manifest["jobs"],
            STATUS_FIELDS,
        )

        manifest["output_sha256"] = {
            filename: sha256_file(output / filename)
            for filename in (
                "component_profiles.json",
                "component_profiles.csv",
                "composition_predictions.json",
                "composition_predictions.csv",
                "configuration_status.csv",
            )
        }

        write_json(
            output / "experiment_manifest.json",
            manifest,
        )

    result = run_construction_plan(
        "composition",
        directory,
        limits,
        budget,
        operation=OPERATION,
        jobs=plan,
        worker_script=Path(__file__),
        worker_arguments=lambda job: [
            job["architecture"],
            job["mcx_policy"],
        ],
        publish_progress=save_progress,
        validate_worker_result=validate_worker,
        manifest_metadata={
            "stage": "composition",
            "method": METHOD,
            "decomposition_method": DECOMPOSITION_METHOD,
            "source_is_untranspiled": True,
            "full_double_scalar_circuit_constructed": False,
            "fitted_to_double_scalar_measurements": False,
            "scalar_widths": list(WIDTHS),
            "logical_reference": str(reference),
            "construction_reference": str(construction_reference),
            **hashes,
        },
    )

    manifest = json.loads(
        (directory / "experiment_manifest.json").read_text()
    )

    print(
        f"Components measured: "
        f"{manifest['component_count']}/{len(plan)}"
    )

    print(
        f"Configurations matched: "
        f"{manifest['exact_prediction_count']}/"
        f"{expected_predictions}"
    )

    print(
        f"Exact metric matches: "
        f"{manifest['exact_metric_count']}/"
        f"{manifest['expected_metric_count']}"
    )

    if result:

        return result

    return (
        0
        if manifest["prediction_validation_status"]
        == "predictions_validated"
        else 1
    )


def main(argv=None):

    argv = list(sys.argv[1:] if argv is None else argv)

    if argv and argv[0] == "_worker":

        parser = argparse.ArgumentParser()

        parser.add_argument(
            "architecture",
            choices=("baseline", "optimized_rccx"),
        )

        parser.add_argument(
            "policy",
            choices=("ccx_chain", "rccx_chain"),
        )

        parser.add_argument("result_file", type=Path)

        args = parser.parse_args(argv[1:])

        component_worker(
            args.architecture,
            args.policy,
            args.result_file,
        )

        return 0

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--reference",
        type=Path,
        default=DEFAULT_LOGICAL,
    )

    parser.add_argument(
        "--construction-reference",
        type=Path,
        default=DEFAULT_REFERENCE,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    parser.add_argument(
        "--memory-limit-gib",
        type=float,
        default=6,
    )

    parser.add_argument(
        "--reserve-gib",
        type=float,
        default=2,
    )

    parser.add_argument(
        "--job-timeout-seconds",
        type=float,
        default=1800,
    )

    parser.add_argument(
        "--session-budget-seconds",
        type=float,
        default=7200,
    )

    parser.add_argument(
        "--plan-only",
        action="store_true",
    )

    args = parser.parse_args(argv)

    numeric = (
        args.memory_limit_gib,
        args.reserve_gib,
        args.job_timeout_seconds,
        args.session_budget_seconds,
    )

    if (
        not all(math.isfinite(value) for value in numeric)
        or args.memory_limit_gib <= 0
        or args.reserve_gib < 0
        or args.job_timeout_seconds <= 0
        or args.session_budget_seconds <= 0
    ):

        parser.error("Invalid resource guard limits.")

    try:

        limits = GuardLimits(
            memory_limit_bytes=int(args.memory_limit_gib * GIB),
            reserve_bytes=int(args.reserve_gib * GIB),
            timeout_seconds=args.job_timeout_seconds,
        )

        if args.plan_only:

            print(json.dumps({
                "method": METHOD,
                "component_jobs": make_component_plan(),
                "prediction_configurations": (
                    make_logical_plan("scaling")
                ),
                "expected_metric_count": (
                    len(make_logical_plan("scaling"))
                    * len(METRICS)
                ),
                "full_double_scalar_circuit_constructed": False,
            }, indent=2))

            return 0

        return run_experiment(
            args.output_dir,
            args.reference,
            args.construction_reference,
            limits,
            args.session_budget_seconds,
        )

    except (OSError, ValueError, KeyError) as exc:

        parser.error(str(exc))


if __name__ == "__main__":

    raise SystemExit(main())
