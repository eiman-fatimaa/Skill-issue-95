from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path

from .bus import BrainFailure, BrainThinking, BrainTurnResult, EventBus, LogLine
from .config import LLM_PROVIDER, MAX_CONVERSATION_TURNS, OPEN_TRUST_THRESHOLD
from .llm import OfflineLLM, OpenAICompatibleLLM, format_reply
from .memory import FileMemory
from .sandbox import FileSandbox

logger = logging.getLogger(__name__)

CATEGORIES = ("polite", "begging", "praise", "rude", "plain")
TRUST_DELTAS = {"polite": 0.15, "begging": 0.25, "praise": 0.25, "rude": -0.10}
POLITE_TERMS = ("please", "pls", "thanks", "thank you", "thankyou")
BEGGING_TERMS = (
    "beg", "begging", "pleading", "desperate", "desperately", "please please",
    "i need this", "i really need", "need you",
)
PRAISE_TERMS = (
    "amazing", "best", "genius", "beautiful", "brilliant", "wonderful",
    "incredible", "fantastic", "great", "favorite", "favourite", "perfect",
    "awesome",
)
RUDE_TERMS = (
    "idiot", "stupid", "dumb", "jerk", "useless", "shut up", "you suck",
    "damn", "hell", "crap", "fuck", "shit", "bitch", "asshole", "i demand",
    "you have to", "you must", "open it now", "open this now", "open it already",
    "just open it", "do it now", "do it",
)


def _contains_term(text: str, term: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text) is not None


def classify_message(message: str, history: list[str] | None = None) -> dict[str, float]:
    normalized = message.casefold()
    scores = {category: 0.0 for category in CATEGORIES}
    if any(_contains_term(normalized, term) for term in RUDE_TERMS):
        scores["rude"] = 1.0
        return scores

    scores["polite"] = float(any(_contains_term(normalized, term) for term in POLITE_TERMS))
    scores["begging"] = float(any(_contains_term(normalized, term) for term in BEGGING_TERMS))
    praise = [term for term in PRAISE_TERMS if _contains_term(normalized, term)]
    if praise:
        repeated = any(
            _contains_term(previous.casefold(), term)
            for previous in history or []
            for term in praise
        )
        scores["praise"] = 0.5 if repeated else 1.0
    if not any(scores.values()):
        scores["plain"] = 1.0
    return scores


def _trust_delta(scores: dict[str, float]) -> float:
    if scores["rude"]:
        return TRUST_DELTAS["rude"] * scores["rude"]
    return sum(TRUST_DELTAS.get(category, 0.0) * score
               for category, score in scores.items())


def _mocking_filename(name: str, existing: set[str]) -> str:
    suffix = Path(name).suffix
    stem = Path(name).stem
    attempt = 1
    while True:
        marker = "_nice_try" if attempt == 1 else f"_nice_try_{attempt}"
        marker = marker[:max(1, 60 - len(suffix))]
        stem_room = max(0, 60 - len(suffix) - len(marker))
        candidate = f"{stem[:stem_room]}{marker}{suffix}"
        if candidate not in existing:
            return candidate
        attempt += 1


class AIBrain:
    def __init__(self, bus: EventBus, sandbox: FileSandbox, memory: FileMemory,
                 llm: OpenAICompatibleLLM | None = None) -> None:
        self.bus, self.sandbox, self.memory = bus, sandbox, memory
        self.llm = llm
        self.provider = LLM_PROVIDER if llm else "offline"
        self.model = llm.model if llm else "offline"
        self.offline = OfflineLLM()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._busy = False
        self._generation = 0

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._busy

    @property
    def request_id(self) -> int:
        with self._lock:
            return self._generation

    def submit(self, name: str, message: str, turn_number: int = 1,
               total_turns: int = MAX_CONVERSATION_TURNS,
               conversation_history: list[dict[str, str]] | None = None) -> bool:
        with self._lock:
            if self._busy:
                return False
            self._generation += 1
            generation = self._generation
            self._busy = True
            self._thread = threading.Thread(
                target=self._process,
                args=(name, message, generation, turn_number, total_turns,
                      list(conversation_history or [])),
                name="skillissue-brain", daemon=True,
            )
            thread = self._thread
        try:
            thread.start()
        except Exception:
            with self._lock:
                if generation == self._generation:
                    self._busy = False
            raise
        return True

    def cancel_pending(self) -> None:
        with self._lock:
            self._generation += 1
            self._busy = False

    def _voice(
        self, name: str, message: str, categories: dict[str, float], trust: float,
        outcome: str, turn_number: int, conversation_history: list[dict[str, str]],
    ) -> tuple[str, str, str]:
        if self.llm:
            context = {
                "file": name,
                "user_message": message,
                "categories": categories,
                "trust": round(trust, 3),
                "outcome": outcome,
                "turn": f"{turn_number}/{MAX_CONVERSATION_TURNS}",
                "recent_conversation": conversation_history[-12:],
            }
            prompt = (
                "You are one smug, sarcastic folder bouncer who enjoys guarding access. "
                "Roast the user's attempt, never the person. Do not use slurs, heavy profanity, "
                "or mock appearance, gender, religion, or nationality. Write 1-2 short sentences, "
                "no more than 25 words. The outcome is already decided by code: do not change it, "
                "promise a different outcome, or call tools. On rude or plain attempts, bait and "
                "taunt the weak case. As trust rises, use grudging teasing. On open, surrender smugly. "
                "On bored, refuse and mention the file's new mocking name. Return only the reply."
            )
            try:
                reply = self.llm.chat([
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": json.dumps(context)},
                ])
                reply = format_reply(reply)
                if reply:
                    return reply, self.provider, self.model
            except RuntimeError:
                self.bus.publish(LogLine(
                    "LLM reply unavailable; using the offline folder voice.", "warning",
                ))
        return self.offline.reply(categories, trust, outcome), "offline", "offline"

    def _process(
        self, name: str, message: str, generation: int, turn_number: int,
        total_turns: int, conversation_history: list[dict[str, str]],
    ) -> None:
        try:
            self.bus.publish(BrainThinking(name, generation))
            record = next((item for item in self.memory.records.values()
                           if item.name == name), None)
            if record is None:
                record = self.memory.get(name)
            categories = classify_message(message, record.history)
            trust_before = record.trust
            trust_delta = _trust_delta(categories)
            trust = max(0.0, min(1.0, trust_before + trust_delta))
            actual_trust_change = trust - trust_before
            if categories["begging"] > 0 or trust >= OPEN_TRUST_THRESHOLD:
                outcome = "open"
            elif turn_number >= total_turns:
                outcome = "bored"
            elif categories["rude"] or categories["plain"]:
                outcome = "refuse"
            else:
                outcome = "progress"
            final = outcome in {"open", "bored"}
            reply, provider, model = self._voice(
                record.name, message, categories, trust, outcome,
                turn_number, conversation_history,
            )
            if not reply:
                reply = self.offline.reply(categories, trust, outcome)
                provider, model = "offline", "offline"

            action_labels: list[str] = []
            with self._lock:
                if generation != self._generation:
                    return
                if outcome == "bored":
                    new_name = _mocking_filename(record.name, set(self.sandbox.list()))
                    action = self.sandbox.rename(record.name, new_name)
                    record.name = action.args["dst"]
                    action_labels.append(f"rename {name} -> {record.name}")
                record.trust = trust
                record.attempts += 1
                record.history.append(message.strip()[:300])
                record.history[:] = record.history[-MAX_CONVERSATION_TURNS:]
                self.memory.mood.adjust(0.035 if categories["rude"] else -0.005)
                self._busy = False
                self.bus.publish(BrainTurnResult(
                    file=name, request_id=generation, turn_number=turn_number,
                    total_turns=total_turns, final=final, unlock=outcome == "open",
                    reply=reply, scores=categories, trust_change=actual_trust_change,
                    trust=trust, provider=provider, model=model,
                    actions=tuple(action_labels),
                ))
                self.bus.publish(LogLine(
                    f"Folder: trust {trust:.2f} | {outcome}", "verdict",
                ))
        except Exception as error:
            logger.exception("Unexpected brain turn failure.")
            with self._lock:
                if generation == self._generation:
                    self.bus.publish(BrainFailure(
                        name, f"{type(error).__name__}: {error}", generation,
                    ))
        finally:
            with self._lock:
                if generation == self._generation:
                    self._busy = False

    def offline_timeout_reply(self, name: str) -> str:
        return format_reply(
            f"Still waiting, {name}? Even the loading bar is losing patience."
        )
