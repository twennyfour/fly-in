"""Command-line entry point handling."""

import argparse
import sys
from dataclasses import dataclass

from .errors import FlyInError
from .flow.scheduler import Scheduler
from .parser import MapParser
from .render.base import Broadcast, Renderer
from .render.text import ColorTextRenderer
from .simulation import Simulation


@dataclass(frozen=True)
class Options:
    """What the command line asked for.

    Attributes:
        map_file: Path of the map to fly.
        visual: Whether to open the graphical view as well.
        color: Whether the printed lines may carry color.
    """

    map_file: str
    visual: bool
    color: bool


def parse_options(argv: list[str]) -> Options:
    """Read the command line.

    Args:
        argv: Arguments, excluding the program name.

    Returns:
        The options asked for.
    """
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Fly a fleet of drones across a map of zones."
    )
    parser.add_argument("map_file", help="map file to read")
    parser.add_argument(
        "--visual",
        action="store_true",
        help="open a graphical view of the run as well"
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="print the turns without color"
    )
    parsed = parser.parse_args(argv)
    return Options(
        map_file=str(parsed.map_file),
        visual=bool(parsed.visual),
        color=not bool(parsed.no_color)
    )


def build_view(options: Options) -> Renderer:
    """Assemble the views the run will be shown.

    The graphical view is imported only when it is wanted, so the
    program still runs on a machine where pygame is missing.

    Args:
        options: What the command line asked for.

    Returns:
        The view to hand the simulation.

    Raises:
        FlyInError: If the graphical view was asked for and pygame is
            not installed.
    """
    text = ColorTextRenderer(enabled=None if options.color else False)
    if not options.visual:
        return text
    try:
        from .render.pygame_view import PygameView
    except ImportError as err:
        raise FlyInError(f"the graphical view needs pygame: {err}") from err
    return Broadcast(text, PygameView())


def main(argv: list[str]) -> int:
    """Run the simulator.

    Args:
        argv: Command-line arguments, excluding the program name.

    Returns:
        Process exit code, 0 on success.
    """
    options = parse_options(argv)
    try:
        scenario = MapParser(options.map_file).parse()
        schedule = Scheduler(scenario).solve()
        Simulation(scenario, schedule).run(build_view(options))
    except FlyInError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0
