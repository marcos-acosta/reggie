import time

import numpy as np
from PIL import Image

from screens import screen
from ui import Node, Picture

SIZE = 64
FPS = 15
DAY_SECONDS = 240
SEED = 7

ROWS = np.arange(SIZE)[:, None]
COLUMNS = np.arange(SIZE)

# Night colors stay above ~16 per channel; the panel's 16-bit color drops anything darker.
DAY_SKY = (np.array([25, 80, 200]), np.array([120, 185, 240]))
NIGHT_SKY = (np.array([4, 6, 24]), np.array([24, 32, 80]))
SUNSET = np.array([255, 100, 30])
MOUNTAIN = np.array([75, 62, 125])
SNOW = np.array([235, 240, 250])
HILL = np.array([40, 95, 105])
GRASS_TOP = np.array([130, 210, 70])
GRASS = np.array([55, 140, 45])
SOIL = np.array([70, 45, 30])
WATER = np.array([30, 85, 190])
FOAM = np.array([140, 190, 255])
TRUNK = np.array([110, 65, 30])
PINE = np.array([20, 115, 55])
OAK = np.array([80, 160, 35])
FLOWERS = (np.array([255, 70, 120]), np.array([255, 220, 50]), np.array([240, 240, 255]))
MOONLIGHT = np.array([0.3, 0.38, 0.75])
GOLDEN = np.array([1.3, 0.85, 0.6])


def hash01(*coords: np.ndarray | int) -> np.ndarray:
    h = np.uint64(SEED * 0x9E3779B1)
    with np.errstate(over="ignore"):
        for coord in coords:
            h = (h ^ np.asarray(coord).astype(np.int64).astype(np.uint64)) * np.uint64(0x9E3779B97F4A7C15)
            h ^= h >> np.uint64(29)
    return (h & np.uint64(0xFFFFFF)).astype(np.float64) / 0xFFFFFF


def noise(x: np.ndarray, layer: int) -> np.ndarray:
    cell = np.floor(x)
    f = x - cell
    f = f * f * (3 - 2 * f)
    return hash01(cell, layer) * (1 - f) + hash01(cell + 1, layer) * f


def noise2(x: np.ndarray, y: np.ndarray, layer: int) -> np.ndarray:
    cx, cy = np.floor(x), np.floor(y)
    fx, fy = x - cx, y - cy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    top = hash01(cx, cy, layer) * (1 - fx) + hash01(cx + 1, cy, layer) * fx
    bottom = hash01(cx, cy + 1, layer) * (1 - fx) + hash01(cx + 1, cy + 1, layer) * fx
    return top * (1 - fy) + bottom * fy


def fbm(x: np.ndarray, layer: int, octaves: int = 4) -> np.ndarray:
    weights = 0.5 ** np.arange(octaves)
    return sum(w * noise(x * 2**o, layer * 10 + o) for o, w in enumerate(weights)) / weights.sum()


def smoothstep(edge0: float, edge1: float, x):
    t = np.clip((x - edge0) / (edge1 - edge0), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * np.asarray(t)[..., None]


WATER_LINE = 55


def ground_height(x: np.ndarray) -> np.ndarray:
    return np.rint(49 + 7 * (fbm(x * 0.06, 3) - 0.5) * 2 + 3 * (fbm(x * 0.015, 4) - 0.5) * 2).astype(int)


def world_columns(t: float, speed: float) -> np.ndarray:
    """Whole-pixel scrolling keeps terrain from shimmering between frames."""
    return COLUMNS + np.floor(t * speed)


class Scene:
    def __init__(self, t: float):
        self.t = t
        self.pixels = np.zeros((SIZE, SIZE, 3))
        angle = 2 * np.pi * ((t / DAY_SECONDS) % 1 - 0.25)
        self.angle = angle
        self.sun_height = np.sin(angle)
        self.daylight = float(smoothstep(-0.25, 0.3, self.sun_height))
        self.golden = float(1 - smoothstep(0.05, 0.45, abs(self.sun_height)))

    def paint(self, mask: np.ndarray, color: np.ndarray) -> None:
        self.pixels[mask] = np.broadcast_to(color, self.pixels.shape)[mask]

    def lit(self, color: np.ndarray) -> np.ndarray:
        light = mix(MOONLIGHT, np.ones(3), self.daylight)
        return color * light * mix(np.ones(3), GOLDEN, self.golden * self.daylight)

    def sky(self) -> None:
        height = ROWS / (SIZE - 1)
        day = mix(DAY_SKY[0], DAY_SKY[1], height)
        night = mix(NIGHT_SKY[0], NIGHT_SKY[1], height)
        sky = mix(night, day, self.daylight)
        glow = self.golden * smoothstep(0.1, 0.6, height)
        self.pixels[:] = mix(sky, SUNSET, glow * 0.85)

    def stars(self) -> None:
        x = world_columns(self.t, 0.15)[None, :]
        twinkle = hash01(x, ROWS, np.floor(self.t * 3)) > 0.25
        star = (hash01(x, ROWS, 99) > 0.975) & twinkle & (ROWS < 40)
        self.pixels[star] = mix(self.pixels[star], np.array([255, 255, 230]), 1 - self.daylight)

    def sun_and_moon(self) -> None:
        for direction, color, radius in ((1, np.array([255, 225, 90]), 2.6), (-1, np.array([225, 230, 245]), 1.8)):
            cx = 32 - 30 * np.cos(self.angle) * direction
            cy = 46 - 40 * np.sin(self.angle) * direction
            disc = (ROWS - cy) ** 2 + (COLUMNS - cx) ** 2 <= radius**2
            self.paint(disc, color)

    def clouds(self) -> None:
        x = world_columns(self.t, 2.5)[None, :] + np.floor(self.t * 1.0)
        density = noise2(x * 0.09, ROWS * 0.22, 5) * 0.65 + noise2(x * 0.25, ROWS * 0.5, 6) * 0.35
        band = smoothstep(2, 8, ROWS) * (1 - smoothstep(18, 26, ROWS))
        cloud = density * band > 0.58
        self.paint(cloud, self.lit(np.array([235, 238, 245])) * (0.75 + 0.25 * self.daylight))

    def mountains(self) -> None:
        x = world_columns(self.t, 1.2)
        ridge = 36 - 26 * fbm(x * 0.03, 1) ** 1.2
        body = ROWS >= ridge[None, :]
        haze = mix(MOUNTAIN, self.pixels[SIZE // 2, 0], 0.15)
        self.paint(body, self.lit(haze))
        snow_depth = np.clip((25 - ridge) * 0.5, 0, 4)
        self.paint(body & (ROWS < ridge + snow_depth), self.lit(SNOW))

    def hills(self) -> None:
        x = world_columns(self.t, 3.5)
        top = 41 - 9 * fbm(x * 0.045, 2)
        self.paint(ROWS >= top[None, :], self.lit(HILL))

    def foreground(self) -> None:
        x = world_columns(self.t, 8)
        ground = ground_height(x)
        lake = ground > WATER_LINE
        depth = ROWS - ground[None, :]
        self.paint(depth >= 0, self.lit(GRASS))
        self.paint(depth >= 7, self.lit(SOIL))
        self.paint(depth == 0, self.lit(GRASS_TOP))
        water = (ROWS >= WATER_LINE) & lake[None, :]
        shimmer = hash01(x[None, :], ROWS, np.floor(self.t * 4)) > 0.85
        self.paint(water, self.lit(WATER))
        self.paint(water & (shimmer | (ROWS == WATER_LINE)), self.lit(FOAM))

        flower = (~lake) & (hash01(x, 31) > 0.86)
        for index, color in enumerate(FLOWERS):
            pick = flower & (np.floor(hash01(x, 32) * len(FLOWERS)) == index)
            self.paint((ROWS == ground[None, :] - 1) & pick[None, :], self.lit(color))

        for column in range(-3, SIZE + 3):
            world = int(np.floor(self.t * 8)) + column
            if hash01(world, 40) > 0.11:
                continue
            base = int(ground_height(np.array([world]))[0])
            if base > WATER_LINE:
                continue
            self.tree(column, base, pine=hash01(world, 41) > 0.5, height=3 + int(hash01(world, 42) * 3))

    def tree(self, column: int, base: int, pine: bool, height: int) -> None:
        dx = COLUMNS[None, :] - column
        trunk = (dx == 0) & (ROWS < base) & (ROWS >= base - 2)
        if pine:
            top = base - 2 - height
            crown = (ROWS >= top) & (ROWS < base - 1) & (abs(dx) <= (ROWS - top) // 2)
            self.paint(crown, self.lit(PINE))
        else:
            cy = base - 2 - height / 2
            crown = (dx / 2.2) ** 2 + ((ROWS - cy) / (height / 2 + 0.6)) ** 2 <= 1
            self.paint(crown, self.lit(OAK))
        self.paint(trunk, self.lit(TRUNK))

    def render(self) -> Image.Image:
        self.sky()
        self.stars()
        self.sun_and_moon()
        self.clouds()
        self.mountains()
        self.hills()
        self.foreground()
        return Image.fromarray(np.clip(self.pixels, 0, 255).astype(np.uint8))


@screen("landscape", refresh=1 / FPS)
def landscape() -> Node:
    return Picture(Scene(time.time()).render())
