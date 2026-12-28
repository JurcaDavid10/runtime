"""Explicit hardware topology constraints for QARW profiling."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CouplingTopology:
    """
    Abstract directed qubit connectivity.

    Qubit indices range from zero to num_qubits - 1.
    Edges are directed and are not implicitly symmetrized.
    """

    num_qubits: int
    edges: tuple[tuple[int, int], ...]

    def __post_init__(self):
        if (
            type(self.num_qubits) is not int
            or self.num_qubits < 1
        ):
            raise ValueError(
                "num_qubits must be a positive integer"
            )

        if not isinstance(
            self.edges, (tuple, list)
        ):
            raise ValueError(
                "edges must be a list or tuple"
            )

        normalized = []

        for edge in self.edges:
            if (
                not isinstance(edge, (tuple, list))
                or len(edge) != 2
            ):
                raise ValueError(
                    "Each edge must contain two qubit indices"
                )

            source, target = edge

            if (
                type(source) is not int
                or type(target) is not int
            ):
                raise ValueError(
                    "Edge indices must be integers"
                )

            if (
                not 0 <= source < self.num_qubits
                or not 0 <= target < self.num_qubits
            ):
                raise ValueError(
                    "Edge index is outside the topology"
                )

            if source == target:
                raise ValueError(
                    "Self-loop edges are not permitted"
                )

            normalized.append((source, target))

        if len(set(normalized)) != len(normalized):
            raise ValueError(
                "Duplicate directed edges are not permitted"
            )

        object.__setattr__(
            self,
            "edges",
            tuple(normalized),
        )

    def to_dict(self) -> dict:
        return {
            "num_qubits": self.num_qubits,
            "edges": [
                list(edge)
                for edge in self.edges
            ],
        }
