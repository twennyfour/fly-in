"""The text views print exactly the format the subject grades."""

import re
import pytest

from src.parser import MapParser
from src.render.text import ColorTextRenderer, TextRenderer
from src.scenario import Scenario
from src.schedule import AtZone, Move, Schedule

MAP: str = "maps/easy/01_linear_path.txt"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
EXPECTED: list[str] = [
    "D1-waypoint1",
    "D1-waypoint2 D2-waypoint1",
    "D1-goal D2-waypoint2",
    "D2-goal",
]


@pytest.fixture
def scenario() -> Scenario:
    """Parse the linear map used by every test here.

    Returns:
        The scenario the map describes.
    """
    return MapParser(MAP).parse()


def build_schedule(scenario: Scenario) -> Schedule:
    """Walk two drones down the linear map, one turn apart.

    Args:
        scenario: The parsed linear map.

    Returns:
        A four-turn schedule delivering both drones.
    """
    zones = scenario.network.zones
    schedule = Schedule(scenario)
    schedule.add_turn([Move(1, AtZone(zones["waypoint1"]))])
    schedule.add_turn([
        Move(1, AtZone(zones["waypoint2"])),
        Move(2, AtZone(zones["waypoint1"])),
    ])
    schedule.add_turn([
        Move(1, AtZone(zones["goal"])),
        Move(2, AtZone(zones["waypoint2"])),
    ])
    schedule.add_turn([Move(2, AtZone(zones["goal"]))])
    return schedule


def replay(renderer: TextRenderer, schedule: Schedule) -> None:
    """Feed a schedule to a renderer the way the simulator will.

    Args:
        renderer: The view under test.
        schedule: The run to show.
    """
    renderer.begin(schedule.scenario)
    for index, moves in enumerate(schedule, start=1):
        renderer.show_turn(index, moves)
    renderer.finish(schedule.turns)


def test_plain_output_matches_the_subject(
    scenario: Scenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """The plain view prints movements and nothing else."""
    replay(TextRenderer(), build_schedule(scenario))
    assert capsys.readouterr().out.splitlines() == EXPECTED


def test_color_output_only_adds_escapes(
    scenario: Scenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """Stripping the escapes gives back the graded format."""
    replay(ColorTextRenderer(enabled=True), build_schedule(scenario))
    printed = capsys.readouterr().out
    assert "\x1b[" in printed
    assert ANSI.sub("", printed).splitlines() == EXPECTED


def test_color_can_be_turned_off(
    scenario: Scenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """A non-terminal destination gets no escapes at all."""
    replay(ColorTextRenderer(enabled=False), build_schedule(scenario))
    assert capsys.readouterr().out.splitlines() == EXPECTED


def test_positions_at_tracks_every_drone(scenario: Scenario) -> None:
    """Drones that hold still keep their previous placement."""
    schedule = build_schedule(scenario)
    start = schedule.positions_at(0)
    assert {placement.current_zone().name for placement in start.values()} \
        == {"start"}
    after_one = schedule.positions_at(1)
    assert after_one[1].label() == "waypoint1"
    assert after_one[2].label() == "start"


def test_a_drone_cannot_move_twice_in_one_turn(scenario: Scenario) -> None:
    """The schedule rejects two placements for the same drone."""
    zones = scenario.network.zones
    schedule = Schedule(scenario)
    with pytest.raises(ValueError, match="D1"):
        schedule.add_turn([
            Move(1, AtZone(zones["waypoint1"])),
            Move(1, AtZone(zones["waypoint2"])),
        ])


def test_unknown_drones_are_rejected(scenario: Scenario) -> None:
    """The schedule rejects identifiers outside the drone count."""
    zones = scenario.network.zones
    schedule = Schedule(scenario)
    with pytest.raises(ValueError, match="D3"):
        schedule.add_turn([Move(3, AtZone(zones["waypoint1"]))])
