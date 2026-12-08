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

# Icon chase presets. The hard preset is tuned for 80-pixel icons.
DIFFICULTY_DEFAULT = "hard"
DIFFICULTY = {
    "easy": {
        "flee_radius": 130.0, "repulsion_strength": 300.0, "max_speed": 260.0,
        "damping": 0.92, "prediction_seconds": 0.12,
        "edge_avoidance_distance": 80.0, "edge_avoidance_force": 280.0,
        "cursor_speed_limit": 700.0, "cursor_still_distance": 3.0,
        "cursor_still_duration": 0.8, "still_force_multiplier": 0.3,
        "still_stamina_recovery": 0.5, "stamina_drain": 0.14,
        "stamina_recovery": 0.12, "stamina_floor": 0.02,
        "separation_padding": 6.0, "separation_force": 70.0,
        "mood_scale": 1.8, "mood_flock_threshold": 0.55,
        "flock_radius": 190.0, "flock_center_force": 0.025,
        "flock_velocity_force": 0.08, "bounce_damping": 0.7,
        "top_margin": 35.0, "bottom_margin": 100.0,
        "personality_force": {"savvy": 1.25, "jolly": 0.85, "weepy": 0.64, "sarcastic": 0.51},
        "personality_drain": {"savvy": 0.75, "jolly": 1.0, "weepy": 1.8, "sarcastic": 1.0},
        "personality_recovery": {"savvy": 1.0, "jolly": 1.0, "weepy": 0.75, "sarcastic": 1.0},
        "personality_seek": {"savvy": 0.0, "jolly": 18.0, "weepy": 0.0, "sarcastic": 0.0},
    },
    "normal": {
        "flee_radius": 170.0, "repulsion_strength": 520.0, "max_speed": 700.0,
        "damping": 0.96, "prediction_seconds": 0.18,
        "edge_avoidance_distance": 80.0, "edge_avoidance_force": 420.0,
        "cursor_speed_limit": 700.0, "cursor_still_distance": 3.0,
        "cursor_still_duration": 0.8, "still_force_multiplier": 0.3,
        "still_stamina_recovery": 0.5, "stamina_drain": 0.14,
        "stamina_recovery": 0.12, "stamina_floor": 0.02,
        "separation_padding": 6.0, "separation_force": 70.0,
        "mood_scale": 1.8, "mood_flock_threshold": 0.55,
        "flock_radius": 190.0, "flock_center_force": 0.025,
        "flock_velocity_force": 0.08, "bounce_damping": 0.7,
        "top_margin": 35.0, "bottom_margin": 100.0,
        "personality_force": {"savvy": 1.25, "jolly": 0.85, "weepy": 0.64, "sarcastic": 0.51},
        "personality_drain": {"savvy": 0.75, "jolly": 1.0, "weepy": 1.8, "sarcastic": 1.0},
        "personality_recovery": {"savvy": 1.0, "jolly": 1.0, "weepy": 0.75, "sarcastic": 1.0},
        "personality_seek": {"savvy": 0.0, "jolly": 18.0, "weepy": 0.0, "sarcastic": 0.0},
    },
    "hard": {
        "flee_radius": 220.0, "repulsion_strength": 720.0, "max_speed": 1400.0,
        "damping": 0.985, "prediction_seconds": 0.25,
        "edge_avoidance_distance": 80.0, "edge_avoidance_force": 600.0,
        "cursor_speed_limit": 1400.0, "cursor_still_distance": 3.0,
        "cursor_still_duration": 0.8, "still_force_multiplier": 0.3,
        "still_stamina_recovery": 0.5, "stamina_drain": 0.14,
        "stamina_recovery": 0.12, "stamina_floor": 0.02,
        "separation_padding": 6.0, "separation_force": 70.0,
        "mood_scale": 1.8, "mood_flock_threshold": 0.55,
        "flock_radius": 190.0, "flock_center_force": 0.025,
        "flock_velocity_force": 0.08, "bounce_damping": 0.7,
        "top_margin": 35.0, "bottom_margin": 100.0,
        "personality_force": {"savvy": 1.25, "jolly": 0.85, "weepy": 0.64, "sarcastic": 0.51},
        "personality_drain": {"savvy": 0.75, "jolly": 1.0, "weepy": 1.8, "sarcastic": 1.0},
        "personality_recovery": {"savvy": 1.0, "jolly": 1.0, "weepy": 0.75, "sarcastic": 1.0},
        "personality_seek": {"savvy": 0.0, "jolly": 18.0, "weepy": 0.0, "sarcastic": 0.0},
    },
}
for _settings in DIFFICULTY.values():
    _settings.update({
        "icon_radius": 40.0,
        "simulation_hz": 120.0,
        "frame_delta_cap": 0.1,
        "max_substeps": 12,
        "spatial_cell_size": 128.0,
        "icon_hitbox_extra": 34.0,
        "icon_hitbox_bottom_extra": 50.0,
        "icon_hitbox_top_extra": 2.0,
        "icon_hitbox_default_radius": 31.0,
        "icon_edge_x_extent": 74.0,
    })


def provider_config() -> tuple[str, str, str] | None:
    if LLM_PROVIDER not in PROVIDERS or not LLM_API_KEY:
        return None
    url, default_model = PROVIDERS[LLM_PROVIDER]
    return url, LLM_MODEL or default_model, LLM_API_KEY
