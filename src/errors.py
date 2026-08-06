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
