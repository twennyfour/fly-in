"""Command-line entry point handling."""

import sys

from .errors import FlyInError
from .parser import MapParser
from .scenario import Scenario


def summarize(scenario: Scenario) -> str:
    """Describe a parsed map in one line.

    Args:
        scenario: The map that was read.

    Returns:
        A human-readable summary of its size.
    """
    network = scenario.network
    return (
        f"{scenario.nb_drones} drones, "
        f"{len(network)} zones, "
        f"{len(network.connections)} connections, "
        f"{network.start.name} -> {network.end.name}"
    )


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
    except FlyInError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    print(summarize(scenario))
    return 0
