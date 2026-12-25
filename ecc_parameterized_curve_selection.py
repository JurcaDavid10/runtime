"""Deterministic prime-order toy curves for resource benchmarks."""

from dataclasses import dataclass

from ecc_parameterized_reference import (
    INFINITY,
    Point,
    PrimeFieldCurve,
    is_prime,
    require_integer,
)

from ecc_parameterized_point_encoding import PointEncoding


# p: (a, b, expected group order, generator, reference scalar)
_CASE_SPECS = {
    5:   (2, 1, 7,   (0, 1),   2),
    7:   (2, 1, 5,   (0, 1),   2),
    11:  (2, 4, 17,  (0, 2),   2),
    17:  (2, 2, 19,  (5, 1),   7),
    31:  (2, 14, 23, (0, 13),  2),
    61:  (2, 5, 59,  (0, 26),  2),
    127: (2, 51, 109, (3, 46), 2),
    251: (2, 34, 239, (3, 103), 2),
    257: (2, 18, 269, (0, 77), 2),
}

SUPPORTED_MODULI = tuple(_CASE_SPECS)

# One primary curve for every supported field bit width.
# Moduli 5 and 31 provide additional same-width controls.
PRIMARY_MODULI = (7, 11, 17, 61, 127, 251, 257)


@dataclass(frozen=True)
class CurveBenchmarkCase:
    """Validated toy curve and synthetic reference workload."""

    curve: PrimeFieldCurve
    generator: Point
    group_order: int
    reference_scalar: int

    def __post_init__(self):
        if not isinstance(self.curve, PrimeFieldCurve):
            raise TypeError("Expected a PrimeFieldCurve")

        require_integer(self.group_order, "group order")
        require_integer(
            self.reference_scalar,
            "reference scalar",
        )

        if self.curve.group_order != self.group_order:
            raise ValueError("Incorrect declared group order")

        if self.group_order < 5 or not is_prime(self.group_order):
            raise ValueError(
                "Benchmark requires a prime-order curve"
            )

        if self.group_order == self.curve.p:
            raise ValueError(
                "Group order must differ from field modulus"
            )

        self.curve.require_point(self.generator)

        if self.generator is INFINITY:
            raise ValueError(
                "Generator cannot be the point at infinity"
            )

        if self.curve.point_order(self.generator) != self.group_order:
            raise ValueError("Generator has incorrect order")

        if not 1 <= self.reference_scalar < self.group_order:
            raise ValueError(
                "Reference scalar outside subgroup range"
            )

        if self.public_key is INFINITY:
            raise ValueError(
                "Reference public point cannot be infinity"
            )

    @property
    def case_id(self):
        return (
            f"toy_p{self.curve.p}"
            f"_a{self.curve.a}"
            f"_b{self.curve.b}"
        )

    @property
    def subgroup_order(self):
        return self.group_order

    @property
    def cofactor(self):
        return self.group_order // self.subgroup_order

    @property
    def scalar_bits(self):
        return (self.subgroup_order - 1).bit_length()

    @property
    def point_bits(self):
        return PointEncoding(self.curve).point_bits

    @property
    def public_key(self):
        return self.curve.scalar_mul(
            self.reference_scalar,
            self.generator,
        )

    def to_record(self):
        return {
            "case_id": self.case_id,
            "field_modulus": self.curve.p,
            "field_bits": self.curve.field_bits,
            "curve_a": self.curve.a,
            "curve_b": self.curve.b,
            "group_order": self.group_order,
            "subgroup_order": self.subgroup_order,
            "cofactor": self.cofactor,
            "point_bits": self.point_bits,
            "scalar_bits": self.scalar_bits,
            "generator": self.generator,
            "public_key": self.public_key,
            "reference_scalar": self.reference_scalar,
            "primary_case": self.curve.p in PRIMARY_MODULI,
        }


def select_curve_case(modulus):
    require_integer(modulus, "modulus")

    if modulus not in _CASE_SPECS:
        raise ValueError(
            f"Unsupported benchmark modulus: {modulus}"
        )

    a, b, order, generator, scalar = _CASE_SPECS[modulus]

    return CurveBenchmarkCase(
        curve=PrimeFieldCurve(modulus, a, b),
        generator=generator,
        group_order=order,
        reference_scalar=scalar,
    )


def select_curve_cases(primary_only=False):
    moduli = (
        PRIMARY_MODULI
        if primary_only
        else SUPPORTED_MODULI
    )

    return tuple(
        select_curve_case(modulus)
        for modulus in moduli
    )
