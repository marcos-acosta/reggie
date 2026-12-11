from collections import deque

import numpy as np

SIZE = 64
MAX_GENERATIONS = 150
# A board that revisits one of its recent states is frozen or just oscillating.
REPEAT_WINDOW = 30
STALE_GENERATIONS = 10
NEIGHBORS = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0)]

# Small patterns that take hundreds or thousands of generations to settle.
METHUSELAHS = {
    "r-pentomino": [".##", "##.", ".#."],
    "acorn": [".#.....", "...#...", "##..###"],
    "b-heptomino": ["#.##", "###.", ".#.."],
    "rabbits": ["#...###", "###..#.", ".#....."],
    "pi-heptomino": ["###", "#.#", "#.#"],
}


class Life:
    """Conway's Game of Life on a wraparound board that reseeds when it dies, stalls, or reaches MAX_GENERATIONS."""

    def __init__(self, seed: int | None = None):
        self.rng = np.random.default_rng(seed)
        self.boards = -1
        self.reset()

    def reset(self) -> None:
        seeders = (self._soup, self._symmetric_soup, self._methuselahs)
        self.cells = seeders[self.rng.choice(len(seeders), p=(0.45, 0.2, 0.35))]()
        self.generation = 0
        self.boards += 1
        self.recent: deque[int] = deque(maxlen=REPEAT_WINDOW)
        self.stale_for = 0

    def step(self) -> None:
        neighbors = sum(np.roll(self.cells, offset, (0, 1)) for offset in NEIGHBORS)
        self.cells = (neighbors == 3) | (self.cells & (neighbors == 2))
        self.generation += 1
        self._track_staleness()
        if not self.cells.any() or self.stale_for >= STALE_GENERATIONS or self.generation >= MAX_GENERATIONS:
            self.reset()

    def _track_staleness(self) -> None:
        state = hash(self.cells.tobytes())
        self.stale_for = self.stale_for + 1 if state in self.recent else 0
        self.recent.append(state)

    def _random_patch(self, height: int, width: int) -> np.ndarray:
        return self.rng.random((height, width)) < self.rng.uniform(0.3, 0.4)

    def _place(self, patch: np.ndarray, top: int, left: int) -> np.ndarray:
        cells = np.zeros((SIZE, SIZE), bool)
        rows = (np.arange(patch.shape[0]) + top) % SIZE
        columns = (np.arange(patch.shape[1]) + left) % SIZE
        cells[np.ix_(rows, columns)] = patch
        return cells

    def _soup(self) -> np.ndarray:
        size = SIZE if self.rng.random() < 0.3 else int(self.rng.integers(16, 40))
        start = (SIZE - size) // 2
        return self._place(self._random_patch(size, size), start, start)

    def _symmetric_soup(self) -> np.ndarray:
        half = int(self.rng.integers(18, 32))
        patch = self._random_patch(half, half)
        mirror = self.rng.choice(["left-right", "top-bottom", "both"])
        if mirror in ("left-right", "both"):
            patch = np.hstack([patch, patch[:, ::-1]])
        if mirror in ("top-bottom", "both"):
            patch = np.vstack([patch, patch[::-1]])
        top, left = (SIZE - patch.shape[0]) // 2, (SIZE - patch.shape[1]) // 2
        return self._place(patch, top, left)

    def _methuselahs(self) -> np.ndarray:
        cells = np.zeros((SIZE, SIZE), bool)
        for _ in range(int(self.rng.integers(1, 3))):
            rows = METHUSELAHS[self.rng.choice(list(METHUSELAHS))]
            pattern = np.array([[cell == "#" for cell in row] for row in rows])
            pattern = np.rot90(pattern, int(self.rng.integers(4)))
            if self.rng.random() < 0.5:
                pattern = pattern[:, ::-1]
            cells |= self._place(pattern, *self.rng.integers(0, SIZE, 2).tolist())
        return cells


GAME = Life()
