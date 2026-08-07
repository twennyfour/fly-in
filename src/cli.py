"""Command-line entry point handling."""

import sys

from .errors import FlyInError
from .flow.scheduler import Scheduler
from .parser import MapParser
from .render.text import ColorTextRenderer
from .simulation import Simulation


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
        Simulation(scenario, schedule).run(ColorTextRenderer())
    except FlyInError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0
