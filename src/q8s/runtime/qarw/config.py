"""Validated configuration for the QARW profiling workflow."""

from dataclasses import dataclass

from .topology import CouplingTopology


@dataclass(frozen=True)
class CompilationConfig:
    """Configuration for basis-constrained Qiskit compilation."""

    optimization_level: int = 2
    basis_gates: tuple[str, ...] = ("u", "cx")
    seed_transpiler: int | None = 42
    top_n: int = 5
    topology: CouplingTopology | None = None
    initial_layout: tuple[int, ...] | None = None

    def __post_init__(self):
        if (
            type(self.optimization_level) is not int
            or not 0 <= self.optimization_level <= 3
        ):
            raise ValueError(
                "optimization_level must be an integer "
                "between 0 and 3"
            )

        if not isinstance(
            self.basis_gates, (list, tuple)
        ):
            raise ValueError(
                "basis_gates must be a list or tuple"
            )

        gates = tuple(self.basis_gates)

        if not gates:
            raise ValueError(
                "basis_gates cannot be empty"
            )

        if any(
            not isinstance(gate, str)
            or not gate
            or gate != gate.strip()
            for gate in gates
        ):
            raise ValueError(
                "basis_gates must contain nonempty "
                "gate names"
            )

        if len(set(gates)) != len(gates):
            raise ValueError(
                "basis_gates cannot contain duplicates"
            )

        object.__setattr__(
            self,
            "basis_gates",
            gates,
        )

        if self.seed_transpiler is not None:
            if (
                type(self.seed_transpiler) is not int
                or not 0 <= self.seed_transpiler < 2**32
            ):
                raise ValueError(
                    "seed_transpiler must be None or "
                    "an unsigned 32-bit integer"
                )

        if (
            type(self.top_n) is not int
            or self.top_n < 1
        ):
            raise ValueError(
                "top_n must be a positive integer"
            )

        if (
            self.topology is not None
            and not isinstance(
                self.topology, CouplingTopology
            )
        ):
            raise ValueError(
                "topology must be a CouplingTopology"
            )

        if self.initial_layout is not None:
            if self.topology is None:
                raise ValueError(
                    "initial_layout requires a topology"
                )

            if not isinstance(
                self.initial_layout, (tuple, list)
            ):
                raise ValueError(
                    "initial_layout must be a list or tuple"
                )

            layout = tuple(self.initial_layout)

            if not layout:
                raise ValueError(
                    "initial_layout cannot be empty"
                )

            if any(
                type(index) is not int
                or not 0 <= index < self.topology.num_qubits
                for index in layout
            ):
                raise ValueError(
                    "initial_layout contains invalid indices"
                )

            if len(set(layout)) != len(layout):
                raise ValueError(
                    "initial_layout cannot contain duplicates"
                )

            object.__setattr__(
                self,
                "initial_layout",
                layout,
            )

    def to_dict(self) -> dict:
        return {
            "optimization_level": self.optimization_level,
            "basis_gates": list(self.basis_gates),
            "seed_transpiler": self.seed_transpiler,
            "top_n": self.top_n,
            "topology": (
                self.topology.to_dict()
                if self.topology is not None
                else None
            ),
            "initial_layout": (
                list(self.initial_layout)
                if self.initial_layout is not None
                else None
            ),
        }
