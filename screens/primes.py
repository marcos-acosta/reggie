import numpy as np
from PIL import Image, ImageDraw

from screens import screen
from services.primes import COUNTER, FIRST, STEP_SECONDS
from ui import Node, Picture, load_font

SIZE = 64
PRIME = (255, 0, 0)
COMPOSITE = (100, 100, 100)
FONT = "tom-thumb"

COUNTER.start()


def grid(number: int, window_start: int, primes: list[int]) -> np.ndarray:
    """Numbers fill rows left to right from the top-left; once full, rows scroll up."""
    pixels = np.zeros((SIZE, SIZE, 3), dtype=np.uint8)
    first_row = max(0, (number - FIRST) // SIZE - (SIZE - 1))
    numbers = np.arange(max(window_start, FIRST + first_row * SIZE), number + 1)
    index = numbers - FIRST
    rows, columns = index // SIZE - first_row, index % SIZE
    is_prime = np.isin(numbers, primes)
    pixels[rows, columns] = np.where(is_prime[:, None], PRIME, COMPOSITE)
    return pixels


def invert_text(pixels: np.ndarray, text: str, bottom: int) -> None:
    """Draws right-aligned text by inverting whatever is beneath it."""
    font = load_font(FONT)
    width = font.getmask(text).getbbox()[2]
    height = font.getbbox(text)[3]
    mask = Image.new("L", (width, height))
    ImageDraw.Draw(mask).text((0, 0), text, fill=255, font=font)
    region = pixels[bottom - height : bottom, SIZE - width - 1 : SIZE - 1]
    lit = np.asarray(mask) > 0
    region[lit] = 255 - region[lit]


@screen("primes", refresh=STEP_SECONDS)
def primes() -> Node:
    state = COUNTER.snapshot(window=SIZE * SIZE)
    pixels = grid(state.number, state.window_start, state.window_primes)
    if state.number >= FIRST:
        line = load_font(FONT).getbbox("0")[3]
        invert_text(pixels, str(state.number), bottom=SIZE)
        if state.latest_prime:
            invert_text(pixels, str(state.latest_prime), bottom=SIZE - line)
    return Picture(Image.fromarray(pixels))
