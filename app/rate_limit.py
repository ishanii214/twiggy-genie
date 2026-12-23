import time
from collections import Counter
from collections.abc import Callable


class RateLimiter:
    """Allow each client a fixed number of calls per time window.

    Counts live in memory, which is enough because the app runs as one process.
    They are cleared when a new window starts, so memory use stays small.
    """

    def __init__(self, limit: int, seconds: int, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.seconds = seconds
        self.clock = clock
        self.window = -1
        self.counts: Counter[str] = Counter()

    def allow(self, client: str) -> bool:
        window = int(self.clock() // self.seconds)
        if window != self.window:
            self.window = window
            self.counts.clear()
        self.counts[client] += 1
        return self.counts[client] <= self.limit
