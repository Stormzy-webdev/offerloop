"""When the backend should shut itself down.

The browser window sends a heartbeat every 30 seconds while it is open.
When the window is closed the heartbeats stop, and a few minutes later the
backend exits, unless an analysis is still queued or running.

Only the desktop launcher's server (serve.py) acts on this. In dev mode
nothing is wired to `on_quit`, so the backend keeps running.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

# How long without a heartbeat before shutting down. Long enough to survive
# a browser throttling a minimised window (timers can drop to once a minute).
IDLE_SECONDS = 5 * 60


class Lifecycle:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._last_seen = clock()  # counts from start-up until the first heartbeat
        self._lock = threading.Lock()
        # Set by serve.py to stop the server. None in dev mode and in tests.
        self.on_quit: Callable[[], None] | None = None

    def beat(self) -> None:
        with self._lock:
            self._last_seen = self._clock()

    def idle_seconds(self) -> float:
        with self._lock:
            return self._clock() - self._last_seen

    def should_shut_down(self, busy: bool) -> bool:
        """True when the window has been gone long enough and no analysis is running."""
        return not busy and self.idle_seconds() >= IDLE_SECONDS

    @property
    def can_quit(self) -> bool:
        return self.on_quit is not None

    def quit(self) -> bool:
        """Ask the server to stop. Returns False if this backend wasn't started by the launcher."""
        if self.on_quit is None:
            return False
        self.on_quit()
        return True
