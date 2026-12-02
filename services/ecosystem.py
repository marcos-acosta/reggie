import os
import pickle
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SIZE = 64
FOOD_SPREAD = 0.02
FOOD_REGROWTH = 0.004
FOOD_ENERGY = 1
BITE = 0.4
KILL_CHANCE = 0.5
KILL_ENERGY = 12
REST_AFTER_KILL = 30
SPEED_RANGE = (0.1, 1.0)
VISION_RANGE = (1.0, 10.0)
MUTATION = {"speed": 0.04, "vision": 0.4}
REFOUND_AFTER = 200
STEPS = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0)]


@dataclass(frozen=True)
class Species:
    name: str
    start_energy: float
    split_energy: float
    base_cost: float
    speed_cost: float
    vision_cost: float
    lifespan: int
    founders: int

    def __reduce__(self):
        return _species_named, (self.name,)


GRAZER = Species("grazer", start_energy=4, split_energy=8, base_cost=0.08, speed_cost=0.12, vision_cost=0.0, lifespan=600, founders=150)
HUNTER = Species("hunter", start_energy=15, split_energy=30, base_cost=0.06, speed_cost=0.2, vision_cost=0.015, lifespan=1500, founders=15)


def _species_named(name: str) -> Species:
    """Saved worlds pick up the current species settings."""
    return {GRAZER.name: GRAZER, HUNTER.name: HUNTER}[name]


@dataclass(eq=False)
class Creature:
    species: Species
    y: int
    x: int
    energy: float
    speed: float
    vision: float
    age: int = 0
    resting: int = 0
    alive: bool = True


def wrap(y: int, x: int) -> tuple[int, int]:
    return y % SIZE, x % SIZE


class World:
    """One creature per cell; grazers eat food, hunters eat grazers by stepping onto them, then rest."""

    def __init__(self, seed: int | None = None):
        self.rng = np.random.default_rng(seed)
        self.food = self.rng.uniform(0.3, 1.0, (SIZE, SIZE))
        self.grid: dict[tuple[int, int], Creature] = {}
        self.extinct_for = {GRAZER: 0, HUNTER: 0}
        self.births = {GRAZER: 0, HUNTER: 0}
        self.tick = 0
        for species in (GRAZER, HUNTER):
            self.found(species)

    def count(self, species: Species) -> int:
        return sum(c.species is species for c in self.grid.values())

    def found(self, species: Species) -> None:
        for _ in range(species.founders):
            y, x = wrap(*self.rng.integers(0, SIZE, 2).tolist())
            if (y, x) not in self.grid:
                genes = self.rng.uniform(*SPEED_RANGE), self.rng.uniform(*VISION_RANGE)
                age = int(self.rng.integers(0, species.lifespan // 2))
                self.place(Creature(species, y, x, species.start_energy, *genes, age=age))

    def place(self, creature: Creature) -> None:
        self.grid[creature.y, creature.x] = creature

    def remove(self, creature: Creature) -> None:
        creature.alive = False
        del self.grid[creature.y, creature.x]

    def move(self, creature: Creature, cell: tuple[int, int]) -> None:
        del self.grid[creature.y, creature.x]
        creature.y, creature.x = cell
        self.place(creature)

    def step(self) -> None:
        self.grow_food()
        creatures = list(self.grid.values())
        for index in self.rng.permutation(len(creatures)):
            if creatures[index].alive:
                self.act(creatures[index])
        for species in (GRAZER, HUNTER):
            self.extinct_for[species] = 0 if self.count(species) else self.extinct_for[species] + 1
            if self.extinct_for[species] >= REFOUND_AFTER:
                self.found(species)
        self.tick += 1

    def grow_food(self) -> None:
        neighbors = sum(np.roll(self.food, step, (0, 1)) for step in STEPS) / len(STEPS)
        self.food += (FOOD_REGROWTH + FOOD_SPREAD * neighbors) * (1 - self.food)

    def act(self, creature: Creature) -> None:
        s = creature.species
        creature.energy -= s.base_cost + s.speed_cost * creature.speed**2 + s.vision_cost * creature.vision
        creature.age += 1
        if creature.energy <= 0 or creature.age > s.lifespan:
            self.remove(creature)
            return
        if creature.resting:
            creature.resting -= 1
        elif self.rng.random() < creature.speed:
            target = self.hunt_target(creature) if s is HUNTER else self.graze_target(creature)
            self.advance(creature, target)
        if s is GRAZER:
            bite = min(BITE, self.food[creature.y, creature.x])
            self.food[creature.y, creature.x] -= bite
            creature.energy += bite * FOOD_ENERGY
        if creature.energy >= s.split_energy:
            self.split(creature)

    def neighbors(self, creature: Creature) -> list[tuple[int, int]]:
        return [wrap(creature.y + dy, creature.x + dx) for dy, dx in STEPS]

    def graze_target(self, creature: Creature) -> tuple[int, int]:
        options = [cell for cell in self.neighbors(creature) if cell not in self.grid]
        options.append((creature.y, creature.x))
        appetite = [self.food[cell] + self.rng.uniform(0, 0.05) for cell in options]
        return options[int(np.argmax(appetite))]

    def hunt_target(self, creature: Creature) -> tuple[int, int]:
        if prey := self.nearest_prey(creature):
            dy, dx = prey
            return wrap(creature.y + int(np.sign(dy)), creature.x + int(np.sign(dx)))
        dy, dx = STEPS[self.rng.integers(len(STEPS))]
        return wrap(creature.y + dy, creature.x + dx)

    def nearest_prey(self, creature: Creature) -> tuple[int, int] | None:
        reach = int(creature.vision)
        best, best_distance = None, reach + 1
        for dy in range(-reach, reach + 1):
            for dx in range(-reach, reach + 1):
                distance = max(abs(dy), abs(dx))
                if distance and distance < best_distance:
                    other = self.grid.get(wrap(creature.y + dy, creature.x + dx))
                    if other is not None and other.species is GRAZER:
                        best, best_distance = (dy, dx), distance
        return best

    def advance(self, creature: Creature, cell: tuple[int, int]) -> None:
        occupant = self.grid.get(cell)
        if occupant is None:
            self.move(creature, cell)
        elif creature.species is HUNTER and occupant.species is GRAZER:
            odds = KILL_CHANCE * creature.speed / (creature.speed + occupant.speed)
            if self.rng.random() < odds:
                self.remove(occupant)
                creature.energy += KILL_ENERGY
                creature.resting = REST_AFTER_KILL
                self.move(creature, cell)

    def split(self, creature: Creature) -> None:
        empty = [cell for cell in self.neighbors(creature) if cell not in self.grid]
        if not empty:
            return
        creature.energy /= 2
        y, x = empty[self.rng.integers(len(empty))]
        speed = np.clip(creature.speed + self.rng.normal(0, MUTATION["speed"]), *SPEED_RANGE)
        vision = np.clip(creature.vision + self.rng.normal(0, MUTATION["vision"]), *VISION_RANGE)
        self.place(Creature(creature.species, y, x, creature.energy, float(speed), float(vision)))
        self.births[creature.species] += 1


STATE_PATH = Path(__file__).resolve().parent.parent / "data" / "ecosystem.pkl"
TICKS_PER_SECOND = 8
SAVE_INTERVAL = 60


@dataclass(frozen=True)
class Snapshot:
    food: np.ndarray
    creatures: list[tuple[int, int, Species, float, float]]


class Terrarium:
    """Keeps one World running in the background, saved to disk so it outlives restarts."""

    def __init__(self, path: Path = STATE_PATH):
        self.path = path
        self.lock = threading.Lock()
        self.world: World | None = None
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        with self.lock:
            if self.thread:
                return
            self.world = self._load()
            self.thread = threading.Thread(target=self._run, name="terrarium", daemon=True)
            self.thread.start()

    def snapshot(self) -> Snapshot:
        with self.lock:
            creatures = [(c.y, c.x, c.species, c.speed, c.vision) for c in self.world.grid.values()]
            return Snapshot(self.world.food.copy(), creatures)

    def _run(self) -> None:
        next_tick = next_save = time.monotonic()
        while True:
            with self.lock:
                self.world.step()
            next_tick += 1 / TICKS_PER_SECOND
            if time.monotonic() >= next_save:
                self._save()
                next_save = time.monotonic() + SAVE_INTERVAL
            time.sleep(max(0.0, next_tick - time.monotonic()))

    def _load(self) -> World:
        try:
            with self.path.open("rb") as file:
                return pickle.load(file)
        except (OSError, pickle.UnpicklingError, AttributeError, EOFError):
            return World()

    def _save(self) -> None:
        with self.lock:
            data = pickle.dumps(self.world)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as file:
            file.write(data)
        os.replace(file.name, self.path)


TERRARIUM = Terrarium()
