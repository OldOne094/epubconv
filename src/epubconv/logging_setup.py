"""Async, non-blocking logging via stdlib QueueHandler/QueueListener.

Producers enqueue with put_nowait (never block). A single background thread
writes to file + console. Levels: DEBUG/INFO/WARNING/ERROR only.
"""

from __future__ import annotations

import logging
import logging.handlers
import queue
from pathlib import Path

_LEVELS = (logging.DEBUG, logging.INFO, logging.WARNING, logging.ERROR)


def setup_logging(
    log_path: Path | None = None,
    level: int = logging.INFO,
) -> logging.handlers.QueueListener:
    """Install async logging. Returns the QueueListener (kept alive by caller)."""
    log_path = log_path or Path("epubconv.log")
    root = logging.getLogger()
    root.setLevel(level)
    if any(isinstance(h, logging.handlers.QueueHandler) for h in root.handlers):
        raise RuntimeError("logging already configured")

    q: queue.Queue = queue.Queue(maxsize=1000)
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        handlers.append(logging.FileHandler(log_path, encoding="utf-8"))
    except OSError as exc:
        logging.getLogger(__name__).warning("cannot open log file %s: %s", log_path, exc)

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    for h in handlers:
        h.setFormatter(fmt)
        h.setLevel(level)

    listener = logging.handlers.QueueListener(q, *handlers)
    qh = logging.handlers.QueueHandler(q)
    root.handlers = [qh]
    listener.start()
    return listener
