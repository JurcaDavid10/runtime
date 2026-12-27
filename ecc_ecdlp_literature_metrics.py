"""Metric definitions and conservative comparison rules for ECDLP literature."""

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Optional, Tuple


@dataclass(frozen=True)
class MetricDefinition:
    resource_level: str
    canonical_unit: str
    description: str
    requires_gate_basis: bool = False


METRIC_DEFINITIONS = MappingProxyType({
    "logical_qubits": MetricDefinition(
        "logical", "qubits",
        "Logical qubit requirement under the stated accounting convention.",
    ),
    "t_count": MetricDefinition(
        "logical", "gates", "Number of T or T-dagger gates.", True,
    ),
    "toffoli_count": MetricDefinition(
        "logical", "gates", "Number of Toffoli gates.", True,
    ),
    "ccz_count": MetricDefinition(
        "logical", "gates", "Number of CCZ gates.", True,
    ),
    "cnot_count": MetricDefinition(
        "logical", "gates", "Number of CNOT gates.", True,
    ),
    "clifford_count": MetricDefinition(
        "logical", "gates", "Number of Clifford gates.", True,
    ),
    "t_depth": MetricDefinition(
        "logical", "layers", "Number of sequential T-gate layers.", True,
    ),
    "toffoli_depth": MetricDefinition(
        "logical", "layers", "Number of sequential Toffoli layers.", True,
    ),
    "circuit_depth": MetricDefinition(
        "logical", "layers", "Circuit depth under the stated basis.", True,
    ),
    "total_physical_qubits": MetricDefinition(
        "physical", "qubits",
        "Physical qubit requirement under the stated hardware model.",
    ),
    "runtime_s": MetricDefinition(
        "physical", "seconds",
        "Execution time under the stated physical resource model.",
    ),
    "result_throughput": MetricDefinition(
        "physical", "results_per_second",
        "Rate of producing results under the stated execution model.",
    ),
    "physical_qubit_seconds": MetricDefinition(
        "physical", "qubit_seconds",
        "Physical space-time cost under the stated accounting convention.",
    ),
})


VALUE_KINDS = frozenset({
    "exact",
    "estimate",
    "upper_bound",
    "lower_bound",
    "estimated_upper_bound",
    "estimated_lower_bound",
    "interval",
})


RESOURCE_SCOPES = frozenset({
    "component",
    "single_execution",
    "expected_recovery",
    "target_confidence_recovery",
    "fixed_execution_budget",
    "batch_execution",
    "amortized_per_result",
    "steady_state_throughput",
})


RECOVERY_SCOPES = frozenset({
    "expected_recovery",
    "target_confidence_recovery",
})


@dataclass(frozen=True)
class ComparisonContext:
    """Reviewed semantic metadata for one resource observation.

    None represents unavailable or insufficiently verified information.
    Shared identifiers must represent reviewed semantic equivalence,
    rather than merely similar terminology across publications.
    """

    metric_id: str
    definition_id: Optional[str] = None
    value_kind: Optional[str] = None
    scope: Optional[str] = None
    workload_id: Optional[str] = None
    field_type: Optional[str] = None
    field_bits: Optional[int] = None
    curve_id: Optional[str] = None
    execution_contract_id: Optional[str] = None
    gate_basis_id: Optional[str] = None
    component_id: Optional[str] = None
    physical_assumption_id: Optional[str] = None
    recovery_model_id: Optional[str] = None
    target_confidence: Optional[float] = None

    def __post_init__(self):
        if self.metric_id not in METRIC_DEFINITIONS:
            raise ValueError(f"Unknown metric: {self.metric_id}")

        for name in (
            "definition_id",
            "workload_id",
            "curve_id",
            "execution_contract_id",
            "gate_basis_id",
            "component_id",
            "physical_assumption_id",
            "recovery_model_id",
        ):
            value = getattr(self, name)

            if value is not None and (
                not isinstance(value, str)
                or not value
                or value.strip() != value
            ):
                raise ValueError(f"Invalid identifier: {name}")

        if (
            self.value_kind is not None
            and self.value_kind not in VALUE_KINDS
        ):
            raise ValueError("Invalid value kind")

        if self.scope is not None and self.scope not in RESOURCE_SCOPES:
            raise ValueError("Invalid resource scope")

        if self.field_type not in (None, "prime", "binary"):
            raise ValueError("Invalid field type")

        if self.field_bits is not None and (
            type(self.field_bits) is not int or self.field_bits < 1
        ):
            raise ValueError("Invalid field width")

        if self.target_confidence is not None:
            value = self.target_confidence

            if (
                type(value) not in (int, float)
                or not isfinite(value)
                or not 0 < value <= 1
            ):
                raise ValueError("Invalid target confidence")

            if self.scope != "target_confidence_recovery":
                raise ValueError(
                    "Target confidence requires target-confidence scope"
                )

        if self.component_id is not None and self.scope != "component":
            raise ValueError("Component identifier requires component scope")

        if (
            self.recovery_model_id is not None
            and self.scope not in RECOVERY_SCOPES
        ):
            raise ValueError("Recovery model requires recovery scope")

        definition = METRIC_DEFINITIONS[self.metric_id]

        if (
            self.metric_id == "result_throughput"
            and self.scope not in (None, "steady_state_throughput")
        ):
            raise ValueError(
                "Throughput metric requires throughput scope"
            )

        if (
            self.scope == "steady_state_throughput"
            and self.metric_id != "result_throughput"
        ):
            raise ValueError(
                "Throughput scope requires throughput metric"
            )

        if (
            self.scope == "amortized_per_result"
            and definition.canonical_unit not in {
                "gates", "seconds", "qubit_seconds"
            }
        ):
            raise ValueError(
                "Metric does not support amortized per-result scope"
            )

        if (
            self.physical_assumption_id is not None
            and definition.resource_level != "physical"
        ):
            raise ValueError(
                "Physical assumptions require a physical metric"
            )


@dataclass(frozen=True)
class ComparisonDecision:
    status: str
    reasons: Tuple[str, ...]

    @property
    def direct_comparison_allowed(self) -> bool:
        return self.status == "comparable"


def assess_comparability(
    left: ComparisonContext,
    right: ComparisonContext,
) -> ComparisonDecision:
    """Determine eligibility for a matched resource comparison.

    This function does not convert values, derive cost ratios,
    establish source correctness, or extrapolate resource estimates.
    """

    if left.metric_id != right.metric_id:
        return ComparisonDecision(
            "incompatible",
            ("different_metric",),
        )

    definition = METRIC_DEFINITIONS[left.metric_id]

    required = [
        "definition_id",
        "value_kind",
        "scope",
        "workload_id",
        "field_type",
        "field_bits",
        "curve_id",
        "execution_contract_id",
    ]

    if definition.requires_gate_basis:
        required.append("gate_basis_id")

    if definition.resource_level == "physical":
        required.append("physical_assumption_id")

    scopes = {left.scope, right.scope}

    if "component" in scopes:
        required.append("component_id")

    if scopes.intersection(RECOVERY_SCOPES):
        required.append("recovery_model_id")

    if "target_confidence_recovery" in scopes:
        required.append("target_confidence")

    reasons = []

    for field in required:
        left_value = getattr(left, field)
        right_value = getattr(right, field)

        if left_value is None or right_value is None:
            reasons.append(f"missing:{field}")
        elif left_value != right_value:
            reasons.append(f"different:{field}")

    if reasons:
        return ComparisonDecision(
            "contextual_only",
            tuple(reasons),
        )

    return ComparisonDecision("comparable", ())


def main():
    print("=" * 72)
    print("ECDLP LITERATURE METRIC CATALOG")
    print("=" * 72)

    for metric_id, definition in METRIC_DEFINITIONS.items():
        print(
            f"{metric_id:28s} "
            f"{definition.resource_level:8s} "
            f"{definition.canonical_unit}"
        )

    logical = sum(
        item.resource_level == "logical"
        for item in METRIC_DEFINITIONS.values()
    )

    physical = sum(
        item.resource_level == "physical"
        for item in METRIC_DEFINITIONS.values()
    )

    print()
    print(f"Registered metrics: {len(METRIC_DEFINITIONS)}")
    print(f"Logical metrics: {logical}")
    print(f"Physical metrics: {physical}")
    print()
    print("Comparison statuses:")
    print("  comparable")
    print("  contextual_only")
    print("  incompatible")
    print()
    print("PASS: Literature metric catalog loaded.")


if __name__ == "__main__":
    main()
