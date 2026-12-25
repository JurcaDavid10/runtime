"""Parameterized reversible modular addition and subtraction.

Clean-workspace semantics:
    (a, b, 0) -> (a, (a + b) mod p, 0)

If either input is outside the field domain, preserve both
input registers when the workspace is initialized to zero.
"""

from qiskit import QuantumCircuit, QuantumRegister
from qiskit.circuit.library import RCCXGate

from ecc_parameterized_reference import PrimeField


ARCHITECTURES = ("exact_mcx", "clean_rccx")


def _toggle(qc, controls, target, required=None, work=None):
    """Apply a controlled X with optional negative controls."""

    controls = tuple(controls)

    if required is None:
        required = (1,) * len(controls)
    else:
        required = tuple(required)

    if len(controls) != len(required):
        raise ValueError("Inconsistent control specification")

    for qubit, bit in zip(controls, required):
        if bit == 0:
            qc.x(qubit)

    count = len(controls)

    if count == 0:
        qc.x(target)

    elif count == 1:
        qc.cx(controls[0], target)

    elif count == 2:
        qc.ccx(controls[0], controls[1], target)

    elif work is None:
        qc.mcx(list(controls), target)

    else:
        if len(work) < count - 2:
            raise ValueError("Insufficient clean ancillas")

        chain = [
            (controls[0], controls[1], work[0])
        ]

        for i in range(2, count - 1):
            chain.append(
                (
                    work[i - 2],
                    controls[i],
                    work[i - 1],
                )
            )

        for qubits in chain:
            qc.append(RCCXGate(), list(qubits))

        qc.ccx(
            work[count - 3],
            controls[-1],
            target,
        )

        for qubits in reversed(chain):
            qc.append(
                RCCXGate().inverse(),
                list(qubits),
            )

    for qubit, bit in reversed(
        tuple(zip(controls, required))
    ):
        if bit == 0:
            qc.x(qubit)


def _toggle_less_than(
    qc,
    register,
    bound,
    target,
    enables=(),
    work=None,
):
    """Toggle target iff the register is smaller than bound.

    The comparison uses mutually exclusive binary prefixes.
    No enumeration of the register's complete domain is needed.
    """

    register = tuple(register)
    enables = tuple(enables)
    width = len(register)

    limit = 1 << width

    if not 0 <= bound <= limit:
        raise ValueError("Comparison bound outside register range")

    if bound == 0:
        return

    if bound == limit:
        _toggle(
            qc,
            enables,
            target,
            work=work,
        )
        return

    for i in range(width):
        if not (bound >> i) & 1:
            continue

        controls = list(enables)
        required = [1] * len(enables)

        controls.append(register[i])
        required.append(0)

        for j in range(i + 1, width):
            controls.append(register[j])
            required.append((bound >> j) & 1)

        _toggle(
            qc,
            controls,
            target,
            required=required,
            work=work,
        )


def _add_constant(
    qc,
    register,
    constant,
    enables=(),
    work=None,
):
    """Controlled addition of a constant modulo 2**width."""

    register = tuple(register)
    enables = tuple(enables)

    width = len(register)
    constant %= 1 << width

    for start in range(width):
        if not (constant >> start) & 1:
            continue

        # Add 2**start using a high-to-low carry cascade.
        for target in range(width - 1, start - 1, -1):
            controls = (
                enables
                + register[start:target]
            )

            _toggle(
                qc,
                controls,
                register[target],
                work=work,
            )


def _controlled_modular_constant_add(
    qc,
    register,
    constant,
    modulus,
    wrap,
    enables=(),
    work=None,
):
    """Add a constant modulo p and restore the wrap flag.

    Preconditions:
    - If enabled, the input register contains a valid residue.
    - The wrap flag and work ancillas start at zero.
    """

    constant %= modulus
    enables = tuple(enables)

    if constant == 0:
        return

    # wrap ^= enabled AND (register >= modulus - constant)
    _toggle(
        qc,
        enables,
        wrap,
        work=work,
    )

    _toggle_less_than(
        qc,
        register,
        modulus - constant,
        wrap,
        enables=enables,
        work=work,
    )

    # Add the constant.
    _add_constant(
        qc,
        register,
        constant,
        enables=enables,
        work=work,
    )

    # Subtract p if modular reduction is required.
    _add_constant(
        qc,
        register,
        -modulus,
        enables=(wrap,),
        work=work,
    )

    # A reduced output is smaller than constant exactly
    # when the modular wrap occurred.
    _toggle_less_than(
        qc,
        register,
        constant,
        wrap,
        enables=enables,
        work=work,
    )


def build_modular_adder(
    modulus,
    architecture="exact_mcx",
):
    field = PrimeField(modulus)

    if architecture not in ARCHITECTURES:
        raise ValueError(
            f"Unsupported architecture: {architecture}"
        )

    width = field.bits

    a = QuantumRegister(width, "a")
    b = QuantumRegister(width, "b")
    flags = QuantumRegister(3, "flags")

    registers = [a, b, flags]
    work = None

    if architecture == "clean_rccx":
        # At most width+3 controls are used by comparisons.
        work_register = QuantumRegister(width + 1, "work")

        registers.append(work_register)
        work = tuple(work_register)

    qc = QuantumCircuit(
        *registers,
        name=f"add_mod_{modulus}_{architecture}",
    )

    valid_a, valid_b, wrap = flags

    # Record validity of both input registers.
    _toggle_less_than(
        qc,
        a,
        modulus,
        valid_a,
        work=work,
    )

    _toggle_less_than(
        qc,
        b,
        modulus,
        valid_b,
        work=work,
    )

    # a is unchanged throughout the computation.
    for i in range(width):
        constant = (1 << i) % modulus

        _controlled_modular_constant_add(
            qc,
            b,
            constant,
            modulus,
            wrap,
            enables=(valid_a, valid_b, a[i]),
            work=work,
        )

    # Valid residue membership is preserved, allowing
    # both validity flags to be uncomputed.
    _toggle_less_than(
        qc,
        b,
        modulus,
        valid_b,
        work=work,
    )

    _toggle_less_than(
        qc,
        a,
        modulus,
        valid_a,
        work=work,
    )

    qc.metadata = {
        "operation": "modular_addition",
        "modulus": modulus,
        "field_bits": width,
        "architecture": architecture,
        "invalid_input_behavior": "identity",
        "requires_clean_workspace": True,
    }

    return qc


def build_modular_subtractor(
    modulus,
    architecture="exact_mcx",
):
    adder = build_modular_adder(
        modulus,
        architecture,
    )

    subtractor = adder.inverse()

    subtractor.name = f"sub_mod_{modulus}_{architecture}"

    subtractor.metadata = {
        **adder.metadata,
        "operation": "modular_subtraction",
    }

    return subtractor
