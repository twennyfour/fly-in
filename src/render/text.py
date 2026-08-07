"""Terminal views of a run."""

import sys
from typing import Final

from ..scenario import Scenario
from ..schedule import Move
from .base import Renderer

RESET: Final[str] = "\x1b[0m"
ANSI_COLORS: Final[dict[str, str]] = {
    "black": "\x1b[30m",
    "red": "\x1b[31m",
    "green": "\x1b[32m",
    "yellow": "\x1b[33m",
    "blue": "\x1b[34m",
    "magenta": "\x1b[35m",
    "purple": "\x1b[35m",
    "cyan": "\x1b[36m",
    "white": "\x1b[37m",
    "gray": "\x1b[90m",
    "grey": "\x1b[90m",
    "orange": "\x1b[38;5;208m",
    "pink": "\x1b[38;5;213m",
}


class TextRenderer(Renderer):
    """Prints the graded output: one line of movements per turn.

    The format is fixed by the subject, so nothing else reaches
    standard output.
    """

    def begin(self, scenario: Scenario) -> None:
        """Print nothing, since the output format allows no header.

        Args:
            scenario: The map about to be replayed, unused here.
        """

    def show_turn(self, index: int, moves: list[Move]) -> None:
        """Print one turn's movements, space-separated.

        A turn where nobody moves prints nothing rather than an empty
        line, since such a turn contributes no movement to read.

        Args:
            index: 1-based number of the turn, unused here.
            moves: The drones that moves this turn.
        """
        if not moves:
            return
        print(" ".join(self.format_move(move) for move in moves))

    def finish(self, total_turns: int) -> None:
        """Print nothing, since the output format allows no summary.

        Args:
            total_turns: Length of the run, unused here
        """

    def format_move(self, move: Move) -> str:
        """Spell one movement.

        Args:
            move: The movement to spell.

        Returns:
            The plain ``D<ID>-<place>`` form.
        """
        return move.label()


class ColorTextRenderer(TextRenderer):
    """Prints the same lines, colored by destination zone.

    The map's ``color=`` metadata drives the escape codes. A color the
    table does not know is printed plain: the subject fixes no list of
    color names.
    """

    def __init__(self, enabled: bool | None = None) -> None:
        """Choose whether to emit escape codes.

        Args:
            enabled: Force colors on or off. When omitted, colors are
                used only if standard output is a terminal, so piping
                the run to a file keeps the graded format clean.
        """
        self._enabled = sys.stdout.isatty() if enabled is None else enabled

    def format_move(self, move: Move) -> str:
        """Spell one movement, wrapped in its zone's color.

        Args:
            move: The movement to spell.

        Returns:
            The ``D<ID>-<place>`` form, colored when possible.
        """
        label = move.label()
        if not self._enabled:
            return label
        color = move.placement.current_zone().color
        escape = ANSI_COLORS.get(color) if color is not None else None
        if escape is None:
            return label
        return f"{escape}{label}{RESET}"
