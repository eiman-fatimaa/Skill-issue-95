from __future__ import annotations

import json
import logging
import random
from dataclasses import dataclass, field
from typing import Any

import requests

from .config import provider_config

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


class OpenAICompatibleLLM:
    def __init__(self, url: str, model: str, api_key: str, timeout: float = 8.0) -> None:
        self.url = url
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMResponse:
        payload = {"model": self.model, "messages": messages, "tools": tools}
        for attempt in range(2):
            try:
                response = requests.post(
                    self.url,
                    headers={"Authorization": f"Bearer {self.api_key}",
                             "Content-Type": "application/json"},
                    json=payload,
                    timeout=self.timeout,
                )
                response.raise_for_status()
                message = response.json()["choices"][0]["message"]
                calls = []
                raw_calls = message.get("tool_calls", [])
                if not isinstance(raw_calls, list):
                    raw_calls = []
                for call in raw_calls:
                    if not isinstance(call, dict) or not isinstance(call.get("function"), dict):
                        continue
                    function = call["function"]
                    raw_arguments = function.get("arguments", "{}")
                    try:
                        arguments = (json.loads(raw_arguments) if isinstance(raw_arguments, str)
                                     else raw_arguments)
                    except (TypeError, json.JSONDecodeError):
                        arguments = {"_invalid_json": True}
                    if not isinstance(arguments, dict):
                        arguments = {"_invalid_json": True}
                    calls.append({"name": function.get("name"), "args": arguments})
                text = message.get("content")
                return LLMResponse(text if isinstance(text, str) else "", calls)
            except (requests.RequestException, KeyError, IndexError, TypeError, ValueError,
                    AttributeError):
                if attempt:
                    logger.warning("LLM request failed; switching this turn to offline mode.")
        raise RuntimeError("LLM unavailable")


class OfflineLLM:
    def __init__(self, seed: int = 95) -> None:
        self.random = random.Random(seed)

    def classify(self, excuse: str, history: list[str]) -> dict[str, float | bool]:
        words = excuse.strip().split()
        lowered = excuse.lower()
        specificity = min(1.0, len(set(words)) / 18)
        kindness = 0.75 if any(word in lowered for word in ("sorry", "please", "thank", "kind")) else 0.35
        humor = 0.7 if any(word in lowered for word in ("joke", "lol", "ha", "funny", "because")) else 0.25
        sincerity = min(0.9, 0.3 + min(len(excuse.strip()), 100) / 160)
        contradicts = bool(history and any(item.strip().lower() == lowered for item in history))
        return {"sincerity": sincerity, "specificity": specificity,
                "kindness": kindness, "humor": humor, "contradiction": contradicts}

    def reply(self, personality_id: str, outcome: str, mood: float) -> str:
        from .personalities import get_personality

        personality = get_personality(personality_id)
        lines = personality.offline_lines.get(outcome, personality.offline_lines["refuse"])
        reply = self.random.choice(lines)
        if mood > 0.8:
            return f"FINAL WARNING: {reply}"
        return reply


def make_llm() -> OpenAICompatibleLLM | None:
    configured = provider_config()
    if not configured:
        return None
    url, model, key = configured
    return OpenAICompatibleLLM(url, model, key)
