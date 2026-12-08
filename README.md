# Skill Issue 95

A Win98-inspired desktop game where files flee your cursor and judge whether you have earned access to them.

## Prerequisites

- Windows 10 or 11
- Python 3.10 or newer (Python 3.12 is verified for this repository)
- A webcam for the vibe check
- Internet access on the first run, unless the MediaPipe model is already installed

Open PowerShell in the repository directory (the directory containing `pyproject.toml`) before running the commands below.

## Local setup and run

```powershell
# Create an isolated Python environment.
python -m venv .venv

# Allow PowerShell to activate it for this terminal.
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1

# Install the app and test dependencies.
python -m pip install --upgrade pip
python -m pip install -e ".[test]"

# Start the game.
python -m skillissue95.main
```

The package console entry point is equivalent:

```powershell
skillissue95
```

To start in debug mode:

```powershell
python -m skillissue95.main --debug
```

You should run all commands from the repository root. `--debug` enables the on-screen debug Vibe Meter/HUD.

## First-run behavior

On the first launch, if `sandbox_files/` is empty or missing, the app creates it with sample files and copies the pristine contents to `sandbox_backup/`. All game file operations are confined to `sandbox_files/`. The app does not open or modify unrelated files.

The app downloads the MediaPipe Face Landmarker model on first launch and saves it at:

```text
%LOCALAPPDATA%\SkillIssue95\face_landmarker.task
```

The repository's `face_landmarker.task` file is not used by the app's automatic model path. OpenCV scans camera indices 0–3 using DirectShow and reconnects if the camera is lost. Camera frames stay in memory; they are not saved or sent to the LLM.

Missing cameras, stale frames, missing faces, or detector/download errors keep access locked. F12 restores `sandbox_files/` from `sandbox_backup/`.

## Optional `.env` or environment configuration

The app uses the deterministic offline Folder Service by default and does not require credentials. To use an OpenAI-compatible provider, create a `.env` file in the repository root or set variables in the PowerShell process:

```dotenv
LLM_PROVIDER=groq
LLM_API_KEY=your-api-key
# Optional:
LLM_MODEL=your-provider-model
# Optional camera selection:
CAMERA_INDEX=0
```

Supported `LLM_PROVIDER` values are `groq`, `gemini`, and `openai`. `LLM_MODEL` overrides the provider default. API keys come only from the environment or `.env`; they are not displayed or logged. Network errors and timeouts fall back to offline replies.

PowerShell environment example:

```powershell
$env:LLM_PROVIDER = "groq"
$env:LLM_API_KEY = "your-api-key"
python -m skillissue95.main
```

Remove the provider variables to return to offline mode:

```powershell
Remove-Item Env:LLM_PROVIDER -ErrorAction SilentlyContinue
Remove-Item Env:LLM_API_KEY -ErrorAction SilentlyContinue
Remove-Item Env:LLM_MODEL -ErrorAction SilentlyContinue
```

## Controls

- **Click a file**: start a conversation.
- **Enter**: submit the typed message.
- **F1**: toggle the vibe lock override.
- **F2**: undo the last file action.
- **F3**: toggle scanlines.
- **F12**: restore the fake crash screen and reset the sandbox.
- **Esc**: close a dialog or quit.
- **Right-click the desktop**: open the Start/menu; **Properties → Background** changes wallpaper display.

The System Event Log and Vibe Meter windows can be dragged by their title bars. Only `.txt` and `.md` files can be opened as text or receive notes; the other sample files contain dummy placeholders.

## Tests

With the virtual environment activated:

```powershell
python -m pytest
```
