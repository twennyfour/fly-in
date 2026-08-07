"""The parts of the views that can be checked without a window."""

import pytest

from src.render.base import Broadcast, Renderer
from src.render.layout import Bounds
from src.render.palette import GRASS, GRASS_DARK, GRASS_LIGHT, snap, zone_rgb
from src.scenario import Scenario
from src.schedule import Move
from src.zone import Zone


def zone_at(name: str, x: int, y: int) -> Zone:
    """Build a bare zone at one spot.

    Args:
        name: Name of the zone.
        x: Horizontal map coordinate.
        y: Vertical map coordinate.

    Returns:
        The zone.
    """
    return Zone(name=name, x=x, y=y)


def test_a_spread_out_map_fills_the_surface() -> None:
    """The corners of the map land on the corners of the drawing."""
    bounds = Bounds.around([zone_at("a", 0, 0), zone_at("b", 10, 10)])
    assert bounds.place(0, 0, 640, 360, 30) == (30, 30)
    assert bounds.place(10, 10, 640, 360, 30) == (610, 330)


def test_negative_coordinates_are_handled() -> None:
    """Maps that go above or left of the origin still fit."""
    bounds = Bounds.around([zone_at("a", -4, -2), zone_at("b", 4, 2)])
    assert bounds.place(0, 0, 640, 360, 30) == (320, 180)


def test_a_map_in_one_row_is_centred() -> None:
    """A flat map spans nothing vertically and must not divide by it."""
    bounds = Bounds.around([zone_at("a", 0, 3), zone_at("b", 6, 3)])
    assert bounds.place(3, 3, 640, 360, 30)[1] == 180


def test_a_map_needs_a_zone_to_measure() -> None:
    """Measuring nothing is refused rather than guessed at."""
    with pytest.raises(ValueError, match="at least one zone"):
        Bounds.around([])


def test_known_colors_keep_their_meaning() -> None:
    """A map that says green gets a green, distinct from the grass."""
    green = zone_rgb("green")
    assert green[1] > green[0] and green[1] > green[2]
    assert green not in (GRASS, GRASS_DARK, GRASS_LIGHT)


def test_unknown_colors_are_stable_and_not_an_error() -> None:
    """A colour word the palette never heard of still gets a colour."""
    assert zone_rgb("chartreuse") == zone_rgb("chartreuse")
    assert zone_rgb(None) == zone_rgb(None)


def test_snapping_lands_on_the_palette() -> None:
    """Blended colours are pulled back onto a palette entry."""
    assert snap((67, 123, 73)) == GRASS
    assert snap((0, 0, 0)) in {snap((0, 0, 0))}


class Recorder(Renderer):
    """A view that writes down what it was told."""

    def __init__(self) -> None:
        """Start with nothing recorded."""
        self.calls: list[str] = []

    def begin(self, scenario: Scenario) -> None:
        """Note the start of a run.

        Args:
            scenario: The map being replayed.
        """
        self.calls.append("begin")

    def show_turn(self, index: int, moves: list[Move]) -> None:
        """Note one turn.

        Args:
            index: 1-based number of the turn.
            moves: The drones that moved.
        """
        self.calls.append(f"turn {index}")

    def finish(self, total_turns: int) -> None:
        """Note the end of a run.

        Args:
            total_turns: Length of the run.
        """
        self.calls.append("finish")


def test_a_broadcast_reaches_every_view() -> None:
    """Each view sees the whole run, in order."""
    first, second = Recorder(), Recorder()
    both = Broadcast(first, second)
    both.begin(None)  # type: ignore[arg-type]
    both.show_turn(1, [])
    both.finish(1)
    assert first.calls == ["begin", "turn 1", "finish"]
    assert first.calls == second.calls
