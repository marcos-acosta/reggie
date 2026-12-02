import colorsys

import numpy as np
from PIL import Image

from screens import screen
from services.ecosystem import GRAZER, SPEED_RANGE, TERRARIUM, TICKS_PER_SECOND, VISION_RANGE
from ui import Node, Picture

FRAME_INTERVAL = 1 / TICKS_PER_SECOND
FOOD_BRIGHTNESS = 60
CREATURE_BRIGHTNESS = 0.8
GRAZER_HUES = (200, 245)
HUNTER_HUES = (-15, 20)
VISION_FADE = 0.55

TERRARIUM.start()


def normalize(value: float, bounds: tuple[float, float]) -> float:
    return (value - bounds[0]) / (bounds[1] - bounds[0])


def color(is_grazer: bool, speed: float, vision: float) -> tuple[int, int, int]:
    """Hue from speed within the species' range, paler with sharper vision."""
    low, high = GRAZER_HUES if is_grazer else HUNTER_HUES
    hue = low + (high - low) * normalize(speed, SPEED_RANGE)
    saturation = 1 - VISION_FADE * normalize(vision, VISION_RANGE)
    return tuple(round(channel * 255) for channel in colorsys.hsv_to_rgb(hue % 360 / 360, saturation, CREATURE_BRIGHTNESS))


@screen("ecosystem", refresh=FRAME_INTERVAL)
def ecosystem() -> Node:
    snapshot = TERRARIUM.snapshot()
    pixels = np.zeros((*snapshot.food.shape, 3), dtype=np.uint8)
    pixels[..., 1] = (snapshot.food * FOOD_BRIGHTNESS).astype(np.uint8)
    for y, x, species, speed, vision in snapshot.creatures:
        pixels[y, x] = color(species is GRAZER, speed, vision)
    return Picture(Image.fromarray(pixels))
