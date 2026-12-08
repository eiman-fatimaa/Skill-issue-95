from __future__ import annotations

import shutil
import time
from pathlib import Path

from skillissue95.brain import AIBrain, CATEGORIES, classify_message
from skillissue95.bus import BrainFailure, BrainTurnResult, EventBus
from skillissue95.config import MAX_CONVERSATION_TURNS, OPEN_TRUST_THRESHOLD
from skillissue95.memory import FileMemory
from skillissue95.sandbox import FileSandbox


def _make_brain(tmp_path: Path) -> tuple[AIBrain, EventBus, Path]:
    root = tmp_path / "sandbox_files"
    backup = tmp_path / "sandbox_backup"
    root.mkdir()
    (root / "note.txt").write_text("safe", encoding="utf-8")
    shutil.copytree(root, backup)
    bus = EventBus()
    brain = AIBrain(bus, FileSandbox(root, backup), FileMemory())
    brain.memory.get("note.txt", "note.txt")
    return brain, bus, root


def _wait_for_turn(bus: EventBus) -> BrainTurnResult:
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        for event in bus.drain():
            if isinstance(event, BrainTurnResult):
                return event
            if isinstance(event, BrainFailure):
                raise AssertionError(f"Conversation worker failed: {event.message}")
        time.sleep(0.005)
    raise AssertionError("The conversation worker did not publish its result.")


def _send(brain: AIBrain, bus: EventBus, message: str, turn: int) -> BrainTurnResult:
    name = brain.memory.records["note.txt"].name
    assert brain.submit(name, message, turn_number=turn)
    return _wait_for_turn(bus)


def test_classifier_scores_all_categories_and_halves_repeated_praise() -> None:
    first = classify_message("Please, you're amazing.")
    repeated = classify_message("Please, you're amazing.", ["You're amazing."])
    assert tuple(first) == CATEGORIES
    assert first["polite"] == first["praise"] == 1.0
    assert repeated["praise"] == 0.5
    assert all(0.0 <= score <= 1.0 for score in repeated.values())
    assert classify_message("Open it.")["plain"] == 1.0


def test_rude_message_is_refused_without_trust_gain(tmp_path: Path) -> None:
    brain, bus, root = _make_brain(tmp_path)
    result = _send(brain, bus, "You're useless. Open it.", 1)

    assert result.scores["rude"] == 1.0
    assert result.trust_change == 0.0
    assert result.trust == 0.0
    assert not result.unlock
    assert not result.final
    assert (root / "note.txt").exists()


def test_please_and_praise_open_within_three_turns(tmp_path: Path) -> None:
    brain, bus, _ = _make_brain(tmp_path)
    for turn in range(1, 4):
        result = _send(brain, bus, "Please, you're amazing.", turn)
        assert result.turn_number == turn
        if result.final:
            break

    assert result.unlock
    assert turn <= 3
    assert result.trust >= OPEN_TRUST_THRESHOLD


def test_begging_opens_within_three_turns(tmp_path: Path) -> None:
    brain, bus, _ = _make_brain(tmp_path)
    result = _send(brain, bus, "I'm begging you; I desperately need this.", 1)

    assert result.unlock
    assert result.turn_number == 1
    assert result.trust_change == 0.25


def test_six_plain_requests_refuse_and_rename_the_file(tmp_path: Path) -> None:
    brain, bus, root = _make_brain(tmp_path)
    for turn in range(1, MAX_CONVERSATION_TURNS + 1):
        result = _send(brain, bus, "Open it.", turn)

    assert result.final
    assert not result.unlock
    assert result.turn_number == MAX_CONVERSATION_TURNS
    assert result.actions == ("rename note.txt -> note_nice_try.txt",)
    assert not (root / "note.txt").exists()
    assert (root / "note_nice_try.txt").exists()


def test_offline_mode_uses_the_same_trust_and_unlock_rules(tmp_path: Path) -> None:
    brain, bus, _ = _make_brain(tmp_path)
    assert brain.llm is None

    for turn in range(1, 4):
        result = _send(brain, bus, "Please, you're amazing.", turn)
        assert result.provider == result.model == "offline"
        assert len(result.reply) <= 160
        assert len(result.reply.split()) <= 25
        if result.final:
            break

    assert result.unlock
    assert turn <= 3
