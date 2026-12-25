"""Parameterized reversible modular inversion using Fermat exponentiation."""

from functools import lru_cache
from math import isqrt

from qiskit import QuantumCircuit, QuantumRegister

from ecc_parameterized_reference import (
    MAX_TOY_FIELD_MODULUS,
    PrimeField,
    require_integer,
)

from parameterized_modular_arithmetic import ARCHITECTURES

from parameterized_modular_products import (
    build_modular_multiplier,
    build_modular_squarer,
)


SCHEDULES = ("binary", "factorized")


def _validate_exponent(exponent):
    require_integer(exponent, "exponent")

    if not 1 <= exponent <= MAX_TOY_FIELD_MODULUS - 2:
        raise ValueError(
            "Exponent outside supported toy range"
        )


def binary_exponentiation_plan(exponent):
    """Produce an addition chain using binary exponentiation."""

    _validate_exponent(exponent)

    current = 1
    steps = []

    for bit in bin(exponent)[3:]:
        doubled = 2 * current

        steps.append(
            (current, current, doubled)
        )

        current = doubled

        if bit == "1":
            steps.append(
                (current, 1, current + 1)
            )

            current += 1

    return tuple(steps)


@lru_cache(maxsize=None)
def _factorized_plan(exponent):
    candidates = [
        binary_exponentiation_plan(exponent)
    ]

    for divisor in range(
        2,
        isqrt(exponent) + 1,
    ):
        if exponent % divisor:
            continue

        quotient = exponent // divisor

        for first, second in (
            (divisor, quotient),
            (quotient, divisor),
        ):
            initial = _factorized_plan(first)

            continuation = tuple(
                (
                    first * left,
                    first * right,
                    first * result,
                )
                for left, right, result
                in _factorized_plan(second)
            )

            candidates.append(
                initial + continuation
            )

    # Prefer fewer steps, then fewer general multiplications,
    # then a deterministic lexicographic tie-break.
    return min(
        candidates,
        key=lambda plan: (
            len(plan),
            sum(left != right for left, right, _ in plan),
            plan,
        ),
    )


def factorized_exponentiation_plan(exponent):
    """Select a deterministic factorization-based addition chain."""

    _validate_exponent(exponent)

    return _factorized_plan(exponent)


def select_exponentiation_plan(
    exponent,
    schedule="factorized",
):
    if schedule == "binary":
        return binary_exponentiation_plan(exponent)

    if schedule == "factorized":
        return factorized_exponentiation_plan(exponent)

    raise ValueError(
        f"Unsupported exponentiation schedule: {schedule}"
    )


def build_modular_inverter(
    modulus,
    architecture="exact_mcx",
    schedule="factorized",
    *,
    flatten=False,
):
    """Build a clean-workspace XOR modular inversion circuit.

    Large circuits remain hierarchical by default.
    """

    field = PrimeField(modulus)

    if architecture not in ARCHITECTURES:
        raise ValueError(
            f"Unsupported architecture: {architecture}"
        )

    width = field.bits
    exponent = modulus - 2

    plan = select_exponentiation_plan(
        exponent,
        schedule,
    )

    square = build_modular_squarer(
        modulus,
        architecture,
    )

    multiply = build_modular_multiplier(
        modulus,
        architecture,
    )

    a = QuantumRegister(width, "a")
    output = QuantumRegister(width, "out")

    history = QuantumRegister(
        width * len(plan),
        "history",
    )

    flags = QuantumRegister(4, "flags")

    registers = [a, output, history, flags]

    work = ()

    if architecture == "clean_rccx":
        workspace = QuantumRegister(
            width + 3,
            "work",
        )

        registers.append(workspace)

        work = tuple(workspace)

    qc = QuantumCircuit(
        *registers,
        name=f"inverse_mod_{modulus}_{architecture}_{schedule}",
    )

    components = {
        "square": square,
        "multiply": multiply,
    }

    if flatten:
        forward = components
    else:
        forward = {
            name: component.to_gate()
            for name, component in components.items()
        }

    backward = {
        name: operation.inverse()
        for name, operation in forward.items()
    }

    def apply(operation, qubits):
        if flatten:
            qc.compose(
                operation,
                qubits=list(qubits),
                inplace=True,
            )
        else:
            qc.append(
                operation,
                list(qubits),
            )

    powers = {
        1: tuple(a),
    }

    stages = []

    for position, (left, right, result) in enumerate(plan):
        destination = tuple(
            history[
                position * width:(position + 1) * width
            ]
        )

        if left == right:
            name = "square"

            qubits = (
                powers[left]
                + destination
                + tuple(flags[:3])
                + work[:width + 2]
            )

        else:
            name = "multiply"

            qubits = (
                powers[left]
                + powers[right]
                + destination
                + tuple(flags)
                + work
            )

        apply(forward[name], qubits)

        powers[result] = destination

        stages.append(
            (name, qubits)
        )

    # XOR the inverse into an independent output register.
    # Invalid or zero input propagates zero through the chain.
    for source, target in zip(
        powers[exponent],
        output,
    ):
        qc.cx(source, target)

    # Restore every intermediate power and workspace register.
    for name, qubits in reversed(stages):
        apply(backward[name], qubits)

    square_count = sum(
        left == right
        for left, right, _ in plan
    )

    multiply_count = len(plan) - square_count

    expanded_operations = (
        2 * (
            square_count * square.size()
            + multiply_count * multiply.size()
        )
        + width
    )

    serial_depth_upper_bound = (
        2 * (
            square_count * square.depth()
            + multiply_count * multiply.depth()
        )
        + 1
    )

    qc.metadata = {
        "operation": "modular_inversion",
        "construction": "fermat_compute_copy_uncompute",
        "architecture": architecture,
        "modulus": modulus,
        "field_bits": width,
        "exponent": exponent,
        "schedule": schedule,
        "addition_chain": [
            list(step)
            for step in plan
        ],
        "forward_stages": len(plan),
        "forward_squarings": square_count,
        "forward_multiplications": multiply_count,
        "expanded_source_operations": expanded_operations,
        "serial_depth_upper_bound": serial_depth_upper_bound,
        "hierarchical": not flatten,
        "target_semantics": "xor",
        "zero_or_invalid_behavior": "identity",
        "requires_clean_workspace": True,
    }

    return qc
