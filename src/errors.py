"""Exceptions raised on purpose by the fly-in simulator."""


class FlyInError(Exception):
    """Base for every error this program raises on purpose."""


class ParserError(FlyInError):
    """A map file line that violates the format."""

    def __init__(self, line_no: int, line: str, reason: str) -> None:
        """Record where the map file went wrong.

        Args:
            line_no: 1-based number of the offending line.
            line: Raw text of that line, as read from the file.
            reason: Human-readable explanation of the violation.
        """
        self.line_no = line_no
        self.line = line
        self.reason = reason
        super().__init__(f"line {line_no}: {reason}\n   {line}")


class SimulationError(FlyInError):
    """A schedule that breaks a rule of the simulation.

    Unlike a parser error this blames the program, not the map: the
    solver produced a run the rules forbid.
    """

    def __init__(self, turn: int, reason: str) -> None:
        """Record which turn of the replay went wrong.

        Args:
            turn: 1-based number of the turn being replayed.
            reason: Human-readable explanation of the violation.
        """
        self.turn = turn
        self.reason = reason
        super().__init__(f"internal: turn {turn}: {reason}")
