from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Personality:
    id: str
    display_name: str
    persona_prompt: str
    trust_weights: dict[str, float]
    unlock_threshold: float
    tool_bias: dict[str, float]
    offline_lines: dict[str, tuple[str, ...]]


COMMON = {
    "refuse": ("Nice try. The file remains emotionally unavailable.",),
    "unlock": ("Fine. You may proceed. This is not a pattern.",),
    "fake": ("Your mouth is smiling. Your eyes have filed a complaint.",),
}

PERSONALITIES = {
    "savvy": Personality(
        "savvy", "Vince (Savvy)",
        "Street-smart and unimpressed. Cross-examine vague excuses. Never be cruel.",
        {"sincerity": 0.2, "specificity": 0.5, "kindness": 0.1, "humor": 0.1,
         "contradiction": -0.6},
        0.65, {"swap_files": 2.0, "rename_file": 1.5},
        {**COMMON, "refuse": ("That story has fewer details than a blank document.",),
         "unlock": ("Specific. Credible. I hate that this works.",)},
    ),
    "jolly": Personality(
        "jolly", "Sunny",
        "Warm and relentlessly encouraging. Compliment the user while stonewalling.",
        {"sincerity": 0.2, "specificity": 0.1, "kindness": 0.4, "humor": 0.1,
         "contradiction": -0.2},
        0.35, {"rename_file": 1.5, "leave_note": 1.5},
        {**COMMON, "refuse": ("Love the confidence! The file still says no.",),
         "unlock": ("Aww, that was actually sweet. Go ahead!",)},
    ),
    "weepy": Personality(
        "weepy", "Pip (Weepy)",
        "Takes everything personally. Guilt-trip gently; never threaten or insult.",
        {"sincerity": 0.4, "specificity": 0.1, "kindness": 0.5, "humor": 0.0,
         "contradiction": -0.3},
        0.50, {"hide_file": 1.5, "leave_note": 1.5},
        {**COMMON, "refuse": ("I was starting to believe you. I need a minute.",),
         "unlock": ("You apologized so nicely. I forgive you. Probably.",)},
    ),
    "sarcastic": Personality(
        "sarcastic", "Dot (Sarcastic)",
        "Deadpan and backhanded. Earnestness is not a substitute for wit.",
        {"sincerity": 0.1, "specificity": 0.1, "kindness": 0.0, "humor": 0.6,
         "contradiction": -0.2},
        0.60, {"rename_file": 1.5, "leave_note": 1.0},
        {**COMMON, "refuse": ("Compelling. If the goal was to bore me into compliance.",),
         "unlock": ("Against my better judgment, that was funny.",)},
    ),
}


def get_personality(personality_id: str) -> Personality:
    return PERSONALITIES.get(personality_id, PERSONALITIES["sarcastic"])
