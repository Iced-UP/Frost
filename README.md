# Nothing Island — Windows 11

A lightweight, monochrome, Nothing-inspired top-center island for Windows 11. Built with Python + PySide6.

## Features
- **Magnetic island**: as your cursor approaches, the island swells toward you and leans into the pointer (an eased, asymptotic pull). Hover to settle into the medium stage; tap to open the full menu. Esc or **Collapse** closes it.
- **Spring physics** drive every size change, so interrupting an animation mid-flight stays fluid.
- **Dotted cube**: a small 3x3 dot cube at the left of the capsule with a flowing colour gradient that follows the clock: orange-to-yellow by day, navy-to-lapis blue at night, with a violet-rose transition at dawn and dusk. Headlines and the countdown glow softly white as your cursor nears them.
- Light that travels around the edge on approach, hover and while open.
- Animated segmented mode switch (Focus / Short / Long), gliding progress line, press-and-hover buttons.
- Pulse feedback when the timer starts and when a session completes.
- Select a task and use **Delete task** to remove it.
- Configurable Pomodoro focus, short-break, long-break and sessions-before-long-break durations.
- Optional automatic transitions and completion notifications.
- Custom website/app quick-launch shortcuts.
- Persistent task checklist and settings stored in `%APPDATA%\NothingIsland\settings.json`.
- Optional Windows startup shortcut.
- System tray menu to show/toggle or quit.


## What's new
- **Settings window fixed**: every dialog now opens centred on the screen, always on top, and focused (it used to open half off-screen / under the island). Settings now has tabs: Timer, Animations, Widgets, Reaction, General.
- **Timer lengths**: focus / short break / long break in Settings > Timer, plus the − / + buttons beside the big timer in the menu (Shift = 5 min).
- **Digit animations**: pick a style (roll, drop, fade, slide, zoom, flip, bounce, glitch, none) separately for the menu clock, hover clock, resting current time and resting timer, with live previews.
- **Resting widget**: choose what the capsule shows while the timer is off and while it runs: current time, timer, music-wave visualiser (simulated, dot-matrix) or days left to a date.
- **Menu boxes**: up to 4 dot-matrix boxes (clock, timer, visualiser, days-left countdown) in small / medium / large sizes.
- **Reaction sliders**: magnetic pull, lean left-right, lean up-down, springy pop. Coloured with the cube's time-of-day palette. 100% = original feel.
- **Task deadlines**: set one with the stopwatch button (or on any task). When it passes, a dot-grid skull forms in white, flashes red and fades away over the resting island. Tray menu > "Test skull animation" previews it.

## Run it (one double-click)

1. Extract the zip anywhere (any drive, any folder name).
2. Double-click **run.bat**.

The first time, run.bat does everything for you: installs Python 3.12 with winget if it is missing, creates the `.venv` virtual environment, installs the packages from `requirements.txt` (plus the optional real-audio visualiser packages), and asks in the terminal:

> Start Frost automatically when Windows boots? [Y/N]

Choosing **Y** puts a shortcut to `run.bat` in your Startup folder (`shell:startup`); **N** removes it if it was there. After that, run.bat just launches `Frost.py` instantly.

- run.bat finds `Frost.py` by itself (its own folder first, then sub-folders), so the folder can live anywhere.
- Run `run.bat setup` to repair the install or answer the startup question again (do this too if you move the folder).
- An internet connection is needed for the first run only.

Manual setup, if you prefer:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python Frost.py
```

## Start with Windows
Either answer **Y** during first-time setup, or open the island > **Settings** > **Launch when Windows starts**. Use only one of the two, otherwise Frost may start twice.

## Add shortcuts
Use the `+` button in Quick Launch or Settings. Enter a label and a URL (`https://...`) or local app/file path (`C:\...`, an executable, or a Windows command such as `explorer.exe`). Website links open in your default browser.

## Data and troubleshooting
- Settings/tasks are saved to `%APPDATA%\NothingIsland\settings.json`.
- Keep the extracted project folder in place if you use Windows startup.
- If the app fails to launch, run it from PowerShell using `python Frost.py` to see the error.
- Quit from the tray icon's context menu.
- This is a compact desktop utility, not a Microsoft Store package. Windows display scaling may affect the visual size.
