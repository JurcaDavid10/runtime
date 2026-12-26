"""Complete hierarchical reversible addition for parameterized ECC."""

from dataclasses import dataclass

from qiskit import QuantumCircuit

from ecc_point_encoding import (
    ECAdditionCase,
)

from ecc_parameterized_point_encoding import (
    PointEncoding,
)

from ecc_parameterized_case_selection import (
    CaseSelectionLayout,
    build_ec_case_selector,
)

from ecc_parameterized_point_addition import (
    PointAdditionLayout,
    build_ec_point_adder,
)

from ecc_parameterized_point_doubling import (
    PointDoublingLayout,
    build_ec_point_doubler,
)


COMPOSITIONS = (
    "candidate_copy",
    "controlled_copy",
)


@dataclass(frozen=True)
class CompleteAdditionLayout:
    """Register layout for complete parameterized group addition."""

    encoding: PointEncoding
    architecture: str = "exact_mcx"
    schedule: str = "factorized"
    composition: str = "controlled_copy"

    def __post_init__(self):
        if not isinstance(self.encoding, PointEncoding):
            raise TypeError("Expected a PointEncoding")

        if self.composition not in COMPOSITIONS:
            raise ValueError(
                f"Unsupported composition: {self.composition}"
            )

        # Validate arithmetic architecture and schedule.

        PointAdditionLayout(
            self.encoding,
            self.architecture,
            self.schedule,
        )

        PointDoublingLayout(
            self.encoding,
            self.architecture,
            self.schedule,
        )

    @property
    def field_bits(self):
        return self.encoding.coordinate_bits

    @property
    def point_bits(self):
        return self.encoding.point_bits

    @property
    def coordinate_pair_bits(self):
        return 2 * self.field_bits

    @property
    def p_offset(self):
        return 0

    @property
    def q_offset(self):
        return self.point_bits

    @property
    def output_offset(self):
        return 2 * self.point_bits

    @property
    def case_offset(self):
        return 3 * self.point_bits

    @property
    def case_bits(self):
        return len(ECAdditionCase)

    @property
    def candidate_offset(self):
        return self.case_offset + self.case_bits

    @property
    def candidate_bits(self):
        if self.composition == "candidate_copy":
            return self.point_bits

        return 0

    @property
    def work_offset(self):
        return (
            self.candidate_offset
            + self.candidate_bits
        )

    @property
    def addition_work_bits(self):
        layout = PointAdditionLayout(
            self.encoding,
            self.architecture,
            self.schedule,
        )

        return (
            layout.num_qubits
            - layout.workspace_offset
        )

    @property
    def doubling_work_bits(self):
        layout = PointDoublingLayout(
            self.encoding,
            self.architecture,
            self.schedule,
        )

        return (
            layout.num_qubits
            - layout.workspace_offset
        )

    @property
    def selector_work_bits(self):
        layout = CaseSelectionLayout(
            self.encoding
        )

        return (
            layout.num_qubits
            - layout.work_offset
        )

    @property
    def workspace_bits(self):
        return max(
            self.addition_work_bits,
            self.doubling_work_bits,
            self.selector_work_bits,
        )

    @property
    def num_qubits(self):
        return (
            self.work_offset
            + self.workspace_bits
        )


def _controlled_copy(
    circuit,
    control,
    source,
    target,
):
    """Conditionally XOR a register into a second register."""

    if len(source) != len(target):
        raise ValueError("Register widths must match")

    for first, second in zip(source, target):
        circuit.ccx(
            control,
            first,
            second,
        )


def _append_selected_output(
    circuit,
    formula,
    mapping,
    control,
    output_offset,
    output_bits,
):
    """Control only the formula's final output XOR operations.

    Arithmetic operations are left unchanged.

    The formula must write each output qubit exactly once,
    through a CX or CCX operation, and must never read an
    output qubit as a control.
    """

    mapping = list(mapping)

    if len(mapping) != formula.num_qubits:
        raise ValueError("Incorrect formula mapping size")

    if len(set(mapping)) != len(mapping):
        raise ValueError("Formula mapping must be injective")

    if control in mapping:
        raise ValueError(
            "Selection control must be external to formula"
        )

    if formula.num_clbits:
        raise ValueError(
            "Classical formula registers are unsupported"
        )

    if not (
        0 <= output_offset
        and output_bits > 0
        and output_offset + output_bits
        <= formula.num_qubits
    ):
        raise ValueError("Invalid formula output range")

    output_set = set(
        range(
            output_offset,
            output_offset + output_bits,
        )
    )

    output_writes = {}

    instruction_plan = []

    # Validate the entire transformation before attaching
    # instructions to the destination circuit.

    for instruction in formula.data:
        operation = instruction.operation

        indices = [
            formula.find_bit(qubit).index
            for qubit in instruction.qubits
        ]

        touches = [
            index
            for index in indices
            if index in output_set
        ]

        mapped = [
            mapping[index]
            for index in indices
        ]

        if not touches:
            instruction_plan.append(
                (operation, mapped, False)
            )

            continue

        arity = {
            "cx": 2,
            "ccx": 3,
        }.get(operation.name)

        if (
            arity is None
            or len(indices) != arity
            or len(touches) != 1
            or touches[0] != indices[-1]
        ):
            raise ValueError(
                "Unsupported output-register interaction: "
                f"{operation.name}"
            )

        output_index = indices[-1]

        output_writes[output_index] = (
            output_writes.get(output_index, 0)
            + 1
        )

        instruction_plan.append(
            (operation, mapped, True)
        )

    if (
        set(output_writes) != output_set
        or any(
            count != 1
            for count in output_writes.values()
        )
    ):
        raise ValueError(
            "Expected exactly one XOR write per output qubit"
        )

    # Apply the validated transformation.

    circuit.global_phase += formula.global_phase

    for operation, mapped, selected in instruction_plan:
        if not selected:
            circuit.append(
                operation,
                mapped,
            )

        elif operation.name == "cx":
            circuit.ccx(
                control,
                mapped[0],
                mapped[1],
            )

        else:
            circuit.mcx(
                [control, *mapped[:-1]],
                mapped[-1],
            )


def _apply_candidate_formula(
    circuit,
    formula,
    mapping,
    control,
    candidate,
    output,
):
    """Reference compute-candidate-copy-uncompute composition."""

    circuit.compose(
        formula,
        qubits=mapping,
        inplace=True,
    )

    _controlled_copy(
        circuit,
        control,
        candidate,
        output,
    )

    circuit.compose(
        formula.inverse(),
        qubits=mapping,
        inplace=True,
    )


def build_complete_ec_point_adder(
    curve,
    architecture="exact_mcx",
    schedule="factorized",
    composition="controlled_copy",
) -> QuantumCircuit:
    """Build complete reversible ECC group addition.

    Register contract:

        |P, Q, R, 0>
            ->
        |P, Q, R XOR encode(P+Q), 0>

    P and Q must contain valid canonical point encodings.

    Both input registers are preserved and all temporary
    registers are restored to zero.
    """

    encoding = PointEncoding(curve)

    layout = CompleteAdditionLayout(
        encoding,
        architecture,
        schedule,
        composition,
    )

    adder = build_ec_point_adder(
        curve,
        architecture,
        schedule,
    )

    doubler = build_ec_point_doubler(
        curve,
        architecture,
        schedule,
    )

    selector = build_ec_case_selector(
        curve
    )

    addition_layout = PointAdditionLayout(
        encoding,
        architecture,
        schedule,
    )

    doubling_layout = PointDoublingLayout(
        encoding,
        architecture,
        schedule,
    )

    circuit = QuantumCircuit(
        layout.num_qubits,
        name=(
            f"complete_ec_adder_{curve.p}_"
            f"{architecture}_{schedule}_{composition}"
        ),
    )

    point_bits = layout.point_bits

    coordinate_bits = (
        layout.coordinate_pair_bits
    )

    p = list(
        range(
            layout.p_offset,
            layout.p_offset + point_bits,
        )
    )

    q = list(
        range(
            layout.q_offset,
            layout.q_offset + point_bits,
        )
    )

    output = list(
        range(
            layout.output_offset,
            layout.output_offset + point_bits,
        )
    )

    cases = list(
        range(
            layout.case_offset,
            layout.case_offset + layout.case_bits,
        )
    )

    candidate = list(
        range(
            layout.candidate_offset,
            layout.candidate_offset
            + layout.candidate_bits,
        )
    )

    workspace = list(
        range(
            layout.work_offset,
            layout.num_qubits,
        )
    )

    def case_flag(case):
        return cases[int(case)]

    # ---------------------------------------------------------
    # Compute coherent one-hot addition cases.
    # ---------------------------------------------------------

    selector_mapping = (
        p
        + q
        + cases
        + workspace[:layout.selector_work_bits]
    )

    circuit.compose(
        selector,
        qubits=selector_mapping,
        inplace=True,
    )

    # ---------------------------------------------------------
    # General addition and point doubling.
    # ---------------------------------------------------------

    if composition == "controlled_copy":

        addition_mapping = (
            p[:coordinate_bits]
            + q[:coordinate_bits]
            + output[:coordinate_bits]
            + workspace[:layout.addition_work_bits]
        )

        _append_selected_output(
            circuit,
            adder,
            addition_mapping,
            case_flag(ECAdditionCase.GENERAL_ADD),
            addition_layout.output_offset,
            coordinate_bits,
        )

        doubling_mapping = (
            p
            + output
            + workspace[:layout.doubling_work_bits]
        )

        _append_selected_output(
            circuit,
            doubler,
            doubling_mapping,
            case_flag(ECAdditionCase.DOUBLE),
            doubling_layout.output_offset,
            point_bits,
        )

    else:

        addition_mapping = (
            p[:coordinate_bits]
            + q[:coordinate_bits]
            + candidate[:coordinate_bits]
            + workspace[:layout.addition_work_bits]
        )

        _apply_candidate_formula(
            circuit,
            adder,
            addition_mapping,
            case_flag(ECAdditionCase.GENERAL_ADD),
            candidate[:coordinate_bits],
            output[:coordinate_bits],
        )

        doubling_mapping = (
            p
            + candidate
            + workspace[:layout.doubling_work_bits]
        )

        _apply_candidate_formula(
            circuit,
            doubler,
            doubling_mapping,
            case_flag(ECAdditionCase.DOUBLE),
            candidate,
            output,
        )

    # ---------------------------------------------------------
    # Identity branches.
    # ---------------------------------------------------------

    _controlled_copy(
        circuit,
        case_flag(ECAdditionCase.LEFT_INFINITY),
        q,
        output,
    )

    _controlled_copy(
        circuit,
        case_flag(ECAdditionCase.RIGHT_INFINITY),
        p,
        output,
    )

    # ---------------------------------------------------------
    # Canonical infinity branches.
    # ---------------------------------------------------------

    output_infinity = output[-1]

    circuit.cx(
        case_flag(
            ECAdditionCase.INVERSE_OR_ZERO_DOUBLE
        ),
        output_infinity,
    )

    circuit.cx(
        case_flag(
            ECAdditionCase.BOTH_INFINITY
        ),
        output_infinity,
    )

    # ---------------------------------------------------------
    # Uncompute every temporary case flag.
    # ---------------------------------------------------------

    circuit.compose(
        selector.inverse(),
        qubits=selector_mapping,
        inplace=True,
    )

    circuit.metadata = {
        "operation": "ecc_complete_addition",
        "construction": "coherent_case_selected_group_law",
        "composition": composition,
        "modulus": curve.p,
        "curve_a": curve.a,
        "curve_b": curve.b,
        "field_bits": layout.field_bits,
        "point_bits": point_bits,
        "architecture": architecture,
        "inversion_schedule": schedule,
        "target_semantics": "xor",
        "hierarchical": True,
        "requires_valid_input_points": True,
        "requires_clean_workspace": True,
        "shared_arithmetic_workspace": True,
        "candidate_bits": layout.candidate_bits,
    }

    return circuit