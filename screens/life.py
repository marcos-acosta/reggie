import numpy as np
from PIL import Image

from screens import screen
from services.life import GAME
from ui import Node, Picture

# Alternates warm and cool so each new board looks different from the last.
PALETTE = [
    (255, 110, 90),   # coral
    (40, 200, 200),   # teal
    (255, 180, 60),   # amber
    (170, 130, 255),  # lavender
    (170, 230, 70),   # lime
    (255, 105, 180),  # rose
    (80, 170, 255),   # sky
    (90, 220, 150),   # mint
]
STEP_SECONDS = 2


@screen("life", refresh=STEP_SECONDS)
def life() -> Node:
    pixels = np.zeros((*GAME.cells.shape, 3), dtype=np.uint8)
    pixels[GAME.cells] = PALETTE[GAME.boards % len(PALETTE)]
    GAME.step()
    return Picture(Image.fromarray(pixels))
