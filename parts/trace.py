"""Records what each lookup did: timed steps in SQLite, and failures in logs/app.log.

Nothing here may hold a message, a card or a key.
"""

import json
import logging
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

from parts.store import Event

log = logging.getLogger("nuance")
log.addHandler(logging.NullHandler())  # keeps the scripts quiet when no log file is set up


class JsonLines(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {"time": self.formatTime(record), "level": record.levelname}
        return json.dumps({**line, "event": record.getMessage(), **getattr(record, "fields", {})})


def set_up_logging(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        folder / "app.log", maxBytes=1_000_000, backupCount=4, encoding="utf-8"
    )
    handler.setFormatter(JsonLines())
    for old in log.handlers[:]:
        log.removeHandler(old)
        old.close()
    log.addHandler(handler)
    log.setLevel(logging.WARNING)


class Trace:
    """Collects the steps of one lookup under one ID."""

    def __init__(self) -> None:
        self.id = uuid.uuid4().hex
        self.events: list[Event] = []
        self._start = time.perf_counter()

    @property
    def seconds(self) -> float:
        return time.perf_counter() - self._start

    def event(self, name: str, **fields) -> None:
        self.events.append(Event(trace_id=self.id, name=name, **fields))

    @contextmanager
    def span(self, name: str) -> Iterator[None]:
        start = time.perf_counter()
        result = "ok"
        try:
            yield
        except Exception as error:
            result = type(error).__name__
            raise
        finally:
            self.event(name, seconds=time.perf_counter() - start, result=result)

    def on_model_event(self, name: str, **fields) -> None:
        """Passed to LLMClient.ask."""
        if name == "model_started":
            why = fields.pop("why")
            if why != "first":
                self.event("retry" if why == "retry" else "fallback_used", result=why, **fields)
        else:
            self.event("model_call", **fields)

    def warn(self, name: str, **fields) -> None:
        log.warning(name, extra={"fields": {"trace_id": self.id, **fields}})
