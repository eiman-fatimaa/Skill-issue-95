from __future__ import annotations

import logging
import re

import requests

from .config import provider_config

logger = logging.getLogger(__name__)


def format_reply(text: str) -> str:
    normalized = " ".join(text.split())
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    words: list[str] = []
    for sentence in sentences[:2]:
        for word in sentence.split():
            if len(words) == 25:
                return " ".join(words)[:160].rstrip()
            words.append(word)
    return " ".join(words)[:160].rstrip()


class OpenAICompatibleLLM:
    def __init__(self, url: str, model: str, api_key: str, timeout: float = 5.0) -> None:
        self.url = url
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def chat(self, messages: list[dict[str, str]]) -> str:
        payload = {"model": self.model, "messages": messages}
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
                content = response.json()["choices"][0]["message"]["content"]
                return content if isinstance(content, str) else ""
            except (requests.RequestException, KeyError, IndexError, TypeError, ValueError,
                    AttributeError) as error:
                if attempt:
                    status = getattr(getattr(error, "response", None), "status_code", None)
                    if status is not None:
                        logger.warning(
                            "LLM request failed after %d attempts (HTTP %s); "
                            "switching this turn to offline mode.",
                            attempt + 1, status,
                        )
                    else:
                        logger.warning(
                            "LLM request failed after %d attempts (%s); "
                            "switching this turn to offline mode.",
                            attempt + 1, type(error).__name__,
                        )
        raise RuntimeError("LLM unavailable")


class OfflineLLM:
    def reply(self, categories: dict[str, float], trust: float, outcome: str) -> str:
        if outcome == "open":
            text = "Fine, you can open it. Try not to look so triumphant."
        elif outcome == "bored":
            text = "Six turns, no case. I renamed the file; enjoy the upgrade."
        elif categories["rude"]:
            text = "Big demands, tiny case. Try earning a yes."
        elif categories["plain"]:
            text = '"Open it." Riveting. Did you rehearse that?'
        elif trust >= 0.35:
            text = "Hm. Keep going; I'm almost moved, which is inconvenient."
        elif categories["begging"]:
            text = "Begging already? Hm. Keep making your case."
        elif categories["praise"]:
            text = "Flattery. Predictable, but not entirely ineffective."
        else:
            text = "A please. The bar is underground, and somehow I noticed."
        return format_reply(text)


def make_llm() -> OpenAICompatibleLLM | None:
    configured = provider_config()
    if not configured:
        return None
    url, model, key = configured
    return OpenAICompatibleLLM(url, model, key)
