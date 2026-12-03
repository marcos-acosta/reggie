import bisect
import json
import os
import threading
import time
from array import array
from dataclasses import dataclass
from pathlib import Path

from .power import AWAKE

DATA = Path(__file__).resolve().parent.parent / "data"
PRIMES_PATH = DATA / "primes.bin"
PROGRESS_PATH = DATA / "primes.json"
FIRST = 2
STEP_SECONDS = 3.0
SAVE_INTERVAL = 30


@dataclass(frozen=True)
class Snapshot:
    number: int
    latest_prime: int | None
    window_start: int
    window_primes: list[int]


class PrimeCounter:
    """Counts up once a second, keeping every prime found so far on disk."""

    def __init__(self, primes_path: Path = PRIMES_PATH, progress_path: Path = PROGRESS_PATH):
        self.primes_path = primes_path
        self.progress_path = progress_path
        self.lock = threading.Lock()
        self.primes = array("Q")
        self.number = FIRST - 1
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        with self.lock:
            if self.thread:
                return
            self._load()
            self.thread = threading.Thread(target=self._run, name="primes", daemon=True)
            self.thread.start()

    def snapshot(self, window: int) -> Snapshot:
        with self.lock:
            start = max(FIRST, self.number - window + 1)
            recent = self.primes[bisect.bisect_left(self.primes, start) :]
            return Snapshot(self.number, self.primes[-1] if self.primes else None, start, recent.tolist())

    def factorize(self, n: int) -> list[int]:
        factors = []
        for prime in self.primes:
            if prime * prime > n:
                break
            while n % prime == 0:
                factors.append(prime)
                n //= prime
        if n > 1:
            factors.append(n)
        return factors

    def advance(self) -> list[int]:
        with self.lock:
            n = self.number + 1
            factors = self.factorize(n)
            if factors == [n]:
                self.primes.append(n)
                self._append_prime(n)
            self.number = n
            return factors

    def _run(self) -> None:
        next_step = next_save = time.monotonic()
        while True:
            if not AWAKE.is_set():
                AWAKE.wait()
                next_step = time.monotonic()
            self.advance()
            if time.monotonic() >= next_save:
                self._save_progress()
                next_save = time.monotonic() + SAVE_INTERVAL
            next_step += STEP_SECONDS
            time.sleep(max(0.0, next_step - time.monotonic()))

    def _load(self) -> None:
        if self.primes_path.exists():
            self.primes.frombytes(self.primes_path.read_bytes())
        try:
            saved = json.loads(self.progress_path.read_text())["number"]
        except (OSError, ValueError, KeyError):
            saved = FIRST - 1
        # Primes are written as they're found, so they can be ahead of the last saved number.
        self.number = max(saved, self.primes[-1] if self.primes else FIRST - 1)

    def _append_prime(self, prime: int) -> None:
        self.primes_path.parent.mkdir(parents=True, exist_ok=True)
        with self.primes_path.open("ab") as file:
            file.write(array("Q", [prime]).tobytes())

    def _save_progress(self) -> None:
        with self.lock:
            data = json.dumps({"number": self.number})
        self.progress_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.progress_path.with_suffix(".tmp")
        temporary.write_text(data)
        os.replace(temporary, self.progress_path)


COUNTER = PrimeCounter()
