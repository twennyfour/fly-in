"""The parser accepts real maps and rejects malformed ones."""

from pathlib import Path

import pytest

from src.errors import FlyInError, ParserError
from src.parser import MapParser
from src.scenario import Scenario
from src.zone import UNLIMITED, ZoneRole, ZoneType

MAPS: list[str] = [
    "maps/easy/01_linear_path.txt",
    "maps/easy/02_simple_fork.txt",
    "maps/easy/03_basic_capacity.txt",
    "maps/medium/01_dead_end_trap.txt",
    "maps/medium/02_circular_loop.txt",
    "maps/medium/03_priority_puzzle.txt",
    "maps/hard/01_maze_nightmare.txt",
    "maps/hard/02_capacity_hell.txt",
    "maps/hard/03_ultimate_challenge.txt",
    "maps/challenger/01_the_impossible_dream.txt",
    "maps/edge/01_blocked_detour.txt",
    "maps/edge/02_sealed_exit.txt",
    "maps/edge/03_link_capacity.txt",
]

BROKEN: list[tuple[str, str, str]] = [
    (
        "a keyword before the drone count",
        "start_hub: s 0 0\nnb_drones: 1\n",
        "before nb_drones",
    ),
    (
        "the drone count given twice",
        "nb_drones: 2\nnb_drones: 3\n",
        "declared twice",
    ),
    (
        "a drone count of zero",
        "nb_drones: 0\n",
        "must be positive",
    ),
    (
        "a drone count that is not a number",
        "nb_drones: many\n",
        "must be a positive integer",
    ),
    (
        "a drone count written with an underscore",
        "nb_drones: 1_0\n",
        "must be a positive integer",
    ),
    (
        "a line without a colon",
        "nb_drones: 1\nhub s 0 0\n",
        "expected '<keyword>: <value>'",
    ),
    (
        "an unknown keyword",
        "nb_drones: 1\nroof: s 0 0\n",
        "unknown keyword",
    ),
    (
        "a zone missing a coordinate",
        "nb_drones: 1\nhub: s 0\n",
        "expected '<name> <x> <y>",
    ),
    (
        "a coordinate that is not a number",
        "nb_drones: 1\nhub: s 0 up\n",
        "not an integer",
    ),
    (
        "a coordinate with two signs",
        "nb_drones: 1\nhub: s 0 --2\n",
        "not an integer",
    ),
    (
        "a zone name holding a dash",
        "nb_drones: 1\nhub: roof-top 1 1\n",
        "contains a dash",
    ),
    (
        "a zone name used twice",
        "nb_drones: 1\nstart_hub: s 0 0\nhub: s 1 1\n",
        "duplicate zone name",
    ),
    (
        "a second start zone",
        "nb_drones: 1\nstart_hub: a 0 0\nstart_hub: b 1 1\n",
        "more than one start_hub",
    ),
    (
        "a second end zone",
        "nb_drones: 1\nend_hub: a 0 0\nend_hub: b 1 1\n",
        "more than one end_hub",
    ),
    (
        "an unknown zone type",
        "nb_drones: 1\nhub: s 0 0 [zone=fast]\n",
        "unknown zone type",
    ),
    (
        "an occupancy limit of zero",
        "nb_drones: 1\nhub: s 0 0 [max_drones=0]\n",
        "must be positive",
    ),
    (
        "a metadata key the zone lines do not accept",
        "nb_drones: 1\nhub: s 0 0 [speed=2]\n",
        "unknown metadata key",
    ),
    (
        "a metadata key given twice",
        "nb_drones: 1\nhub: s 0 0 [color=red color=blue]\n",
        "given twice",
    ),
    (
        "a metadata key with no value",
        "nb_drones: 1\nhub: s 0 0 [color=]\n",
        "has no value",
    ),
    (
        "a metadata entry with no equals sign",
        "nb_drones: 1\nhub: s 0 0 [red]\n",
        "malformed metadata entry",
    ),
    (
        "a metadata block left open",
        "nb_drones: 1\nhub: s 0 0 [color=red\n",
        "malformed metadata block",
    ),
    (
        "a metadata block with no opening bracket",
        "nb_drones: 1\nhub: s 0 0 color=red]\n",
        "missing its",
    ),
    (
        "a connection to a zone that does not exist",
        "nb_drones: 1\nstart_hub: a 0 0\nconnection: a-ghost\n",
        "unknown zone",
    ),
    (
        "a connection from a zone to itself",
        "nb_drones: 1\nstart_hub: a 0 0\nconnection: a-a",
        "linked to itself",
    ),
    (
        "the same connection given in reverse",
        (
            "nb_drones: 1\nstart_hub: a 0 0\nend_hub: b 1 1\n"
            "connection: a-b\nconnection: b-a\n"
        ),
        "duplicate connection",
    ),
    (
        "a connection with no dash",
        "nb_drones: 1\nstart_hub: a 0 0\nconnection: ab\n",
        "malformed connection",
    ),
    (
        "a connection with three parts",
        "nb_drones: 1\nstart_hub: a 0 0\nconnection: a-b-c\n",
        "malformed connection",
    ),
    (
        "a link capacity of zero",
        (
            "nb_drones: 1\nstart_hub: a 0 0\nend_hub: b 1 1\n"
            "connection: a-b [max_link_capacity=0]\n"
        ),
        "must be positive",
    ),
    (
        "a metadata key the connection lines do not accept",
        (
            "nb_drones: 1\nstart_hub: a 0 0\nend_hub: b 1 1\n"
            "connection: a-b [color=red]\n"
        ),
        "unknown metadata key",
    ),
]

WHOLE_FILE: list[tuple[str, str, str]] = [
    (
        "a map with no drone count at all",
        "# just a comment\n",
        "must start with 'nb_drones",
    ),
    (
        "a map with no start zone",
        "nb_drones: 1\nend_hub: g 1 1\n",
        "no start_hub",
    ),
    (
        "a map with no end zone",
        "nb_drones: 1\nstart_hub: s 0 0\n",
        "no end_hub",
    ),
]


def write(tmp_path: Path, text: str) -> str:
    """Put a map on disk so the parser can read it.

    Args:
        tmp_path: Directory pytest set aside for this test.
        text: Contents of the map file.

    Returns:
        Path of the written file.
    """
    path = tmp_path / "map.txt"
    path.write_text(text, encoding="utf-8")
    return str(path)


def parse(tmp_path: Path, text: str) -> Scenario:
    """Write a map and read it straight back.

    Args:
        tmp_path: Directory pytest set aside for this test.
        text: Contents of the map file.

    Returns:
        The scenario the map describes.
    """
    return MapParser(write(tmp_path, text)).parse()


@pytest.mark.parametrize("path", MAPS)
def test_every_supplied_map_parses(path: str) -> None:
    """The maps that ship with the project are all readable."""
    scenario = MapParser(path).parse()
    assert scenario.nb_drones > 0
    assert len(scenario.network) > 1
    assert scenario.network.start is not scenario.network.end


def test_a_map_is_read_field_by_field() -> None:
    """Every part of a zone and a link line reaches the objects."""
    scenario = MapParser("maps/easy/02_simple_fork.txt").parse()
    network = scenario.network
    assert scenario.nb_drones == 4
    assert len(network) == 5
    assert len(network.connections) == 5

    junction = network.zones["junction"]
    assert (junction.x, junction.y) == (1, 0)
    assert junction.color == "yellow"
    assert junction.max_drones == 2
    assert junction.capacity == 2
    assert junction.zone_type is ZoneType.NORMAL
    assert junction.role is ZoneRole.INTERMEDIATE

    assert network.start.name == "start"
    assert network.end.name == "goal"
    link = network.connections[("junction", "start")]
    assert link.max_link_capacity == 2
    assert network.connections[("goal", "path_a")].max_link_capacity == 1


def test_negative_coordinates_are_read() -> None:
    """Maps may place zones above or left of the origin."""
    scenario = MapParser("maps/easy/02_simple_fork.txt").parse()
    assert scenario.network.zones["path_b"].y == -1


def test_zone_types_are_read() -> None:
    """The zone metadata key selects the kind of zone."""
    scenario = MapParser("maps/medium/03_priority_puzzle.txt").parse()
    zones = scenario.network.zones
    assert zones["slow_path1"].zone_type is ZoneType.RESTRICTED
    assert zones["fast_junction"].zone_type is ZoneType.PRIORITY
    assert zones["merge_point"].zone_type is ZoneType.NORMAL


def test_comments_and_blank_lines_are_skipped(tmp_path: Path) -> None:
    """A map may be written with comments anywhere, even inline."""
    scenario = parse(
        tmp_path,
        "# a heading\n"
        "\n"
        "nb_drones: 2  # two of them\n"
        "\n"
        "start_hub: s 0 0\n"
        "# the way out\n"
        "end_hub: g 1 0\n"
        "connection: s-g\n",
    )
    assert scenario.nb_drones == 2
    assert len(scenario.network) == 2


def test_an_empty_metadata_block_is_allowed(tmp_path: Path) -> None:
    """Brackets with nothing in them say nothing, which is fine."""
    scenario = parse(
        tmp_path,
        "nb_drones: 1\n"
        "start_hub: s 0 0 []\n"
        "end_hub: g 1 0\n"
        "connection: s-g []\n",
    )
    assert scenario.network.zones["s"].color is None


def test_the_occupancy_of_start_and_end_is_ignored(tmp_path: Path) -> None:
    """A limit on the start or end zone is stored but never applied."""
    scenario = parse(
        tmp_path,
        "nb_drones: 5\n"
        "start_hub: s 0 0 [max_drones=2]\n"
        "end_hub: g 1 0 [max_drones=3]\n"
        "connection: s-g\n",
    )
    zones = scenario.network.zones
    assert zones["s"].max_drones == 2
    assert zones["s"].capacity == UNLIMITED
    assert zones["g"].capacity == UNLIMITED


def test_zones_default_to_holding_one_drone(tmp_path: Path) -> None:
    """A hub with no metadata takes a single drone at a time."""
    scenario = parse(
        tmp_path,
        "nb_drones: 1\n"
        "start_hub: s 0 0\n"
        "hub: m 1 0\n"
        "end_hub: g 2 0\n"
        "connection: s-m\n"
        "connection: m-g\n",
    )
    assert scenario.network.zones["m"].capacity == 1
    assert scenario.network.connections[("m", "s")].max_link_capacity == 1


@pytest.mark.parametrize(
    "text,message",
    [case[1:] for case in BROKEN],
    ids=[case[0] for case in BROKEN],
)
def test_a_bad_line_names_itself(
    tmp_path: Path, text: str, message: str
) -> None:
    """Every rejected line reports its number and its reason."""
    with pytest.raises(ParserError, match=message) as caught:
        parse(tmp_path, text)
    assert caught.value.line_no >= 1
    assert caught.value.line.strip()


@pytest.mark.parametrize(
    "text,message",
    [case[1:] for case in WHOLE_FILE],
    ids=[case[0] for case in WHOLE_FILE],
)
def test_a_bad_file_is_refused_as_a_whole(
    tmp_path: Path, text: str, message: str
) -> None:
    """Faults with no single guilty line carry no line number."""
    with pytest.raises(FlyInError, match=message) as caught:
        parse(tmp_path, text)
    assert not isinstance(caught.value, ParserError)


def test_a_missing_file_is_reported_plainly(tmp_path: Path) -> None:
    """A path that leads nowhere is the user's mistake, not a crash."""
    with pytest.raises(FlyInError, match="cannot read"):
        MapParser(str(tmp_path / "nowhere.txt")).parse()


def test_a_directory_is_reported_plainly(tmp_path: Path) -> None:
    """Handing over a folder fails the same civilised way."""
    with pytest.raises(FlyInError, match="cannot read"):
        MapParser(str(tmp_path)).parse()
