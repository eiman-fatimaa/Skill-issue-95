from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class FileRecord:
    name: str
    original_name: str
    trust: float = 0.5
    grudge: float = 0.0
    attempts: int = 0
    history: list[str] = field(default_factory=list)
    hidden: bool = False
    personality: str = "sarcastic"


@dataclass
class GlobalMood:
    value: float = 0.0
    lie_count: int = 0
    last_smile_quality: float = 0.0

    def adjust(self, delta: float) -> None:
        self.value = max(-1.0, min(1.0, self.value + delta))


def personality_for(name: str, seed: int = 0) -> str:
    sample_personalities = {
        "vacation_photo.png": "showoff",
        "backup_archive.zip": "hoarder",
        "meeting_minutes.pdf": "napper",
        "project_readme.md": "copycat",
        "important_notes.txt": "drama_queen",
        "taxes_2026.xlsx": "know_it_all",
    }
    sample_personality = sample_personalities.get(Path(name).name.casefold())
    if sample_personality:
        return sample_personality
    extension = Path(name).suffix.lower()
    by_extension = {
        ".xlsx": "savvy", ".csv": "savvy",
        ".png": "jolly", ".zip": "jolly",
        ".txt": "weepy", ".docx": "weepy",
        ".pdf": "sarcastic", ".md": "sarcastic", ".py": "sarcastic",
    }
    if extension in by_extension:
        return by_extension[extension]
    choices = ("savvy", "jolly", "weepy", "sarcastic")
    return choices[seed % len(choices)]


class FileMemory:
    def __init__(self, force_personality: str | None = None) -> None:
        self.records: dict[str, FileRecord] = {}
        self.mood = GlobalMood()
        self.force_personality = force_personality

    def get(self, original_name: str, current_name: str | None = None) -> FileRecord:
        if original_name not in self.records:
            name = current_name or original_name
            self.records[original_name] = FileRecord(
                name=name,
                original_name=original_name,
                personality=self.force_personality or personality_for(original_name, len(self.records)),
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
