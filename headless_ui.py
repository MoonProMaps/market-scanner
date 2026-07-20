"""Headless stand-in for ui.ScannerUI — used where there's no display (Render).

Same public surface the scanner thread touches (`post_event`, `run`) plus the
same `UILogHandler`, but backed by nothing: status events are dropped (the
console log handler in main.py already streams everything the server needs) and
`run()` simply parks the main thread so the daemon scanner keeps running. The
real Tkinter dashboard in ui.py is left completely untouched for desktop runs.
"""
from __future__ import annotations

import logging
import threading


class ScannerUI:
    def __init__(self):
        self._stop = threading.Event()

    def post_event(self, kind: str, **data) -> None:
        # Display-only in the real UI; nothing to render when headless.
        pass

    def run(self):
        # Park the main thread forever so the daemon scanner thread keeps going.
        self._stop.wait()


class UILogHandler(logging.Handler):
    """No-op here — main.py's console handler already streams logs to stdout."""

    def __init__(self, ui: ScannerUI):
        super().__init__()
        self.ui = ui

    def emit(self, record: logging.LogRecord) -> None:
        pass
