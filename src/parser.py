"""Reading a map file into a :class:`~src.scenario.Scenario`."""

from typing import Final

from .connection import Connection
from .errors import FlyInError, ParserError
from .network import Network
from .scenario import Scenario
from .zone import Zone, ZoneRole, ZoneType

ROLES: Final[dict[str, ZoneRole]] = {
    "start_hub": ZoneRole.START,
    "end_hub": ZoneRole.END,
    "hub": ZoneRole.INTERMEDIATE,
}
KEYWORDS: Final[frozenset[str]] = frozenset(ROLES) | {
    "nb_drones",
    "connection",
}
ZONE_KEYS: Final[frozenset[str]] = frozenset(
    {"zone", "color", "max_drones"}
)
LINK_KEYS: Final[frozenset[str]] = frozenset({"max_link_capacity"})


class MapParser:
    """Turns the lines of a map file into a scenario.

    Every helper reports a problem as a plain ``ValueError`` carrying
    only the reason. :meth:`_handle_line` is the single place that
    knows the line number, and it converts those into ``ParserError``.
    """

    def __init__(self, path: str) -> None:
        """Prepare a parser for one map file.

        Args:
            path: Filesystem path of the map to read.
        """
        self._path = path
        self._nb_drones: int | None = None
        self._network = Network()

    def parse(self) -> Scenario:
        """Read the whole file and build the scenario.

        Returns: The drone count and the network the map describes.

        Raises:
            ParserError: If a line violates the map format.
            FlyInError: If the file cannot be read, if it declares no
                drone count, or if a start or end zone is missing.
        """
        try:
            with open(self._path, encoding="utf-8") as stream:
                for line_no, raw in enumerate(stream, start=1):
                    self._handle_line(line_no, raw.rstrip("\n"))
        except OSError as err:
            raise FlyInError(f"cannot read {self._path!r}: {err}") from err
        if self._nb_drones is None:
            raise FlyInError("map must start with 'nb_drones: <count>'")
        self._require_endpoints()
        return Scenario(self._nb_drones, self._network)

    def _require_endpoints(self) -> None:
        """Check that the map declared both a start and an end zone.

        Raises:
            FlyInError: If either one is missing. The error carries no
                line number: it is the file as a whole that is wrong.
        """
        try:
            self._network.start
            self._network.end
        except ValueError as err:
            raise FlyInError(str(err)) from err

    def _handle_line(self, line_no: int, raw: str) -> None:
        """Strip, split and dispatch one line of the file.

        Args:
            line_no: 1-based number of the line.
            raw: The line as read, without its trailing newline.

        Raises:
            ParserError: If the line is malformed or breaks a rule.
        """
        line = raw.split("#", 1)[0].strip()
        if not line:
            return
        if ":" not in line:
            raise ParserError(line_no, raw, "expected '<keyword>: <value>'")
        keyword, _, rest = line.partition(":")
        try:
            self._dispatch(keyword.strip(), rest.strip())
        except ValueError as err:
            raise ParserError(line_no, raw, str(err)) from err

    def _dispatch(self, keyword: str, rest: str) -> None:
        """Route one line to the handler for its keyword.

        Args:
            keyword: Text before the colon.
            rest: Text after the colon, already stripped.

        Raises:
            ValueError: If the keyword is unknown, if it comes before
                the drone count, or if the body is malformed.
        """
        if keyword not in KEYWORDS:
            raise ValueError(f"unknown keyword {keyword!r}")
        if keyword == "nb_drones":
            self._set_nb_drones(rest)
            return
        if self._nb_drones is None:
            raise ValueError(f"{keyword!r} before nb_drones")
        if keyword in ROLES:
            self._network.add_zone(self._parse_zone(ROLES[keyword], rest))
        else:
            self._network.add_connection(self._parse_connection(rest))

    def _set_nb_drones(self, rest: str) -> None:
        """Record the drone count declared by the first line.

        Args:
            rest: Text after the ``nb_drones:`` keyword.

        Raises:
            ValueError: If the count was already given, or is not a
                positive integer.
        """
        if self._nb_drones is not None:
            raise ValueError("nb_drones declared twice")
        self._nb_drones = self._positive_int(rest, "nb_drones")

    def _parse_zone(self, role: ZoneRole, rest: str) -> Zone:
        """Build a zone from ``hub``-family line.

        Args:
            role: Whether the keyword was start, end or plain hub.
            rest: Text after the colon.

        Returns:
            The zone the line describes.

        Raises:
            ValueError: If the fields or the metadata are malformed.
        """
        head, block = self._split_metadata(rest)
        fields = head.split()
        if len(fields) != 3:
            raise ValueError("expected '<name> <x> <y> [metadata]'")
        name, raw_x, raw_y = fields
        if "-" in name:
            raise ValueError(f"zone name {name!r} contains a dash")
        data = self._parse_metadata(block, ZONE_KEYS)
        zone_type = ZoneType.NORMAL
        if "zone" in data:
            zone_type = ZoneType.from_label(data["zone"])
        max_drones = 1
        if "max_drones" in data:
            max_drones = self._positive_int(data["max_drones"], "max_drones")
        return Zone(
            name=name,
            x=self._coordinate(raw_x),
            y=self._coordinate(raw_y),
            zone_type=zone_type,
            role=role,
            color=data.get("color"),
            max_drones=max_drones,
        )

    def _parse_connection(self, rest: str) -> Connection:
        """Build a connection from a ``connection:`` line.

        Args:
            rest: Text after the colon.

        Returns:
            The connection the line describes.

        Raises:
            ValueError: If the endpoints or the metadata are malformed.
        """
        head, block = self._split_metadata(rest)
        fields = head.split()
        if len(fields) != 1:
            raise ValueError("expected '<zone1>-<zone2> [metadata]'")
        endpoints = fields[0].split("-")
        if len(endpoints) != 2 or not all(endpoints):
            raise ValueError(f"malformed connection {fields[0]!r}")
        data = self._parse_metadata(block, LINK_KEYS)
        capacity = 1
        if "max_link_capacity" in data:
            capacity = self._positive_int(
                data["max_link_capacity"], "max_link_capacity"
            )
        return Connection(endpoints[0], endpoints[1], capacity)

    @staticmethod
    def _split_metadata(text: str) -> tuple[str, str]:
        """Cut a line body into its fields and its metadata block.

        Args:
            text: Everything after the colon of a zone or link line.

        Returns:
            The field before the block, and the block's contents
            without its brackets. Both are stripped, and the second is
            empty when the line carries no metadata.

        Raises:
            ValueError: If the brackets are unbalanced or misplaced.
        """
        opening = text.find("[")
        if opening == -1:
            if "]" in text:
                raise ValueError("metadata block is missing its '['")
            return text.strip(), ""
        head, block = text[:opening], text[opening:].strip()
        misplaced = "[" in block[1:] or "]" in block[:-1]
        if not block.endswith("]") or misplaced:
            raise ValueError(f"malformed metadata block {block!r}")
        return head.strip(), block[1:-1].strip()

    @staticmethod
    def _parse_metadata(block: str, allowed: frozenset[str]) -> dict[str, str]:
        """Read the ``key=value`` pairs of metadata block.

        Args:
            block: Contents of the block, without its brackets.
            allowed: Keys this kind of line accepts.

        Returns:
            The pairs found, keyed by name. Empty when the block is.

        Raises:
            ValueError: On a malformed entry, an unknown key, an empty
                value, or a key given twice.
        """
        data: dict[str, str] = {}
        for entry in block.split():
            if entry.count("=") != 1:
                raise ValueError(f"malformed metadata entry {entry!r}")
            key, value = entry.split("=")
            if key not in allowed:
                raise ValueError(f"unknown metadata key {key!r}")
            if not value:
                raise ValueError(f"metadata key {key!r} has no value")
            if key in data:
                raise ValueError(f"metadata key {key!r} given twice")
            data[key] = value
        return data

    @staticmethod
    def _positive_int(text: str, key: str) -> int:
        """Read a strictly positive integer.

        Args:
            text: The written value.
            key: Name of the field, used in the error message.

        Returns:
            The parsed value.

        Raises:
            ValueError: If the text is not a positive decimal integer.
        """
        digits = text.strip()
        if not digits.isascii() or not digits.isdigit():
            raise ValueError(
                f"{key} must be a positive integer, got {text!r}"
            )
        value = int(digits)
        if value == 0:
            raise ValueError(f"{key} must be positive, got 0")
        return value

    @staticmethod
    def _coordinate(text: str) -> int:
        """Read a possibly negative integer coordinate.

        Args:
            text: The written value.

        Returns:
            The parsed coordinate.

        Raises:
            ValueError: If the text is not a decimal integer.
        """
        digits = text[1:] if text[:1] in {"+", "-"} else text
        if not digits.isascii() or not digits.isdigit():
            raise ValueError(f"coordinate {text!r} is not an integer")
        return int(text)
