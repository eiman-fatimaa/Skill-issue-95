from __future__ import annotations

from dataclasses import dataclass, field
from queue import Empty, Queue
from typing import Any


@dataclass(frozen=True)
class SmileUpdate:
    score: float
    quality: float
    status: str


@dataclass(frozen=True)
class UserExcuse:
    file: str
    text: str


@dataclass(frozen=True)
class BrainThinking:
    file: str


@dataclass(frozen=True)
class BrainVerdict:
    file: str
    unlock: bool
    reply: str
    actions: tuple[str, ...] = ()


@dataclass(frozen=True)
class FileChanged:
    pass


@dataclass(frozen=True)
class Reset:
    pass


@dataclass(frozen=True)
class LogLine:
    text: str
    kind: str = "info"


@dataclass(frozen=True)
class CameraStatus:
    available: bool
    message: str
    state: str = "MISSING"


class EventBus:
    def __init__(self) -> None:
        self._queue: Queue[Any] = Queue()

    def publish(self, event: Any) -> None:
        self._queue.put(event)

    def drain(self, limit: int = 256) -> list[Any]:
        events = []
        for _ in range(limit):
            try:
                events.append(self._queue.get_nowait())
            except Empty:
                break
        return events
