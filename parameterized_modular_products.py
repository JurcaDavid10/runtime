"""Parameterized reversible modular multiplication and squaring.

Arithmetic accumulator semantics with clean workspace:

    (a, b, c, 0) -> (a, b, (c + a*b) mod p, 0)
    (a, c, 0)    -> (a, (c + a*a) mod p, 0)

Invalid field inputs preserve all data registers.
"""

from qiskit import QuantumCircuit, QuantumRegister

from ecc_parameterized_reference import PrimeField

from parameterized_modular_arithmetic import (
    ARCHITECTURES,
    _controlled_modular_constant_add,
    _toggle_less_than,
)


def _validate_architecture(architecture):
    if architecture not in ARCHITECTURES:
        raise ValueError(
            f"Unsupported architecture: {architecture}"
        )


def _mark_valid_registers(
    qc,
    registers,
    flags,
    modulus,
    work,
    reverse=False,
):
    pairs = list(zip(registers, flags))

    if reverse:
        pairs.reverse()

    for register, flag in pairs:
        _toggle_less_than(
            qc,
            register,
            modulus,
            flag,
            work=work,
        )


def build_modular_multiplier(
    modulus,
    architecture="exact_mcx",
):
    """Build a reversible modular product accumulator."""

    field = PrimeField(modulus)

    _validate_architecture(architecture)

    width = field.bits

    a = QuantumRegister(width, "a")
    b = QuantumRegister(width, "b")
    accumulator = QuantumRegister(width, "c")

    flags = QuantumRegister(4, "flags")

    registers = [a, b, accumulator, flags]

    work = None

    if architecture == "clean_rccx":
        # At most width+5 controls:
        # coordinate comparison, three validity flags,
        # and two source bits.
        workspace = QuantumRegister(width + 3, "work")

        registers.append(workspace)
        work = tuple(workspace)

    qc = QuantumCircuit(
        *registers,
        name=f"mul_acc_mod_{modulus}_{architecture}",
    )

    valid_a, valid_b, valid_c, wrap = flags

    validity_flags = (
        valid_a,
        valid_b,
        valid_c,
    )

    data_registers = (
        a,
        b,
        accumulator,
    )

    _mark_valid_registers(
        qc,
        data_registers,
        validity_flags,
        modulus,
        work,
    )

    # Binary partial products:
    # a*b = sum(a_i * b_j * 2**(i+j)).
    for i in range(width):
        for j in range(width):
            constant = (1 << (i + j)) % modulus

            _controlled_modular_constant_add(
                qc,
                accumulator,
                constant,
                modulus,
                wrap,
                enables=validity_flags + (a[i], b[j]),
                work=work,
            )

    # Source registers and residue membership are preserved.
    _mark_valid_registers(
        qc,
        data_registers,
        validity_flags,
        modulus,
        work,
        reverse=True,
    )

    qc.metadata = {
        "operation": "modular_multiplication",
        "construction": "binary_partial_product_accumulator",
        "modulus": modulus,
        "field_bits": width,
        "architecture": architecture,
        "partial_product_terms": width * width,
        "invalid_input_behavior": "identity",
        "requires_clean_workspace": True,
    }

    return qc


def build_modular_squarer(
    modulus,
    architecture="exact_mcx",
):
    """Build a dedicated symmetric modular square accumulator."""

    field = PrimeField(modulus)

    _validate_architecture(architecture)

    width = field.bits

    a = QuantumRegister(width, "a")
    accumulator = QuantumRegister(width, "c")

    flags = QuantumRegister(3, "flags")

    registers = [a, accumulator, flags]

    work = None

    if architecture == "clean_rccx":
        # At most width+4 controls:
        # coordinate comparison, two validity flags,
        # and two source bits.
        workspace = QuantumRegister(width + 2, "work")

        registers.append(workspace)
        work = tuple(workspace)

    qc = QuantumCircuit(
        *registers,
        name=f"square_acc_mod_{modulus}_{architecture}",
    )

    valid_a, valid_c, wrap = flags

    validity_flags = (valid_a, valid_c)

    data_registers = (a, accumulator)

    _mark_valid_registers(
        qc,
        data_registers,
        validity_flags,
        modulus,
        work,
    )

    for i in range(width):
        # Diagonal term:
        # a_i**2 * 2**(2*i) = a_i * 2**(2*i).
        diagonal = (1 << (2 * i)) % modulus

        _controlled_modular_constant_add(
            qc,
            accumulator,
            diagonal,
            modulus,
            wrap,
            enables=validity_flags + (a[i],),
            work=work,
        )

        # Combined symmetric cross terms:
        # 2 * a_i * a_j * 2**(i+j).
        for j in range(i + 1, width):
            cross = (1 << (i + j + 1)) % modulus

            _controlled_modular_constant_add(
                qc,
                accumulator,
                cross,
                modulus,
                wrap,
                enables=validity_flags + (a[i], a[j]),
                work=work,
            )

    _mark_valid_registers(
        qc,
        data_registers,
        validity_flags,
        modulus,
        work,
        reverse=True,
    )

    qc.metadata = {
        "operation": "modular_squaring",
        "construction": "symmetric_partial_product_accumulator",
        "modulus": modulus,
        "field_bits": width,
        "architecture": architecture,
        "partial_product_terms": width * (width + 1) // 2,
        "invalid_input_behavior": "identity",
        "requires_clean_workspace": True,
    }

    return qc
