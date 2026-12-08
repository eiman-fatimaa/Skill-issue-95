from __future__ import annotations

import time
from typing import TYPE_CHECKING

from .bus import BrainFailure, BrainTurnResult
from .config import MAX_CONVERSATION_TURNS

if TYPE_CHECKING:
    from .brain import AIBrain


class InterrogationSession:
    timeout_seconds = 12.0
    speaker = "Folder"

    def __init__(self) -> None:
        self.state = "desktop"
        self.selected: str | None = None
        self.selected_key: str | None = None
        self.reply = ""
        self.error_message: str | None = None
        self.messages: list[tuple[str, str]] = []
        self.conversation_history: list[dict[str, str]] = []
        self.scroll_offset = 0
        self.turn_number = 1
        self.total_turns = MAX_CONVERSATION_TURNS
        self.trust = 0.0
        self.trust_change = 0.0
        self.last_result: BrainTurnResult | None = None
        self.abandoned = False
        self.waiting = False
        self.started_at: float | None = None
        self._request_name: str | None = None
        self._request_id: int | None = None

    def open(self, name: str, key: str, initial_trust: float = 0.0) -> str:
        self.state = "interrogate"
        self.selected = name
        self.selected_key = key
        self.turn_number = 1
        self.total_turns = MAX_CONVERSATION_TURNS
        self.trust = initial_trust
        self.trust_change = 0.0
        self.messages = []
        self.conversation_history = []
        self.scroll_offset = 0
        self.last_result = None
        self.abandoned = False
        self.reply = "What do you need me for? Make it convincing."
        self._add_message(self.speaker, self.reply)
        self.error_message = None
        return self.reply

    def submit(self, brain: AIBrain, message: str, now: float | None = None) -> bool:
        if self.state != "interrogate" or not self.selected:
            return False
        history = [
            {"role": "assistant" if speaker == self.speaker else "user",
             "content": text}
            for speaker, text in self.messages
        ][-12:]
        request_history = [*history, {"role": "user", "content": message}]
        if not brain.submit(
                self.selected, message, turn_number=self.turn_number,
                total_turns=self.total_turns, conversation_history=request_history):
            return False
        self._add_message("You", message)
        self.conversation_history = request_history[-12:]
        self.state = "thinking"
        self.waiting = True
        self.started_at = time.monotonic() if now is None else now
        self._request_name = self.selected
        self._request_id = brain.request_id
        self.error_message = None
        return True

    def handle_event(self, event: BrainTurnResult | BrainFailure) -> bool:
        if (not self.waiting or event.request_id != self._request_id
                or event.file != self._request_name):
            return False
        if isinstance(event, BrainFailure):
            self.error_message = event.message
            self.state = "error"
            self._add_message("System", event.message)
        else:
            self.last_result = event
            self.turn_number = event.turn_number
            self.total_turns = event.total_turns
            self.trust = event.trust
            self.trust_change = event.trust_change
            self.reply = event.reply
            self._add_message(self.speaker, event.reply)
            self.error_message = None
            if event.final:
                self.state = "desktop"
            else:
                self.turn_number += 1
                self.state = "interrogate"
        self._clear_request()
        if self.state in {"desktop", "error"}:
            self.selected = None
            self.selected_key = None
        return True

    def check_timeout(self, brain: AIBrain, now: float | None = None) -> str | None:
        if not self.waiting or self.started_at is None or self._request_name is None:
            return None
        current_time = time.monotonic() if now is None else now
        if current_time - self.started_at < self.timeout_seconds:
            return None
        brain.cancel_pending()
        reply = brain.offline_timeout_reply(self._request_name)
        self._add_message(self.speaker, reply)
        self.reply = reply
        self.state = "interrogate"
        self.error_message = None
        self._clear_request()
        return reply

    def close(self, brain: AIBrain) -> None:
        self.abandoned = self.state in {"interrogate", "thinking"}
        if self.waiting:
            brain.cancel_pending()
        self.state = "desktop"
        self.selected = None
        self.selected_key = None
        self.reply = ""
        self.error_message = None
        self._clear_request()

    @property
    def round_label(self) -> str:
        return f"Turn {self.turn_number}/{self.total_turns} | Trust {self.trust:.2f}"

    def scroll(self, amount: int) -> None:
        self.scroll_offset = max(0, self.scroll_offset + amount)

    def _add_message(self, speaker: str, text: str) -> None:
        self.messages.append((speaker, text))
        self.scroll_offset = 0

    def _clear_request(self) -> None:
        self.waiting = False
        self.started_at = None
        self._request_name = None
        self._request_id = None
