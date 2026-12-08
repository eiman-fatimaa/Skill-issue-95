# SKILL ISSUE 95: End-to-End Technical Plan

A fake retro desktop whose files run from your cursor, refuse to open unless you smile (and mean it), and gaslight you through an LLM that takes real actions on real files in a sandbox.

**Budget:** ~3.5 hours with personalities (cut list in Section 6 gets it back toward 2.5-3), plus buffer. **Stack:** Python 3.10+, Pygame, OpenCV, MediaPipe, any OpenAI-compatible LLM API (Groq / Gemini / OpenAI), offline fallback.

---

## 1. Goals and non-goals

**Goals**
- Looks like a real retro OS (Win98 gray by default), not a Pygame demo.
- Technical depth visible to judges: fake-smile detection, tool-calling LLM with validated actions, per-file memory and mood, undoable action log.
- Never crashes live: every external dependency (webcam, MediaPipe, network, LLM) has a fallback.
- Fun: escalation, personality, juice (shake, particles, sounds, BSOD).

**Non-goals**
- No real OS integration. All file actions are confined to `./sandbox_files/`.
- No local model hosting, no packaging/installer, no multiplayer.

---

## 2. Architecture

```
                 ┌──────────────────────── main thread (60 FPS) ───────────────────────┐
 input events ──▶│  Scene/Window Manager ─▶ Physics World ─▶ Renderer (+ FX layer)     │
                 │          ▲                    ▲                    │                │
                 └──────────┼────────────────────┼────────────────────┼────────────────┘
                            │ events             │ mood → params       ▼ screen
                      ┌─────┴──────┐       ┌─────┴──────┐
                      │  EventBus  │◀──────│ AI Brain   │  (worker thread, LLM + tool exec)
                      │ (queue.Queue)      │ Mood/Memory│
                      └─────▲──────┘       └─────▲──────┘
                            │                    │ file ops via ActionLog
                 ┌──────────┴─────┐       ┌──────┴────────┐
                 │ Vision thread  │       │  FileSandbox  │  (only module touching disk)
                 │ webcam+smile   │       │  + ActionLog  │
                 └────────────────┘       └───────────────┘
```

**Rules that keep it sound**
1. **Main thread owns rendering and Pygame state.** Workers never touch Pygame surfaces.
2. **Workers talk to main only through `EventBus`** (`queue.Queue`, drained once per frame). Events are small dataclasses.
3. **`FileSandbox` is the only module that touches disk.** Everything else asks it. It enforces path confinement and logs every operation.
4. **Every external dependency has a degraded mode** (see Section 11).

### Module layout

```
skillissue95/
  main.py                 # entry point, wires everything
  config.py               # constants + env/CLI flags
  bus.py                  # EventBus + event dataclasses
  sandbox.py              # FileSandbox, ActionLog, undo, reset
  vision.py               # camera thread, SmileDetector (MediaPipe / Haar)
  brain.py                # AIBrain: prompt build, LLM call, tool dispatch, fallback
  llm.py                  # provider abstraction (OpenAI-compatible) + OfflineLLM
  memory.py               # FileMemory, Mood model
  physics.py              # World, IconBody, spatial hash, forces
  ui/
    theme.py              # colors, bevel drawing, fonts
    widgets.py            # Window, Button, TextInput, Taskbar, Dialog
    desktop.py            # desktop scene, icons rendering, brain log panel
    fx.py                 # screen shake, particles, CRT scanlines, BSOD
  audio.py                # generated beeps + optional wav assets
  assets/                 # fonts, sounds (optional)
  sandbox_backup/         # pristine copy for reset (generated on first run)
  sandbox_files/          # live sandbox
```

---

## 3. Core data model

```python
@dataclass
class FileRecord:              # memory.py
    name: str                  # current name on disk
    original_name: str         # name at boot (identity key)
    trust: float = 0.5         # 0..1, rises on honesty, falls on lies/spam
    grudge: float = 0.0        # decays slowly; raised by insults/lies
    attempts: int = 0
    history: list[str]         # last N (excuse, verdict) pairs, capped at 5
    hidden: bool = False
    personality: str = "sarcastic"   # savvy | jolly | weepy | sarcastic (see 4.8)

@dataclass
class GlobalMood:              # memory.py
    value: float = 0.0         # -1 calm/amused .. +1 furious
    lie_count: int = 0
    last_smile_quality: float = 0.0
```

**Identity key = `original_name`.** Renames change `name` but never the key, so memory and sprites survive the AI's sabotage.

### Event types (`bus.py`)
`SmileUpdate(score, quality, genuine)`, `UserExcuse(file, text)`, `BrainThinking(file)`, `BrainVerdict(file, unlock, reply, actions)`, `FileChanged()`, `Reset()`, `LogLine(text, kind)`.

---

## 4. Module specs

### 4.1 `sandbox.py`: safe file operations + undo

- `ROOT = Path("sandbox_files").resolve()`. Every path goes through `_resolve(name)`: `p = (ROOT / name).resolve()`, then **reject unless `ROOT in p.parents`** and name has no separators, no leading dot, length ≤ 60.
- Operations: `rename(src, dst)`, `hide(name)` (move to `.lost_and_found/`), `restore(name)`, `swap(a, b)` (via temp name), `rewrite_note(name, text)` (writes only into `*.txt`/`*.md`), `list()`.
- Each operation returns an `Action(kind, args, inverse)` appended to `ActionLog`. `undo_last()` applies the inverse. `reset()` = `rmtree(ROOT)` then `copytree(BACKUP, ROOT)` and clears `ActionLog` and memory.
- Collision handling: if destination exists, raise `SandboxError` (brain reports it, tool result goes back to the LLM so it can retry).
- Extension is preserved on rename unless the tool call is `swap` (swap keeps names, swaps contents' positions, which is the funniest sabotage).

### 4.2 `vision.py`: genuine-smile detection

**Thread loop:** capture → flip → detect → publish `SmileUpdate` at ~20-30 Hz.

**Primary: MediaPipe Face Landmarker** (`face_landmarker.task`, float16 variant, auto-download on first run, with a clear error message if offline). Request `output_face_blendshapes=True`.

Blendshapes used:
- Mouth: `mouthSmileLeft`, `mouthSmileRight`
- Eyes/cheeks (Duchenne marker): `cheekSquintLeft`, `cheekSquintRight`, `eyeSquintLeft`, `eyeSquintRight`
- Anti-signals: `mouthFrownLeft/Right`, `jawOpen` (big open mouth is not a smile)

```
mouth   = min(smileL, smileR)                 # require both sides
eyes    = mean(cheekSquintL/R, eyeSquintL/R)
raw     = mouth
quality = 0.65*mouth + 0.35*eyes              # smoothed
genuine = mouth > T_MOUTH and eyes > T_EYES
```

- **Smoothing:** exponential moving average (α≈0.3) plus **hysteresis**: enter "smiling" at `score > 0.55`, leave at `< 0.40`. Prevents flicker. A **hold timer** (1.0 s) keeps the lock open briefly after the last good frame.
- **Calibration (10 s at boot):** user holds a neutral face for 3 s and a smile for 3 s; thresholds become `neutral_mean + k*(smile_mean - neutral_mean)`. This is what makes it robust across faces and lighting. Falls back to defaults if skipped (press Space).
- **Three outcomes:** `NO_SMILE` (locked, red), `FAKE_SMILE` (mouth yes, eyes no: the AI mocks you, partial unlock only), `GENUINE` (unlocked). The fake-smile result also feeds the LLM prompt.

**Fallback chain:** MediaPipe → OpenCV Haar (binary smile, no quality) → no camera (smile lock off, banner "Camera not found, vibes unverified"). `F1` toggles the lock for debugging.

### 4.3 `llm.py`: provider abstraction

One interface, `chat(messages, tools) -> LLMResponse(text, tool_calls)`, implemented over the **OpenAI-compatible chat completions API**, which Groq, OpenAI, and Gemini (via its OpenAI-compatible endpoint) all expose. Config:

| Env var | Meaning |
|---|---|
| `LLM_PROVIDER` | `groq` \| `gemini` \| `openai` \| `offline` |
| `LLM_API_KEY` | key for the chosen provider |
| `LLM_MODEL` | model override |

- Timeout 8 s, one retry, then `OfflineLLM`.
- **Validation of tool calls** happens in `brain.py`, not trusted blindly: unknown tool, missing args, bad types, or sandbox errors are returned to the model as tool results (one repair round max), otherwise dropped and logged.

### 4.4 `brain.py`: tool-calling AI

**Flow per excuse (worker thread):**
1. Build context: target file, excuse, folder listing, `FileRecord` (trust, grudge, history), `GlobalMood`, smile status (`NO_SMILE` / `FAKE_SMILE` / `GENUINE`).
2. System prompt sets persona: smug, passive-aggressive file system; **tone scales with mood** (calm → sarcastic, furious → unhinged, ALL CAPS allowed). Reply ≤ 25 words.
3. Call LLM with tools. Execute up to **3 tool calls**, validated.
4. Update memory/mood from the verdict, emit `BrainVerdict` and log lines.

**Tool schema (all arguments validated server-side):**

| Tool | Args | Effect |
|---|---|---|
| `verdict` | `unlock: bool`, `reply: str` | Required. Opens or refuses. |
| `rename_file` | `file`, `new_name` | Rename in sandbox, extension preserved. |
| `hide_file` | `file` | Move to `.lost_and_found/`. |
| `swap_files` | `a`, `b` | Swap two names. |
| `leave_note` | `file`, `text` | Overwrite text file with a passive-aggressive note. |
| `set_mood` | `delta: float` | Clamp ±0.3, drives physics + tone. |

**Server-side policy (so the LLM can't wreck the demo):**
- Max 3 actions per turn; `unlock=true` never combined with destructive actions on the same file.
- `trust`/`grudge` update is computed by code, not the LLM: honest-sounding excuse + genuine smile raises trust; repeating the same excuse, spamming, or a fake smile lowers it. The LLM only sees the numbers.
- If trust > 0.8 and smile genuine, force `unlock=true` regardless of model (guarantees a winnable demo).

**Offline fallback (`OfflineLLM`):** deterministic templated replies keyed by mood and smile status, plus randomly chosen sabotage actions. Same tool-call interface, so the rest of the code path is identical and the brain log still looks real.

**Escalation:** after N lies (`lie_count`), mood climbs. At `mood > 0.8` the "FINAL WARNING" dialog triggers and icons begin flocking away in coordinated groups.

### 4.5 `physics.py`: icons with attitude

- `IconBody`: position, velocity, radius, mass, `fear` multiplier.
- **Forces per step (fixed timestep 1/120 s, accumulator):**
  - Cursor repulsion: `F = k * (R - d)/R` for `d < R`, with `R` and `k` scaled by mood (angrier → larger radius, stronger push).
  - Inter-icon separation (soft collision) via **spatial hash grid** (cell = 2×radius) so neighbor checks are O(n).
  - **Flocking** (cohesion + alignment, weak) when mood is high: icons flee as a pack.
  - Edge bounce with restitution 0.7, linear damping 0.97/step, max speed clamp.
- **Catchability:** icons slow down when cornered or when the cursor stays still for >0.8 s, so the game is hard but winnable. A "tired" icon (stamina drops while fleeing, regenerates idle) gives a natural catch mechanic.
- Frozen while a dialog is open.

### 4.6 `ui/`: retro desktop that looks intentional

**Theme (`theme.py`):** strict Win98 system palette only: `#C0C0C0` face, `#808080` shadow, `#FFFFFF` highlight, `#000000` text, `#000080` title bar (classic navy-to-`#1084D0` gradient), teal `#008080` desktop. **UI rules:** no neon, no glow, no dark hacker-terminal look, no rounded corners, no anti-aliased text (`font.render(..., antialias=False)`), no shadows beyond the 1-px bevel. Personality accents use only the 16-color VGA palette (olive, maroon, navy, teal, gray) and show up as a small pixel emote plus title-bar text, never as glowing color. **On-screen copy is diegetic:** the OS never says "AI", "LLM" or "brain"; messages read like a real OS (`Folder Service: rename pending`). `draw_bevel(rect, raised=True)` draws the 2-px 3D border; all widgets use it. A bundled pixel font (e.g. a free "Pixelated MS Sans Serif" style TTF), with `pygame.font.SysFont` fallback.

**Widgets (`widgets.py`):**
- `Window`: title bar with gradient, close/min buttons, drag by title bar, z-order stack, modal flag.
- `TextInput`: caret blink, backspace, paste (Ctrl+V), max length, Enter to submit.
- `Dialog`: icon + message + buttons (error/warn/info variants, with sound).
- `Taskbar`: Start button, running "windows", system tray with **live clock**, camera indicator, smile-meter light.

**Desktop scene (`desktop.py`):**
- Icons drawn as small pixel-art file glyphs by extension (`.txt`, `.pdf`, `.zip`, `.png`, etc., drawn procedurally with rects so no assets are required).
- **System Event Log window** (draggable, styled like a classic Notepad/Event Viewer: black fixed-width text on a white sunken pane): timestamped entries that read like a real OS (`10:02:11  FolderSvc  rename pending: taxes_2026.xlsx`). Prefixes `>` excuse, `<` verdict, `!` sabotage; severity shown with small pixel info/warning/error icons, no text colors. The real mechanics (tool calls, validation results, trust deltas) stay in it so judges still see the technical depth.
- **Vibe Meter window:** webcam preview (mirrored) with face box, smile score bar, genuine/fake/none indicator, and mood gauge.
- **Calibration overlay** at boot.
- **Branding, Win98 style:** window caption "Skill Issue 95"; a 2-second boot splash with the logo text and a fake loading bar; a Start-menu "About Skill Issue 95" dialog in the style of winver ("Skill Issue 95, Version 4.10.1998. Copyright (c) Nobody. This product is licensed to: You, apparently."). Keep it all in the Win98 palette.

**FX (`fx.py`):**
- Screen shake (`offset = amp * noise`, decays), triggered on refusal and sabotage.
- Particle bursts (dust puff when a file is renamed/hidden).
- Optional scanline pass, **off by default** (`F3` toggles); no vignette, no bloom.
- **BSOD scene** on F12 spam or `mood == 1.0` (fake crash text, auto-recovers into reset).
- Locked state: a 50% checkerboard dither over the desktop (like the Win98 shutdown screen) plus a standard modal error dialog ("Vibe Check Failed. Please smile to continue.") whose OK button does nothing. No pulsing red, no glow.

### 4.7 `audio.py`
Generated square-wave beeps (no assets needed): error, success, "ding," glitch. Optional WAV drop-ins in `assets/sounds/` override generated ones. `pygame.mixer` init wrapped in try/except; silent mode if it fails.

### 4.8 `personalities.py`: folder personalities

A personality is **data, not code**: four profiles run through one engine, so adding a fifth later costs about 10 minutes.

```python
@dataclass(frozen=True)
class Personality:
    id: str                          # "savvy" | "jolly" | "weepy" | "sarcastic"
    display_name: str                # shown in dialog title: "Message from Vince (Savvy)"
    persona_prompt: str              # voice rules + 2-3 few-shot lines + banned phrases
    trust_weights: dict[str, float]  # weights over the excuse scores below
    unlock_threshold: float          # trust needed to open
    tool_bias: dict[str, float]      # relative odds of each sabotage tool
    physics: PhysicsProfile          # flee radius, speed, stamina, behavior mode
    fx: FxProfile                    # pixel emote sprite, beep sound, dialog title text (VGA-palette colors only)
    offline_lines: dict[str, list[str]]  # verdict type -> templated replies (offline mode)
```

**Assignment:** by extension map (`.xlsx`/`.csv` → savvy, `.png`/`.zip` → jolly, `.txt`/`.docx` → weepy, `.pdf`/`.md`/`.py` → sarcastic), with a seeded random fallback. The assignment is stored on `FileRecord.personality`, so it survives renames.

**Two-step AI flow (this keeps the game fair and the policy in code):**
1. **Classifier call** (personality-agnostic, strict JSON): the LLM scores the excuse on `sincerity`, `specificity`, `kindness`, `humor` (each 0-1) and `contradicts_history` (bool, given the file's last 5 excuses).
2. **Policy in code:** `trust += Σ(weight_i × score_i) − penalties` using that personality's weights. Smile status adds a bonus or penalty. `unlock = trust ≥ unlock_threshold` plus the personality's extra condition. The LLM never decides unlock.
3. **Voice call:** the LLM gets the personality prompt, the decided outcome, and the allowed sabotage tools (weighted by `tool_bias`), and writes the reply and tool calls in character. If latency matters, steps 1 and 3 can be merged into one call with the same fields, since code still overrides the outcome.

| | **Savvy** (Vince) | **Jolly** (Sunny) | **Weepy** (Pip) | **Sarcastic** (Dot) |
|---|---|---|---|---|
| **Voice** | Street-smart, unimpressed, cross-examines you and cites your earlier excuses | Warm, endlessly encouraging, compliments you while stonewalling | Takes everything personally, guilt-trips, sniffles in text | Deadpan, backhanded, says the opposite of what it means |
| **Wins them over** | High specificity, no contradictions (weights: specificity 0.5, sincerity 0.2, contradiction −0.6) | Genuine smile and kindness (kindness 0.4, smile quality 0.4). Fake smiles still work, which is the joke | Apology and empathy (kindness 0.5, sincerity 0.4). Rudeness drops trust fast | Being funny (humor 0.6, plus a decent excuse). Earnest excuses lose points |
| **Unlock threshold** | 0.65 (hardest) | 0.35 (easiest) | 0.50 | 0.60 and `humor ≥ 0.6` |
| **Sabotage style** | `swap_files` (shell game), `rename_file` to look-alike names | `rename_file` to cheerful nonsense, `leave_note` with pep talks | `hide_file` (runs away crying), `leave_note` guilt trips | `rename_file` to roast your excuse, `leave_note` with mockery |
| **Movement** | Predicts the cursor's velocity and dodges where you are heading; rarely tires | Playful: drifts toward you at long range, bounces away up close | Easy to catch (low stamina), trembles, flees when you get near | Barely flees; lets you come close, then sidesteps at the last moment |
| **FX** | Pixel sunglasses emote, low "cool" beep, gray title text | Small pixel smiley and star sprites, bright major-chord blip, olive title text | Pixel tear drops, puddle forming under the icon, sniffle sound, navy title text | Pixel eye-roll emote, flat "bwomp" tone, maroon title text |

**Shared rules**
- A personality changes **voice, thresholds, movement and sabotage preferences only**. Tool validation, path confinement, the 3-action cap and the F12 reset are identical for everyone.
- **Peanut gallery (cheap, no extra LLM call):** after a verdict, one nearby icon of another personality posts a templated one-liner to the brain log (for example, Dot mocking Pip's crying).
- **Offline mode is per-personality too:** `offline_lines` has about 6 lines per verdict type per personality, so the demo keeps its character with no network. These lines also double as few-shot examples in the prompts.
- Mood still applies on top: Jolly gets manic instead of angry at high mood, Weepy gets inconsolable, Savvy gets colder, Sarcastic gets more savage.

---

## 5. Game loop and state machine

```
BOOT → CALIBRATE → DESKTOP ──(catch icon)──▶ INTERROGATE ──(Enter)──▶ THINKING ──▶ VERDICT ──▶ DESKTOP
                       │                                                              │
                       └── locked overlay when not smiling                    mood=1 → BSOD → RESET
```

Per frame: drain `EventBus` → update state → physics step(s) → draw scene → draw FX → flip. Target 60 FPS; physics uses fixed timestep.

---

## 6. Build schedule (≈2.5 h)

| Time | Block | Deliverable | Done when |
|---|---|---|---|
| 0:00–0:15 | **Scaffold** | Repo layout, `config.py`, `bus.py`, `sandbox.py` with path confinement, backup/reset | `reset()` works, unit-style asserts on traversal (`../x` rejected) |
| 0:15–0:50 | **UI foundation** | `theme.py`, `widgets.py`, `desktop.py`: bevels, window drag, taskbar + clock, icons drawn | Looks like a desktop; windows drag |
| 0:50–1:15 | **Physics** | `physics.py` with spatial hash, mood-scaled repulsion, stamina | Icons flee, bounce, can be caught when tired |
| 1:15–1:45 | **Vision** | `vision.py`: camera thread, MediaPipe blendshapes, hysteresis, calibration, Haar fallback | Meter reacts; fake vs genuine distinguishable |
| 1:45–2:15 | **Brain** | `llm.py`, `brain.py`, tools, validation, memory/mood, offline fallback | Excuse → real rename/hide + log lines |
| 2:15–2:40 | **Personalities** | `personalities.py`: 4 profiles, two-step classifier/voice flow, per-personality movement, offline lines | Same excuse gets four different reactions |
| 2:40–3:00 | **Juice** | Shake, particles, tears/sparkles/emotes, sounds, BSOD, escalation dialog | Refusals feel punchy |
| 3:00–3:25 | **Hardening + demo prep** | Failure drills (Section 10), demo script, README | Passes the checklist |

**If behind schedule, cut in this order:** CRT pass → flocking → BSOD → calibration (use defaults) → particle effects. **Never cut:** sandbox confinement, offline fallback, F12 reset.

---

## 7. Setup

```
python -m venv .venv && .venv\Scripts\activate      # (source .venv/bin/activate on mac/linux)
pip install pygame opencv-python mediapipe requests numpy
set LLM_PROVIDER=groq          # or gemini | openai | offline
set LLM_API_KEY=...
python -m skillissue95.main
```

`face_landmarker.task` downloads to `./assets/` on first run (single GET, cached; if it fails, Haar is used and the log says so).

**Controls:** `F12` panic reset · `F1` toggle smile lock · `F2` undo last sabotage · `F3` toggle CRT · `Esc` cancel dialog / quit · `Space` skip calibration.

---

## 8. Security and safety

- **Path confinement** in `sandbox.py` (resolve + parent check); no model-supplied string is ever used as a raw path.
- **LLM output is untrusted:** schema-validated, clamped, capped per turn. Filenames sanitized (strip separators, control chars, leading dots, cap length).
- **API key** read from env only; never logged; brain log redacts anything resembling a key.
- **Webcam privacy:** frames stay in memory, are never written to disk or sent to the LLM. Only the derived smile status (`NO_SMILE` / `FAKE_SMILE` / `GENUINE`) is included in the prompt. State this in the README and demo.
- The sandbox contains only dummy generated files; the app never reads real user files.

---

## 9. Testing checklist

**Automated (quick `pytest` or plain asserts, 15 min total):**
- Sandbox rejects `../`, absolute paths, dotfiles, overlong names.
- Rename → undo returns original state; swap → undo too; reset restores byte-identical backup.
- Tool-call validator rejects unknown tools / bad args / >3 actions.
- Offline LLM returns valid tool calls for every mood × smile state.
- Smile hysteresis: scripted score sequence doesn't flicker.

**Manual, before the demo:**
- Run in the actual demo room: test webcam lighting, glasses/no glasses, backlight from windows.
- Run 20 full interrogations; confirm no crash, no stuck dialog, no leaked threads.
- Confirm F12 mid-interrogation recovers cleanly.

---

## 10. Failure drills (run each once)

| Failure | Expected behavior |
|---|---|
| Wi-Fi off | Offline LLM takes over; log shows `LLM unreachable → offline mode`; demo continues |
| Wrong/missing API key | Same fallback, clear log line, no stack trace on screen |
| No webcam / camera in use | Smile lock disabled, banner shown, `F1` unnecessary |
| MediaPipe model missing | Haar fallback, log notes reduced accuracy |
| LLM returns garbage / bad JSON / bad tool | Repair round once, else drop + log; UI never blocks |
| LLM slow (>8 s) | Timeout → offline reply; "thinking…" dialog never hangs |
| Sandbox emptied by mistake | Auto-restore from backup on boot |
| Mixer init fails | Silent mode, no exceptions |

---

## 11. Demo script (3 minutes)

1. **Boot + calibrate** (10 s): "It learns your face first."
2. **Chase** a file; it flees. Show tired mechanic: stand still, it slows.
3. **Frown** → red BAD VIBES overlay, clicks frozen.
4. **Fake smile** (mouth only) → AI calls you out. **Real smile** → unlocks.
5. **Catch a file, lie in the excuse** → file gets renamed on disk; open Explorer side-by-side to prove it is real.
6. **Lie again** → mood rises, icons flock away, FINAL WARNING.
7. **Brain log** shown with the tool calls the LLM made and validation results.
8. **F2 undo**, then **F12** reset: "and the sandbox is safe."

Judging talking points: genuine-smile detection (Duchenne), tool-calling with server-side policy, untrusted-output validation, graceful degradation, undoable action log.

---

## 12. Stretch goals (only after everything above is green)

- Voice: speak AI replies with `pyttsx3`.
- A fifth personality (for example a paranoid one that suspects the webcam is a trap), added as one more profile in `personalities.py`.
- Persist trust/grudge across sessions (`memory.json`) so files remember you tomorrow.
- Leaderboard of "time to successfully open a file."
- Windows XP theme toggle.

---

## 13. Open decisions (defaults chosen)

| Decision | Default | Change if |
|---|---|---|
| Theme | Win98 gray | You prefer XP blue/green |
| LLM provider | Groq (fast) with Gemini via OpenAI-compatible endpoint as alternative | You only have a different key |
| Camera detector | MediaPipe blendshapes | Install problems, then Haar |
| Persistence | None (fresh each run) | You want grudges to last |
