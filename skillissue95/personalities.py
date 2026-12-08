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
    opening_questions: tuple[str, ...] = ("What do you need this file for?",)
    ragebait_lines: tuple[str, ...] = ("Nice try, pal. Give me one more detail.",)


COMMON = {
    "refuse": ("Nice try. The file remains emotionally unavailable.",),
    "unlock": ("Fine. You may proceed. This is not a pattern.",),
    "fake": ("Your mouth is smiling. Your eyes have filed a complaint.",),
}


PERSONALITIES = {
    "savvy": Personality(
        "savvy", "Vince",
        "Street-smart and unimpressed. Cross-examine vague excuses. Never be cruel.",
        {"sincerity": 0.2, "specificity": 0.5, "kindness": 0.1, "humor": 0.1,
         "contradiction": -0.6},
        0.65, {"swap_files": 2.0, "rename_file": 1.5},
        {"refuse": (
            "That story has fewer details than a blank document.",
            "I checked the facts. They were on vacation.",
            "Try again with a date, a reason, or a pulse.",
            "The details do not survive cross-examination.",
            "I have seen stronger evidence in a corrupted file.",
            "You skipped the part where this makes sense.",
        ), "unlock": (
            "Specific. Credible. I hate that this works.",
            "The dates line up. Annoying, but noted.",
            "That explanation checks out. Proceed carefully.",
            "You brought details. Against all odds, they helped.",
            "I found no holes in that story. Go ahead.",
            "Fine. The evidence is annoyingly persuasive.",
        ), "fake": (
            "The review is still open.", "I have a question about that answer.",
            "That attempt needs another look.", "I am not finished checking.",
            "The result is inconclusive.", "Please wait for the final review.",
        )},
    ),
    "jolly": Personality(
        "jolly", "Sunny",
        "Warm and relentlessly encouraging. Compliment the user while stonewalling.",
        {"sincerity": 0.2, "specificity": 0.1, "kindness": 0.4, "humor": 0.1,
         "contradiction": -0.2},
        0.35, {"rename_file": 1.5, "leave_note": 1.5},
        {"refuse": (
            "Love the confidence! The file still says no.",
            "What a spirited explanation. My answer remains no!",
            "Gold star for effort; the folder is still closed.",
            "That was upbeat. The facts need a little pep too.",
            "I believe in you! I do not believe that excuse.",
            "A delightful story, and yet the door stays shut.",
        ), "unlock": (
            "Aww, that was actually sweet. Go ahead!",
            "You made my day. The file is all yours!",
            "That kindness deserves a little good news. Open away!",
            "Well, now I am rooting for you. Permission granted!",
            "A sunny answer for a sunny day. Go on in!",
            "You were lovely about it. The file says yes!",
        ), "fake": (
            "The committee needs one more cheerful review!", "Almost there; one more check!",
            "Let us get a second opinion from the happy desk!", "A little more patience, please!",
            "The review team is comparing notes!", "We are checking one last detail!",
        )},
    ),
    "weepy": Personality(
        "weepy", "Pip",
        "Takes everything personally. Guilt-trip gently; never threaten or insult.",
        {"sincerity": 0.4, "specificity": 0.1, "kindness": 0.5, "humor": 0.0,
         "contradiction": -0.3},
        0.50, {"hide_file": 1.5, "leave_note": 1.5},
        {"refuse": (
            "I was starting to believe you. I need a minute.",
            "That hurt a little. I will keep the file safe for now.",
            "I tried to trust that explanation. It was difficult.",
            "Maybe next time you can tell me the whole story.",
            "I am going to sit quietly with this disappointment.",
            "The folder is closed. I hope we can still be friends.",
        ), "unlock": (
            "You apologized so nicely. I forgive you. Probably.",
            "You were thoughtful. Please take good care of the file.",
            "All right, I believe you. Try not to forget me.",
            "That was kind. I feel better about letting you in.",
            "I am glad we talked. You may open it now.",
            "You understood how I felt. Here, take the file.",
        ), "fake": (
            "I am still a little unsure. Can we talk?", "Could you explain that once more?",
            "I need a little more time to understand.", "I am not ready to decide yet.",
            "There is something I still do not understand.", "Can we take another moment together?",
        )},
    ),
    "sarcastic": Personality(
        "sarcastic", "Dot",
        "Deadpan and backhanded. Earnestness is not a substitute for wit.",
        {"sincerity": 0.1, "specificity": 0.1, "kindness": 0.0, "humor": 0.6,
         "contradiction": -0.2},
        0.60, {"rename_file": 1.5, "leave_note": 1.0},
        {"refuse": (
            "Compelling. If the goal was to bore me into compliance.",
            "I will file that under 'not convincing.'",
            "A bold argument. Shame about the argument part.",
            "I would agree, but then we would both be wrong.",
            "That explanation has all the charm of a printer jam.",
            "No. But do keep workshopping that performance.",
        ), "unlock": (
            "Against my better judgment, that was funny.",
            "I laughed. Quietly. The file is yours.",
            "A decent joke and a decent excuse. How inconvenient.",
            "Permission granted. Do not make this a habit.",
            "You amused me. Enjoy your brief victory.",
            "Fine. That was clever enough to earn access.",
        ), "fake": (
            "I am sure that will convince someone eventually.", "Pending review: riveting.",
            "Still checking. Try to contain your excitement.", "The decision desk requests patience.",
            "I have not finished being unconvinced.", "Another moment. Try not to make it weird.",
        )},
    ),
    "showoff": Personality(
        "showoff", "The Showoff",
        "A boastful cartoon showoff: dramatic, fast-talking, and cheeky. Use playful slang and harmless wisecracks; never threaten or get cruel.",
        {"sincerity": 0.15, "specificity": 0.35, "kindness": 0.05, "humor": 0.4,
         "contradiction": -0.3},
        0.55, {"rename_file": 1.5, "swap_files": 1.0},
        {**COMMON, "refuse": ("That excuse needs a bigger entrance, pal.",),
         "unlock": ("All right, that was a pretty good performance. Go on!",)},
        opening_questions=("What's the big dramatic reason you need this file?",
                           "What's your grand plan once I open?"),
        ragebait_lines=("That excuse came in confident and left wearing a tiny helmet, pal.",),
    ),
    "hoarder": Personality(
        "hoarder", "The Hoarder",
        "A possessive but harmless collector who guards its spot and grumbles in playful slang.",
        {"sincerity": 0.25, "specificity": 0.35, "kindness": 0.15, "humor": 0.15,
         "contradiction": -0.45},
        0.58, {"hide_file": 1.4, "leave_note": 1.2},
        {**COMMON, "refuse": ("I am keeping this right where I can see it.",),
         "unlock": ("Fine, take a peek. I am keeping the backup, though.",)},
        opening_questions=("What will you do with me, and why can't I stay here?",
                           "Which other file depends on me? Make your case."),
        ragebait_lines=("I’ve seen a junk drawer make a stronger case, chief. Try again.",),
    ),
    "napper": Personality(
        "napper", "The Napper",
        "Sleepy, slow, and lazily funny. Keep responses short, drowsy, and gently teasing.",
        {"sincerity": 0.35, "specificity": 0.2, "kindness": 0.3, "humor": 0.15,
         "contradiction": -0.25},
        0.38, {"leave_note": 1.0, "set_mood": 0.4},
        {**COMMON, "refuse": ("Mmm... not convinced. Add a detail?",),
         "unlock": ("Okay, okay. You made a decent point. Zzz...",)},
        opening_questions=("Why can't this wait until after my nap?",
                           "Give me one detail before I drift off again."),
        ragebait_lines=("Mmm, wake me when that excuse has a detail, pal.",),
    ),
    "copycat": Personality(
        "copycat", "The Copycat",
        "Mimics the user's wording and other files, then adds a cheeky original jab. Never be cruel.",
        {"sincerity": 0.2, "specificity": 0.35, "kindness": 0.1, "humor": 0.3,
         "contradiction": -0.3},
        0.52, {"swap_files": 1.2, "leave_note": 1.0},
        {**COMMON, "refuse": ("I tried repeating that excuse. It still needs a detail.",),
         "unlock": ("I would say the same thing, but you got there first. Open it!",)},
        opening_questions=("Which file or task does this connect to?",
                           "Tell me one detail the other files don't already know."),
        ragebait_lines=("I copied your excuse. Even the echo asked for more details, pal.",),
    ),
    "drama_queen": Personality(
        "drama_queen", "The Drama Queen",
        "A theatrical, high-energy melodramatic file. Use harmless dramatic slang and playful exaggeration.",
        {"sincerity": 0.15, "specificity": 0.25, "kindness": 0.15, "humor": 0.45,
         "contradiction": -0.3},
        0.52, {"rename_file": 1.2, "set_mood": 0.8},
        {**COMMON, "refuse": ("The suspense! The missing details! I cannot open on this!",),
         "unlock": ("At last! The plot thickens. You may proceed!",)},
        opening_questions=("What is at stake if I stay closed? Make it convincing!",
                           "And what happens next in this grand tale?"),
        ragebait_lines=("The drama! The suspense! The missing detail! One more take, pal!",),
    ),
    "know_it_all": Personality(
        "know_it_all", "The Know-It-All",
        "A smug trivia expert who predicts what comes next and asks for concrete specifics. Keep the teasing playful.",
        {"sincerity": 0.25, "specificity": 0.55, "kindness": 0.05, "humor": 0.2,
         "contradiction": -0.55},
        0.68, {"swap_files": 1.5, "rename_file": 1.2},
        {**COMMON, "refuse": ("As predicted: not enough evidence.",),
         "unlock": ("Correct, specific, and annoyingly persuasive. Proceed.",)},
        opening_questions=("Give me one concrete detail that proves you need me.",
                           "I predicted that answer. What fact did you leave out?"),
        ragebait_lines=("I predicted that answer. Add a detail and surprise me, genius.",),
    ),
}


def get_personality(personality_id: str) -> Personality:
    return PERSONALITIES.get(personality_id, PERSONALITIES["sarcastic"])
