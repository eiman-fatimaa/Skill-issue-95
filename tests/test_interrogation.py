from __future__ import annotations

import shutil
import threading
import time

from skillissue95.brain import AIBrain, CATEGORIES
from skillissue95.bus import BrainFailure, BrainTurnResult, EventBus
from skillissue95.interrogation import InterrogationSession
from skillissue95.memory import FileMemory
from skillissue95.sandbox import FileSandbox


def _make_brain(tmp_path) -> tuple[AIBrain, EventBus]:
    root = tmp_path / "sandbox_files"
    backup = tmp_path / "sandbox_backup"
    root.mkdir()
    (root / "note.txt").write_text("safe", encoding="utf-8")
    shutil.copytree(root, backup)
    bus = EventBus()
    memory = FileMemory()
    memory.get("note.txt", "note.txt")
    return AIBrain(bus, FileSandbox(root, backup), memory), bus


def _wait_for_result(bus: EventBus) -> BrainTurnResult | BrainFailure:
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        for event in bus.drain():
            if isinstance(event, (BrainTurnResult, BrainFailure)):
                return event
        time.sleep(0.005)
    raise AssertionError("The conversation worker did not publish its result.")


def test_two_turn_session_tracks_single_folder_speaker_and_unlocks(tmp_path) -> None:
    brain, bus = _make_brain(tmp_path)
    session = InterrogationSession()
    assert session.open("note.txt", "note.txt").startswith("What do you need")

    for turn, message in enumerate(
        ("Please, you're amazing.", "Please, you're amazing."), 1,
    ):
        assert session.submit(brain, message, now=100.0 + turn)
        result = _wait_for_result(bus)
        assert isinstance(result, BrainTurnResult)
        assert session.handle_event(result)
        if turn == 1:
            assert session.state == "interrogate"
            assert session.round_label.startswith("Turn 2/6")
        else:
            assert result.unlock
            assert session.state == "desktop"

    assert [speaker for speaker, _ in session.messages].count("Folder") == 3
    assert [text for speaker, text in session.messages if speaker == "You"] == [
        "Please, you're amazing.", "Please, you're amazing.",
    ]


def test_one_begging_turn_unlocks_and_finishes_the_session(tmp_path) -> None:
    brain, bus = _make_brain(tmp_path)
    session = InterrogationSession()
    session.open("note.txt", "note.txt")

    assert session.submit(brain, "I'm begging you.", now=100.0)
    result = _wait_for_result(bus)

    assert isinstance(result, BrainTurnResult)
    assert result.final and result.unlock
    assert result.turn_number == 1
    assert session.handle_event(result)
    assert session.state == "desktop"


def test_worker_failure_is_reported_and_session_is_cleared(tmp_path) -> None:
    brain, bus = _make_brain(tmp_path)

    def fail_voice(*_args, **_kwargs):
        raise ValueError("worker boom")

    brain._voice = fail_voice
    session = InterrogationSession()
    session.open("note.txt", "note.txt")
    assert session.submit(brain, "Please.", now=100.0)
    failure = _wait_for_result(bus)

    assert isinstance(failure, BrainFailure)
    assert session.handle_event(failure)
    assert session.state == "error"
    assert session.error_message == "ValueError: worker boom"
    assert session.selected is None
    assert session.selected_key is None
    assert not session.waiting
    assert not brain.busy


def test_hung_reply_times_out_without_closing_conversation(tmp_path) -> None:
    brain, bus = _make_brain(tmp_path)
    started, release = threading.Event(), threading.Event()

    class HangingLLM:
        model = "test-model"

        def chat(self, _messages):
            started.set()
            release.wait()
            return "A late answer."

    brain.llm = HangingLLM()
    brain.provider = "test"
    session = InterrogationSession()
    session.open("note.txt", "note.txt")
    assert session.submit(brain, "Please, you're amazing.", now=100.0)
    assert started.wait(1.0)
    stale_request_id = brain.request_id

    try:
        timeout_at = 100.0 + session.timeout_seconds
        assert session.check_timeout(brain, now=timeout_at - 0.1) is None
        offline_reply = session.check_timeout(brain, now=timeout_at)
        assert offline_reply
        assert session.state == "interrogate"
        assert session.selected == "note.txt"
        assert session.reply == offline_reply
        assert session.messages[-1] == (session.speaker, offline_reply)
        assert not session.waiting
        assert not brain.busy
        assert not session.handle_event(BrainTurnResult(
            file="note.txt", request_id=stale_request_id, turn_number=1,
            total_turns=6, final=False, unlock=False, reply="late reply",
            scores={category: 0.0 for category in CATEGORIES}, trust_change=0.0,
            trust=0.0, provider="offline", model="offline",
        ))
    finally:
        release.set()
        if brain._thread is not None:
            brain._thread.join(timeout=1.0)


def test_close_marks_conversation_as_abandoned(tmp_path) -> None:
    brain, _ = _make_brain(tmp_path)
    session = InterrogationSession()
    session.open("note.txt", "note.txt")
    session.close(brain)
    assert session.abandoned
    assert session.state == "desktop"
