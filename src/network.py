"""The zone graph assembled from a map file."""

from .connection import Connection
from .zone import Zone, ZoneRole


class Network:
    """A map's zones and the connections between them.

    Structural rules are enforced here and reported as ``ValueError``.
    The parser catches those and re-raises them as ``ParserError`` with
    the line number attached, so this class stays unaware of the files.
    """

    def __init__(self) -> None:
        """Create an empty network."""
        self.zones: dict[str, Zone] = {}
        self.connections: dict[tuple[str, str], Connection] = {}
        self._adjacency: dict[str, list[Connection]] = {}
        self._start: Zone | None = None
        self._end: Zone | None = None

    def add_zone(self, zone: Zone) -> None:
        """Register a zone.

        Args:
            zone: The zone to add.

        Raises:
            ValueError: If the name is taken, or if the map declares a
                second start or end zone.
        """
        if zone.name in self.zones:
            raise ValueError(f"duplicate zone name {zone.name!r}")
        if zone.role is ZoneRole.START and self._start is not None:
            raise ValueError("more than one start_hub")
        if zone.role is ZoneRole.END and self._end is not None:
            raise ValueError("more than one end_hub")
        self.zones[zone.name] = zone
        self._adjacency[zone.name] = []
        if zone.role is ZoneRole.START:
            self._start = zone
        elif zone.role is ZoneRole.END:
            self._end = zone

    def add_connection(self, connection: Connection) -> None:
        """Register a connection between two known zones.

        Args:
            connection: The connection to add.

        Raises:
            ValueError: If an endpoint is unknown, if the two endpoints
                are the same zone, or if the link already exists in
                either direction.
        """
        for name in (connection.a, connection.b):
            if name not in self.zones:
                raise ValueError(f"unknown zone {name!r}")
        if connection.a == connection.b:
            raise ValueError(f"zone {connection.a!r} linked to itself")
        if connection.key in self.connections:
            raise ValueError(f"duplicate connection {connection}")
        self.connections[connection.key] = connection
        self._adjacency[connection.a].append(connection)
        self._adjacency[connection.b].append(connection)

    def neighbors(self, name: str) -> list[tuple[Zone, Connection]]:
        """List the zones reachable in one hop from a zone.

        Blocked zones are included: callers decide whether to skip
        them, so the renderer can still draw the whole map.

        Args:
            name: Name of the zone to look around.

        Returns:
            Pairs of neighbouring zone and the link leading to it.

        Raises:
            KeyError: If no zone carries that name.
        """
        links = self._adjacency[name]
        return [(self.zones[link.other(name)], link) for link in links]

    @property
    def start(self) -> Zone:
        """The zone every drone departs from.

        Returns:
            The start zone.

        Raises:
            ValueError: If the map declared none.
        """
        if self._start is None:
            raise ValueError("map declares no start_hub")
        return self._start

    @property
    def end(self) -> Zone:
        """The zone drones are delivered to.

        Returns:
            The end zone.

        Raises:
            ValueError: If the map declared none.
        """
        if self._end is None:
            raise ValueError("map declares no end_hub")
        return self._end

    def __len__(self) -> int:
        """Count the zones in the network.

        Returns:
            The number of registered zones.
        """
        return len(self.zones)
