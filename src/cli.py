"""Command-line entry point handling."""

import sys

from .errors import FlyInError
from .flow.scheduler import Scheduler
from .parser import MapParser
from .render.text import ColorTextRenderer


def main(argv: list[str]) -> int:
    """Run the simulator.

    Args:
        argv: Command-line arguments, excluding the program name.

    Returns:
        Process exit code, 0 on success.
    """
    if len(argv) != 1:
        print("usage: python -m src <map_file>", file=sys.stderr)
        return 1
    try:
        scenario = MapParser(argv[0]).parse()
        schedule = Scheduler(scenario).solve()
    except FlyInError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    renderer = ColorTextRenderer()
    renderer.begin(scenario)
    for index, moves in enumerate(schedule, start=1):
        renderer.show_turn(index, moves)
    renderer.finish(schedule.turns)
    return 0
