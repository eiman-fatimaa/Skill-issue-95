from __future__ import annotations

from dataclasses import dataclass
from queue import Empty, Queue
from typing import Any


@dataclass(frozen=True)
class SmileUpdate:
    score: float
    quality: float
    status: str


@dataclass(frozen=True)
class BrainThinking:
    file: str
    request_id: int = 0


@dataclass(frozen=True)
class BrainTurnResult:
    file: str
    request_id: int
    turn_number: int
    total_turns: int
    final: bool
    unlock: bool
    reply: str
    scores: dict[str, float]
    trust_change: float
    trust: float
    provider: str
    model: str
    actions: tuple[str, ...] = ()


@dataclass(frozen=True)
class BrainFailure:
    file: str
    message: str
    request_id: int = 0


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
