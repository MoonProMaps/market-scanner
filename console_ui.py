"""No-op UI shims for running the scanner as a background service (no desktop).

The scanner thread still calls `post_event(...)` for status and logs through
`UILogHandler`, so these keep that surface valid without a window. Status pings
are dropped as heartbeat noise; everything that matters (baselines built, alerts
fired, UOA passes) already goes through the console logger set up in main.py,
which the host captures. `run()` just parks the main thread so the daemon
scanner thread keeps going.
"""
from __future__ import annotations

import logging
import threading


class ScannerUI:
    def __init__(self):
        self._stop = threading.Event()

    def post_event(self, kind: str, **data) -> None:
        pass

    def run(self):
        # Park the main thread forever so the daemon scanner thread keeps going.
        self._stop.wait()


class UILogHandler(logging.Handler):
    """No-op — main.py's console handler already streams logs to stdout."""

    def __init__(self, ui: ScannerUI):
        super().__init__()
        self.ui = ui

    def emit(self, record: logging.LogRecord) -> None:
        pass
