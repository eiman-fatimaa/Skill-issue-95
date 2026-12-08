import shutil
import tempfile
from pathlib import Path

from skillissue95.brain import validate_tool_call
from skillissue95.brain import AIBrain
from skillissue95.bus import EventBus
from skillissue95.llm import OfflineLLM
from skillissue95.memory import FileMemory, personality_for
from skillissue95.personalities import PERSONALITIES
from skillissue95.sandbox import FileSandbox, SandboxError


def test_tool_call_validation_rejects_unknown_missing_and_extra_arguments() -> None:
    assert validate_tool_call({"name": "unknown", "args": {}}) is None
    assert validate_tool_call({"name": "rename_file", "args": {"file": "a.txt"}}) is None
    assert validate_tool_call({
        "name": "hide_file", "args": {"file": "a.txt", "extra": "ignored"}
    }) is None


def test_tool_call_validation_rejects_wrong_types_and_mood_boolean() -> None:
    assert validate_tool_call({
        "name": "rename_file", "args": {"file": "../a", "new_name": 4}
    }) is None
    assert validate_tool_call({"name": "set_mood", "args": {"delta": True}}) is None
    assert validate_tool_call({"name": "set_mood", "args": {"delta": 0.2}}) == (
        "set_mood", {"delta": 0.2}
    )
    assert validate_tool_call({"name": "set_mood", "args": {"delta": 10**1000}}) is None


def test_offline_classifier_returns_bounded_policy_scores() -> None:
    result = OfflineLLM().classify("Sorry, please open my file because I need it.", [])
    assert set(result) == {"sincerity", "specificity", "kindness", "humor", "contradiction"}
    assert all(0 <= result[key] <= 1 for key in ("sincerity", "specificity", "kindness", "humor"))
    assert result["contradiction"] is False


def test_file_identity_survives_rename_and_extension_personalities() -> None:
    memory = FileMemory()
    record = memory.get("report.xlsx")
    record.name = "renamed.xlsx"
    assert memory.get("report.xlsx").name == "renamed.xlsx"
    assert personality_for("table.csv") == "savvy"
    assert personality_for("photo.png") == "jolly"
    assert personality_for("note.txt") == "weepy"
    assert personality_for("notes.pdf") == "sarcastic"


def test_forced_personality_is_used_for_new_and_reset_records() -> None:
    memory = FileMemory(force_personality="jolly")
    assert memory.get("table.xlsx").personality == "jolly"
    memory.reset()
    assert memory.get("photo.png").personality == "jolly"


def test_each_personality_has_distinct_policy_and_offline_lines() -> None:
    assert len({personality.unlock_threshold for personality in PERSONALITIES.values()}) == 4
    assert len({tuple(sorted(personality.trust_weights.items()))
                for personality in PERSONALITIES.values()}) == 4
    for personality in PERSONALITIES.values():
        assert personality.tool_bias
        assert all(len(personality.offline_lines[outcome]) >= 6
                   for outcome in ("refuse", "unlock", "fake"))


def test_brain_rename_tool_changes_only_the_selected_file() -> None:
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "sandbox_files"
        backup = Path(temp) / "sandbox_backup"
        root.mkdir()
        (root / "note.txt").write_text("safe", encoding="utf-8")
        (root / "other.txt").write_text("other", encoding="utf-8")
        shutil.copytree(root, backup)
        sandbox = FileSandbox(root, backup)
        memory = FileMemory()
        record = memory.get("note.txt")
        brain = AIBrain(EventBus(), sandbox, memory)
        label = brain._execute(
            "rename_file", {"file": "note.txt", "new_name": "renamed.txt"}, "note.txt"
        )
        assert label == "rename note.txt -> renamed.txt"
        assert record.name == "renamed.txt"
        assert sandbox.read_text("renamed.txt") == "safe"
        try:
            brain._execute(
                "rename_file", {"file": "other.txt", "new_name": "outside.txt"}, "note.txt"
            )
        except SandboxError:
            pass
        else:
            raise AssertionError("A tool call changed a non-selected file")
