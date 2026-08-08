"""A pixel-art view of a run, drawn with pygame."""

import os
from dataclasses import dataclass
from math import cos, radians, sin
from random import Random
from typing import Final

from ..connection import Connection
from ..errors import FlyInError
from ..scenario import Scenario
from ..schedule import AtZone, InFlight, Move, Placement
from ..zone import Zone, ZoneRole, ZoneType
from .base import Renderer
from .layout import Bounds
from .palette import (
    DIRT,
    DIRT_DARK,
    GRASS,
    GRASS_DARK,
    GRASS_LIGHT,
    INK,
    PAPER,
    RAINBOW,
    RGB,
    STONE,
    HINT,
    MUTED,
    ember,
    snap,
    zone_rgb,
)

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

WIDTH: Final[int] = 640
HEIGHT: Final[int] = 360
MARGIN: Final[int] = 30
BAR: Final[int] = 12
ZONE_RADIUS: Final[int] = 8
DRONE_SIZE: Final[int] = 20
BLAST_SIZE: Final[int] = 26
SHOWN_PER_ZONE: Final[int] = 4
CROWDED: Final[int] = 20
OFFSETS: Final[tuple[tuple[int, int], ...]] = (
    (0, -12), (12, 0), (-12, 0), (0, 12),
)
LABEL_DROP: Final[int] = 12
RAINBOW_MS: Final[int] = 130
FLAP_MS: Final[int] = 110
BOOM_MS: Final[int] = 190
ASSETS: Final[str] = "assets"


@dataclass
class Blast:
    """An explosion playing where a drone was delivered.

    Effects keep their own clock so a delivery on the final turn still
    plays out in full, and a paused or hurried turn never stretches or
    clips one.

    Attributes:
        x: Horizontal pixel of the blast.
        y: Vertical pixel of the blast.
        started: Millisecond the blast began at.
    """
    x: int
    y: int
    started: int


class PygameView(Renderer):
    """Draws a run in a window while the text view prints it."""

    def __init__(self, scale: int = 2, turn_seconds: float = 0.7) -> None:
        """ Set up a view without opening anything yet.

        Args:
            scale: How many pixels wide each drawn pixel starts out.
            turn_seconds: How long one turn takes to play.
        """
        self._scale = scale
        self._turn_seconds = turn_seconds
        self._closed = False
        self._paused = False
        self._stepping = False
        self._labels = True
        self._fullscreen = False
        self._places: dict[int, Placement] = {}
        self._delivered: set[int] = set()
        self._blasts: list[Blast] = []
        self._points: dict[str, tuple[int, int]] = {}
        self._font: pygame.font.Font | None = None
        self._captions: list[tuple[int, int, str]] = []
        self._bar: list[tuple[str, RGB]] = []
        self._status: list[tuple[str, RGB]] = []
        self._fly: list[pygame.Surface] = []
        self._boom: list[pygame.Surface] = []

    def begin(self, scenario: Scenario) -> None:
        """Open the window and draw the ground.

        Args:
            scenario: The map about to be replayed.

        Raises:
            FlyInError: If no window can be open.
        """
        self._scenario = scenario
        try:
            pygame.init()
            self._window = pygame.display.set_mode(
                (WIDTH * self._scale, HEIGHT * self._scale),
                pygame.RESIZABLE,
            )
        except pygame.error as err:
            raise FlyInError(f"cannot open a window: {err}") from err
        pygame.display.set_caption("fly-in")
        self._clock = pygame.time.Clock()
        self._open_font()
        self._canvas = pygame.Surface((WIDTH, HEIGHT))
        self._load_sprites()
        self._measure()
        self._ground = self._bake()
        self._labels = len(scenario.network) <= CROWDED
        self._places = {
            drone: AtZone(scenario.network.start)
            for drone in range(1, scenario.nb_drones + 1)
        }

    def show_turn(self, index: int, moves: list[Move]) -> None:
        """Play one turn of the run.

        Args:
            index: 1-based number of the turn.
            moves: The drones that moved this turn.
        """
        if self._closed:
            return
        before = dict(self._places)
        for move in moves:
            self._places[move.drone_id] = move.placement
        self._play(index, before)
        self._deliver()

    def finish(self, total_turns: int) -> None:
        """Hold the last picture until the explosions are done.

        Args:
            total_turns: Length of the run.
        """
        if self._closed:
            return
        ends = pygame.time.get_ticks() + 2500
        while not self._closed and pygame.time.get_ticks() < ends:
            self._pump()
            if self._closed:
                break
            self._paint(total_turns, dict(self._places), 1.0)
            self._clock.tick(60)
        self._shut()

    def _open_font(self) -> None:
        """Fetch a font and carry on without labels if there is none."""
        factor = self._factor()
        try:
            self._font = pygame.font.Font(None, 7 * factor + 6)
        except (pygame.error, NotImplementedError, ImportError):
            self._font = None
        self._font_factor = factor

    def _load_sprites(self) -> None:
        """Read the drone artwork, if it is there to read."""
        names = (("drone0", "drone1"), ("droneexplode0", "droneexplode1"))
        for target, group in zip((self._fly, self._boom), names):
            for name in group:
                path = os.path.join(ASSETS, f"{name}.png")
                try:
                    image = pygame.image.load(path)
                except (pygame.error, OSError):
                    target.clear()
                    break
                if target is self._boom:
                    target.append(
                        self._pixelate(image, BLAST_SIZE, burning=True)
                    )
                else:
                    target.append(
                        self._halo(self._pixelate(image, DRONE_SIZE))
                    )

    @staticmethod
    def _halo(sprite: pygame.Surface) -> pygame.Surface:
        """Trace a pale outline around a sprite.

        The artwork is drawn in near-black, which disappears against
        the grass. A one pixel outline keeps the silhouette readable
        where the drone happens to be.

        Args:
            sprite: The sprite to outline.

        Returns:
            A sprite two pixels larger, outlined.
        """
        width, height = sprite.get_size()
        lifted = pygame.Surface((width + 2, height + 2), pygame.SRCALPHA)
        for x in range(width):
            for y in range(height):
                if sprite.get_at((x, y))[3] < 128:
                    continue
                for dx, dy in ((1, 0), (0, 1), (2, 1), (1, 2)):
                    lifted.set_at((x + dx, y + dy), (*PAPER, 255))
        lifted.blit(sprite, (1, 1))
        return lifted

    @staticmethod
    def _pixelate(
            image: pygame.Surface, size: int, burning: bool = False
    ) -> pygame.Surface:
        """Shrink a drawing and force it back onto the palette.

        Args:
            image: The artwork as it was loaded.
            size: Width and height to shrink it to.
            burning: Whether to recolor the grays as flame.

        Returns:
            The shrunken, palette-bound sprite.
        """
        small = pygame.transform.smoothscale(
            image.convert_alpha(), (size, size)
        )
        for x in range(size):
            for y in range(size):
                red, green, blue, alpha = small.get_at((x, y))
                if alpha < 128:
                    small.set_at((x, y), (0, 0, 0, 0))
                    continue
                gray = (red, green, blue)
                shade = ember(gray) if burning else snap(gray)
                small.set_at((x, y), (*shade, 255))
        return small

    def _measure(self) -> None:
        """Work out where each zone sits on the drawing surface."""
        zones = list(self._scenario.network.zones.values())
        bounds = Bounds.around(zones)
        for zone in zones:
            self._points[zone.name] = bounds.place(
                zone.x, zone.y, WIDTH, HEIGHT - BAR, MARGIN
            )

    def _bake(self) -> pygame.Surface:
        """Draw the ground once, to be blitted every frame.

        Returns:
            The grass, the dirt paths and the landing paths.
        """
        ground = pygame.Surface((WIDTH, HEIGHT))
        seed = sum(
            sum(ord(letter) for letter in name)
            for name in self._scenario.network.zones
        )
        rng = Random(seed)
        self._sow(ground, rng)
        for link in self._scenario.network.connections.values():
            self._tread(ground, link, rng, DIRT_DARK, 1)
        for link in self._scenario.network.connections.values():
            self._tread(ground, link, rng, DIRT, 0)
        for zone in self._scenario.network.zones.values():
            spot = self._points[zone.name]
            pygame.draw.circle(ground, DIRT_DARK, spot, ZONE_RADIUS + 3)
            pygame.draw.circle(ground, STONE, spot, ZONE_RADIUS + 2)
        return ground

    @staticmethod
    def _sow(ground: pygame.Surface, rng: Random) -> None:
        """Fill the surface with speckled grass.

        Args:
            ground: The surface to cover.
            rng: The source of speckles, seeded from the map so the
                same map always grows the same grass.
        """
        ground.fill(GRASS)
        for _ in range(WIDTH * HEIGHT // 9):
            x = rng.randrange(WIDTH)
            y = rng.randrange(HEIGHT)
            ground.set_at((x, y), rng.choice((GRASS_DARK, GRASS_LIGHT)))
        for _ in range(WIDTH * HEIGHT // 400):
            x = rng.randrange(WIDTH)
            y = rng.randrange(2, HEIGHT)
            ground.set_at((x, y), GRASS_LIGHT)
            ground.set_at((x, y - 1), GRASS_LIGHT)
            ground.set_at((x, y - 2), GRASS_DARK)

    def _tread(
        self,
        ground: pygame.Surface,
        link: Connection,
        rng: Random,
        color: RGB,
        swell: int
    ) -> None:
        """Wear a dirt path between two zones.

        The path is a run of small circles rather than a straight band:
        a clean-edged band reads as a drawn line, and the whole point
        of the generated ground is that it does not.

        Args:
            ground: The surface to draw on.
            link: The connection to wear a path for.
            rng: The source of the ragged edges.
            color: The dirt shade to lay down.
            swell: Extra width, used to lay a darker edge first.
        """
        start = self._points[link.a]
        end = self._points[link.b]
        thickness = min(1 + link.max_link_capacity, 7) + swell
        steps = max(
            abs(end[0] - start[0]), abs(end[1] - start[1]), 1
        )
        for step in range(steps + 1):
            along = step / steps
            x = round(start[0] + (end[0] - start[0]) * along)
            y = round(start[1] + (end[1] - start[1]) * along)
            radius = thickness + rng.choice((0, 0, 0, 1))
            pygame.draw.circle(ground, color, (x, y), radius)

    def _play(self, index: int, before: dict[int, Placement]) -> None:
        """Animate one turn, honoring pauses and steps.

        Args:
            index: 1-based number of the turn.
            before: Where every drone stood when the turn began.
        """
        frames = max(1, round(60 * self._turn_seconds))
        frame = 0
        while frame < frames and not self._closed:
            self._pump()
            if self._closed:
                break
            if self._paused and not self._stepping:
                self._paint(index, before, frame / frames)
                self._clock.tick(60)
                continue
            frame += 1
            self._paint(index, before, frame / frames)
            self._clock.tick(60)
        self._stepping = False

    def _deliver(self) -> None:
        """Blow up the drones that reached the end zone this turn."""
        now = pygame.time.get_ticks()
        for drone, place in self._places.items():
            if drone in self._delivered:
                continue
            if not isinstance(place, AtZone):
                continue
            if place.zone.role is not ZoneRole.END:
                continue
            self._delivered.add(drone)
            spot = self._points[place.zone.name]
            self._blasts.append(Blast(spot[0], spot[1], now))

    def _pump(self) -> None:
        """Read the keyboard and the window buttons."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self._shut()
            elif event.type == pygame.VIDEORESIZE:
                self._window = pygame.display.set_mode(
                    event.size, pygame.RESIZABLE
                )
            elif event.type == pygame.KEYDOWN:
                self._press(event.key)

    def _press(self, key: int) -> None:
        """Act on one key.

        Args:
            key: The pygame key code that went down.
        """
        if key in (pygame.K_q, pygame.K_ESCAPE):
            self._shut()
        elif key == pygame.K_SPACE:
            self._paused = not self._paused
        elif key == pygame.K_RIGHT:
            self._paused = True
            self._stepping = True
        elif key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
            self._turn_seconds = max(0.05, self._turn_seconds / 1.5)
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self._turn_seconds = min(3.0, self._turn_seconds * 1.5)
        elif key == pygame.K_l:
            self._labels = not self._labels
        elif key in (pygame.K_f, pygame.K_F11):
            self._toggle_fullscreen()

    def _toggle_fullscreen(self) -> None:
        """Swap between a window and the whole screen."""
        self._fullscreen = not self._fullscreen
        if self._fullscreen:
            self._window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self._window = pygame.display.set_mode(
                (WIDTH * self._scale, HEIGHT * self._scale),
                pygame.RESIZABLE,
            )

    def _shut(self) -> None:
        """Close the window and stop drawing."""
        if not self._closed:
            self._closed = True
            pygame.quit()

    def _paint(
        self, index: int, before: dict[int, Placement], along: float
    ) -> None:
        """Draw one frame and put it on the screen.

        Args:
            index: 1-based number of the turn being played.
            before: Where every drone stood when the turn began.
            along: How far through the turn this frame sits, 0 to 1.
        """
        self._captions.clear()
        self._canvas.blit(self._ground, (0, 0))
        self._draw_zones()
        self._draw_drones(before, along)
        self._draw_blasts()
        self._draw_bar(index)
        self._show()

    def _draw_zones(self) -> None:
        """Draw every zone and its name when labels are on."""
        held = self._occupancy()
        for zone in self._scenario.network.zones.values():
            spot = self._points[zone.name]
            if zone.zone_type is ZoneType.BLOCKED:
                self._draw_rocks(spot)
            else:
                self._draw_pad(zone, spot)
            if self._labels:
                self._draw_name(zone, spot, held.get(zone.name, 0))

    def _draw_pad(self, zone: Zone, spot: tuple[int, int]) -> None:
        """Draw one zone the drones may stand in.

        The fill is the map's own color and the outline is the zone
        type, so the two never fight over the same pixels.

        Args:
            zone: The zone to draw.
            spot: Where is sits on the surface.
        """
        radius = ZONE_RADIUS + (
            1 if zone.role is not ZoneRole.INTERMEDIATE else 0
        )
        pygame.draw.circle(self._canvas, self._fill_of(zone), spot, radius)
        pygame.draw.circle(self._canvas, INK, spot, radius, 1)
        if zone.zone_type is ZoneType.PRIORITY:
            pygame.draw.circle(self._canvas, PAPER, spot, radius + 2, 1)
        elif zone.zone_type is ZoneType.RESTRICTED:
            for step in range(8):
                angle = step * 45
                self._dot_ring(spot, radius + 2, angle)

    @staticmethod
    def _fill_of(zone: Zone) -> RGB:
        """Pick the color a zone is filled with this frame.

        A zone that calls itself rainbow names an animation rather
        than a color, so it walks the bright end of the palette
        instead of settling on one entry.

        Args:
            zone: The zone being drawn.

        Returns:
            The color to fill it with.
        """
        if zone.color is not None and zone.color.lower() == "rainbow":
            step = pygame.time.get_ticks() // RAINBOW_MS
            return RAINBOW[step % len(RAINBOW)]
        return zone_rgb(zone.color)

    def _dot_ring(
        self, spot: tuple[int, int], radius: int, angle: int
    ) -> None:
        """Put one dot of a dashed ring around a zone.

        Args:
            spot: Center of the ring.
            radius: How far out the dot sits.
            angle: Where around the ring it sits, in degrees.
        """
        x = round(spot[0] + radius * cos(radians(angle)))
        y = round(spot[1] + radius * sin(radians(angle)))
        self._canvas.set_at((max(0, min(WIDTH - 1, x)),
                             max(0, min(HEIGHT - 1, y))), PAPER)

    def _draw_rocks(self, spot: tuple[int, int]) -> None:
        """Draw a blocked zone as a heap of stones.

        The lumps are measured from the zone radius rather than fixed,
        so a blocked zone always fills as much room as a passable one
        and reads as terrain instead of as a hole in the map.

        Args:
            spot: Where the zone sits on the surface.
        """
        pygame.draw.circle(self._canvas, DIRT_DARK, spot, ZONE_RADIUS)
        big = max(3, ZONE_RADIUS * 3 // 5)
        step = max(2, ZONE_RADIUS // 2)
        lumps = (
            (-step, step // 2, big),
            (step, step // 2, big - 1),
            (0, -step, big),
        )
        for dx, dy, size in lumps:
            middle = (spot[0] + dx, spot[1] + dy)
            pygame.draw.circle(self._canvas, STONE, middle, size)
            pygame.draw.circle(self._canvas, INK, middle, size, 1)

    def _draw_name(
        self, zone: Zone, spot: tuple[int, int], held: int
    ) -> None:
        """Write a zone's name, and how full it is.

        Args:
            zone: The zone being labelled.
            spot: Where it sits on the surface.
            held: How many drones stand there right now.
        """
        text = zone.name
        if zone.role is ZoneRole.INTERMEDIATE and held:
            text = f"{text} {held}/{zone.max_drones}"
        self._captions.append((spot[0], spot[1] + LABEL_DROP, text))

    def _occupancy(self) -> dict[str, int]:
        """Count the drones standing in each zone.

        Returns:
            Zone names mapped to how many drones they hold.
        """
        held: dict[str, int] = {}
        for drone, place in self._places.items():
            if drone in self._delivered or not isinstance(place, AtZone):
                continue
            held[place.zone.name] = held.get(place.zone.name, 0) + 1
        return held

    def _draw_drones(
        self, before: dict[int, Placement], along: float
    ) -> None:
        """Draw every drone partway between its two positions.

        Only drones standing still are ever left out. A crowded zone
        would otherwise be a pile of sprites, so past a handful the
        rest are counted instead of drawn. A drone on its way
        somewhere is at a place of its own for the whole turn, so it
        is always drawn however many share its destination.

        Args:
            before: Where every drone stood when the turn began.
            along: How far through the turn this frame sits, 0 to 1.
        """
        crowds: dict[str, list[int]] = {}
        for drone, place in sorted(self._places.items()):
            if drone not in self._delivered:
                crowds.setdefault(place.label(), []).append(drone)
        for label, drones in crowds.items():
            hidden = 0
            for rank, drone in enumerate(drones):
                resting = before[drone] == self._places[drone]
                if rank >= SHOWN_PER_ZONE and resting:
                    hidden += 1
                    continue
                self._draw_drone(
                    drone, before, along, rank, len(drones)
                )
            if hidden and self._labels:
                self._draw_crowd(label, hidden)

    def _draw_drone(
        self,
        drone: int,
        before: dict[int, Placement],
        along: float,
        rank: int,
        crowd: int,
    ) -> None:
        """Draw one drone at its place in this frame.

        Args:
            drone: Identifier of the drone.
            before: Where every drone stood when the turn began.
            along: How far through the turn this frame its, 0 to 1.
            rank: Its place in the queue sharing the same spot.
            crowd: How many drones share that spot.
        """
        was = self._spot_of(before[drone])
        now = self._spot_of(self._places[drone])
        shift = (0, 0)
        if crowd > 1:
            shift = OFFSETS[rank % len(OFFSETS)]
        x = round(was[0] + (now[0] - was[0]) * along) + shift[0]
        y = round(was[1] + (now[1] - was[1]) * along) + shift[1]
        if not self._fly:
            pygame.draw.circle(self._canvas, PAPER, (x, y), 3)
            pygame.draw.circle(self._canvas, INK, (x, y), 3, 1)
            return
        frame = (pygame.time.get_ticks() // FLAP_MS) % len(self._fly)
        sprite = self._fly[frame]
        self._canvas.blit(
            sprite,
            (x - sprite.get_width() // 2, y - sprite.get_height() // 2)
        )

    def _draw_crowd(self, label: str, extra: int) -> None:
        """Say how many drones a spot holds beyond those drawn.

        Args:
            label: The placement the crowd shares.
            extra: How many drones are not drawn.
        """
        spot = self._points.get(label)
        if spot is None or self._font is None:
            return
        self._captions.append(
            (spot[0] + ZONE_RADIUS + 8, spot[1] - 12, f"+{extra}")
        )

    def _spot_of(self, place: Placement) -> tuple[int, int]:
        """Find the pixel a placement sits on.

        A drone in flight hangs halfway along its connection, which is
        what the placement already describes.

        Args:
            place: Where the drone is.

        Returns:
            The pixel to draw it at.
        """
        if isinstance(place, InFlight):
            first = self._points[place.connection.a]
            second = self._points[place.connection.b]
            return ((first[0] + second[0]) // 2,
                    (first[1] + second[1]) // 2)
        return self._points[place.current_zone().name]

    def _draw_blasts(self) -> None:
        """Draw the explosion still playing, and drop the finished."""
        now = pygame.time.get_ticks()
        alive: list[Blast] = []
        for blast in self._blasts:
            frame = (now - blast.started) // BOOM_MS
            if not self._boom:
                continue
            if frame >= len(self._boom):
                continue
            alive.append(blast)
            sprite = self._boom[int(frame)]
            self._canvas.blit(
                sprite,
                (blast.x - BLAST_SIZE // 2, blast.y - BLAST_SIZE // 2)
            )
        self._blasts = alive

    def _draw_bar(self, index: int) -> None:
        """Lay out the strip of numbers and keys along the bottom.

        The bar ignores the label switch: it is the only thing telling
        you which keys exist, so hiding it would hide the way to bring
        it back.

        Args:
            index: 1-based number of the turn being played.
        """
        pygame.draw.rect(
            self._canvas, INK, pygame.Rect(0, HEIGHT - BAR, WIDTH, BAR)
        )
        pygame.draw.line(
            self._canvas, MUTED,
            (0, HEIGHT - BAR), (WIDTH, HEIGHT - BAR),
        )
        delivered = f"{len(self._delivered)}/{self._scenario.nb_drones}"
        self._status = [
            ("turn ", MUTED),
            (str(index), PAPER),
            ("   delivered ", MUTED),
            (delivered, PAPER),
        ]
        self._bar = []
        keys = (
            ("space", "resume" if self._paused else "pause"),
            ("right", "step"),
            ("+/-", "speed"),
            ("l", "labels"),
            ("f", "fullscreen"),
            ("q", "quit"),
        )
        for key, action in keys:
            if self._bar:
                self._bar.append(("    ", MUTED))
            self._bar.append((key.upper() + " ", HINT))
            self._bar.append((action, MUTED))

    def _show(self) -> None:
        """Blow the drawing up to the window and flip it.

        The scale is kept whole so every drawn pixel stays a square
        block; whatever does not divide evenly becomes a border.
        """
        window = self._window.get_size()
        factor = self._factor()
        size = (WIDTH * factor, HEIGHT * factor)
        corner = ((window[0] - size[0]) // 2, (window[1] - size[1]) // 2)
        self._window.fill(INK)
        self._window.blit(
            pygame.transform.scale(self._canvas, size), corner
        )
        self._write_captions(corner, factor)
        self._write_bar(corner, factor)
        pygame.display.flip()

    def _factor(self) -> int:
        """Work out how many screen pixels one drawn pixel takes.

        Returns:
            The whole number the drawing is blown up by.
        """
        window = self._window.get_size()
        return max(1, min(window[0] // WIDTH, window[1] // HEIGHT))

    def _write_captions(
        self, corner: tuple[int, int], factor: int
    ) -> None:
        """Write the queued text straight onto the window.

        Args:
            corner: Where the blown-up drawing starts on the window.
            factor: How many screen pixels one drawn pixel takes.
        """
        if self._font is None:
            return
        if factor != self._font_factor:
            self._open_font()
            if self._font is None:
                return
        for x, y, text in self._captions:
            drawn = self._font.render(text, True, PAPER, INK)
            top = corner[1] + y * factor
            middle = corner[0] + x * factor - drawn.get_width() // 2
            self._window.blit(drawn, (middle, top))

    def _write_bar(self, corner: tuple[int, int], factor: int) -> None:
        """Write the status bar across the bottom of the window.

        The keys sit in the middle and the running totals in the right
        corner, so the numbers never shuffle the keys sideways as they
        grow. On a narrow window the keys give way rather than run
        into the totals.

        Args:
            corner: Where the blown-up drawing starts on the window.
            factor: How many screen pixels one drawn pixel takes.
        """
        if self._font is None:
            return
        keys = self._render(self._bar)
        totals = self._render(self._status)
        keys_width = sum(piece.get_width() for piece in keys)
        totals_width = sum(piece.get_width() for piece in totals)
        strip = corner[1] + (HEIGHT - BAR) * factor
        y = strip + (BAR * factor - self._font.get_height()) // 2
        width = WIDTH * factor
        right = corner[0] + width - totals_width - 4 * factor
        middle = corner[0] + (width - keys_width) // 2
        middle = min(middle, right - keys_width - 6 * factor)
        self._blit_run(keys, max(corner[0] + 2 * factor, middle), y)
        self._blit_run(totals, right, y)

    def _render(
        self, pieces: list[tuple[str, RGB]]
    ) -> list[pygame.Surface]:
        """Draw each colored piece of the bar on its own.

        Args:
            pieces: The text and color of each piece.

        Returns:
            One surface per piece, in order.

        Raises:
            ValueError: If no font was opened.
        """
        if self._font is None:
            raise ValueError("no font to write the bar with")
        return [self._font.render(text, True, tone) for text, tone in pieces]

    def _blit_run(
        self, pieces: list[pygame.Surface], x: int, y: int
    ) -> None:
        """Lay a row of pieces down side by side.

        Args:
            pieces: The surfaces to place.
            x: Where the row starts.
            y: The top of the row.
        """
        for piece in pieces:
            self._window.blit(piece, (x, y))
            x += piece.get_width()
