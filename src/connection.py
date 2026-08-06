"""Connections: the bidirectional edges of a network."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Connection:
    """A bidirectional link between two zones.

    Endpoints are stored by name rather than by ``Zone`` object: a
    connection line can be read before its zones are looked up, and
    names keep the two frozen dataclasses free of cycles.

    Attributes:
        a: Name of the first endpoint, as written in the map.
        b: Name of the second endpoint, as written in the map.
        max_link_capacity: Drones that may traverse it in one turn.
    """

    a: str
    b: str
    max_link_capacity: int = 1

    @property
    def key(self) -> tuple[str, str]:
        """Order-independent identity of this connection.

        ``a-b`` and ``b-a`` name the same link, so both yield the same
        key and duplicates collapse in a dictionary.

        Returns:
            The endpoint names in alphabetical order.
        """
        return (self.a, self.b) if self.a < self.b else (self.b, self.a)

    def other(self, name: str) -> str:
        """Return the endpoint opposite to the given one.

        Args:
            name: Name of one of the two endpoints.

        Returns:
            The name of the far endpoint.

        Raises:
            ValueError: If the name is not an endpoint of this link.
        """
        if name == self.a:
            return self.b
        if name == self.b:
            return self.a
        raise ValueError(f"{name!r} is not an endpoint of {self.a}-{self.b}")

    def __str__(self) -> str:
        """Format the connection the way the output lines spell it.

        Returns:
            The two endpoint names joined by a dash.
        """
        return f"{self.a}-{self.b}"
