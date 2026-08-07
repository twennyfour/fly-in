"""The plan of a run: what every drone does on every turn."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator

from .connection import Connection
from .scenario import Scenario
from .zone import Zone


class Placement(ABC):
    """Where a single drone sits at the end of a turn."""

    @abstractmethod
    def label(self) -> str:
        """Spell this placement the way an output line does.

        Returns:
            A zone name, or a dashed connection name while in flight.
        """

    @abstractmethod
    def current_zone(self) -> Zone:
        """Name the zone this placement belongs to.

        A drone in flight is already committed to its destination, so
        it counts as that zone for display purposes.

        Returns:
            The zone occupied, or the one being entered.
        """


@dataclass(frozen=True)
class AtZone(Placement):
    """A drone resting in a zone.

    Attributes:
        zone: The zone it occupies.
    """

    zone: Zone

    def label(self) -> str:
        """Spell the placement as the zone's name.

        Returns:
            The zone name.
        """
        return self.zone.name

    def current_zone(self) -> Zone:
        """Name the occupied zone.

        Returns:
            The zone the drone rests in.
        """
        return self.zone


@dataclass(frozen=True)
class InFlight(Placement):
    """A drone crossing a connection toward a restricted zone.

    Attributes:
        connection: The link it is currently on.
        target: The restricted zone it must reach next turn.
    """

    connection: Connection
    target: Zone

    def label(self) -> str:
        """Spell the placement as the connection's two endpoints.

        Returns:
            The endpoint names joined by a dash.
        """
        return str(self.connection)

    def current_zone(self) -> Zone:
        """Name the zone this drone is committed to entering.

        Returns:
            The destination zone.
        """
        return self.target


@dataclass(frozen=True)
class Move:
    """One drone changing place during one turn.

    Attributes:
        drone_id: 1-based identifier, printed as ``D1``.
        placement: Where the drone ends the turn.
    """

    drone_id: int
    placement: Placement

    def label(self) -> str:
        """Spell the move the way an output line does.

        Returns:
            The drone identifier and its placement, dash-separated.
        """
        return f"D{self.drone_id}-{self.placement.label()}"


class Schedule:
    """The ordered turns of a run.

    A turn records only the drones that moved, because the output
    format omits the others. :meth:`positions_at` replays those deltas
    for callers that need every drone at once, such as a graphical
    view.
    """

    def __init__(self, scenario: Scenario) -> None:
        """Start an empty schedule for one scenario.

        Args:
            scenario: The map and drone count being solved.
        """
        self._scenario = scenario
        self._turns: list[list[Move]] = []

    @property
    def scenario(self) -> Scenario:
        """The scenario this schedule belongs to.

        Returns:
            The map and drone count.
        """
        return self._scenario

    @property
    def turns(self) -> int:
        """How many turns the run takes, which is its score.

        Returns:
            The number of recorded turns.
        """
        return len(self._turns)

    def add_turn(self, moves: list[Move]) -> None:
        """Append one turn's worth of movements.

        Args:
            moves: The drones that move, at most one entry each.

        Raises:
            ValueError: If a drone identifier is out of range or
                appears twice in the same turn.
        """
        seen: set[int] = set()
        for move in moves:
            if not 1 <= move.drone_id <= self._scenario.nb_drones:
                raise ValueError(f"no drone D{move.drone_id}")
            if move.drone_id in seen:
                raise ValueError(f"D{move.drone_id} moves twice in one turn")
            seen.add(move.drone_id)
        self._turns.append(list(moves))

    def positions_at(self, turn: int) -> dict[int, Placement]:
        """Locate every drone once a number of turns have passed.

        Args:
            turn: How many turns to replay; 0 is the initial state,
                with every drone still in the start zone.

        Returns:
            Each drone identifier mapped to its placement.

        Raises:
            ValueError: If the turn is outside the recorded run.
        """
        if not 0 <= turn <= len(self._turns):
            raise ValueError(f"turn {turn} is outside the run")
        start = AtZone(self._scenario.network.start)
        positions: dict[int, Placement] = {
            drone: start
            for drone in range(1, self._scenario.nb_drones + 1)
        }
        for moves in self._turns[:turn]:
            for move in moves:
                positions[move.drone_id] = move.placement
        return positions

    def __iter__(self) -> Iterator[list[Move]]:
        """Walk the turns in order.

        Returns:
            An iterator over each turn's movements.
        """
        return iter(self._turns)

    def __len__(self) -> int:
        """Count the turns of the run.

        Returns:
            The number of recorded turns.
        """
        return len(self._turns)
