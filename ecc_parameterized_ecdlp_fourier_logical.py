"""Hierarchical logical resource accounting for synthesized inverse QFTs."""

import math

from collections import Counter

from qiskit import QuantumCircuit

from ecc_ecdlp_fourier import (
    build_inverse_qft,
)

from ecc_parameterized_ecdlp_rotation_synthesis import (
    EPSILONS,
    required_denominators,
    select_candidate,
    qft_width_profile,
)


INVERSE_GATE = {
    "h": "h",
    "t": "tdg",
    "tdg": "t",
}

DIRECT_VERIFICATION_MAX_WIDTH = 3


def require(condition, message):
    if not condition:
        raise ValueError(message)


def controlled_phase_denominator(angle):
    """Return the denominator of the half-angle phase rotation."""

    angle = float(angle)

    require(
        math.isfinite(angle) and angle != 0,
        "Expected a finite nonzero controlled-phase angle.",
    )

    denominator = round(
        2 * math.pi / abs(angle)
    )

    require(
        denominator >= 4
        and denominator & (denominator - 1) == 0,
        "Unsupported controlled-phase denominator.",
    )

    require(
        math.isclose(
            abs(angle),
            2 * math.pi / denominator,
            rel_tol=1e-12,
            abs_tol=1e-12,
        ),
        "Unsupported controlled-phase angle.",
    )

    return denominator


def selected_rotations(candidates, width, epsilon):
    denominators = required_denominators(width)

    require(
        epsilon in EPSILONS,
        "Unsupported synthesis precision.",
    )

    selected = {}

    for denominator in denominators:
        candidate = select_candidate(
            candidates,
            denominator,
            epsilon,
        )

        require(
            candidate is not None,
            f"Missing rotation candidate: {denominator}",
        )

        require(
            candidate["denominator"] == denominator,
            "Selected denominator mismatch.",
        )

        require(
            candidate["operator_error"] <= epsilon,
            "Selected candidate exceeds precision.",
        )

        selected[denominator] = candidate

    return selected


def lowering_plan(width):
    """Lower the inverse QFT into Clifford gates and phase rotations.

    Each controlled phase CP(theta) uses three single-qubit
    phase rotations of magnitude abs(theta)/2 and two CNOTs.

    SWAP is represented by three CNOTs.
    """

    required_denominators(width)

    source = build_inverse_qft(width)

    plan = []

    for instruction in source.data:
        operation = instruction.operation

        qubits = tuple(
            source.find_bit(qubit).index
            for qubit in instruction.qubits
        )

        name = operation.name

        if name == "h":
            plan.append(
                ("h", qubits[0])
            )

        elif name == "swap":
            a, b = qubits

            plan.extend((
                ("cx", a, b),
                ("cx", b, a),
                ("cx", a, b),
            ))

        elif name == "cp":
            control, target = qubits

            angle = float(
                operation.params[0]
            )

            denominator = (
                controlled_phase_denominator(angle)
            )

            sign = (
                1 if angle > 0 else -1
            )

            plan.extend((
                (
                    "rotation",
                    control,
                    denominator,
                    sign,
                ),
                ("cx", control, target),
                (
                    "rotation",
                    target,
                    denominator,
                    -sign,
                ),
                ("cx", control, target),
                (
                    "rotation",
                    target,
                    denominator,
                    sign,
                ),
            ))

        else:
            raise ValueError(
                f"Unsupported inverse QFT gate: {name}"
            )

    return source, plan


def rotation_gate_counts(candidate, sign):
    require(
        sign in (-1, 1),
        "Invalid rotation sign.",
    )

    counts = Counter(
        candidate["gate_sequence"]
    )

    require(
        set(counts).issubset(INVERSE_GATE),
        "Unsupported rotation primitive.",
    )

    if sign == 1:
        return counts

    return Counter({
        INVERSE_GATE[name]: count
        for name, count in counts.items()
    })


def account_inverse_qft(candidates, width, epsilon):
    """Compute unsimplified Clifford+T counts and ordered T-depth."""

    selected = selected_rotations(
        candidates,
        width,
        epsilon,
    )

    source, plan = lowering_plan(width)

    counts = Counter()

    t_layers = [0] * width

    rotation_counts = Counter()

    rotation_errors = []

    for action in plan:
        name = action[0]

        if name == "h":
            counts["h"] += 1

        elif name == "cx":
            _, a, b = action

            counts["cx"] += 1

            layer = max(
                t_layers[a],
                t_layers[b],
            )

            t_layers[a] = layer
            t_layers[b] = layer

        elif name == "rotation":
            _, qubit, denominator, sign = action

            candidate = selected[denominator]

            local_counts = rotation_gate_counts(
                candidate,
                sign,
            )

            counts.update(local_counts)

            t_layers[qubit] += (
                local_counts["t"]
                + local_counts["tdg"]
            )

            rotation_counts[denominator] += 1

            rotation_errors.append(
                candidate["operator_error"]
            )

        else:
            raise ValueError(
                f"Unsupported lowering action: {name}"
            )

    t_count = (
        counts["t"] + counts["tdg"]
    )

    clifford_count = (
        counts["h"] + counts["cx"]
    )

    t_depth = max(
        t_layers,
        default=0,
    )

    error_bound = math.fsum(
        rotation_errors
    )

    profile = qft_width_profile(
        candidates,
        width,
        epsilon,
    )

    require(
        profile["status"] == "complete",
        "Incomplete calibrated QFT profile.",
    )

    require(
        t_count == profile["inverse_qft_t_count"],
        "QFT T-count mismatch.",
    )

    require(
        clifford_count
        == profile["inverse_qft_clifford_count"],
        "QFT Clifford-count mismatch.",
    )

    require(
        sum(rotation_counts.values())
        == profile["rotation_count"],
        "QFT rotation multiplicity mismatch.",
    )

    require(
        math.isclose(
            error_bound,
            profile["rotation_error_bound"],
            rel_tol=1e-12,
            abs_tol=1e-12,
        ),
        "QFT accumulated error mismatch.",
    )

    require(
        math.ceil(t_count / width)
        <= t_depth
        <= t_count,
        "Invalid QFT T-depth.",
    )

    return {
        **profile,
        "logical_qubits": width,
        "source_operation_counts": dict(
            sorted(source.count_ops().items())
        ),
        "gate_counts": {
            name: count
            for name, count in sorted(counts.items())
            if count
        },
        "inverse_qft_t_depth": t_depth,
        "magic_states": t_count,
        "rotation_multiplicities": {
            str(denominator): count
            for denominator, count
            in sorted(rotation_counts.items())
        },
        "t_depth_method": (
            "ordered_clifford_t_dependency_accounting"
        ),
        "resource_scope": (
            "hierarchical_unsimplified_synthesized_inverse_qft"
        ),
    }


def expand_inverse_qft(candidates, width, epsilon):
    """Explicit small-width expansion for independent verification."""

    required_denominators(width)

    require(
        width <= DIRECT_VERIFICATION_MAX_WIDTH,
        "Explicit expansion is restricted to verification widths.",
    )

    selected = selected_rotations(
        candidates,
        width,
        epsilon,
    )

    _, plan = lowering_plan(width)

    circuit = QuantumCircuit(width)

    for action in plan:
        name = action[0]

        if name == "h":
            circuit.h(action[1])

        elif name == "cx":
            circuit.cx(
                action[1],
                action[2],
            )

        elif name == "rotation":
            _, qubit, denominator, sign = action

            sequence = selected[
                denominator
            ]["gate_sequence"]

            if sign == -1:
                sequence = [
                    INVERSE_GATE[gate]
                    for gate in reversed(sequence)
                ]

            for gate in sequence:
                getattr(circuit, gate)(qubit)

        else:
            raise ValueError(
                f"Unsupported lowering action: {name}"
            )

    return circuit
