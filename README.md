# Skill Issue 95

A Win98-inspired desktop game where files flee your cursor and judge whether you have earned access to them.

## Run

Requires Python 3.10 or later. From the repository directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
python -m skillissue95.main
```

The first launch creates `sandbox_files/` with dummy files and a pristine `sandbox_backup/`. Game operations are confined to `sandbox_files/`; no other user files are opened or changed. F12 restores the dummy files from the backup.

## Optional LLM

The app is playable without credentials and uses its deterministic offline Folder Service by default. To enable an OpenAI-compatible provider, set `LLM_PROVIDER` to `groq`, `gemini`, or `openai`, then set `LLM_API_KEY`. `LLM_MODEL` can override the provider's default model. Keys are read from the environment, never displayed or logged. Network errors and timeouts fall back to offline replies. The code classifies each message and controls trust and unlocks; the model only writes the Folder's short reply.

```powershell
$env:LLM_PROVIDER = "groq"
$env:LLM_API_KEY = "your-key"
python -m skillissue95.main
```

## Camera and privacy

OpenCV tries camera indices 0–3 with the Windows DirectShow backend, reconnecting in the background when a feed is lost. MediaPipe Face Landmarker blendshapes enforce the local vibe check; the model is downloaded on first launch if needed. Camera frames remain in memory and are never saved or sent to the LLM. Missing cameras, stale frames, missing faces, and detector errors keep access locked. F1 toggles the lock only when started with `--debug`.

The desktop loads `skillissue95/assets/wallpaper.jpg` by default; a `wallpaper.png` takes precedence when present. Right-click the desktop to choose Center, Tile, or Stretch. Icon chase tuning lives in `config.py` under `DIFFICULTY` (default: hard). Each file has one smug, sarcastic voice. A conversation lasts at most six turns; polite, begging, and praise messages increase trust, while rude and plain requests do not unlock the file. Replies are limited to two sentences, 25 words, and 160 characters.

## Controls

- **Click a file** to make it explain itself; type an excuse and press **Enter**.
- **F1** debug lock toggle (requires `--debug`) · **F2** undo last file action · **F3** toggle scanlines.
- Right-click the desktop, then choose **Properties → Background** to switch wallpaper display mode.
- **F12** show the fake crash screen and restore the sandbox.
- **Esc** close a dialog or quit.

The System Event Log and Vibe Meter windows can be dragged by their title bars. Only `.txt` and `.md` files can be opened as text or receive notes; other sample files contain dummy placeholders.

## Tests

```powershell
python -m pytest
```
