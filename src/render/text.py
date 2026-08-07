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
    "crimson": "\x1b[38;5;160m",
    "darkred": "\x1b[38;5;88m",
    "maroon": "\x1b[38;5;52m",
    "gold": "\x1b[38;5;220m",
    "lime": "\x1b[38;5;118m",
    "violet": "\x1b[38;5;135m",
    "teal": "\x1b[38;5;30m",
    "navy": "\x1b[38;5;18m",
    "silver": "\x1b[38;5;250m",
    "brown": "\x1b[38;5;130m",
    "rainbow": "\x1b[38;5;201m",
}
ANSI_UNNAMED: Final[tuple[str, ...]] = (
    "\x1b[38;5;109m",
    "\x1b[38;5;144m",
    "\x1b[38;5;139m",
    "\x1b[38;5;151m",
)


def ansi_of(color: str | None) -> str | None:
    """Pick the escape code a zone's name is printed in.

    A color word the table does not know is not an error, since the
    subject fixes no list of names. Rather than printing it plain,
    which reads as a bug next to its coloured neighbours, the word is
    spread over a few neutral codes by its letters: the same word
    always lands on the same color.

    Args:
        color: The map's ``color=`` value, or None when it gave none.

    Returns:
        The escape code to wrap the name in, or None for an uncolored
        zone.
    """
    if color is None:
        return None
    known = ANSI_COLORS.get(color.lower())
    if known is not None:
        return known
    spread = sum(ord(letter) for letter in color)
    return ANSI_UNNAMED[spread % len(ANSI_UNNAMED)]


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

    The map's ``color=`` metadata drives the escape codes, through the
    same rule the graphical view follows: a known word keeps its
    meaning, an unknown one is given a stable color of its own. A zone
    that named no color is the only one printed plain.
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
        escape = ansi_of(move.placement.current_zone().color)
        if escape is None:
            return label
        return f"{escape}{label}{RESET}"
