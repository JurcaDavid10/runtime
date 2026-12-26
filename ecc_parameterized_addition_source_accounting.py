"""Verified compositional source accounting for complete ECC addition."""

import hashlib
import json

from collections import Counter
from pathlib import Path

import qiskit

from ecc_parameterized_complete_addition import (
    COMPOSITIONS,
)


REPOSITORY_ROOT = Path(
    __file__
).resolve().parent


PRIOR_STUDIES = (
    "ecc_parameterized_point_predicates",
    "ecc_parameterized_point_doubling",
)


INVERSE_GATE_NAMES = {
    "x": "x",
    "cx": "cx",
    "ccx": "ccx",
    "mcx": "mcx",
    "rccx": "rccx_dg",
    "rccx_dg": "rccx",
}


def sha256_file(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def curve_key(row):
    return (
        row["modulus"],
        row["curve_a"],
        row["curve_b"],
    )


def load_verified_prior_resources(
    root=REPOSITORY_ROOT,
):
    """Load prior measurements after verifying their provenance."""

    root = Path(root)

    datasets = {}

    input_sha256 = {}

    for study in PRIOR_STUDIES:
        directory = (
            root
            / "benchmark_outputs"
            / study
            / "source"
        )

        manifest_path = (
            directory / "experiment_manifest.json"
        )

        manifest = json.loads(
            manifest_path.read_text(
                encoding="utf-8"
            )
        )

        if manifest["qiskit_version"] != qiskit.__version__:
            raise RuntimeError(
                f"Qiskit version mismatch: {study}"
            )

        input_sha256[
            str(manifest_path.relative_to(root))
        ] = sha256_file(manifest_path)

        for filename, expected in (
            manifest["source_sha256"].items()
        ):
            actual = sha256_file(
                root / filename
            )

            if actual != expected:
                raise RuntimeError(
                    f"Source checksum mismatch: {filename}"
                )

        for filename, expected in (
            manifest["output_sha256"].items()
        ):
            path = directory / filename

            actual = sha256_file(path)

            if actual != expected:
                raise RuntimeError(
                    f"Artifact checksum mismatch: {path}"
                )

            input_sha256[
                str(path.relative_to(root))
            ] = actual

        rows = json.loads(
            (
                directory / "source_resources.json"
            ).read_text(
                encoding="utf-8"
            )
        )

        if len(rows) != manifest["configuration_count"]:
            raise RuntimeError(
                f"Configuration count mismatch: {study}"
            )

        datasets[study] = rows

    selectors = {}

    for row in datasets[
        "ecc_parameterized_point_predicates"
    ]:
        if row["operation"] != "case_selection":
            continue

        key = curve_key(row)

        if key in selectors:
            raise RuntimeError(
                f"Duplicate selector: {key}"
            )

        selectors[key] = row

    doublers = {}

    for row in datasets[
        "ecc_parameterized_point_doubling"
    ]:
        key = (
            *curve_key(row),
            row["architecture"],
            row["inversion_schedule"],
        )

        if key in doublers:
            raise RuntimeError(
                f"Duplicate doubler: {key}"
            )

        doublers[key] = row

    return {
        "selectors": selectors,
        "doublers": doublers,
        "input_sha256": dict(
            sorted(input_sha256.items())
        ),
    }


def inverse_operation_counts(counts):
    """Compute source operation counts for an inverse circuit."""

    inverse = Counter()

    for name, count in counts.items():
        if name not in INVERSE_GATE_NAMES:
            raise ValueError(
                f"Unsupported source gate: {name}"
            )

        inverse[
            INVERSE_GATE_NAMES[name]
        ] += count

    return inverse


def derive_complete_resource_record(
    general,
    doubler,
    selector,
    layout,
):
    """Derive complete-addition resources without building its circuit.

    Expanded source operation counts are exact relative to
    the existing source gate basis.

    Depth metrics are conservative compositional upper
    bounds, not direct measurements of complete circuits.
    """

    composition = layout.composition

    if composition not in COMPOSITIONS:
        raise ValueError(
            f"Unsupported composition: {composition}"
        )

    if not (
        curve_key(general)
        == curve_key(doubler)
        == curve_key(selector)
    ):
        raise ValueError(
            "Component curve mismatch"
        )

    if (
        general["architecture"]
        != doubler["architecture"]
    ):
        raise ValueError(
            "Arithmetic architecture mismatch"
        )

    if (
        general["inversion_schedule"]
        != doubler["inversion_schedule"]
    ):
        raise ValueError(
            "Inversion schedule mismatch"
        )

    n = layout.field_bits

    point_bits = layout.point_bits

    coordinate_bits = 2 * n

    formula_copy_count = (
        coordinate_bits + point_bits
    )

    identity_copy_count = (
        2 * point_bits
    )

    infinity_copy_count = 2

    general_counts = general[
        "operation_counts"
    ]

    doubler_counts = doubler[
        "operation_counts"
    ]

    selector_counts = selector[
        "operation_counts"
    ]

    counts = Counter()

    # Each formula oracle is invoked at least once.

    counts.update(general_counts)
    counts.update(doubler_counts)

    # Compute and uncompute the case selector.

    counts.update(selector_counts)

    counts.update(
        inverse_operation_counts(
            selector_counts
        )
    )

    general_ops = general[
        "expanded_source_operations"
    ]

    doubler_ops = doubler[
        "expanded_source_operations"
    ]

    selector_ops = selector[
        "source_size"
    ]

    general_size = general[
        "hierarchical_size"
    ]

    doubler_size = doubler[
        "hierarchical_size"
    ]

    general_depth = general[
        "expanded_source_depth_upper_bound"
    ]

    doubler_depth = doubler[
        "expanded_source_depth_upper_bound"
    ]

    selector_depth = selector[
        "source_depth"
    ]

    overhead = (
        2 * selector_ops
        + identity_copy_count
        + infinity_copy_count
    )

    depth_overhead = (
        2 * selector_depth
        + identity_copy_count
        + infinity_copy_count
    )

    if composition == "candidate_copy":

        # Both formula oracles must be uncomputed.

        counts.update(
            inverse_operation_counts(
                general_counts
            )
        )

        counts.update(
            inverse_operation_counts(
                doubler_counts
            )
        )

        # Conditional copying of the candidate point.

        counts["ccx"] += (
            formula_copy_count
        )

        expected_operations = (
            2 * general_ops
            + 2 * doubler_ops
            + overhead
            + formula_copy_count
        )

        hierarchical_size = (
            2 * general_size
            + 2 * doubler_size
            + overhead
            + formula_copy_count
        )

        expanded_depth_upper_bound = (
            2 * general_depth
            + 2 * doubler_depth
            + depth_overhead
            + formula_copy_count
        )

        hierarchical_depth_upper_bound = (
            2 * general["hierarchical_depth"]
            + 2 * doubler["hierarchical_depth"]
            + depth_overhead
            + formula_copy_count
        )

    else:

        # General output: 2n CX -> CCX.
        # Doubler infinity output: 1 CX -> CCX.

        cx_replacements = (
            coordinate_bits + 1
        )

        counts["cx"] -= cx_replacements
        counts["ccx"] += cx_replacements

        # Doubler coordinate output: 2n CCX -> MCX.

        counts["ccx"] -= coordinate_bits
        counts["mcx"] += coordinate_bits

        expected_operations = (
            general_ops
            + doubler_ops
            + overhead
        )

        hierarchical_size = (
            general_size
            + doubler_size
            + overhead
        )

        # Allow extra serialization of output writes
        # sharing a common external case control.

        expanded_depth_upper_bound = (
            general_depth
            + doubler_depth
            + depth_overhead
            + formula_copy_count
        )

        hierarchical_depth_upper_bound = (
            general["hierarchical_depth"]
            + doubler["hierarchical_depth"]
            + depth_overhead
            + formula_copy_count
        )

    # Identity branches.

    counts["ccx"] += identity_copy_count

    # Both canonical infinity branches.

    counts["cx"] += infinity_copy_count

    if any(
        count < 0
        for count in counts.values()
    ):
        raise RuntimeError(
            "Negative derived gate count"
        )

    counts = {
        str(name): int(count)
        for name, count in sorted(
            counts.items()
        )
        if count
    }

    if sum(counts.values()) != expected_operations:
        raise RuntimeError(
            "Compositional operation count mismatch"
        )

    # Preserve the measured row's schema and replace
    # the complete-addition-specific resource fields.

    row = dict(general)

    row.update({
        "operation": "complete_addition",
        "composition": composition,
        "resource_scope": (
            "verified_hierarchical_composition"
        ),
        "num_qubits": layout.num_qubits,
        "data_qubits": layout.case_offset,
        "workspace_qubits": (
            layout.num_qubits
            - layout.case_offset
        ),
        "candidate_qubits": (
            layout.candidate_bits
        ),
        "hierarchical_size": hierarchical_size,

        # Do not claim a direct depth measurement
        # for a circuit that was not constructed.

        "hierarchical_depth": None,

        "hierarchical_depth_upper_bound": (
            hierarchical_depth_upper_bound
        ),
        "expanded_source_operations": (
            expected_operations
        ),
        "expanded_source_depth_upper_bound": (
            expanded_depth_upper_bound
        ),
        "depth_bound_method": (
            "conservative_serial_composition"
        ),
        "operation_counts": counts,
    })

    return row