# Skill Issue 95

### A deliberately inconvenient retro desktop experience

**Created by Eiman Fatima and Ibrahim Asad**

> Your files are not cooperating. They will run from your cursor, judge your excuses, and demand a genuine smile before letting you open them.

**[Watch the demo](https://youtu.be/A0WFQfZ2m8g?si=pFbcWeRwZoA6HgAV)**

## Screenshot

<!-- Add the project screenshot at skillissue95/assets/ss.png (or ss.jpg). -->
![Skill Issue 95 screenshot](skillissue95/assets/ss.png)

## About the Game

**Skill Issue 95** is a Windows 98-inspired desktop game in which ordinary files become sarcastic, evasive, and oddly judgmental. Catch an icon, make a convincing case, and satisfy the webcam-powered vibe check to earn access.

The game combines:

- Fleeing file icons with stamina, mood, and flocking physics
- A local webcam and MediaPipe face-landmark smile check
- An offline conversational Folder Service
- Optional Groq, Gemini, or OpenAI-compatible responses
- A confined sandbox containing only dummy files
- Undo, reset, wallpaper, scanline, and fake-crash effects

It is meant to be charming, frustrating, and as inconvenient as a badly designed 1995 operating system.

## Requirements

- Windows 10 or 11
- Python 3.10 or newer
- A webcam for the vibe check
- Internet access for the first-run MediaPipe model download, unless it is already cached

Python 3.12 is verified for this repository.

## Run Locally

Open PowerShell in the repository root, then run:

```powershell
# Create a local virtual environment
python -m venv .venv

# Allow activation in this PowerShell process
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1

# Install the application and test dependencies
python -m pip install --upgrade pip
python -m pip install -e ".[test]"

# Launch the game
python -m skillissue95.main
```

The installed console command is also available:

```powershell
skillissue95
```

### Debug mode

```powershell
python -m skillissue95.main --debug
```

Debug mode enables the Vibe Meter/HUD and `F1`, which toggles the vibe-lock override.

## First Launch

If `sandbox_files/` is empty or missing, Skill Issue 95 creates sample dummy files and a pristine copy in `sandbox_backup/`.

All file actions are confined to `sandbox_files/`. The game does not open or modify unrelated user files. F12 restores the sandbox to its backup state.

The MediaPipe model is downloaded on first launch to:

```text
%LOCALAPPDATA%\SkillIssue95\face_landmarker.task
```

OpenCV tries camera indices `0` through `3` through the Windows DirectShow backend. Camera frames remain in memory and are never saved or sent to the optional LLM.

No camera, an unavailable face detector, a lost feed, or missing facial expression keeps access locked.

## Optional LLM Setup

The game works without credentials and uses its deterministic offline Folder Service by default.

To use an OpenAI-compatible provider, create a `.env` file in the repository root:

```dotenv
LLM_PROVIDER=groq
LLM_API_KEY=your-api-key

# Optional overrides
LLM_MODEL=your-provider-model
CAMERA_INDEX=0
```

Supported providers:

- `groq`
- `gemini`
- `openai`

The provider API key is read from the environment or `.env` file, never displayed or logged. Network failures and timeouts automatically fall back to the offline responses.

PowerShell environment setup:

```powershell
$env:LLM_PROVIDER = "groq"
$env:LLM_API_KEY = "your-api-key"
python -m skillissue95.main
```

To clear provider settings in the current terminal:

```powershell
Remove-Item Env:LLM_PROVIDER -ErrorAction SilentlyContinue
Remove-Item Env:LLM_API_KEY -ErrorAction SilentlyContinue
Remove-Item Env:LLM_MODEL -ErrorAction SilentlyContinue
```

## Controls

| Key / Action | Result |
| --- | --- |
| Click a file | Start an interrogation |
| Enter | Submit an excuse |
| F1 | Toggle the debug vibe-lock override |
| F2 | Undo the last file action |
| F3 | Toggle scanlines |
| F12 | Trigger the fake crash and restore the sandbox |
| Esc | Close a dialog or quit |
| Right-click desktop | Open the desktop menu |
| Properties → Background | Change wallpaper display mode |

The Event Log and Vibe Meter windows can be dragged by their title bars. Only `.txt` and `.md` files can be opened or receive notes; other sample files are dummy placeholders.

## Run Tests

With the virtual environment activated:

```powershell
python -m pytest
```
