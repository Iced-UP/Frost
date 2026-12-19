import sys, os, re, json, time, math, copy, random, subprocess, webbrowser, shutil, uuid, ctypes
try:
    import ctypes.wintypes
except Exception:
    pass
from pathlib import Path
from datetime import datetime, timedelta

from PySide6.QtCore import (
    Qt, QTimer, QPropertyAnimation, QEasingCurve, QRect, QRectF, QPointF, QSize,
    QVariantAnimation, Signal, QElapsedTimer, QDate, QTime, QDateTime, QUrl, QAbstractNativeEventFilter
)
from PySide6.QtGui import (
    QFont, QFontMetricsF, QColor, QPainter, QPen, QBrush, QAction, QGuiApplication, QCursor,
    QConicalGradient, QPainterPath, QRadialGradient, QKeyEvent, QRegion, QLinearGradient, QPolygonF,
    QImage, QPixmap, QShortcut, QKeySequence, QTextCursor, QTextImageFormat, QTextDocument
)
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QSpinBox, QCheckBox, QDialog, QFormLayout, QListWidget,
    QListWidgetItem, QMessageBox, QFrame, QSystemTrayIcon, QMenu, QStyle,
    QInputDialog, QGraphicsOpacityEffect, QComboBox, QTabWidget, QDateTimeEdit, QDateEdit, QGridLayout,
    QTextEdit, QScrollArea, QFileDialog
)


APP_NAME = "Frost"
_ROAMING = Path(os.environ.get("APPDATA", str(Path.home())))
APP_DIR = _ROAMING / "Frost"
CONFIG_PATH = APP_DIR / "settings.json"
_OLD_APP_DIR = _ROAMING / "NothingIsland"          # folder used before the project was renamed to Frost
if not APP_DIR.exists() and _OLD_APP_DIR.is_dir():
    try:
        shutil.copytree(_OLD_APP_DIR, APP_DIR)      # one-time copy of settings + notes; the old folder is left untouched
    except Exception:
        shutil.rmtree(APP_DIR, ignore_errors=True)
APP_DIR.mkdir(parents=True, exist_ok=True)

DEFAULTS = {
    "focus_minutes": 25, "short_break_minutes": 5, "long_break_minutes": 15,
    "sessions_until_long_break": 4, "auto_start_breaks": False,
    "auto_start_focus": False, "start_with_windows": False,
    # what the resting capsule shows: clock | timer | viz | date
    "clock_24h": True,
    "rest_idle": "clock",        # while the timer is NOT running
    "rest_running": "timer",     # while the timer IS running
    "icon_anim": "cube",         # island icon: cube | dog | sakura | crystal | saturn | flame | rain | galaxy | moon
    "countdown_name": "", "countdown_date": "",
    # digit animation per place: roll drop fade slide zoom flip bounce glitch none
    "anim_styles": {"menu_clock": "roll", "hover_clock": "roll", "rest_time": "roll", "rest_timer": "none"},
    # 1.0 = the original feel, 0 = off, 2.0 = double
    "reaction": {"magnetic": 1.0, "lean_x": 1.0, "lean_y": 1.0, "spring": 1.0},
    "boxes": [],   # [{"type": clock|timer|viz|date, "size": small|medium|large, "label": "", "date": "YYYY-MM-DD"}]
    "shortcuts": [
        {"name": "YouTube", "target": "https://youtube.com", "kind": "website"},
        {"name": "ChatGPT", "target": "https://chatgpt.com", "kind": "website"},
        {"name": "Explorer", "target": "explorer.exe", "kind": "app"}
    ],
    "tasks": [],  # [{"text": "", "done": False, "deadline": "ISO datetime or None", "alerted": False}]
    "theme": "classic",           # classic | glass
    "notes_hotkey": "Ctrl+Alt+N"   # global shortcut: opens a fresh note from anywhere (edit in settings.json)
}

# ----------------------------------------------------------------------------
# Config / system helpers
# ----------------------------------------------------------------------------

def load_config():
    cfg = copy.deepcopy(DEFAULTS)
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return cfg
    if not isinstance(data, dict):
        return cfg
    for k, v in data.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)      # nested settings keep any default the file doesn't have
        else:
            cfg[k] = v
    return cfg

def save_config(config):
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")          # write then swap: a crash can't leave half a file
    tmp.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, CONFIG_PATH)

_STARTUP_DIR = _ROAMING / r"Microsoft\Windows\Start Menu\Programs\Startup"

def startup_shortcut_path():
    return _STARTUP_DIR / "Frost.lnk"          # run.bat uses this same name, so the two can never both start Frost

def startup_enabled():
    return startup_shortcut_path().exists()

def set_startup(enabled):
    link = startup_shortcut_path()
    try: (_STARTUP_DIR / "Nothing Island.lnk").unlink(missing_ok=True)       # shortcut from the pre-rename version
    except Exception: pass
    if not enabled:
        try: link.unlink(missing_ok=True)
        except Exception: pass
        return
    try:
        import winshell  # noqa: F401
        from win32com.client import Dispatch
        shell = Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(str(link))
        shortcut.Targetpath = sys.executable if getattr(sys, "frozen", False) else sys.executable.replace("python.exe", "pythonw.exe")
        if not getattr(sys, "frozen", False):
            shortcut.Arguments = '"' + str(Path(__file__).resolve().parent.parent / "Frost.py") + '"'
        shortcut.WorkingDirectory = str(Path(__file__).resolve().parent.parent)
        shortcut.Description = "Launch Frost"
        shortcut.save()
    except Exception as exc:
        raise RuntimeError("Could not create the Windows startup shortcut. Install pywin32 and winshell, then try again.") from exc

_URI_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]+:")     # "https:", "ms-msdt:", "file:" ... (not "C:\\")

def is_web_url(target):
    return str(target).strip().lower().startswith(("http://", "https://"))

def launch_target(target, kind):
    """Opens a shortcut. Only http(s) links, existing files/folders, or programs found on PATH are
    started - custom URI schemes (ms-msdt:, file:, ...) are refused so an edited settings.json
    can't use a shortcut to run something unexpected."""
    target = str(target).strip()
    try:
        if is_web_url(target):
            webbrowser.open(target)
        elif kind == "website" or _URI_SCHEME.match(target):
            raise ValueError("Only http:// and https:// links are allowed for websites.")
        elif target.lower() == "explorer.exe":
            subprocess.Popen(["explorer.exe"])
        else:
            path = os.path.expandvars(os.path.expanduser(target))
            if not os.path.exists(path):
                found = shutil.which(path)
                if not found:
                    raise FileNotFoundError("That file or program does not exist.")
                path = found
            os.startfile(path)
    except Exception as e:
        warn_box(None, "Could not open shortcut", f"Target:\n{target}\n\n{e}")

# ----------------------------------------------------------------------------
# Dialog helpers.
# The island is a frameless, always-on-top window glued to the top of the screen. A dialog that is not
# centred on the screen (or is not itself topmost) opens half off-screen / underneath it. Every dialog
# is therefore opened through run_dialog(): topmost, centred on the screen, raised and focused.
# ----------------------------------------------------------------------------

def place_dialog(dlg, size=None):
    scr = QGuiApplication.primaryScreen().availableGeometry()
    if size is None:
        size = dlg.sizeHint().expandedTo(dlg.minimumSizeHint())
    w = min(size.width(), scr.width() - 40)
    h = min(size.height(), scr.height() - 40)
    dlg.resize(w, h)
    dlg.move(scr.x() + (scr.width() - w) // 2, scr.y() + (scr.height() - h) // 2)

def run_dialog(dlg, size=None):
    dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    place_dialog(dlg, size)
    QTimer.singleShot(0, lambda: (dlg.raise_(), dlg.activateWindow()))
    return dlg.exec()

def ask_text(parent, title, label, text=""):
    d = QInputDialog(parent)
    d.setInputMode(QInputDialog.TextInput)
    d.setWindowTitle(title)
    d.setLabelText(label)
    d.setTextValue(text)
    d.setStyleSheet(DIALOG_STYLE)
    ok = run_dialog(d) == QDialog.Accepted
    return d.textValue(), ok

def warn_box(parent, title, text):
    box = QMessageBox(QMessageBox.Warning, title, text, QMessageBox.Ok, parent)
    box.setStyleSheet(DIALOG_STYLE)
    run_dialog(box)

# ----------------------------------------------------------------------------
# Motion primitives
# ----------------------------------------------------------------------------

def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v

def lerp(a, b, t):
    return a + (b - a) * t

def smoothstep(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)

def mix_color(c1, c2, t):
    return QColor(
        int(lerp(c1.red(), c2.red(), t)), int(lerp(c1.green(), c2.green(), t)),
        int(lerp(c1.blue(), c2.blue(), t)), int(lerp(c1.alpha(), c2.alpha(), t))
    )

class Spring:
    """Damped spring. Interrupting it (changing target mid-flight) stays continuous."""
    def __init__(self, value=0.0, stiffness=220.0, damping=0.78):
        self.value = float(value)
        self.target = float(value)
        self.velocity = 0.0
        self.stiffness = stiffness
        self.damping = damping  # damping ratio: 1 = critical, <1 = bouncy

    def set_params(self, stiffness, damping):
        self.stiffness = stiffness
        self.damping = damping

    def snap(self, value):
        self.value = self.target = float(value)
        self.velocity = 0.0

    def step(self, dt):
        # Sub-step for stability on long frames.
        n = max(1, int(dt / 0.004))
        h = dt / n
        c = 2.0 * self.damping * math.sqrt(self.stiffness)
        for _ in range(n):
            acc = self.stiffness * (self.target - self.value) - c * self.velocity
            self.velocity += acc * h
            self.value += self.velocity * h

    def at_rest(self, eps=0.04):
        return abs(self.target - self.value) < eps and abs(self.velocity) < eps * 4

# ----------------------------------------------------------------------------
# Cube icon, sky colour and typography
# ----------------------------------------------------------------------------



COL_WHITE = QColor(244, 244, 244)
COL_DIM = QColor(255, 255, 255, 30)
COL_RED = QColor(215, 25, 33)  # Nothing red
COL_CYAN = QColor(141, 238, 242)

def day_period(hour=None):
    h = datetime.now().hour if hour is None else hour
    if 5 <= h < 12: return "morning"
    if 12 <= h < 18: return "afternoon"
    return "night"

def greeting_for(hour=None):
    h = datetime.now().hour if hour is None else hour
    if 5 <= h < 12: return "GOOD MORNING"
    if 12 <= h < 18: return "GOOD AFTERNOON"
    if 18 <= h < 22: return "GOOD EVENING"
    return "GOOD NIGHT"

def day_factor(hour_f=None):
    """0 = deep night, 1 = full day, with smooth sunrise (05-08h) and sunset (16-19:30h) ramps."""
    if hour_f is None:
        n = datetime.now()
        hour_f = n.hour + n.minute / 60.0 + n.second / 3600.0
    if hour_f < 5.0: return 0.0
    if hour_f < 8.0: return smoothstep((hour_f - 5.0) / 3.0)
    if hour_f < 16.0: return 1.0
    if hour_f < 19.5: return 1.0 - smoothstep((hour_f - 16.0) / 3.5)
    return 0.0

# each palette is a gradient (A -> B) spread across the cube
PAL_NIGHT = (QColor(22, 40, 118), QColor(52, 112, 206))     # navy -> lapis blue
PAL_TWILIGHT = (QColor(150, 78, 170), QColor(244, 112, 118))  # violet -> rose (the in-between)
PAL_DAY = (QColor(255, 150, 28), QColor(255, 208, 70))      # orange -> yellow

def cube_dot_color(u, f):
    """Colour of a dot at gradient position u (0..1) for day factor f (0 night .. 1 day)."""
    if f < 0.5:
        k = f * 2.0
        lo, hi = PAL_NIGHT, PAL_TWILIGHT
    else:
        k = (f - 0.5) * 2.0
        lo, hi = PAL_TWILIGHT, PAL_DAY
    return mix_color(mix_color(lo[0], lo[1], u), mix_color(hi[0], hi[1], u), smoothstep(k))

def draw_cube(p, x, y, pitch, dot, t_in, clock, color=None, alpha=1.0):
    """3x3 dotted cube. A gradient flows across the dots; its palette follows the time of day."""
    if alpha <= 0.003:
        return
    f = day_factor()
    size = 2 * pitch + dot
    avg = cube_dot_color(0.5, f)
    halo = QColor(avg); halo.setAlphaF(clamp(0.12 * alpha * smoothstep(t_in), 0, 1))
    p.setPen(Qt.NoPen); p.setBrush(halo)
    p.drawEllipse(QPointF(x + size / 2, y + size / 2), size * 0.78, size * 0.78)
    for r in range(3):
        for c in range(3):
            stagger = (r + c) / 4.0
            a = smoothstep(t_in * 1.8 - stagger * 0.8)
            # slow diagonal wave moves the gradient across the cube
            u = 0.5 + 0.5 * math.sin(clock * 0.9 - (r + c) * 0.85)
            col = cube_dot_color(u, f)
            col.setAlphaF(clamp(a * alpha, 0, 1))
            p.setBrush(col)
            d = dot * (1.12 if (r, c) == (1, 1) else 1.0)
            p.drawEllipse(QPointF(x + c * pitch + dot / 2, y + r * pitch + dot / 2), d / 2, d / 2)

# ----------------------------------------------------------------------------
# Island icon animations
# Living miniature scenes that can replace the 3x3 dot cube at the far left of the island.
# Pick one in Settings > Island icon.
#
# Every scene is drawn in a 100 x 80 unit box centred on (0, 0) (+y is down) and is scaled to fit
# whatever slot the island gives it: small in the resting capsule, bigger on the hover stage.
# ----------------------------------------------------------------------------

ICON_W, ICON_H = 100.0, 80.0

ICON_ANIMS = [
    ("cube", "Dot cube (classic)"),
    ("dog", "Dog & butterfly"),
    ("sakura", "Cherry blossom"),
    ("crystal", "Ice crystal"),
    ("saturn", "Ringed planet"),
    ("flame", "Campfire"),
    ("rain", "Rain cloud"),
    ("galaxy", "Spiral galaxy"),
    ("moon", "Moon & stars"),
    ("snowflake", "Snowflake (soft)"),
    ("snowFlake", "Snowflake (detailed)"),
    ("sun", "Sun (live colours)"),
]
ICON_ANIM_KEYS = [k for k, _ in ICON_ANIMS]



def draw_icon_anim(*args, **kw):
    """Loads frostlib/animations.py the first time an animated icon is actually drawn."""
    from .animations import draw_icon_anim as real
    real(*args, **kw)


# ----------------------------------------------------------------------------
# Styles
# ----------------------------------------------------------------------------

STYLE = """
* { font-family: "Segoe UI Variable Text", "Segoe UI"; }
QWidget { color: #f2f2f2; }
QLabel { background: transparent; }
QLabel#eyebrow { color: #8f8f8f; font-size: 10px; font-weight: 500; letter-spacing: 2px; }
QLabel#muted { color: #9b9b9b; }
QFrame#card { background: rgba(255,255,255,0.035); border: 1px solid rgba(255,255,255,0.07); border-radius: 20px; }
QLineEdit { background: #1c1c1c; border: 1px solid #3b3b3b; border-radius: 9px; padding: 9px; }
QListWidget { background: #151515; border: 1px solid #303030; border-radius: 10px; padding: 4px; }
QListWidget::item { padding: 7px; border-radius: 6px; }
QListWidget::item:selected { background: #333; }
QCheckBox { spacing: 9px; color: #f2f2f2; }
QCheckBox::indicator { width: 16px; height: 16px; background-color: #171a1a; border: 1px solid #7b8989; border-radius: 8px; }
QCheckBox::indicator:hover { background-color: #263031; border: 1px solid #a8faff; }
QCheckBox::indicator:checked { background-color: #f4f4f4; border: 1px solid #ffffff; }
QLineEdit#taskInput { background-color: rgba(255,255,255,0.05); color: #f2f5f5; border: 1px solid rgba(255,255,255,0.12); border-radius: 17px; padding: 8px 14px; min-height: 18px; selection-background-color: #38575a; }
QLineEdit#taskInput:focus { background-color: rgba(255,255,255,0.08); border: 1px solid rgba(141,238,242,0.8); }
QListWidget#taskList { background: transparent; border: none; outline: none; padding: 0px; }
QListWidget#taskList::item { background: transparent; border: none; padding: 2px 0px; }
QListWidget#taskList::item:selected { background: transparent; }
QFrame#taskRow { background-color: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.07); border-radius: 14px; }
QScrollBar:vertical { background: transparent; width: 6px; margin: 4px 0; }
QScrollBar::handle:vertical { background: rgba(255,255,255,0.22); border-radius: 3px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""

DIALOG_STYLE = STYLE + """
QDialog { background: #111; color: #f3f3f3; }
QLineEdit, QSpinBox { background: #202020; color: #fff; border: 1px solid #454545; border-radius: 7px; padding: 7px; }
QPushButton { background: #242424; border: 1px solid #3d3d3d; border-radius: 10px; padding: 8px 12px; color: #f5f5f5; }
QPushButton:hover { background: #303535; border-color: #a0b0b0; }
QPushButton:pressed { background: #111; }
QTabWidget::pane { border: 1px solid #2a2a2a; border-radius: 10px; top: -1px; background: #141414; }
QTabBar::tab { background: transparent; color: #9b9b9b; padding: 9px 14px; border: none; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: #ffffff; border-bottom: 2px solid #f4f4f4; }
QTabBar::tab:hover { color: #ffffff; }
QComboBox { background: #202020; color: #fff; border: 1px solid #454545; border-radius: 7px; padding: 6px 10px; min-height: 18px; }
QComboBox:hover { border-color: #8a9a9a; }
QComboBox QAbstractItemView { background: #1a1a1a; color: #fff; border: 1px solid #3d3d3d; selection-background-color: #3a3f3f; outline: none; }
QDateEdit, QDateTimeEdit { background: #202020; color: #fff; border: 1px solid #454545; border-radius: 7px; padding: 6px 10px; }
QCalendarWidget QWidget { background: #1a1a1a; color: #f2f2f2; }
QCalendarWidget QAbstractItemView { selection-background-color: #444; selection-color: #fff; }
QCheckBox { color: #ffffff; }
"""



__all__ = [n for n in dir() if not n.startswith('__')]
