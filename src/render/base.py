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
