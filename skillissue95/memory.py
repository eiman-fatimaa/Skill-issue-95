from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FileRecord:
    name: str
    original_name: str
    trust: float = 0.0
    attempts: int = 0
    history: list[str] = field(default_factory=list)
    hidden: bool = False


@dataclass
class GlobalMood:
    value: float = 0.0

    def adjust(self, delta: float) -> None:
        self.value = max(-1.0, min(1.0, self.value + delta))


class FileMemory:
    def __init__(self) -> None:
        self.records: dict[str, FileRecord] = {}
        self.mood = GlobalMood()

    def get(self, original_name: str, current_name: str | None = None) -> FileRecord:
        if original_name not in self.records:
            name = current_name or original_name
            self.records[original_name] = FileRecord(
                name=name,
                original_name=original_name,
            )
        record = self.records[original_name]
        if current_name:
            record.name = current_name
        return record

    def rename(self, original_name: str, name: str) -> None:
        self.get(original_name).name = name

    def reset(self) -> None:
        self.records.clear()
        self.mood = GlobalMood()
