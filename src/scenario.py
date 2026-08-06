"""The problem a map file describes: a network and a drone count."""

from dataclasses import dataclass

from .network import Network


@dataclass(frozen=True)
class Scenario:
    """Everything the solver and the simulator need about a map.

    Attributes:
        nb_drones: Number of drones waiting in the start zone.
        network: The zones and connections they travel through.
    """

    nb_drones: int
    network: Network
