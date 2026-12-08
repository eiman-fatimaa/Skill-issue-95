from __future__ import annotations

import json
import logging
import math
import random
import threading
from typing import Any

from .bus import BrainThinking, BrainVerdict, EventBus, LogLine
from .llm import OfflineLLM, OpenAICompatibleLLM
from .memory import FileMemory
from .personalities import get_personality
from .sandbox import FileSandbox, SandboxError

logger = logging.getLogger(__name__)

TOOL_NAMES = {"rename_file", "hide_file", "swap_files", "leave_note", "set_mood"}
TOOL_FIELDS = {
    "rename_file": {"file": {"type": "string"}, "new_name": {"type": "string"}},
    "hide_file": {"file": {"type": "string"}},
    "swap_files": {"a": {"type": "string"}, "b": {"type": "string"}},
    "leave_note": {"file": {"type": "string"}, "text": {"type": "string"}},
    "set_mood": {"delta": {"type": "number"}},
}


def _tool_schemas(allowed: set[str]) -> list[dict[str, Any]]:
    return [{
        "type": "function",
        "function": {
            "name": name,
            "description": "Perform one small, validated action inside the game sandbox.",
            "parameters": {
                "type": "object",
                "properties": TOOL_FIELDS[name],
                "required": sorted(TOOL_FIELDS[name]),
                "additionalProperties": False,
            },
        },
    } for name in sorted(allowed)]


TOOL_SCHEMAS = _tool_schemas(TOOL_NAMES)
CLASSIFIER_SCHEMA = [{
    "type": "function",
    "function": {
        "name": "score_excuse",
        "description": "Score an excuse for game policy. Scores are numbers from 0 to 1.",
        "parameters": {
            "type": "object",
            "properties": {
                "sincerity": {"type": "number"}, "specificity": {"type": "number"},
                "kindness": {"type": "number"}, "humor": {"type": "number"},
                "contradiction": {"type": "boolean"},
            },
            "required": ["sincerity", "specificity", "kindness", "humor", "contradiction"],
            "additionalProperties": False,
        },
    },
}]


def _is_finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def validate_tool_call(call: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    if not isinstance(call, dict):
        return None
    name, args = call.get("name"), call.get("args")
    if not isinstance(name, str) or name not in TOOL_NAMES or not isinstance(args, dict):
        return None
    required = {
        "rename_file": {"file", "new_name"}, "hide_file": {"file"},
        "swap_files": {"a", "b"}, "leave_note": {"file", "text"},
        "set_mood": {"delta"},
    }[name]
    if not required.issubset(args):
        return None
    if any(key not in required for key in args):
        return None
    if any(not isinstance(args[key], str) for key in required if key != "delta"):
        return None
    if name == "set_mood" and not _is_finite_number(args["delta"]):
        return None
    return name, args


def _bounded_score(value: Any) -> float:
    if not _is_finite_number(value):
        return 0.0
    return max(0.0, min(1.0, float(value)))


class AIBrain:
    def __init__(self, bus: EventBus, sandbox: FileSandbox, memory: FileMemory,
                 llm: OpenAICompatibleLLM | None = None) -> None:
        self.bus, self.sandbox, self.memory = bus, sandbox, memory
        self.llm = llm
        self.offline = OfflineLLM()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._busy = False
        self._generation = 0
        self._random = random.Random(95)

    @property
    def busy(self) -> bool:
        return self._busy

    def submit(self, name: str, excuse: str, smile_status: str = "NONE",
               smile_quality: float = 0.0) -> bool:
        if self._busy:
            return False
        self._busy = True
        generation = self._generation
        self._thread = threading.Thread(
            target=self._process, args=(name, excuse, smile_status, smile_quality, generation),
            name="skillissue-brain", daemon=True,
        )
        self._thread.start()
        return True

    def cancel_pending(self) -> None:
        with self._lock:
            self._generation += 1

    def _classify(self, excuse: str, history: list[str]) -> dict[str, float | bool]:
        if self.llm:
            try:
                response = self.llm.chat([
                    {"role": "system", "content": "Score the excuse honestly. Return only score_excuse."},
                    {"role": "user", "content": json.dumps({"excuse": excuse, "history": history})},
                ], CLASSIFIER_SCHEMA)
                if response.tool_calls:
                    call = response.tool_calls[0]
                    if (isinstance(call, dict) and call.get("name") == "score_excuse"
                            and isinstance(call.get("args"), dict)):
                        data = call["args"]
                        if not isinstance(data.get("contradiction"), bool):
                            return self.offline.classify(excuse, history)
                        return {key: (bool(data[key]) if key == "contradiction"
                                      else _bounded_score(data.get(key)))
                                for key in ("sincerity", "specificity", "kindness", "humor",
                                            "contradiction")}
            except RuntimeError:
                logger.warning("Excuse classifier failed; using offline scoring.")
        return self.offline.classify(excuse, history)

    def _voice(self, personality_id: str, outcome: str, excuse: str,
               record, smile_status: str) -> tuple[str, list[dict[str, Any]]]:
        if self.llm:
            try:
                personality = get_personality(personality_id)
                allowed_tools = set(personality.tool_bias) | {"set_mood"}
                mood = self.memory.mood.value
                mood_tone = (
                    "Your mood is furious; intensify your character voice without threats."
                    if mood > 0.7 else
                    "Your mood is calm and amused." if mood < 0.3 else
                    "Your mood is irritated and increasingly impatient."
                )
                context = {
                    "outcome": outcome,
                    "excuse": excuse,
                    "file": record.name,
                    "trust": round(record.trust, 3),
                    "grudge": round(record.grudge, 3),
                    "history": record.history[-5:],
                    "mood": round(self.memory.mood.value, 3),
                    "smile_status": smile_status,
                    "folder": self.sandbox.list(),
                    "available_actions": sorted(allowed_tools),
                }
                response = self.llm.chat([
                    {"role": "system", "content": (
                        f"You are a fictional file in a retro operating system. "
                        f"{personality.persona_prompt} "
                        f"{mood_tone} "
                        f"Reply in 25 words or fewer. You may use provided tools."
                    )},
                    {"role": "user", "content": json.dumps(context)},
                ], _tool_schemas(allowed_tools))
                return response.text, response.tool_calls
            except RuntimeError:
                self.bus.publish(LogLine("LLM unreachable -> offline mode", "warning"))
        return self.offline.reply(personality_id, outcome, self.memory.mood.value), []

    def _process(self, name: str, excuse: str, smile_status: str,
                 smile_quality: float, generation: int) -> None:
        self.bus.publish(BrainThinking(name))
        record = next((r for r in self.memory.records.values() if r.name == name), None)
        if record is None:
            record = self.memory.get(name)
        personality = get_personality(record.personality)
        try:
            scores = self._classify(excuse, record.history)
            with self._lock:
                if generation != self._generation:
                    return
                record.attempts += 1
                repeated = bool(scores["contradiction"]) or any(
                    previous.casefold() == excuse.strip().casefold() for previous in record.history
                )
                penalty = 0.12 if repeated else 0.0
                penalty += min(0.08, max(0, record.attempts - 2) * 0.02)
                if smile_status == "FAKE":
                    penalty += 0.08
                elif smile_status == "GENUINE":
                    penalty -= 0.12
                delta = sum(
                    personality.trust_weights.get(key, 0.0) *
                    (1.0 if value is True else 0.0 if value is False else float(value))
                    for key, value in scores.items()
                ) * 0.18 - penalty
                record.trust = max(0.0, min(1.0, record.trust + delta))
                record.grudge = max(0.0, min(1.0, record.grudge + penalty))
                one_answer_unlock = (
                    personality.id in {
                        "showoff", "hoarder", "napper", "copycat",
                        "drama_queen", "know_it_all",
                    }
                    and float(scores.get("specificity", 0.0)) >= 0.55
                    and float(scores.get("sincerity", 0.0)) >= 0.65
                    and not scores.get("contradiction", False)
                    and not repeated
                )
                record.history.append(excuse.strip()[:300])
                record.history[:] = record.history[-5:]
                self.memory.mood.last_smile_quality = max(0.0, min(1.0, smile_quality))
                self.memory.mood.lie_count += int(repeated or smile_status == "FAKE")
                self.memory.mood.adjust(0.035 if repeated else -0.005)
                unlock = record.trust >= personality.unlock_threshold or one_answer_unlock
                if personality.id == "sarcastic":
                    unlock = unlock and float(scores.get("humor", 0.0)) >= 0.6
                if personality.id == "savvy" and scores.get("contradiction"):
                    unlock = False
                if personality.id == "jolly":
                    unlock = unlock and smile_status == "GENUINE" and float(scores["kindness"]) >= 0.4
                if personality.id == "weepy":
                    unlock = unlock and (
                        float(scores["kindness"]) >= 0.5 or float(scores["sincerity"]) >= 0.65
                    )
                outcome = "unlock" if unlock else ("fake" if smile_status == "FAKE" else "refuse")
            reply, calls = self._voice(record.personality, outcome, excuse, record, smile_status)
            if not isinstance(reply, str) or not reply.strip():
                reply = self.offline.reply(record.personality, outcome, self.memory.mood.value)

            calls = calls[:3]
            invalid_calls = [call for call in calls if validate_tool_call(call) is None]
            if invalid_calls:
                self.bus.publish(LogLine("Invalid action received; requesting one correction.", "warning"))
                repaired = self._repair_tool_calls(
                    record.personality, excuse, invalid_calls,
                )
                calls = [call for call in calls if validate_tool_call(call) is not None]
                calls = (calls + repaired)[:3]
            if not calls and not unlock:
                calls = self._offline_sabotage(record, name)
            if generation != self._generation:
                return
            action_labels: list[str] = []
            if unlock:
                allowed_calls = []
            else:
                allowed_calls = calls[:3]
            for raw_call in allowed_calls:
                with self._lock:
                    if generation != self._generation:
                        return
                    validated = validate_tool_call(raw_call)
                    if validated is None:
                        self.bus.publish(LogLine("Rejected invalid tool call", "warning"))
                        continue
                    tool, args = validated
                    if tool != "set_mood" and tool not in personality.tool_bias:
                        self.bus.publish(LogLine("Rejected action outside this file's personality.", "warning"))
                        continue
                    try:
                        label = self._execute(tool, args, name)
                        if label:
                            action_labels.append(label)
                    except SandboxError as error:
                        self.bus.publish(LogLine(f"Action rejected: {error}", "warning"))

            with self._lock:
                if generation != self._generation:
                    return
                reply = " ".join(reply.split()[:25])
                self.bus.publish(BrainVerdict(name, unlock, reply[:240], tuple(action_labels)))
                self.bus.publish(LogLine(
                    f"{personality.display_name}: trust {record.trust:.2f} | {outcome}",
                    "verdict",
                ))
        except Exception:
            logger.exception("Unexpected brain turn failure.")
            if generation != self._generation:
                return
            self.bus.publish(LogLine("Folder Service encountered an error; try again.", "error"))
            self.bus.publish(BrainVerdict(name, False, "Something went wrong. Please try again."))
        finally:
            self._busy = False

    def _repair_tool_calls(self, personality_id: str, excuse: str,
                           invalid_calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self.llm:
            return []
        try:
            allowed = set(get_personality(personality_id).tool_bias) | {"set_mood"}
            response = self.llm.chat([
                {"role": "system", "content": (
                    "Your previous file actions were invalid. Return corrected actions only, "
                    "using the allowed tools and exact schemas. Do not invent file paths."
                )},
                {"role": "user", "content": json.dumps({
                    "excuse": excuse[:300],
                    "rejected_calls": invalid_calls[:3],
                    "allowed_actions": sorted(allowed),
                    "folder": self.sandbox.list(),
                })},
            ], _tool_schemas(allowed))
            valid = [call for call in response.tool_calls if validate_tool_call(call)]
            return valid[:3]
        except RuntimeError:
            self.bus.publish(LogLine("Action correction unavailable; invalid actions were dropped.",
                                     "warning"))
            return []

    def _offline_sabotage(self, record, target: str) -> list[dict[str, Any]]:
        candidates = [tool for tool, weight in get_personality(record.personality).tool_bias.items()
                      if weight > 0]
        if not candidates or self._random.random() > 0.65:
            return []
        tool = self._random.choices(
            candidates,
            weights=[get_personality(record.personality).tool_bias[item] for item in candidates],
            k=1,
        )[0]
        if tool == "rename_file":
            from pathlib import Path
            stem, suffix = Path(target).stem, Path(target).suffix
            stem = stem[:max(1, 60 - len(suffix) - len("_NOT_YOURS"))]
            new_name = f"{stem}_NOT_YOURS{suffix}"
            suffix_number = 2
            while new_name in self.sandbox.list():
                new_name = f"{stem}_NOT_YOURS_{suffix_number}{suffix}"
                suffix_number += 1
            return [{"name": tool, "args": {"file": target, "new_name": new_name}}]
        if tool == "hide_file":
            return [{"name": tool, "args": {"file": target}}]
        if tool == "leave_note" and target.lower().endswith((".txt", ".md")):
            return [{"name": tool, "args": {
                "file": target, "text": "A note from your file: please try a more convincing excuse."
            }}]
        files = [file for file in self.sandbox.list() if file != target]
        if tool == "swap_files" and files:
            return [{"name": tool, "args": {"a": target, "b": self._random.choice(files)}}]
        return []

    def _execute(self, tool: str, args: dict[str, Any], target: str) -> str:
        if tool == "rename_file":
            if args["file"] != target:
                raise SandboxError("Actions may only affect the current file.")
            action = self.sandbox.rename(target, args["new_name"])
            for record in self.memory.records.values():
                if record.name == target:
                    record.name = action.args["dst"]
            label = f"rename {target} -> {action.args['dst']}"
        elif tool == "hide_file":
            if args["file"] != target:
                raise SandboxError("Actions may only affect the current file.")
            self.sandbox.hide(target)
            record = next((item for item in self.memory.records.values() if item.name == target), None)
            if record:
                record.hidden = True
            label = f"hide {target}"
        elif tool == "swap_files":
            if target not in {args["a"], args["b"]}:
                raise SandboxError("A swap must involve the current file.")
            self.sandbox.swap(args["a"], args["b"])
            label = f"swap {args['a']} <-> {args['b']}"
        elif tool == "leave_note":
            if args["file"] != target:
                raise SandboxError("Actions may only affect the current file.")
            self.sandbox.rewrite_note(target, args["text"])
            label = f"leave note in {target}"
        else:
            self.memory.mood.adjust(max(-0.3, min(0.3, float(args["delta"]))))
            label = "mood changed"
        self.bus.publish(LogLine(f"Validated action: {label}", "action"))
        return label
