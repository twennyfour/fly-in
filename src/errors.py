class FlyInError(Exception):
    """Base for every error this program raises on purpose."""


class ParserError(FlyInError):
    """A map file line that violates the format."""

    def __init__(self, line_no: int, line: str, reason: str) -> None:
        self.line_no = line_no
        self.line = line
        self.reason = reason
        super().__init__(f"line {line_no}: {reason}\n   {line}")
