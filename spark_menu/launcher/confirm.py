"""Guards against Enter auto-repeat running things. No GTK, no Gio.

The window reports Enter presses and releases. After something new appears
(a confirm, a deeper level) Enter must be released before it counts again,
so a held key (X auto-repeat, laggy key-up over RustDesk) never fires twice.
"""

from __future__ import annotations

import time
from typing import Callable

CONFIRM_DELAY = 0.25  # seconds a confirm ignores Enter after being shown


class EnterGate:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self.held = False
        self._need_release = False
        self._shown_at: float | None = None

    def shown(self) -> None:
        """Something new was put on screen. If Enter is down, it must come up first."""
        self._need_release = self.held
        self._shown_at = self._clock()

    def press(self, min_delay: float = 0.0) -> bool:
        """Enter key-press (repeats included). True if this press may act."""
        ok = not self._need_release
        if ok and min_delay and self._shown_at is not None:
            ok = self._clock() - self._shown_at >= min_delay
        if not ok:
            self._need_release = True  # a rejected press must come up before Enter counts
        self.held = True
        return ok

    def release(self) -> None:
        self.held = False
        self._need_release = False
