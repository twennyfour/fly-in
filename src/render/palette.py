"""The fixed color palette the graphical view draws with.

Everything on screen comes from here, which is what keeps a map full
of arbitrary ``color=`` words looking like one picture instead of a
handful of clashing primaries. The slots are split in two: terrain
colors are dark and muted so they stay in the background, and zone
colors are bright so they never disappear into the grass.
"""

from typing import Final

RGB = tuple[int, int, int]

GRASS_DARK: Final[RGB] = (48, 96, 60)
GRASS: Final[RGB] = (66, 122, 72)
GRASS_LIGHT: Final[RGB] = (92, 148, 88)
DIRT_DARK: Final[RGB] = (86, 62, 42)
DIRT: Final[RGB] = (122, 92, 62)
STONE: Final[RGB] = (110, 110, 118)
INK: Final[RGB] = (28, 26, 34)
PAPER: Final[RGB] = (236, 236, 228)
HINT: Final[RGB] = (240, 216, 96)
MUTED: Final[RGB] = (152, 152, 160)

TERRAIN: Final[tuple[RGB, ...]] = (
    GRASS_DARK,
    GRASS,
    GRASS_LIGHT,
    DIRT_DARK,
    DIRT,
    STONE
)

ZONE_COLORS: Final[dict[str, RGB]] = {
    "red": (208, 70, 72),
    "green": (148, 224, 108),
    "blue": (90, 140, 226),
    "yellow": (240, 216, 96),
    "orange": (232, 148, 62),
    "purple": (160, 108, 208),
    "magenta": (214, 106, 176),
    "pink": (240, 160, 180),
    "cyan": (104, 208, 208),
    "brown": (168, 116, 76),
    "crimson": (188, 48, 74),
    "darkred": (140, 42, 46),
    "maroon": (112, 40, 52),
    "gold": (232, 190, 72),
    "lime": (176, 232, 88),
    "violet": (176, 132, 232),
    "teal": (72, 160, 160),
    "navy": (58, 82, 168),
    "silver": (200, 200, 208),
    "white": PAPER,
    "gray": (152, 152, 160),
    "grey": (152, 152, 160),
    "black": (56, 54, 64),
}

UNNAMED: Final[tuple[RGB, ...]] = (
    (152, 152, 160),
    (186, 168, 140),
    (140, 168, 186),
    (186, 140, 168),
)

ALL: Final[tuple[RGB, ...]] = TERRAIN + tuple(ZONE_COLORS.values()) + (
    INK,
    PAPER,
) + UNNAMED

FIRE: Final[tuple[RGB, ...]] = (
    INK,
    (208, 70, 72),
    (232, 148, 62),
    (240, 216, 96),
    PAPER,
)


RAINBOW: Final[tuple[RGB, ...]] = (
    ZONE_COLORS["red"],
    ZONE_COLORS["orange"],
    ZONE_COLORS["yellow"],
    ZONE_COLORS["green"],
    ZONE_COLORS["cyan"],
    ZONE_COLORS["blue"],
    ZONE_COLORS["purple"],
)


def zone_rgb(color: str | None) -> RGB:
    """Pick the palette color a zone is drawn in.

    A word the palette does not know isn't an error: the subject
    fixes no list of color names. Unknown words are spread over a few
    neutral slots by their letters, so the same word always lands on
    the same color and two different words rarely collide.

    Args:
        color: The map's ``color=`` value, or None when it gave none.

    Returns:
        The color to fill the zone with.
    """
    if color is None:
        return STONE
    known = ZONE_COLORS.get(color.lower())
    if known is not None:
        return known
    spread = sum(ord(letter) for letter in color)
    return UNNAMED[spread % len(UNNAMED)]


def snap(color: RGB) -> RGB:
    """Round a color to the nearest one the palette holds.

    Sprites are drawn at a much higher resolution than the view uses,
    and shrinking them blends colors the palette never contained.
    Snapping afterwards restores the hard edges pixel art needs.

    Args:
        color: The color to round.

    Returns:
        The closest palette entry.
    """
    red, green, blue = color
    best = ALL[0]
    shortest = -1
    for candidate in ALL:
        gap = (
            (candidate[0] - red) ** 2
            + (candidate[1] - green) ** 2
            + (candidate[2] - blue) ** 2
        )
        if shortest < 0 or gap < shortest:
            shortest = gap
            best = candidate
    return best


def ember(color: RGB) -> RGB:
    """Recolor a gray pixel as a shade of fire.

    The drone artwork is drawn in grays, which makes an explosion look
    like scattered soot rather than a bang. Reading the brightness of
    each pixel and looking it up on a fire ramp turns the same drawing
    into flame without touching the artwork.

    Args:
        color: The gray pixel to recolor.

    Returns:
        The palette color it burns as.
    """
    red, green, blue = color
    light = (red * 299 + green * 587 + blue * 114) // 1000
    return FIRE[min(light * len(FIRE) // 256, len(FIRE) - 1)]
