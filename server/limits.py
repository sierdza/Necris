from collections import defaultdict, deque
from collections.abc import Callable


class RateLimiter:
    def __init__(self, max_events: int, window_seconds: float, clock: Callable[[], float]) -> None:
        self._max_events = max_events
        self._window_seconds = window_seconds
        self._clock = clock
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = self._clock()
        events = self._events[key]
        while events and events[0] <= now - self._window_seconds:
            events.popleft()
        if len(events) >= self._max_events:
            return False
        events.append(now)
        return True


class ReplayGuard:
    def __init__(self, window_seconds: float, clock: Callable[[], float]) -> None:
        self._window_seconds = window_seconds
        self._clock = clock
        self._seen: dict[str, float] = {}

    def first_use(self, signature: str) -> bool:
        now = self._clock()
        self._seen = {sig: t for sig, t in self._seen.items() if t > now - self._window_seconds}
        if signature in self._seen:
            return False
        self._seen[signature] = now
        return True
