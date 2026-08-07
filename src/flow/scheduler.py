"""Finding the shortest run, and reading it back as a schedule."""

from collections import deque

from ..errors import FlyInError
from ..scenario import Scenario
from ..schedule import Move, Placement, Schedule
from ..zone import Zone
from .time_expanded import TimeExpandedNetwork


class Scheduler:
    """Works out the fewest turns a map can be flown in.

    The network is grown one turn at a time and solved again after
    each layer. Because the solver keeps its residual capacities, the
    first turn count that carries every drone is the smallest one that
    can: a shorter run would have filled an earlier layer.
    """

    def __init__(self, scenario: Scenario) -> None:
        """Prepare a scheduler for one map.

        Args:
            scenario: The map and drone count to solve.
        """
        self._scenario = scenario
        self._expanded = TimeExpandedNetwork(scenario)

    def solve(self) -> Schedule:
        """Find a shortest run and describe it turn by turn.

        Returns:
            The schedule every drone follows.

        Raises:
            FlyInError: If no route reaches the end zone, or if the
                run refuses to close within a generous turn limit.
        """
        self._require_a_route()
        self._grow()
        return self._build(self._itineraries())

    def _require_a_route(self) -> None:
        """Check the end zone can be reached at all.

        Capacities are ignored here: this only rules out a map whose
        end zone is walled off, which is worth reporting immediately
        rather than after a hundred fruitless layers.

        Raises:
            FlyInError: If no chain of passable zones joins the ends.
        """
        network = self._scenario.network
        start, end = network.start, network.end
        if not start.is_passable or not end.is_passable:
            raise FlyInError("the start or end zone is blocked")
        seen = {start.name}
        queue: deque[Zone] = deque([start])
        while queue:
            zone = queue.popleft()
            if zone.name == end.name:
                return
            for neighbor, _ in network.neighbors(zone.name):
                if neighbor.is_passable and neighbor.name not in seen:
                    seen.add(neighbor.name)
                    queue.append(neighbor)
        raise FlyInError(
            f"no route leads from {start.name} to {end.name}"
        )

    def _grow(self) -> None:
        """Add turns until every drone reaches the end zone.

        Raises:
            FlyInError: If the limit is reached first, which means the
                capacities of the map cannot pass this many drones.
        """
        graph = self._expanded.graph
        wanted = self._scenario.nb_drones
        limit = 2 * len(self._scenario.network) + 2 * wanted + 8
        delivered = graph.max_flow(
            self._expanded.source, self._expanded.sink
        )
        while delivered < wanted:
            if self._expanded.horizon >= limit:
                raise FlyInError(
                    f"only {delivered} of {wanted} drones can be "
                    f"delivered within {limit} turns"
                )
            self._expanded.extend()
            delivered += graph.max_flow(
                self._expanded.source, self._expanded.sink
            )

    def _itineraries(self) -> list[dict[int, Placement]]:
        """Split the flow back into one route per drone.

        The layered network only ever points forward in time, so a
        walk that always takes an arc still carrying flow cannot loop
        and cannot get stuck: whatever enters a node leaves it again.

        Returns:
            For each drone, where it stands on each of its turns.
        """
        graph = self._expanded.graph
        unread = {
            arc: graph.flow_on(arc)
            for node in range(graph.size)
            for arc in graph.forward_arcs_from(node)
        }
        routes: list[dict[int, Placement]] = []
        for _ in range(self._scenario.nb_drones):
            route: dict[int, Placement] = {}
            node = self._expanded.source
            while node != self._expanded.sink:
                arc = next(
                    candidate
                    for candidate in graph.forward_arcs_from(node)
                    if unread[candidate] > 0
                )
                unread[arc] -= 1
                node = graph.target(arc)
                tag = self._expanded.tag_of(node)
                if tag is not None:
                    route[tag.turn] = tag.placement
            routes.append(route)
        return routes

    def _build(self, routes: list[dict[int, Placement]]) -> Schedule:
        """Turn one route per drone into one line per turn.

        A drone appears in a turn only when its placement changed,
        which is what the output format asks for. A delivered drone
        has no placement left to report, so it simply stops appearing.

        Args:
            routes: Where each drone stands on each of its turns.

        Returns:
            The finished schedule.
        """
        schedule = Schedule(self._scenario)
        for turn in range(1, self._expanded.horizon + 1):
            moves: list[Move] = []
            for drone, route in enumerate(routes, start=1):
                here = route.get(turn)
                if here is None or here == route.get(turn - 1):
                    continue
                moves.append(Move(drone, here))
            schedule.add_turn(moves)
        return schedule
