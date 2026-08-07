"""The interface every view of a run implements."""

from abc import ABC, abstractmethod

from ..scenario import Scenario
from ..schedule import Move


class Renderer(ABC):
    """Shows a run as it is replayed, one turn at a time.

    The simulator drives these calls while it walks the schedule, so a
    view never has to replay the run itself. A graphical view animates
    inside :meth:`show_turn`; the text view simply prints.
    """

    @abstractmethod
    def begin(self, scenario: Scenario) -> None:
        """Prepare to show a run.

        Args:
            scenario: The map and drone count about to be replayed.
        """

    @abstractmethod
    def show_turn(self, index: int, moves: list[Move]) -> None:
        """Show one turn of the run.

        Args:
            index: 1-based number of the turn.
            moves: The drones that moved; others held their position.
        """

    @abstractmethod
    def finish(self, total_turns: int) -> None:
        """Close the view once every drone has been delivered.

        Args:
            total_turns: Length of the run, which is its score.
        """


class Broadcast(Renderer):
    """Shows one run on several views at once.

    It exists so :meth:`src.simulate.Simulation.run` keeps taking a
    single renderer while the graphical view runs alongside the text
    one. Widening the simulator to accept a list would move this loop
    into the part of the program that enforces the rules.
    """

    def __init__(self, *views: Renderer) -> None:
        """Group several views behind one.

        Args:
            *views: The views to show the run on, in order.
        """
        self._views = views

    def begin(self, scenario: Scenario) -> None:
        """Open every view.

        Args:
            scenario: The map and drone count about to be replayed.
        """
        for view in self._views:
            view.begin(scenario)

    def show_turn(self, index: int, moves: list[Move]) -> None:
        """Show one turn on every view.

        Args:
            index: 1-based number of the turn.
            moves: The drones that moved.
        """
        for view in self._views:
            view.show_turn(index, moves)

    def finish(self, total_turns: int) -> None:
        """Close every view.

        Args:
            total_turns: Length of the run.
        """
        for view in self._views:
            view.finish(total_turns)
