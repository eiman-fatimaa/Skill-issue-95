from __future__ import annotations

import os
from pathlib import Path

WIDTH = 1024
HEIGHT = 720
FPS = 60
TITLE = "Skill Issue 95"
ROOT = Path.cwd().resolve()
SANDBOX_PATH = ROOT / "sandbox_files"
BACKUP_PATH = ROOT / "sandbox_backup"

PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "llama-3.3-70b-versatile"),
    "gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "gemini-2.0-flash",
    ),
    "openai": ("https://api.openai.com/v1/chat/completions", "gpt-4o-mini"),
}

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "offline").strip().lower()
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", "0"))


def provider_config() -> tuple[str, str, str] | None:
    if LLM_PROVIDER not in PROVIDERS or not LLM_API_KEY:
        return None
    url, default_model = PROVIDERS[LLM_PROVIDER]
    return url, LLM_MODEL or default_model, LLM_API_KEY
