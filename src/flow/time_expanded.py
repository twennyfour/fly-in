"""Turning a map into a layered flow network, one turn at a time.

Each turn of the simulation becomes one copy of the map. A zone is a
pair of nodes whose joining arc carries its occupancy limit; a
connection is a pair of node whose joining arc carries its own. The
layers are grown on demand so the scheduler can stop at the first turn
count that fits every drone.
"""

from dataclasses import dataclass

from ..connection import Connection
from ..scenario import Scenario
from ..schedule import AtZone, InFlight, Placement
from ..zone import UNLIMITED, Zone, ZoneRole, ZoneType
from .flow_network import FlowNetwork


@dataclass(frozen=True)
class NodeTag:
    """What passing through a node means for a drone.

    Only nodes that stand for a position carry a tag: the inbound node
    of a zone, and the transit node of a flight. The decoder reads a
    drone's itinerary straight off the tags of the path it walks.

    Attributes:
        turn: The turn this position belongs to.
        placement: Where the drone is at that turn.
    """

    turn: int
    placement: Placement


class TimeExpandedNetwork:
    """Build the network with its first turn in place.

    Args:
        scenario: The map and drone count to model.
    """
    def __init__(self, scenario: Scenario) -> None:
        self._scenario = scenario
        self._graph = FlowNetwork()
        self._source = self._graph.add_node()
        self._sink = self._graph.add_node()
        self._tags: dict[int, NodeTag] = {}
        self._in_nodes: list[dict[str, int]] = []
        self._out_nodes: list[dict[str, int]] = []
        self._in_flight: dict[int, list[tuple[int, str]]] = {}
        self._horizon = -1
        self.extend()

    @property
    def graph(self) -> FlowNetwork:
        """The flow network being built.

        Returns:
            The solver holding every node and arc so far.
        """
        return self._graph

    @property
    def source(self) -> int:
        """The node every drone starts from.

        Returns:
            The source node.
        """
        return self._source

    @property
    def sink(self) -> int:
        """The node every delivered drone ends at.

        Returns:
            The sink node.
        """
        return self._sink

    @property
    def horizon(self) -> int:
        """The last turn the network covers.

        Returns:
            The highest turn index built so far.
        """
        return self._horizon

    def tag_of(self, node: int) -> NodeTag | None:
        """Say what a node means, if it means anything.

        Args:
            node: A node of the flow network.

        Returns:
            Its tag, or None for the plumbing nodes that stand for a
            capacity rather than a position.
        """
        return self._tags.get(node)

    def extend(self) -> None:
        """Add one more turn to the network."""
        turn = self._horizon + 1
        self._add_zones(turn)
        if turn > 0:
            self._add_links(turn)
            self._add_waits(turn)
            self._land_flights(turn)
        self._horizon = turn

    def _zones(self) -> list[Zone]:
        """List the zones drones may occupy, in map order.

        Returns:
            Every zone except the blocked ones.
        """
        return [
            zone
            for zone in self._scenario.network.zones.values()
            if zone.is_passable
        ]

    def _links_of(self, zone: Zone) -> list[tuple[Zone, Connection]]:
        """List a zone's usable neighbors, best ones first.

        Priority zones are placed ahead of the rest so the solver
        explores them first. They cost the same turn as a normal zone,
        so this cannot shorten a run; it only decides which of the
        equally short runs comes out.

        Args:
            zone: The zone to look around.

        Returns:
            Neighboring zone and connecting link, priority first.

        Raises:
            KeyError: If the zone is not part of the map.
        """
        usable = [
            pair
            for pair in self._scenario.network.neighbors(zone.name)
            if pair[0].is_passable
        ]
        usable.sort(
            key=lambda pair: pair[0].zone_type is not ZoneType.PRIORITY
        )
        return usable

    def _add_zones(self, turn: int) -> None:
        """Lay out every zone of one turn.

        The arc joining a zone's two nodes carries its occupancy
        limit, so it counts exactly the drones standing there this
        turn. The end zone gets no outbound node: a drone that reaches
        it is delivered and leaves the network.

        Args:
            turn: The turn to build.
        """
        arriving: dict[str, int] = {}
        leaving: dict[str, int] = {}
        for zone in self._zones():
            node = self._graph.add_node()
            self._tags[node] = NodeTag(turn, AtZone(zone))
            arriving[zone.name] = node
            if zone.role is ZoneRole.END:
                self._graph.add_edge(node, self._sink, UNLIMITED)
                continue
            departure = self._graph.add_node()
            self._graph.add_edge(node, departure, zone.capacity)
            leaving[zone.name] = departure
        self._in_nodes.append(arriving)
        self._out_nodes.append(leaving)
        if turn == 0:
            start = self._scenario.network.start.name
            self._graph.add_edge(
                self._source, arriving[start], self._scenario.nb_drones
            )

    def _add_links(self, turn: int) -> None:
        """Lay out every connection of one transition.

        One hub per connection carries its capacity and is shared by
        both directions. Drones enter it from either and leave it
        toward either end, so the model can pair an entry with the
        wrong exit; that reads as a drone which waited while paying
        for a link slot, which is a legal run, only a wasteful one.

        Args:
            turn: The turn drones arrive on, one past their departure.
        """
        hubs: dict[tuple[str, str], tuple[int, int]] = {}
        for link in self._usable_links():
            entrance = self._graph.add_node()
            exit_node = self._graph.add_node()
            self._graph.add_edge(entrance, exit_node, link.max_link_capacity)
            hubs[link.key] = (entrance, exit_node)
        for zone in self._zones():
            departure = self._out_nodes[turn - 1].get(zone.name)
            if departure is None:
                continue
            for _, link in self._links_of(zone):
                self._graph.add_edge(departure, hubs[link.key][0], UNLIMITED)
        for link in self._usable_links():
            zones = self._scenario.network.zones
            for name in (link.a, link.b):
                self._add_arrival(hubs[link.key][1], zones[name], link, turn)

    def _usable_links(self) -> list[Connection]:
        """List the connections drones may cross, in map order.

        Returns:
            Every connection whose two ends are both passable.
        """
        zones = self._scenario.network.zones
        return [
            link
            for link in self._scenario.network.connections.values()
            if zones[link.a].is_passable and zones[link.b].is_passable
        ]

    def _add_arrival(
        self, hub: int, zone: Zone, link: Connection, turn: int
    ) -> None:
        """Let drones leave a link hub into one of its two ends.

        Reaching a restricted zone takes a turn longer, so the drone
        lands on a transit node instead. That node is its position for
        this turn and has a single way out, which is what forces it to
        arrive next turn rather than hover until space appears.

        Args:
            hub: The outbound node of the link's hub.
            zone: The end being entered.
            link: The connection being crossed.
            turn: The turn of the arrival, or of the flight.
        """
        if zone.zone_type is not ZoneType.RESTRICTED:
            self._graph.add_edge(
                hub, self._in_nodes[turn][zone.name], UNLIMITED
            )
            return
        transit = self._graph.add_node()
        self._tags[transit] = NodeTag(turn, InFlight(link, zone))
        self._graph.add_edge(hub, transit, UNLIMITED)
        self._in_flight.setdefault(turn, []).append((transit, zone.name))

    def _add_waits(self, turn: int) -> None:
        """Let drones hold their position for one turn.

        These arcs come after the movement arcs of the same zone, so
        the solver tries every way out before it tries standing still.

        Args:
            turn: The turn being waited into.
        """
        for zone in self._zones():
            departure = self._out_nodes[turn - 1].get(zone.name)
            if departure is None:
                continue
            self._graph.add_edge(
                departure, self._in_nodes[turn][zone.name], UNLIMITED
            )

    def _land_flights(self, turn: int) -> None:
        """Bring last turn's flights down into their destinations.

        A flight left hanging at the final turn simply leads nowehre,
        which is how the model refuses to end a run with a drone still
        on a connection.

        Args:
            turn: The turn the flights arrive on.
        """
        for transit, name in self._in_flight.get(turn - 1, []):
            self._graph.add_edge(
                transit, self._in_nodes[turn][name], UNLIMITED
            )
