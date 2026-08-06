"""Zones: the nodes of a network."""

from dataclasses import dataclass
from enum import Enum
from typing import Final

UNLIMITED: Final[int] = 10 ** 9
"""Stand-in for an unbounded capacity, kept an int for flow arithmetic."""


class ZoneType(Enum):
    """Kind of a zone, together with the turn cost of entering it.

    The cost is a property of the destination zone: entering a
    restricted zone takes two turns, one of them spent in flight on
    the connection itself.
    """
    label: str
    cost: int

    NORMAL = ("normal", 1)
    PRIORITY = ("priority", 1)
    RESTRICTED = ("restricted", 2)
    BLOCKED = ("blocked", 0)

    def __init__(self, label: str, cost: int) -> None:
        """Unpack the member value into named attributes.

        Args:
            label: Spelling used by the ``zone=`` metadata key.
            cost: Number of turns a drone spends entering this zone.
        """
        self.label = label
        self.cost = cost

    @classmethod
    def from_label(cls, label: str) -> "ZoneType":
        """Look a zone type up by its map-file spelling.

        Args:
            label: Value of a ``zone=`` metadata key.

        Returns:
            The matching zone type.

        Raises:
            ValueError: If no zone type carries that label.
        """
        for zone_type in cls:
            if zone_type.label == label:
                return zone_type
        raise ValueError(f"unknown zone type {label!r}")


class ZoneRole(Enum):
    """Whether a zone is the start, the end, or an ordinary hub."""

    START = "start_hub"
    END = "end_hub"
    INTERMEDIATE = "hub"


@dataclass(frozen=True)
class Zone:
    """A single zone of the network.

    Attributes:
        name: Unique identifier, free of dashes and spaces.
        x: Horizontal coordinate, used by the visual representation.
        y: Vertical coordinate, used by the visual representation.
        zone_type: Kind of a zone, which fixes its entry cost.
        role: Start, end, or intermediate hub.
        color: Display color, or None when the map gives none.
        max_drones: Declared occupancy limit; ignored on start and end.
    """

    name: str
    x: int
    y: int
    zone_type: ZoneType = ZoneType.NORMAL
    role: ZoneRole = ZoneRole.INTERMEDIATE
    color: str | None = None
    max_drones: int = 1

    @property
    def capacity(self) -> int:
        """Drones this zone may hold in a single turn.

        The start and end zones are unbounded, so any ``max_drones``
        the map declares on them is stored but never applied.

        Returns:
            The occupancy limit, or ``UNLIMITED`` for start and end.
        """
        if self.role is not ZoneRole.INTERMEDIATE:
            return UNLIMITED
        return self.max_drones

    @property
    def is_passable(self) -> bool:
        """Whether drones may enter this zone at all.

        Returns:
            False for blocked zones, True otherwise.
        """
        return self.zone_type is not ZoneType.BLOCKED
