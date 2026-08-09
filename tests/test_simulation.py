"""The simulation accepts real runs and rejects illegal ones."""

from pathlib import Path

import pytest

from src.errors import FlyInError, SimulationError
from src.flow.scheduler import Scheduler
from src.parser import MapParser
from src.render.base import Renderer
from src.scenario import Scenario
from src.schedule import AtZone, InFlight, Move, Schedule
from src.simulation import Simulation

TARGETS: dict[str, int] = {
    "maps/easy/01_linear_path.txt": 6,
    "maps/easy/02_simple_fork.txt": 8,
    "maps/easy/03_basic_capacity.txt": 6,
    "maps/medium/01_dead_end_trap.txt": 12,
    "maps/medium/02_circular_loop.txt": 15,
    "maps/medium/03_priority_puzzle.txt": 12,
    "maps/hard/01_maze_nightmare.txt": 30,
    "maps/hard/02_capacity_hell.txt": 35,
    "maps/hard/03_ultimate_challenge.txt": 45,
    "maps/challenger/01_the_impossible_dream.txt": 45,
}

PLAIN = """nb_drones: 2
start_hub: s 0 0
hub: a 1 0
end_hub: g 2 0
connection: s-a
connection: a-g
"""

SLOW = """nb_drones: 1
start_hub: s 0 0
hub: r 1 0 [zone=restricted]
end_hub: g 2 0
connection: s-r
connection: r-g
"""

NARROW = """nb_drones: 2
start_hub: s 0 0
hub: a 1 0 [max_drones=2]
end_hub: g 2 0
connection: s-a [max_link_capacity=1]
connection: a-g [max_link_capacity=2]
"""

SEALED = """nb_drones: 2
start_hub: start 0 0
hub: wall_north 1 1 [zone=blocked]
hub: wall_south 1 -1 [zone=blocked]
hub: outpost 1 0
end_hub: goal 2 0
connection: start-wall_north
connection: start-wall_south
connection: start-outpost
connection: wall_north-goal
connection: wall_south-goal
"""

DETOUR = """nb_drones: 3
start_hub: start 0 0
hub: rubble 1 0 [zone=blocked]
hub: bypass1 1 1 [max_drones=2]
hub: bypass2 2 1 [max_drones=2]
hub: bypass3 3 1 [max_drones=2]
end_hub: goal 4 0
connection: start-rubble
connection: rubble-goal
connection: start-bypass1 [max_link_capacity=2]
connection: bypass1-bypass2 [max_link_capacity=2]
connection: bypass2-bypass3 [max_link_capacity=2]
connection: bypass3-goal [max_link_capacity=2]
"""

WALLED = """nb_drones: 1
start_hub: s 0 0
hub: w 1 0 [zone=blocked]
end_hub: g 2 0
connection: s-w
connection: w-g
connection: s-g
"""


class SilentRenderer(Renderer):
    """A view that shows nothing, for tests that only check rules."""

    def begin(self, scenario: Scenario) -> None:
        """Ignore the start of the run.

        Args:
            scenario: The map being replayed.
        """

    def show_turn(self, index: int, moves: list[Move]) -> None:
        """Ignore one turn.

        Args:
            index: 1-based number of the turn.
            moves: The drones that moved.
        """

    def finish(self, total_turns: int) -> None:
        """Ignore the end of the run.

        Args:
            total_turns: Length of the run.
        """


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


def load(tmp_path: Path, text: str) -> tuple[Scenario, Schedule]:
    """Parse a map and start an empty schedule for it.

    Args:
        tmp_path: Directory pytest set aside for this test.
        text: Contents of the map file.

    Returns:
        The scenario and a schedule waiting to be filled in.
    """
    scenario = MapParser(write(tmp_path, text)).parse()
    return scenario, Schedule(scenario)


def replay(scenario: Scenario, schedule: Schedule) -> int:
    """Run a schedule through the simulation.

    Args:
        scenario: The map it belongs to.
        schedule: The run to check.

    Returns:
        The number of turns played.
    """
    return Simulation(scenario, schedule).run(SilentRenderer())


@pytest.mark.parametrize("path", sorted(TARGETS))
def test_every_map_replays_within_its_target(path: str) -> None:
    """Each solved map obeys the rules and beats its target."""
    scenario = MapParser(path).parse()
    schedule = Scheduler(scenario).solve()
    assert replay(scenario, schedule) <= TARGETS[path]


def test_a_map_with_no_way_through_is_refused(tmp_path: Path) -> None:
    """A goal walled off by blocked zones is reported, not searched."""
    scenario = MapParser(write(tmp_path, SEALED)).parse()
    with pytest.raises(FlyInError, match="no route"):
        Scheduler(scenario).solve()


def test_blocked_zones_are_never_entered(tmp_path: Path) -> None:
    """A route around a blocked zone is taken, never through it."""
    scenario = MapParser(write(tmp_path, DETOUR)).parse()
    schedule = Scheduler(scenario).solve()
    visited = {
        place.zone.name
        for turn in range(schedule.turns + 1)
        for place in schedule.positions_at(turn).values()
        if isinstance(place, AtZone)
    }
    assert "rubble" not in visited
    assert "bypass2" in visited


def test_a_legal_run_is_accepted(tmp_path: Path) -> None:
    """A hand-written run that follows the rules replays fine."""
    scenario, schedule = load(tmp_path, PLAIN)
    zones = scenario.network.zones
    schedule.add_turn([Move(1, AtZone(zones["a"]))])
    schedule.add_turn(
        [Move(1, AtZone(zones["g"])), Move(2, AtZone(zones["a"]))]
    )
    schedule.add_turn([Move(2, AtZone(zones["g"]))])
    assert replay(scenario, schedule) == 3


def test_a_drone_cannot_jump_between_unlinked_zones(tmp_path: Path) -> None:
    """Moving without a connection is refused."""
    scenario, schedule = load(tmp_path, PLAIN)
    schedule.add_turn([Move(1, AtZone(scenario.network.zones["g"]))])
    with pytest.raises(SimulationError, match="share no connection"):
        replay(scenario, schedule)


def test_a_restricted_zone_cannot_be_entered_in_one_turn(
    tmp_path: Path,
) -> None:
    """Reaching a restricted zone always costs the extra turn."""
    scenario, schedule = load(tmp_path, SLOW)
    schedule.add_turn([Move(1, AtZone(scenario.network.zones["r"]))])
    with pytest.raises(SimulationError, match="in a single turn"):
        replay(scenario, schedule)


def test_a_drone_cannot_linger_on_a_connection(tmp_path: Path) -> None:
    """A crossing must finish on the turn after it starts."""
    scenario, schedule = load(tmp_path, SLOW)
    network = scenario.network
    flight = InFlight(network.connections[("r", "s")], network.zones["r"])
    schedule.add_turn([Move(1, flight)])
    schedule.add_turn([])
    with pytest.raises(SimulationError, match="stayed on"):
        replay(scenario, schedule)


def test_a_crossing_must_end_where_it_was_headed(tmp_path: Path) -> None:
    """A drone in flight cannot change its mind mid-air."""
    scenario, schedule = load(tmp_path, SLOW)
    network = scenario.network
    flight = InFlight(network.connections[("r", "s")], network.zones["r"])
    schedule.add_turn([Move(1, flight)])
    schedule.add_turn([Move(1, AtZone(network.start))])
    with pytest.raises(SimulationError, match="was crossing"):
        replay(scenario, schedule)


def test_a_zone_cannot_hold_more_drones_than_it_may(tmp_path: Path) -> None:
    """Occupancy limits are enforced once the turn resolves."""
    scenario, schedule = load(tmp_path, PLAIN)
    zone = scenario.network.zones["a"]
    schedule.add_turn([Move(1, AtZone(zone)), Move(2, AtZone(zone))])
    with pytest.raises(SimulationError, match="holds 2 drones"):
        replay(scenario, schedule)


def test_a_connection_cannot_carry_more_drones_than_it_may(
    tmp_path: Path,
) -> None:
    """Link limits are counted per turn, across both directions."""
    scenario, schedule = load(tmp_path, NARROW)
    zone = scenario.network.zones["a"]
    schedule.add_turn([Move(1, AtZone(zone)), Move(2, AtZone(zone))])
    with pytest.raises(SimulationError, match="carries 2 drones"):
        replay(scenario, schedule)


def test_a_blocked_zone_cannot_be_entered(tmp_path: Path) -> None:
    """Blocked zones stay out of bounds even when connected."""
    scenario, schedule = load(tmp_path, WALLED)
    schedule.add_turn([Move(1, AtZone(scenario.network.zones["w"]))])
    with pytest.raises(SimulationError, match="blocked zone"):
        replay(scenario, schedule)


def test_a_delivered_drone_never_moves_again(tmp_path: Path) -> None:
    """Reaching the end zone takes a drone out of the run."""
    scenario, schedule = load(tmp_path, PLAIN)
    zones = scenario.network.zones
    schedule.add_turn([Move(1, AtZone(zones["a"]))])
    schedule.add_turn([Move(1, AtZone(zones["g"]))])
    schedule.add_turn([Move(1, AtZone(zones["a"]))])
    with pytest.raises(SimulationError, match="left the end zone"):
        replay(scenario, schedule)


def test_the_run_must_deliver_every_drone(tmp_path: Path) -> None:
    """A run that stops early is reported rather than printed."""
    scenario, schedule = load(tmp_path, PLAIN)
    schedule.add_turn([Move(1, AtZone(scenario.network.zones["a"]))])
    with pytest.raises(SimulationError, match="undelivered"):
        replay(scenario, schedule)


def test_a_schedule_belongs_to_its_own_map(tmp_path: Path) -> None:
    """Replaying a schedule against another map is refused."""
    first, schedule = load(tmp_path, PLAIN)
    other = tmp_path / "other"
    other.mkdir()
    second = MapParser(write(other, PLAIN)).parse()
    with pytest.raises(ValueError, match="do not match"):
        Simulation(second, schedule).run(SilentRenderer())
