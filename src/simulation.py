"""Replaying a schedule while checking every rule of the flight.

Nothing here comes from :mod:`src.flow`. The solver decides what the
drones do; this module works out, from the map alone, whether they
were allowed to do it.
"""

from .connection import Connection
from .errors import SimulationError
from .render.base import Renderer
from .scenario import Scenario
from .schedule import AtZone, InFlight, Move, Placement, Schedule
from .zone import Zone, ZoneRole, ZoneType


class Simulation:
    """Walks a schedule turn by turn and enforces the rules.

    A turn is checked in full before it is shown, so a schedule that
    breaks a rule never reaches the output. Placements are inspected
    by kind rather than asked what they allow: the rulebook belongs to
    the simulation, and spreading it over the placement classes would
    scatter it across two modules.
    """

    def __init__(self, scenario: Scenario, schedule: Schedule) -> None:
        """Prepare to replay one schedule.

        Args:
            scenario: The map the schedule was built for.
            schedule: The run to check.

        Raises:
            ValueError: If the schedule belongs to another scenario.
        """
        if schedule._scenario is not scenario:
            raise ValueError("schedule and scenario do not match")
        self._scenario = scenario
        self._schedule = schedule
        self._network = scenario.network
        self._places: dict[int, Placement] = {}

    def run(self, renderer: Renderer) -> int:
        """Replay the whole schedule through a view.

        Args:
            renderer: The view to show each turn on.

        Returns:
            The number of turns the tun takes.

        Raises:
            SimulationError: If any turn breaks a rule, or if a drone
                is left undelivered at the end.
        """
        start = self._network.start
        self._places = {
            drone: AtZone(start)
            for drone in range(1, self._scenario.nb_drones + 1)
        }
        renderer.begin(self._scenario)
        turn = 0
        for turn, moves in enumerate(self._schedule, start=1):
            self._play(turn, moves)
            renderer.show_turn(turn, moves)
        self._require_delivery(turn)
        renderer.finish(turn)
        return turn

    def _play(self, turn: int, moves: list[Move]) -> None:
        """Check one turn and apply it.

        Args:
            turn: 1-based number of the turn.
            moves: The drones said to move this turn.

        Raises:
            SimulationError: If the turn breaks a rule.
        """
        movers: dict[int, Placement] = {}
        for move in moves:
            if move.drone_id in movers:
                raise SimulationError(turn, f"D{move.drone_id} moves twice")
            if move.drone_id not in self._places:
                raise SimulationError(turn, f"D{move.drone_id} does not fly")
            movers[move.drone_id] = move.placement
        entered: dict[tuple[str, str], int] = {}
        for drone, place in self._places.items():
            target = movers.get(drone)
            if target is None:
                self._check_stay(turn, drone, place)
                continue
            link = self._check_move(turn, drone, place, target)
            if link is not None:
                entered[link.key] = entered.get(link.key, 0) + 1
        self._places.update(movers)
        self._check_occupancy(turn)
        self._check_links(turn, entered)

    def _check_stay(self, turn: int, drone: int, place: Placement) -> None:
        """Check a drone is allowed to hold its position.

        Args:
            turn: 1-based number of the turn.
            drone: Identifier of the drone.
            place: Where it stood at the end of the previous turn.

        Raises:
            SimulationError: If it was in flight, since a crossing
                must finish on the very next turn.
        """
        if isinstance(place, InFlight):
            raise SimulationError(
                turn,
                f"D{drone} stayed on {place.connection} instead of "
                f"reaching {place.target.name}"
            )

    def _check_move(
        self, turn: int, drone: int, was: Placement, now: Placement
    ) -> Connection | None:
        """Check one drone's movement and report the link it took.

        Args:
            turn: 1-based number of the turn.
            drone: Identifier of the droke.
            was: Where it stood at the end of the previous turn.
            now: Where the schedule puts it this turn.

        Returns:
            The connection it entered this turn, or None when it only
            finished a crossing already under way.

        Raises:
            SimulationError: If the movement breaks a rule.
        """
        if isinstance(was, InFlight):
            landed = isinstance(now, AtZone) and now.zone == was.target
            if not landed:
                raise SimulationError(
                    turn,
                    f"D{drone} was crossing to {was.target.name} and "
                    f"went to {now.label()} instead"
                )
            return None
        if not isinstance(was, AtZone):
            raise SimulationError(turn, f"D{drone} was nowehere in particular")
        if was.zone.role is ZoneRole.END:
            raise SimulationError(
                turn, f"D{drone} left the end zone after delivery"
            )
        if isinstance(now, InFlight):
            return self._check_takeoff(turn, drone, was.zone, now)
        if not isinstance(now, AtZone):
            raise SimulationError(
                turn, f"D{drone} moved nowhere in particular"
            )
        return self._check_hop(turn, drone, was.zone, now.zone)

    def _check_takeoff(
        self, turn: int, drone: int, was: Zone, now: InFlight
    ) -> Connection:
        """Check a drone starting a crossing toward a restricted zone.

        Args:
            turn: 1-based number of the turn.
            drone: Identifier of the drone.
            was: Zone it left.
            now: The crossing it started.

        Returns:
            The connection it entered.

        Raises:
            SimulationError: If the destination is not restricted, or
                the connection does not join the two zones.
        """
        target = self._known(turn, drone, now.target)
        if target.zone_type is not ZoneType.RESTRICTED:
            raise SimulationError(
                turn,
                f"D{drone} flies toward {target.name}, which is not "
                "restricted and takes a single turn to enter"
            )
        link = self._link_between(turn, drone, was, target)
        if now.connection.key != link.key:
            raise SimulationError(
                turn,
                f"D{drone} reports {now.connection} but flies from "
                f"{was.name} to {target.name}"
            )
        return link

    def _check_hop(
        self, turn: int, drone: int, was: Zone, now: Zone
    ) -> Connection:
        """Check a drone crossing to a neighboring zone in one turn.

        Args:
            turn: 1-based number of the turn.
            drone: Identifier of the drone.
            was: Zone it left.
            now: Zone it entered.

        Returns:
            The connection it used.

        Raises:
            SimulationError: If the zones are not joined, if the
                destination is blocked, or if it is restricted and so
                cannot be entered in a single turn.
        """
        target = self._known(turn, drone, now)
        if not target.is_passable:
            raise SimulationError(
                turn, f"D{drone} entered the blocked zone {target.name}"
            )
        if target.zone_type is ZoneType.RESTRICTED:
            raise SimulationError(
                turn,
                f"D{drone} entered the restricted zone {target.name} "
                "in a single turn"
            )
        return self._link_between(turn, drone, was, target)

    def _known(self, turn: int, drone: int, zone: Zone) -> Zone:
        """Check a placement names a zone this map actually holds.

        Args:
            turn: 1-based number of the turn.
            drone: Identifier of the drone.
            zone: The zone named by the placement.

        Returns:
            The map's own copy of that zone.

        Raises:
            SimulationError: If the map holds no such zone.
        """
        known = self._network.zones.get(zone.name)
        if known is None or known != zone:
            raise SimulationError(
                turn, f"D{drone} moved to unknown zone {zone.name!r}"
            )
        return known

    def _link_between(
        self, turn: int, drone: int, was: Zone, now: Zone
    ) -> Connection:
        """Find the connection joining two zones.

        Args:
            turn: 1-based number of the turn.
            drone: Identifier of the drone.
            was: Zone left.
            now: Zone entered.

        Returns:
            The connection joining them.

        Raises:
            SimulationError: If no connection joins them.
        """
        first, second = sorted((was.name, now.name))
        link = self._network.connections.get((first, second))
        if link is None:
            raise SimulationError(
                turn,
                f"D{drone} jumped from {was.name} to {now.name}, "
                "which share no connection"
            )
        return link

    def _check_occupancy(self, turn: int) -> None:
        """Check no zone holds more than it may.

        Occupancy is counted once the turn has been applied, so a
        drone that left frees its place for one that arrives. The
        start and end zone report no limit.

        Args:
            turn: 1-based number of the turn.

        Raises:
            SimulationError: If the zone is over its limit.
        """
        held: dict[str, int] = {}
        for place in self._places.values():
            if isinstance(place, AtZone):
                held[place.zone.name] = held.get(place.zone.name, 0) + 1
        for name, count in held.items():
            allowed = self._network.zones[name].capacity
            if count > allowed:
                raise SimulationError(
                    turn, f"{name} holds {count} drones, over its {allowed}"
                )

    def _check_links(
        self, turn: int, entered: dict[tuple[str, str], int]
    ) -> None:
        """Check no connection was entered by too many drones.

        A drone finishing a crossing is leaving the connection, not
        entering it, so it is not counted here: the same reading of
        the rules the solver uses when it builds its network.

        Args:
            turn: 1-based number of the turn.
            entered: How many drones took each connection this turn.

        Raises:
            SimulationError: If a connection is over its limits.
        """
        for key, count in entered.items():
            link = self._network.connections[key]
            if count > link.max_link_capacity:
                raise SimulationError(
                    turn,
                    f"{link} carries {count} drones, over its "
                    f"{link.max_link_capacity}"
                )

    def _require_delivery(self, turn: int) -> None:
        """Check the run ends with every drone delivered.

        Args:
            turn: Number of the last rurn played.

        Raises:
            SimulationError: If any drone is elsewhere.
        """
        stranded = sorted(
            drone
            for drone, place in self._places.items()
            if not (
                isinstance(place, AtZone)
                and place.zone.role is ZoneRole.END
            )
        )
        if stranded:
            names = " ".join(f"D{drone}" for drone in stranded)
            raise SimulationError(
                turn, f"the run ends with {names} undelivered"
            )
