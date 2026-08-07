"""Fitting a map's coordinates onto the drawing surface."""

from dataclasses import dataclass
from typing import Iterable

from ..zone import Zone


@dataclass(frozen=True)
class Bounds:
    """The rectangle a map's zones occupy in map coordinates.

    Attributes:
        min_x: Leftmost coordinate used by a zone.
        min_y: Topmost coordinate used by a zone.
        max_x: Rightmost coordinate used by a zone.
        max_y: Bottommost coordinate used by a zone.
    """

    min_x: int
    min_y: int
    max_x: int
    max_y: int

    @classmethod
    def around(cls, zones: Iterable[Zone]) -> "Bounds":
        """Measure the rectangle a group of zones spans.

        Args:
            zones: The zones to measure.

        Returns:
            Their bounding rectangle.

        Raises:
            ValueError: If there are no zones to measure.
        """
        xs = [zone.x for zone in zones]
        ys = [zone.y for zone in zones]
        if not xs:
            raise ValueError("a map needs at least one zone")
        return cls(min(xs), min(ys), max(xs), max(ys))

    def place(
        self, x: int, y: int, width: int, height: int, margin: int
    ) -> tuple[int, int]:
        """Convert one map coordiante into a pixel on the surface.

        A map laid out in a single row or column spans nothing in that
        direction, so it is centered rather than divided by zero.

        Args:
            x: Horizontal map coordinate.
            y: Verical map coordinate.
            width: Width of the surface in pixels.
            height: Height of the surface in pixels.
            margin: Pixels to keep clear along each edge.

        Returns:
            The pixel to draw that coordinate at.
        """
        return (
            self._along(x, self.min_x, self.max_x, width, margin),
            self._along(y, self.min_y, self.max_y, height, margin)
        )

    @staticmethod
    def _along(
            value: int, low: int, high: int, size: int, margin: int
    ) -> int:
        """Spread one axis of the map across one axis of the surface.

        Args:
            value: The map coordinate.
            low: Smallest coordinate on this axis.
            high: Largest coordinate on this axis.
            size: Length of this axis in pixels.
            margin: Pixels to keep clear at each end.

        Returns:
            The pixel this coordinate falls on.
        """
        span = high - low
        if span == 0:
            return size // 2
        usable = size - 2 * margin
        return margin + round((value - low) * usable / span)
