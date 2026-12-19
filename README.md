# Frost

A customisable "dynamic island" for the Windows desktop, in the dot-matrix style of Nothing OS.
It sits at the top of your screen as a small capsule and grows toward your cursor.

## Features

- Resting capsule showing a clock, focus timer, audio visualiser or date
- Pomodoro-style focus / break timer (all durations configurable)
- Tasks with optional deadlines and alerts
- Quick-launch shortcuts (websites and apps)
- Notes with pasted screenshots, images and audio, plus a global hotkey (default `Ctrl+Alt+N`)
- Classic and glass themes, animated island icons, custom Google Fonts
- Optional "Start with Windows"

## Run it (one double-click)

1. Download / extract the project **anywhere** (any drive, any folder name).
2. Double-click **`run.bat`**.

The first time, `run.bat` does everything:

1. finds `Frost.py` in its own folder (or a sub-folder);
2. installs Python 3.12 with `winget` if you don't have Python 3.10+;
3. creates a `.venv` and installs `requirements.txt` (plus the optional extras, skipped if they fail);
4. shows the folder Frost was installed in and asks in the terminal:

   > Start Frost automatically when Windows boots? [Y/N]

   **Y** adds a `Frost.lnk` shortcut to your Startup folder (`shell:startup`); **N** removes it.

Afterwards `run.bat` just launches Frost. An internet connection is only needed for the first run.

| Command | What it does |
| --- | --- |
| `run.bat` | install if needed, then start Frost |
| `run.bat setup` | repair the install and answer the startup question again |
| `run.bat debug` | start Frost with a visible console to read errors |

If you move the folder, run `run.bat` once from the new location: the saved install path and the startup shortcut are updated automatically.
You can also toggle startup later in **Settings > General > Launch when Windows starts** (it uses the same shortcut, so Frost never starts twice).

Manual setup:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python Frost.py
```

## Your data

Everything is stored locally in `%APPDATA%\Frost\` (settings and notes from the earlier `%APPDATA%\NothingIsland\` folder are copied over automatically the first time).

| Path | Contents |
| --- | --- |
| `settings.json` | settings, shortcuts, tasks (`notes_hotkey` sets the notes hotkey) |
| `notes/` | notes and their image/audio attachments |
| `fonts/` | Google Fonts you chose to download |

Nothing is uploaded anywhere. The repository contains no user data (`.gitignore` blocks it).

## Security and privacy notes

- The only network access is the optional Google Fonts download (limited to `fonts.googleapis.com` / `fonts.gstatic.com` over HTTPS, with a size cap) and, during first setup, `winget` / `pip`.
- Shortcuts only open `http(s)` links, existing files/folders, or programs on `PATH`. Custom URI schemes (`file:`, `ms-msdt:`, ...) are refused.
- Notes reject any id or attachment name that could point outside the notes folder, and attachments are only opened from there.
- The audio visualiser analyses sound playing on your PC in memory only; nothing is recorded or saved.
- Settings and notes are written atomically so a crash cannot corrupt them.
- `run.bat` never asks for administrator rights and only writes inside this folder plus the Startup shortcut.

## License

MIT, see [LICENSE](LICENSE).
