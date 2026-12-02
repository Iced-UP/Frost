import sys, os, json, time, math, copy, random, subprocess, webbrowser
from pathlib import Path
from datetime import datetime, timedelta

from PySide6.QtCore import (
    Qt, QTimer, QPropertyAnimation, QEasingCurve, QRect, QRectF, QPointF, QSize,
    QVariantAnimation, Signal, QElapsedTimer, QDate, QTime, QDateTime
)
from PySide6.QtGui import (
    QFont, QFontMetricsF, QColor, QPainter, QPen, QBrush, QAction, QGuiApplication, QCursor,
    QConicalGradient, QPainterPath, QRadialGradient, QKeyEvent, QRegion, QLinearGradient, QPolygonF
)
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QSpinBox, QCheckBox, QDialog, QFormLayout, QListWidget,
    QListWidgetItem, QMessageBox, QFrame, QSystemTrayIcon, QMenu, QStyle,
    QInputDialog, QGraphicsOpacityEffect, QComboBox, QTabWidget, QDateTimeEdit, QDateEdit, QGridLayout
)

APP_NAME = "Nothing Island"
APP_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "NothingIsland"
CONFIG_PATH = APP_DIR / "settings.json"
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
        {"name": "Example Site", "target": "https://example.com", "kind": "website"},
        {"name": "Example Docs", "target": "https://example.org", "kind": "website"},
        {"name": "Explorer", "target": "explorer.exe", "kind": "app"}
    ],
    # [{"text": "", "done": False, "deadline": "ISO datetime or None", "alerted": False}]
    "tasks": [
        {"text": "Example task - tick the box when it is done", "done": False, "deadline": None, "alerted": False},
        {"text": "Example task - use the stopwatch button to set a deadline", "done": False, "deadline": None, "alerted": False}
    ]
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
    CONFIG_PATH.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")

def startup_shortcut_path():
    return Path(os.environ.get("APPDATA", str(Path.home()))) / r"Microsoft\Windows\Start Menu\Programs\Startup" / "Nothing Island.lnk"

def set_startup(enabled):
    link = startup_shortcut_path()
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
            shortcut.Arguments = '"' + str(Path(__file__).resolve()) + '"'
        shortcut.WorkingDirectory = str(Path(__file__).resolve().parent)
        shortcut.Description = "Launch Nothing Island"
        shortcut.save()
    except Exception as exc:
        raise RuntimeError("Could not create the Windows startup shortcut. Install pywin32 and winshell, then try again.") from exc

def launch_target(target, kind):
    try:
        if kind == "website" or target.startswith(("http://", "https://")):
            webbrowser.open(target)
        elif target.lower() == "explorer.exe":
            subprocess.Popen(["explorer.exe"])
        else:
            os.startfile(os.path.expandvars(os.path.expanduser(target)))
    except Exception as e:
        warn_box(None, "Could not open shortcut", f"Target:\n{target}\n\n{e}")

# ----------------------------------------------------------------------------
# Dialog helpers.
# The island is a frameless, always-on-top window glued to the top of the screen. A dialog that
# is centred on it (or is not itself topmost) opens half off-screen / underneath it. Every dialog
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
    ("snowflake", "Snowflake"),
    ("snowFlake", "SnowFlake"),
    ("sun", "Sun (live colours)"),
]
ICON_ANIM_KEYS = [k for k, _ in ICON_ANIMS]


def _ia_hash(i, k=0.0):
    """Deterministic pseudo-random 0..1 (so every petal / star / ember keeps its own personality)."""
    v = math.sin(i * 12.9898 + k * 78.233) * 43758.5453
    return v - math.floor(v)

def _ia_col(r, g, b, a=1.0):
    c = QColor(int(clamp(r, 0, 255)), int(clamp(g, 0, 255)), int(clamp(b, 0, 255)))
    c.setAlphaF(clamp(a, 0.0, 1.0))
    return c

def _ia_pen(col, w):
    pen = QPen(col, w)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen

def _ia_dot(p, x, y, r, col):
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawEllipse(QPointF(x, y), r, r)

def _ia_glow(p, x, y, r, rgb, a):
    """Soft radial light."""
    if a <= 0.004:
        return
    g = QRadialGradient(QPointF(x, y), r)
    g.setColorAt(0.0, _ia_col(rgb[0], rgb[1], rgb[2], a))
    g.setColorAt(1.0, _ia_col(rgb[0], rgb[1], rgb[2], 0.0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(x, y), r, r)

def _ia_sparkle(p, x, y, r, col):
    """Four-pointed twinkle."""
    pts = []
    for i in range(8):
        ang = i * math.pi / 4.0
        rad = r if i % 2 == 0 else r * 0.26
        pts.append(QPointF(x + math.cos(ang) * rad, y + math.sin(ang) * rad))
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawPolygon(QPolygonF(pts))

def _ia_ground(p, y, a, t=0.0, speed=0.0, strength=0.2):
    """A row of dots in the Nothing style; with speed > 0 it scrolls left like a treadmill."""
    for i in range(12):
        x = ((i * 9.0 - t * speed) % 108.0) - 54.0
        fade = smoothstep((52.0 - abs(x)) / 14.0)
        big = (i % 3 == 0)
        _ia_dot(p, x, y, 1.5 if big else 1.0,
                _ia_col(255, 255, 255, strength * (1.9 if big else 1.0) * fade * a))


# ---- 1. dog chasing a butterfly ----------------------------------------------------
def _ia_leg(p, hx, hy, swing, lift, col, w):
    fx = hx + swing * 6.5
    fy = -4.4 * lift
    path = QPainterPath()
    path.moveTo(hx, hy)
    path.quadTo((hx + fx) / 2.0 - 2.0, (hy + fy) / 2.0, fx, fy)
    p.setBrush(Qt.NoBrush)
    p.setPen(_ia_pen(col, w))
    p.drawPath(path)
    _ia_dot(p, fx + 0.6, fy, w * 0.62, col)       # paw

def _ia_dog(p, t, a):
    _ia_ground(p, 33.0, a, t, 26.0, 0.2)
    run = t * 9.5                                  # gallop phase
    ph = (t % 3.4) / 0.85                          # every 3.4 s the dog leaps for the butterfly
    leap = math.sin(math.pi * ph) if ph < 1.0 else 0.0
    lb = clamp(leap * 2.5, 0.0, 1.0)
    gx = -24.0 + 4.0 * math.sin(t * 0.8) + 7.0 * leap
    gy = 33.0 - 1.1 * abs(math.sin(run)) * (1.0 - lb) - 15.0 * leap

    def swing(ph_, ext):
        return lerp(math.sin(ph_), ext, lb)

    def lift(ph_):
        return max(0.0, math.cos(ph_)) * (1.0 - lb)

    gold, gold_d = _ia_col(238, 176, 98, a), _ia_col(184, 118, 58, a)
    cream, dark = _ia_col(250, 226, 186, a), _ia_col(40, 28, 24, a)
    hind = run + math.pi * 0.9

    p.save()
    p.translate(gx, gy)
    p.translate(0.0, -10.0); p.rotate(-9.0 * leap + 2.0 * math.sin(run)); p.translate(0.0, 10.0)
    # far legs (darker, behind the body)
    _ia_leg(p, -9.0, -8.0, swing(hind + 0.5, -1.0), lift(hind + 0.5), gold_d, 2.6)
    _ia_leg(p, 9.0, -8.0, swing(run + 0.5, 1.0), lift(run + 0.5), gold_d, 2.6)
    # tail, wagging
    wag = math.sin(t * 15.0)
    tail = QPainterPath()
    tail.moveTo(-13.0, -16.0)
    tail.quadTo(-19.0, -15.0, -21.0 + 0.8 * wag, -23.0 + 2.5 * wag)
    p.setBrush(Qt.NoBrush); p.setPen(_ia_pen(gold_d, 3.0)); p.drawPath(tail)
    # body, chest, belly
    p.setPen(Qt.NoPen)
    p.setBrush(gold)
    p.drawEllipse(QPointF(0.0, -13.0), 14.5, 7.4)
    p.drawEllipse(QPointF(8.5, -13.5), 7.4, 7.6)
    p.setBrush(cream)
    p.drawEllipse(QPointF(3.0, -9.2), 9.0, 2.4)
    # head, snout, nose, eye
    p.setBrush(gold)
    p.drawEllipse(QPointF(16.0, -19.5), 6.4, 6.4)
    p.setBrush(cream)
    p.drawEllipse(QPointF(22.8, -17.8), 4.6, 2.8)
    _ia_dot(p, 27.0, -18.6, 1.5, dark)
    _ia_dot(p, 18.3, -21.0, 1.1, dark)
    _ia_dot(p, 18.6, -21.4, 0.35, _ia_col(255, 255, 255, a))
    # floppy ear
    p.save()
    p.translate(13.5, -23.0)
    p.rotate(22.0 + 16.0 * math.sin(run + 0.6) + 14.0 * leap)
    p.setPen(Qt.NoPen); p.setBrush(gold_d)
    p.drawEllipse(QPointF(-1.0, 3.0), 2.6, 5.0)
    p.restore()
    # near legs
    _ia_leg(p, -9.0, -8.0, swing(hind, -1.0), lift(hind), gold, 3.0)
    _ia_leg(p, 9.0, -8.0, swing(run, 1.0), lift(run), gold, 3.0)
    p.restore()

    # the butterfly: lazy figure-of-eight, hops higher when the dog jumps
    def bpos(tt):
        return (27.0 + 13.0 * math.sin(tt * 1.15) + 3.5 * math.sin(tt * 2.9),
                -10.0 + 9.0 * math.sin(tt * 1.9 + 0.7) + 3.0 * math.sin(tt * 4.1))
    bx, by = bpos(t)
    by -= 7.0 * leap
    for k in range(1, 6):
        tx, ty = bpos(t - k * 0.075)
        f = 1.0 - k / 6.0
        _ia_dot(p, tx, ty, 0.3 + f, _ia_col(255, 170, 225, 0.38 * f * a))
    flap = 0.25 + 0.75 * abs(math.cos(t * 17.0))
    ww = 4.6 * flap
    p.save()
    p.translate(bx, by)
    p.rotate(10.0 * math.sin(t * 2.3))
    _ia_glow(p, 0.0, 0.0, 10.0, (255, 150, 220), 0.22 * a)
    p.setPen(Qt.NoPen)
    p.setBrush(_ia_col(255, 128, 205, 0.96 * a))
    p.drawEllipse(QPointF(-ww * 0.95, -2.0), ww, 3.6)
    p.drawEllipse(QPointF(ww * 0.95, -2.0), ww, 3.6)
    p.setBrush(_ia_col(120, 226, 255, 0.96 * a))
    p.drawEllipse(QPointF(-ww * 0.7, 2.4), ww * 0.75, 2.6)
    p.drawEllipse(QPointF(ww * 0.7, 2.4), ww * 0.75, 2.6)
    p.setPen(_ia_pen(_ia_col(250, 250, 250, a), 1.2))
    p.drawLine(QPointF(0.0, -3.2), QPointF(0.0, 3.4))
    p.restore()


# ---- 2. cherry blossom tree with falling petals ------------------------------------
def _ia_sakura(p, t, a):
    sway = 1.4 * math.sin(t * 0.7)
    _ia_glow(p, sway * 0.5, -14.0, 40.0, (255, 150, 190), 0.14 * a)
    _ia_ground(p, 38.0, a, 0.0, 0.0, 0.14)
    for i in range(7):                                         # petals that already landed
        _ia_dot(p, -26.0 + 52.0 * _ia_hash(i, 21.0), 35.6, 1.1, _ia_col(255, 182, 208, 0.7 * a))
    # trunk and branches
    bark = _ia_col(112, 78, 66, a)
    p.setBrush(Qt.NoBrush)
    p.setPen(_ia_pen(bark, 5.2))
    trunk = QPainterPath()
    trunk.moveTo(0.0, 38.0)
    trunk.cubicTo(-2.5, 29.0, 3.0, 20.0, 1.0 + sway * 0.25, 7.0)
    p.drawPath(trunk)
    p.setPen(_ia_pen(bark, 2.6))
    for x0, y0, cx, cy, x1, y1 in ((1.5, 22.0, -6.0, 18.0, -14.0, 6.0),
                                   (1.2, 15.0, 8.0, 13.0, 15.0, 3.0),
                                   (1.0, 8.0, -1.0, 2.0, -5.0, -8.0)):
        br = QPainterPath()
        br.moveTo(x0, y0)
        br.quadTo(cx, cy, x1 + sway * 0.5, y1)
        p.drawPath(br)
    # canopy: a cloud of blossom clusters that breathes in the wind
    for i in range(105):
        ang = _ia_hash(i, 1.0) * 2.0 * math.pi
        rad = math.sqrt(_ia_hash(i, 2.0))
        bx = 45.0 * rad * math.cos(ang) + sway * (0.8 + _ia_hash(i, 3.0))
        by = -8.7 + 18.0 * rad * math.sin(ang) - 3.0 * rad * rad
        r = (3.0 + 3.2 * _ia_hash(i, 4.0)) * (1.0 + 0.06 * math.sin(t * 1.3 + i))
        sh = _ia_hash(i, 5.0)
        col = mix_color(QColor(255, 200, 215), QColor(236, 115, 185), sh)
        col.setAlphaF(clamp((0.62 + 0.3 * sh) * a, 0.0, 1.0))
        _ia_dot(p, bx, by, r, col)
        if sh < 0.35:                      # sunlit blossoms
            _ia_dot(p, bx - 1.0, by - 1.0, r * 0.42, _ia_col(255, 244, 248, 0.7 * a))
    # falling petals: drift, tumble and flip as they fall
    for i in range(16):
        T = 4.4 + 3.0 * _ia_hash(i, 6.0)
        u = ((t + _ia_hash(i, 7.0) * T * 3.0) % T) / T
        y0 = -18.0 + 14.0 * _ia_hash(i, 8.0)
        x = (-26.0 + 52.0 * _ia_hash(i, 9.0) + sway
             + 6.0 * math.sin(u * 5.5 + _ia_hash(i, 10.0) * 6.28) + 11.0 * u)
        y = y0 + (34.5 - y0) * (u ** 1.15)
        fade = smoothstep(u / 0.08) * (1.0 - smoothstep((u - 0.9) / 0.1))
        flip = 0.28 + 0.72 * abs(math.cos(u * 9.0 + i))
        p.save()
        p.translate(x, y)
        p.rotate(u * 560.0 + _ia_hash(i, 11.0) * 360.0)
        p.scale(1.0, flip)
        p.setPen(Qt.NoPen)
        p.setBrush(_ia_col(255, 190 + 30 * _ia_hash(i, 12.0), 212, 0.95 * fade * a))
        p.drawEllipse(QPointF(0.0, 0.0), 2.7, 1.8)
        p.restore()


# ---- 3. rotating 3D ice crystal ------------------------------------------------------
def _ia_crystal(p, t, a):
    yaw = t * 0.85
    pitch = 0.40 + 0.14 * math.sin(t * 0.6)
    roll = 0.20 * math.sin(t * 0.45)
    cyw, syw = math.cos(yaw), math.sin(yaw)
    cpi, spi = math.cos(pitch), math.sin(pitch)
    cro, sro = math.cos(roll), math.sin(roll)
    R, RY, AY = 15.0, 13.0, 35.0                   # ring radius, ring height, apex height
    verts = [(0.0, -AY, 0.0), (0.0, AY, 0.0)]
    for yy in (-RY, RY):
        for i in range(6):
            ang = i * math.pi / 3.0
            verts.append((R * math.cos(ang), yy, R * math.sin(ang)))
    rv = []
    for x, y, z in verts:
        x, z = x * cyw + z * syw, -x * syw + z * cyw
        y, z = y * cpi - z * spi, y * spi + z * cpi
        x, y = x * cro - y * sro, x * sro + y * cro
        rv.append((x, y, z))
    D = 150.0

    def proj(v):
        k = D / (D + v[2])
        return QPointF(v[0] * k, v[1] * k)

    faces = []
    for i in range(6):
        j = (i + 1) % 6
        faces.append((0, 2 + i, 2 + j))                 # upper point
        faces.append((2 + i, 8 + i, 8 + j, 2 + j))      # sides
        faces.append((1, 8 + j, 8 + i))                 # lower point
    L = (-0.45, -0.62, -0.64)                           # direction towards the light
    ln = math.sqrt(L[0] ** 2 + L[1] ** 2 + L[2] ** 2)
    L = (L[0] / ln, L[1] / ln, L[2] / ln)

    items = []
    for f in faces:
        pts = [rv[k] for k in f]
        mx = sum(q[0] for q in pts) / len(pts)
        my = sum(q[1] for q in pts) / len(pts)
        mz = sum(q[2] for q in pts) / len(pts)
        ax, ay, az = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1], pts[1][2] - pts[0][2]
        bx, by, bz = pts[2][0] - pts[0][0], pts[2][1] - pts[0][1], pts[2][2] - pts[0][2]
        nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
        nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        nx, ny, nz = nx / nl, ny / nl, nz / nl
        if nx * mx + ny * my + nz * mz < 0.0:           # make it point outwards
            nx, ny, nz = -nx, -ny, -nz
        items.append((mz, f, (nx, ny, nz), (mx * D / (D + mz), my * D / (D + mz))))
    items.sort(key=lambda it: -it[0])                   # far faces first

    _ia_glow(p, 0.0, 0.0, 38.0, (110, 200, 255), 0.20 * a)
    best_spec, best_pt = 0.0, None
    for mz, f, n, c in items:
        diff = max(0.0, n[0] * L[0] + n[1] * L[1] + n[2] * L[2])
        facing = n[2] < 0.0
        poly = QPolygonF([proj(rv[k]) for k in f])
        if facing:
            tone = clamp(diff + max(0.0, -n[1]) * 0.12, 0.0, 1.0)
            col = mix_color(QColor(70, 140, 224), QColor(212, 246, 255), tone ** 0.8)
            col.setAlphaF(clamp((0.46 + 0.40 * tone) * a, 0.0, 1.0))
            edge = _ia_col(235, 250, 255, 0.55 * a)
        else:
            col = _ia_col(58, 104, 186, 0.15 * a)
            edge = _ia_col(160, 205, 255, 0.14 * a)
        p.setBrush(col)
        p.setPen(_ia_pen(edge, 0.9))
        p.drawPolygon(poly)
        if facing:
            spec = diff ** 14
            if spec > 0.02:
                p.setPen(Qt.NoPen)
                p.setBrush(_ia_col(255, 255, 255, 0.6 * spec * a))
                p.drawPolygon(poly)
                if spec > best_spec:
                    best_spec, best_pt = spec, c
    if best_pt is not None and best_spec > 0.35:        # glint when a facet catches the light
        _ia_sparkle(p, best_pt[0], best_pt[1], 3.0 + 8.0 * best_spec,
                    _ia_col(255, 255, 255, min(1.0, best_spec * 1.3) * a))
    for i in range(4):                                   # drifting ice dust
        ang = t * 0.8 + i * 1.57
        tw = 0.5 + 0.5 * math.sin(t * 3.0 + i * 2.0)
        _ia_dot(p, 33.0 * math.cos(ang), -6.0 + 10.0 * math.sin(ang) + (i - 1.5) * 6.0,
                0.8 + 0.5 * tw, _ia_col(210, 240, 255, (0.3 + 0.5 * tw) * a))


# ---- 4. ringed planet ------------------------------------------------------------------
def _ia_saturn(p, t, a):
    tilt = -20.0 + 7.0 * math.sin(t * 0.45)
    squash = 0.27 + 0.07 * math.sin(t * 0.45 + 1.0)
    R = 17.0
    for i in range(17):                                   # background stars
        sx, sy = -44.0 + 88.0 * _ia_hash(i, 31.0), -34.0 + 68.0 * _ia_hash(i, 32.0)
        if abs(sx) < 34.0 and abs(sy) < 14.0:
            continue
        tw = 0.5 + 0.5 * math.sin(t * (1.4 + _ia_hash(i, 33.0)) + i * 2.0)
        _ia_dot(p, sx, sy, 0.7 + 0.4 * tw, _ia_col(255, 255, 255, (0.25 + 0.55 * tw) * a))
    _ia_glow(p, 0.0, 0.0, 36.0, (255, 176, 90), 0.26 * a)
    layers = ((40.0, 1.4, 0.55, (255, 214, 150)), (35.0, 2.8, 0.36, (232, 172, 112)),
              (30.0, 1.4, 0.50, (255, 226, 180)))

    def ring(front):
        p.save()
        p.rotate(tilt)
        p.setBrush(Qt.NoBrush)
        for rx, w, al, c in layers:
            ry = rx * squash
            p.setPen(_ia_pen(_ia_col(c[0], c[1], c[2], al * a), w))
            p.drawArc(QRectF(-rx, -ry, 2.0 * rx, 2.0 * ry), (180 if front else 0) * 16, 180 * 16)
        p.restore()

    th = t * 0.45
    moon_far = math.sin(th) < 0.0

    def moon():
        p.save()
        p.rotate(tilt)
        mx, my = 38.0 * math.cos(th), 38.0 * squash * math.sin(th)
        _ia_glow(p, mx, my, 7.0, (225, 230, 255), 0.25 * a)
        _ia_dot(p, mx, my, 3.0 + 0.7 * math.sin(th), _ia_col(228, 231, 238, a))
        p.restore()

    ring(False)
    if moon_far:
        moon()
    # the planet: lit from the upper left
    g = QRadialGradient(QPointF(-6.0, -7.0), 27.0)
    g.setColorAt(0.0, _ia_col(255, 222, 152, a))
    g.setColorAt(0.55, _ia_col(232, 150, 70, a))
    g.setColorAt(1.0, _ia_col(110, 56, 28, a))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(0.0, 0.0), R, R)
    p.save()
    clip = QPainterPath()
    clip.addEllipse(QPointF(0.0, 0.0), R, R)
    p.setClipPath(clip)
    p.rotate(tilt * 0.5)
    p.setBrush(_ia_col(150, 80, 40, 0.28 * a))
    for by, bh in ((-9.0, 2.2), (-3.0, 3.0), (4.0, 2.2), (10.0, 1.6)):
        p.drawRect(QRectF(-R, by, 2.0 * R, bh))
    p.restore()
    ring(True)
    if not moon_far:
        moon()


# ---- 5. campfire ---------------------------------------------------------------------------
def _ia_flame(p, t, a):
    _ia_glow(p, 0.0, 6.0, 42.0, (255, 120, 40), (0.20 + 0.06 * math.sin(t * 9.0)) * a)
    for i in range(9):                                   # embers drifting up
        u = (t * 0.55 + _ia_hash(i, 41.0) * 7.0) % 1.0
        x = (_ia_hash(i, 42.0) - 0.5) * 14.0 + 6.0 * math.sin(u * 6.0 + i)
        y = 8.0 - u * 46.0
        al = (1.0 - u) * smoothstep(u / 0.08)
        _ia_dot(p, x, y, 0.6 + 0.9 * _ia_hash(i, 43.0) * (1.0 - u),
                _ia_col(255, 170 + 50 * _ia_hash(i, 44.0), 70, 0.95 * al * a))

    def flame(h, w, c_bottom, c_top, k):
        sway = 2.6 * math.sin(t * 5.0 + k * 1.7) + 1.2 * math.sin(t * 11.0 + k)
        hh = h * (1.0 + 0.09 * math.sin(t * 8.0 + k * 2.1) + 0.05 * math.sin(t * 13.0 + k))
        path = QPainterPath()
        path.moveTo(-w, 0.0)
        path.cubicTo(-w * 1.15, -hh * 0.42, -w * 0.25 + sway * 0.5, -hh * 0.62, sway, -hh)
        path.cubicTo(w * 0.25 + sway * 0.5, -hh * 0.58, w * 1.15, -hh * 0.38, w, 0.0)
        path.quadTo(0.0, w * 0.9, -w, 0.0)
        g = QLinearGradient(0.0, 0.0, 0.0, -hh)
        g.setColorAt(0.0, c_bottom)
        g.setColorAt(1.0, c_top)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawPath(path)

    p.save()
    p.translate(0.0, 27.0)
    flame(46.0, 14.5, _ia_col(255, 170, 50, 0.95 * a), _ia_col(255, 70, 30, 0.92 * a), 0)
    flame(36.0, 11.0, _ia_col(255, 190, 60, 0.97 * a), _ia_col(255, 128, 36, 0.95 * a), 1)
    flame(25.0, 7.2, _ia_col(255, 226, 110, 0.98 * a), _ia_col(255, 196, 70, 0.97 * a), 2)
    flame(13.0, 3.8, _ia_col(255, 252, 232, 0.97 * a), _ia_col(255, 240, 190, 0.95 * a), 3)
    p.restore()
    # logs
    p.setPen(Qt.NoPen)
    for ang, shade in ((16.0, 0), (-16.0, 1)):
        p.save()
        p.translate(0.0, 31.0)
        p.rotate(ang)
        p.setBrush(_ia_col(92 + 14 * shade, 58 + 8 * shade, 40, a))
        p.drawRoundedRect(QRectF(-18.0, -3.0, 36.0, 6.0), 3.0, 3.0)
        p.setBrush(_ia_col(168, 120, 78, a))
        p.drawEllipse(QPointF(18.0 if ang > 0 else -18.0, 0.0), 1.9, 2.8)
        p.restore()


# ---- 6. rain cloud with lightning ----------------------------------------------------------
def _ia_rain(p, t, a):
    cyc = t % 6.0
    flash = 0.0
    if 4.6 < cyc < 4.95:                                  # a quick double flicker
        flash = max(0.0, math.sin((cyc - 4.6) * math.pi / 0.35)) * (0.65 + 0.35 * (1.0 if math.sin(t * 70.0) > 0 else 0.0))
    _ia_ground(p, 38.0, a, 0.0, 0.0, 0.14)
    bob = 1.2 * math.sin(t * 1.1)
    # drops fall from under the cloud and ring out where they land
    for i in range(11):
        x0 = -22.0 + 44.0 * (i + 0.6 * _ia_hash(i, 51.0)) / 11.0
        u = (t * 1.25 + _ia_hash(i, 52.0)) % 1.0
        if u < 0.9:
            y = -2.0 + (u / 0.9) * 38.0
            x = x0 - (u / 0.9) * 5.0
            fade = smoothstep(u / 0.08)
            p.setBrush(Qt.NoBrush)
            p.setPen(_ia_pen(_ia_col(141, 238, 242, 0.8 * fade * a), 1.1))
            p.drawLine(QPointF(x, y), QPointF(x + 0.7, y - 4.5))
        else:
            k = (u - 0.9) / 0.1
            p.setBrush(Qt.NoBrush)
            p.setPen(_ia_pen(_ia_col(141, 238, 242, 0.5 * (1.0 - k) * a), 0.8))
            p.drawEllipse(QPointF(x0 - 5.0, 37.0), 1.0 + 4.0 * k, 0.5 + 1.2 * k)
    # lightning bolt
    if flash > 0.05:
        _ia_glow(p, 0.0, 12.0, 30.0, (255, 236, 150), 0.35 * flash * a)
        bolt = QPolygonF([QPointF(3.0, -4.0), QPointF(-5.0, 11.0), QPointF(0.0, 11.0),
                          QPointF(-7.0, 28.0), QPointF(6.0, 7.0), QPointF(0.5, 7.0), QPointF(6.0, -4.0)])
        p.setPen(_ia_pen(_ia_col(255, 244, 190, 0.9 * flash * a), 0.8))
        p.setBrush(_ia_col(255, 238, 140, 0.95 * flash * a))
        p.drawPolygon(bolt)
    # the cloud (union of circles, so winding fill)
    p.save()
    p.translate(0.0, bob)
    cloud = QPainterPath()
    cloud.setFillRule(Qt.WindingFill)
    cloud.addEllipse(QPointF(-15.0, -9.0), 11.0, 9.0)
    cloud.addEllipse(QPointF(-2.0, -18.0), 14.0, 12.0)
    cloud.addEllipse(QPointF(14.0, -11.0), 12.0, 10.0)
    cloud.addEllipse(QPointF(5.0, -8.0), 18.0, 8.0)
    cloud.addRoundedRect(QRectF(-24.0, -9.0, 48.0, 9.0), 4.5, 4.5)
    top = mix_color(QColor(168, 182, 204), QColor(255, 255, 255), flash * 0.7)
    bot = mix_color(QColor(88, 102, 130), QColor(214, 224, 244), flash * 0.7)
    top.setAlphaF(clamp(a, 0.0, 1.0)); bot.setAlphaF(clamp(a, 0.0, 1.0))
    g = QLinearGradient(0.0, -31.0, 0.0, 0.0)
    g.setColorAt(0.0, top)
    g.setColorAt(1.0, bot)
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawPath(cloud)
    p.restore()


# ---- 7. spiral galaxy --------------------------------------------------------------------------
def _ia_galaxy(p, t, a):
    rot = t * 0.55
    tilt, squash = -0.35, 0.55
    ct, st = math.cos(tilt), math.sin(tilt)
    for i in range(10):
        sx, sy = -46.0 + 92.0 * _ia_hash(i, 61.0), -36.0 + 72.0 * _ia_hash(i, 62.0)
        tw = 0.5 + 0.5 * math.sin(t * 1.7 + i * 1.9)
        _ia_dot(p, sx, sy, 0.55, _ia_col(255, 255, 255, (0.15 + 0.4 * tw) * a))
    _ia_glow(p, 0.0, 0.0, 30.0, (150, 130, 255), 0.18 * a)
    arms, per = 5, 45
    for arm in range(arms):
        for j in range(per):
            f = (j + 1) / per
            rad = 4.0 + 34.0 * f
            ang = rot + arm * (2.0 * math.pi / arms) + f * 3.4 + (_ia_hash(arm * per + j, 63.0) - 0.5) * 0.35
            x, y = rad * math.cos(ang), rad * math.sin(ang) * squash
            xr, yr = x * ct - y * st, x * st + y * ct
            depth = 0.5 + 0.5 * math.sin(ang)
            size = (1.8 - 1.0 * f) * (0.8 + 0.25 * depth)
            col = mix_color(QColor(255, 226, 170), QColor(120, 150, 255), f ** 0.7)
            tw = 0.65 + 0.35 * math.sin(t * 3.0 + j * 1.7 + arm)
            col.setAlphaF(clamp((0.95 - 0.5 * f) * tw * a, 0.0, 1.0))
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(xr, yr), size, size)
    _ia_glow(p, 0.0, 0.0, 12.0, (255, 236, 200), 0.85 * a)
    _ia_dot(p, 0.0, 0.0, 2.6, _ia_col(255, 246, 224, a))


# ---- 8. moon and stars --------------------------------------------------------------------------
def _ia_moon(p, t, a):
    rock = 5.0 * math.sin(t * 0.6)
    _ia_glow(p, -2.0, -2.0, 34.0, (190, 205, 255), 0.17 * a)
    p.save()
    p.translate(-3.0, 0.0)
    p.rotate(-22.0 + rock)
    disc = QPainterPath(); disc.addEllipse(QPointF(0.0, 0.0), 20.0, 20.0)
    bite = QPainterPath(); bite.addEllipse(QPointF(9.0, -4.0), 17.0, 17.0)
    g = QLinearGradient(-20.0, -20.0, 12.0, 20.0)
    g.setColorAt(0.0, _ia_col(255, 244, 214, a))
    g.setColorAt(1.0, _ia_col(226, 206, 160, a))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawPath(disc.subtracted(bite))
    p.restore()
    stars = ((24, -24, 1.0), (32, -4, 0.7), (18, 18, 0.8), (-34, -26, 0.7),
             (-30, 24, 0.9), (36, 24, 0.6), (8, -33, 0.6))
    for i, (x, y, s) in enumerate(stars):
        tw = 0.5 + 0.5 * math.sin(t * (1.6 + 0.4 * (i % 3)) + i * 2.3)
        if i % 2 == 0:
            _ia_sparkle(p, x, y, s * (2.2 + 3.0 * tw), _ia_col(255, 255, 255, (0.45 + 0.55 * tw) * a))
        else:
            _ia_dot(p, x, y, s * (0.8 + 0.5 * tw), _ia_col(255, 255, 255, (0.4 + 0.5 * tw) * a))
    u = (t % 7.0) / 0.9                                   # shooting star every 7 s
    if u < 1.0:
        hx, hy = 34.0 - 52.0 * u, -34.0 + 30.0 * u
        al = math.sin(math.pi * u)
        for k in range(4):
            f = 1.0 - k / 4.0
            p.setPen(_ia_pen(_ia_col(255, 255, 255, 0.75 * al * f * a), 1.3 * f + 0.3))
            p.drawLine(QPointF(hx + 3.0 * k, hy - 1.9 * k), QPointF(hx + 3.0 * (k + 1), hy - 1.9 * (k + 1)))
# ---- 9. snowflake (dendrite crystal) ------------------------------------------------
def _ia_snow_geometry():
    """One arm of a six-fold snowflake along +x, as (x0, y0, x1, y1, width_class) segments.
    Class 0 = main stem, 1 = side branches / hexagon, 2 = fine twigs / inner details."""
    segs = []
    c60, s60 = math.cos(math.radians(60.0)), math.sin(math.radians(60.0))
    segs.append((7.0, 0.0, 35.0, 0.0, 0))                                   # stem
    for s in (-1, 1):                                                       # fork at the tip
        segs.append((35.0, 0.0, 35.0 + 3.8, s * 3.2, 1))
    for r, L in ((12.0, 9.0), (19.0, 11.5), (26.0, 8.5), (31.0, 4.5)):      # side branches
        for s in (-1, 1):
            segs.append((r, 0.0, r + L * c60, s * L * s60, 1))
            for f, k in ((0.5, 0.40), (0.82, 0.24)):                        # twigs run parallel to the stem
                tx, ty = r + f * L * c60, s * f * L * s60
                segs.append((tx, ty, tx + k * L, ty, 2))
    segs.append((7.0, 0.0, 7.0 * c60, 7.0 * s60, 1))                        # outer hexagon edge
    a30, a90 = math.radians(30.0), math.radians(90.0)
    segs.append((3.6 * math.cos(a30), 3.6 * math.sin(a30), 3.6 * math.cos(a90), 3.6 * math.sin(a90), 2))
    segs.append((0.0, 0.0, 3.6 * math.cos(a30), 3.6 * math.sin(a30), 2))    # spoke
    return segs

_IA_SNOW = _ia_snow_geometry()

def _ia_snowflake(p, t, a):
    spin = t * 0.28
    ax, ay = 0.55 * math.sin(t * 0.7), 0.55 * math.sin(t * 0.5 + 1.0)       # gentle 3D tilt
    cx_, sx_, cy_, sy_ = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay)
    D = 160.0

    def tf(x, y, ang):
        c, s = math.cos(ang), math.sin(ang)
        X, Y = x * c - y * s, x * s + y * c
        Y2, Z2 = Y * cx_, Y * sx_                                           # tilt about X
        X3, Z3 = X * cy_ + Z2 * sy_, -X * sy_ + Z2 * cy_                    # tilt about Y
        k = D / (D + Z3)
        return X3 * k, Y2 * k, Z3

    _ia_glow(p, 0.0, 0.0, 38.0, (150, 210, 255), 0.20 * a)
    arms = []
    for i in range(6):
        ang = spin + i * math.pi / 3.0
        tx, ty, tz = tf(35.0, 0.0, ang)
        arms.append((tz, ang, math.atan2(ty, tx), tx, ty))
    arms.sort(key=lambda it: -it[0])                                        # far arms first
    best, best_pt = 0.0, None
    for tz, ang, pa, tx, ty in arms:
        br = (0.55 + 0.45 * max(0.0, math.cos(pa + 2.2 + 0.5 * math.sin(t * 0.4)))) * (0.78 if tz > 0 else 1.0)
        paths = (QPainterPath(), QPainterPath(), QPainterPath())
        for x0, y0, x1, y1, w in _IA_SNOW:
            ux, uy, _z = tf(x0, y0, ang)
            vx, vy, _z = tf(x1, y1, ang)
            paths[w].moveTo(ux, uy)
            paths[w].lineTo(vx, vy)
        p.setBrush(Qt.NoBrush)
        for w, width in ((0, 2.8), (1, 2.1), (2, 1.6)):
            p.setPen(_ia_pen(_ia_col(140, 205, 255, 0.14 * br * a), width * 2.4))      # soft ice glow
            p.drawPath(paths[w])
        for w, width in ((0, 2.8), (1, 2.1), (2, 1.6)):
            p.setPen(_ia_pen(_ia_col(236, 248, 255, (0.55 + 0.42 * br) * a), width))   # crisp crystal
            p.drawPath(paths[w])
        if br > best:
            best, best_pt = br, (tx, ty)
    if best_pt is not None and best > 0.85:                                  # glint on the brightest tip
        _ia_sparkle(p, best_pt[0], best_pt[1], 2.5 + 6.0 * (best - 0.85) / 0.15, _ia_col(255, 255, 255, a))
    pulse = 0.5 + 0.5 * math.sin(t * 2.4)
    _ia_glow(p, 0.0, 0.0, 9.0, (210, 238, 255), (0.45 + 0.3 * pulse) * a)
    _ia_dot(p, 0.0, 0.0, 1.9, _ia_col(255, 255, 255, a))
# ---- 9. glass snowflake -------------------------------------------------------------
def _ia_leaf(x0, y0, ang, length, width, blunt=0.75, n=7):
    """A pointed leaf / spindle polygon starting at (x0, y0) and heading `ang` (radians)."""
    ca, sa = math.cos(ang), math.sin(ang)
    up, dn = [], []
    for i in range(n + 1):
        u = i / n
        h = 0.5 * width * math.sin(math.pi * u ** blunt)
        lx = u * length
        up.append((x0 + lx * ca - h * sa, y0 + lx * sa + h * ca))
        dn.append((x0 + lx * ca + h * sa, y0 + lx * sa - h * ca))
    return up + dn[-2:0:-1]

def _ia_bar(x0, y0, x1, y1, w):
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / L * w / 2.0, dx / L * w / 2.0
    return [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]

def _ia_ice_geometry():
    """One arm of the snowflake (pointing along +x). The 6-fold rotation does the rest."""
    r = math.radians
    polys = [
        _ia_leaf(6.0, 0.0, 0.0, 31.0, 2.8, 1.0),                  # stem
        _ia_leaf(21.0, 0.0, 0.0, 17.0, 7.4, 0.72),                # spear head
        _ia_leaf(7.4, 4.3, r(30), 15.0, 9.0, 1.0),                # bulb between two arms
        _ia_bar(8.5, 0.0, 8.5 * math.cos(r(60)), 8.5 * math.sin(r(60)), 2.8),   # hexagon ring edge
    ]
    for s in (-1, 1):
        polys.append(_ia_leaf(24.0, s * 0.8, s * r(38), 9.5, 3.4, 0.8))     # leaflets on the spear
        polys.append(_ia_leaf(17.0, s * 0.6, s * r(50), 6.5, 2.8, 0.8))
    veins = [(9.0, 0.0, 36.0, 0.0)]                                          # glass veins
    return polys, veins

_IA_ICE_POLYS, _IA_ICE_VEINS = _ia_ice_geometry()

def _ia_snowFlake(p, t, a):
    spin = t * 0.28
    ax, ay = 0.45 * math.sin(t * 0.7), 0.45 * math.sin(t * 0.5 + 1.0)       # gentle 3D tilt
    cx_, sx_, cy_, sy_ = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay)
    D = 160.0

    def tf(x, y, c, s):
        X, Y = x * c - y * s, x * s + y * c
        Y2, Z2 = Y * cx_, Y * sx_
        X3, Z3 = X * cy_ + Z2 * sy_, -X * sy_ + Z2 * cy_
        k = D / (D + Z3)
        return X3 * k, Y2 * k

    body = QPainterPath()
    body.setFillRule(Qt.WindingFill)
    veins = QPainterPath()
    for i in range(6):
        ang = spin + i * math.pi / 3.0
        c, s = math.cos(ang), math.sin(ang)
        for poly in _IA_ICE_POLYS:
            pts = [tf(x, y, c, s) for x, y in poly]
            area = 0.0
            for k in range(len(pts)):
                x0, y0 = pts[k]; x1, y1 = pts[(k + 1) % len(pts)]
                area += x0 * y1 - x1 * y0
            if area < 0.0:
                pts.reverse()                          # same winding everywhere -> clean union
            body.moveTo(pts[0][0], pts[0][1])
            for x, y in pts[1:]:
                body.lineTo(x, y)
            body.lineTo(pts[0][0], pts[0][1])
        for x0, y0, x1, y1 in _IA_ICE_VEINS:
            ux, uy = tf(x0, y0, c, s); vx, vy = tf(x1, y1, c, s)
            veins.moveTo(ux, uy); veins.lineTo(vx, vy)

    _ia_glow(p, 0.0, 0.0, 40.0, (70, 190, 235), 0.20 * a)
    # soft halo + dark teal rim so the edge reads as thick glass
    p.setBrush(Qt.NoBrush)
    p.setPen(_ia_pen(_ia_col(90, 205, 240, 0.22 * a), 3.0)); p.drawPath(body)
    p.setPen(_ia_pen(_ia_col(34, 124, 172, 0.85 * a), 1.1)); p.drawPath(body)
    # the glass body: the light slides slowly across it
    la = -0.9 + 0.5 * math.sin(t * 0.5)
    dx, dy = math.cos(la), math.sin(la)
    body_g = QLinearGradient(-34.0 * dx, -34.0 * dy, 34.0 * dx, 34.0 * dy)
    body_g.setColorAt(0.0, _ia_col(214, 247, 255, a))
    body_g.setColorAt(0.42, _ia_col(104, 204, 232, a))
    body_g.setColorAt(0.78, _ia_col(38, 134, 182, a))
    body_g.setColorAt(1.0, _ia_col(16, 88, 136, a))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(body_g))
    p.drawPath(body)
    p.save()
    p.setClipPath(body)
    # bevel: bright rim on the lit side, deep teal on the other
    bev = QLinearGradient(-30.0, -30.0, 30.0, 30.0)
    bev.setColorAt(0.0, _ia_col(255, 255, 255, 0.95 * a))
    bev.setColorAt(0.5, _ia_col(190, 238, 252, 0.25 * a))
    bev.setColorAt(1.0, _ia_col(10, 60, 105, 0.80 * a))
    p.setBrush(Qt.NoBrush)
    p.setPen(_ia_pen(QBrush(bev), 2.2)); p.drawPath(body)
    # glass veins
    p.setPen(_ia_pen(_ia_col(235, 250, 255, 0.45 * a), 0.7)); p.drawPath(veins)
    # a bright reflection sweeps across every few seconds
    pos = -50.0 + ((t * 20.0) % 150.0)
    sweep = QLinearGradient((pos - 9.0) * dx, (pos - 9.0) * dy, (pos + 9.0) * dx, (pos + 9.0) * dy)
    sweep.setColorAt(0.0, _ia_col(255, 255, 255, 0.0))
    sweep.setColorAt(0.5, _ia_col(255, 255, 255, 0.6 * a))
    sweep.setColorAt(1.0, _ia_col(255, 255, 255, 0.0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(sweep))
    p.drawRect(QRectF(-48.0, -48.0, 96.0, 96.0))
    p.restore()
    pulse = 0.5 + 0.5 * math.sin(t * 2.4)
    _ia_glow(p, 0.0, 0.0, 7.0, (120, 215, 255), (0.14 + 0.16 * pulse) * a)

# ---- 10. the Sun: colour follows the time of day, with flames, prominences and solar storms ----
SUN_DEMO_SPEED = 0.0   # 0 = real clock.  3600.0 = one hour per second (a whole day every 24 s) - for testing

#            hour   core             mid              rim              flame
_SUN_NIGHT   = ((190, 220, 255), (64, 122, 236), (22, 56, 168),  (110, 170, 255))   # bright lapis blue
_SUN_MORNING = ((255, 250, 205), (255, 208, 48), (255, 146, 8),  (255, 196, 52))    # bright golden
_SUN_NOON    = ((255, 208, 178), (184, 96, 116), (112, 46, 126), (214, 124, 92))    # purplish copper
_SUN_EVENING = ((25, 110, 25), (34, 140, 34), (14, 72, 12),  (18, 83, 18))    # greenish
_SUN_KEYS = (
    (0.0, _SUN_NIGHT), (5.0, _SUN_NIGHT),          # night
    (7.0, _SUN_MORNING), (10.5, _SUN_MORNING),     # morning
    (13.0, _SUN_NOON), (16.0, _SUN_NOON),          # afternoon
    (18.5, _SUN_EVENING), (20.0, _SUN_EVENING),    # evening
    (22.0, _SUN_NIGHT), (24.0, _SUN_NIGHT),        # night again
)

def _sun_hour(t):
    if SUN_DEMO_SPEED > 0:
        return (t * SUN_DEMO_SPEED / 3600.0) % 24.0
    n = datetime.now()
    return n.hour + n.minute / 60.0 + n.second / 3600.0

def _sun_palette(h):
    """(core, mid, rim, flame) RGB tuples, blended smoothly between the time-of-day keyframes."""
    for k in range(len(_SUN_KEYS) - 1):
        h0, pal0 = _SUN_KEYS[k]
        h1, pal1 = _SUN_KEYS[k + 1]
        if h0 <= h <= h1:
            f = smoothstep((h - h0) / (h1 - h0))
            return tuple(tuple(lerp(c0, c1, f) for c0, c1 in zip(pal0[i], pal1[i])) for i in range(4))
    return _SUN_NIGHT

SUN_SPEED = 1.0     # 1.0 = slow and heavy.  0.5 = even calmer, 2.0 = livelier
SUN_SCALE = 1.5     # how big the whole scene is inside the icon slot

# Gyroscope of Dyson discs. Every disc is centred on the star and shares its axis point; the star sits in the middle.
# One row per disc, smallest first (add a row for a 5th disc, e.g. radius 32):
# (radius,
#  tumble start, tumble speed   - the disc tips end over end around the star   (rad, rad/s)
#  swing  start, swing speed    - its axis swings round, like a gimbal           (rad, rad/s)
#  twist  start, twist speed    - the whole thing turns in the viewing plane      (rad, rad/s)
#  wheel speed                  - the panels and windows run round its circumference like a wheel (rad/s)
#  number of panels)
_SUN_DISCS = (
    (18.5, math.radians(0),   0.22, math.radians(20),   0.10, math.radians(0),    0.05,  0.30, 14),
    (22.0, math.radians(60), -0.18, math.radians(70),   0.13, math.radians(40),  -0.04, -0.24, 16),
    (25.5, math.radians(115), 0.14, math.radians(130), -0.09, math.radians(80),   0.06,  0.18, 20),
    (29.0, math.radians(35), -0.11, math.radians(100),  0.07, math.radians(120), -0.05, -0.14, 22),
)

def _sun_fpen(col, wd):
    pen = QPen(col, wd)
    pen.setCapStyle(Qt.FlatCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen

def _sun_disc_axes(t, d):
    """Where the disc's two in-plane axes point in 3D right now: (e1, e2), each (x, y, z). z > 0 = towards us."""
    rho, a0, wa, b0, wb, g0, wg, wheel, nseg = d
    ca, sa = math.cos(a0 + t * wa), math.sin(a0 + t * wa)
    cb, sb = math.cos(b0 + t * wb), math.sin(b0 + t * wb)
    cg, sg = math.cos(g0 + t * wg), math.sin(g0 + t * wg)
    e1 = (cb * cg, cb * sg, -sb)
    e2 = (sa * sb * cg - ca * sg, sa * sb * sg + ca * cg, sa * cb)
    return e1, e2

def _sun_discs(p, t, a, front, pal):
    """The half of every disc that is in front of the star (front=True, painted after it, so it covers the star
    and its glow) or behind it (painted before it, so the star hides it).  Circles around one centre never cross
    each other, so painting big-over-small in front and small-over-big behind is exactly right."""
    core, mid, rim, flame = pal
    depth = 1.0 if front else 0.6
    w = 3.6 if front else 2.5
    for ri, d in enumerate(_SUN_DISCS if front else tuple(reversed(_SUN_DISCS))):
        rho, a0, wa, b0, wb, g0, wg, wheel, nseg = d
        (e1x, e1y, e1z), (e2x, e2y, e2z) = _sun_disc_axes(t, d)
        step = math.tau / nseg
        run = t * wheel                                    # WHEEL: panels travel around the circumference
        body, inner = QPainterPath(), QPainterPath()
        windows = []
        for s in range(nseg):
            u0 = s * step + run + step * 0.10
            u1 = (s + 1) * step + run - step * 0.10
            um = (u0 + u1) * 0.5
            if ((math.cos(um) * e1z + math.sin(um) * e2z) > 0.0) != front:
                continue
            for k in range(2):
                u = lerp(u0, u1, float(k))
                c, sn = math.cos(u), math.sin(u)
                x, y = c * e1x + sn * e2x, c * e1y + sn * e2y
                if k == 0:
                    body.moveTo(QPointF(rho * x, rho * y))
                    inner.moveTo(QPointF((rho - w * 0.5) * x, (rho - w * 0.5) * y))
                else:
                    body.lineTo(QPointF(rho * x, rho * y))
                    inner.lineTo(QPointF((rho - w * 0.5) * x, (rho - w * 0.5) * y))
            for k in range(2):                              # window lights, two rows per panel
                u = lerp(u0, u1, (k + 0.5) / 2.0)
                c, sn = math.cos(u), math.sin(u)
                x, y = c * e1x + sn * e2x, c * e1y + sn * e2y
                for row in (-1, 1):
                    seed = (ri * 97 + s * 7 + k * 2 + (1 if row > 0 else 0)) % 1009
                    h = _ia_hash(seed, 11.0)
                    if h < 0.28:                            # some windows are dark
                        continue
                    tw = 0.55 + 0.45 * math.sin(t * (0.5 + h) + seed)
                    r2 = rho + w * 0.2 * row
                    windows.append((r2 * x, r2 * y, tw))
        p.setBrush(Qt.NoBrush)
        p.setPen(_sun_fpen(_ia_col(flame[0], flame[1], flame[2], 0.12 * depth * a), w + 2.6))     # warm rim light
        p.drawPath(body)
        p.setPen(_sun_fpen(_ia_col(26 + 0.07 * flame[0], 27 + 0.06 * flame[1], 34 + 0.07 * flame[2],
                                   (0.90 if front else 0.72) * a), w))                            # the hull
        p.drawPath(body)
        p.setPen(_sun_fpen(_ia_col(flame[0], flame[1], flame[2], 0.75 * depth * a), 0.5))          # lit inner edge
        p.drawPath(inner)
        p.setPen(Qt.NoPen)
        wr = 0.58 if front else 0.39
        for x, y, tw in windows:
            p.setBrush(_ia_col(255, 255, 255, tw * 0.95 * depth * a))
            p.drawEllipse(QPointF(x, y), wr, wr)

def _ia_sun(p, t, a):
    pal = _sun_palette(_sun_hour(t))
    core, mid, rim, flame = pal
    t *= SUN_SPEED
    p.scale(SUN_SCALE, SUN_SCALE)
    R, TAU = 14.5, math.tau

    def polar(r, ang):
        return QPointF(r * math.cos(ang), r * math.sin(ang))

    # slow solar storm: every 13 s a flare erupts at the limb and a plasma bubble drifts outward
    PERIOD, DUR = 13.0, 5.2
    ev = int(t // PERIOD)
    u = (t % PERIOD) / DUR
    storm = math.sin(math.pi * u) if u < 1.0 else 0.0
    flash = storm * storm
    ev_ang = _ia_hash(ev, 5.0) * TAU
    breathe = 0.5 + 0.5 * math.sin(t * 0.7)

    # 1. soft glow + faint corona streamers (no hard rays)
    _ia_glow(p, 0.0, 0.0, 36.0, rim, (0.20 + 0.06 * breathe + 0.14 * flash) * a)
    _ia_glow(p, 0.0, 0.0, 28.0, mid, (0.30 + 0.07 * breathe + 0.14 * flash) * a)
    _ia_glow(p, 0.0, 0.0, 20.0, core, (0.34 + 0.06 * breathe) * a)
    for i in range(4):
        p.save()
        p.rotate(math.degrees(t * 0.04) + i * 90.0 + 20.0 * math.sin(t * 0.10 + i * 1.3))
        p.scale(1.0, 0.42)
        _ia_glow(p, 15.0, 0.0, 23.0, mid, 0.12 * a)
        p.restore()

    # 2. coronal mass ejection: a slow expanding arc of plasma behind the star
    if storm > 0.01:
        ease = 1.0 - (1.0 - u) ** 2
        span = 60.0 + 70.0 * ease
        rad = R + 3.0 + 18.0 * ease
        fade = (1.0 - u) * smoothstep(u * 5.0)
        arc = QRectF(-rad, -rad, 2.0 * rad, 2.0 * rad)
        start = int((-math.degrees(ev_ang) - span / 2.0) * 16)
        p.setBrush(Qt.NoBrush)
        p.setPen(_ia_pen(_ia_col(flame[0], flame[1], flame[2], 0.38 * fade * a), 4.2 * (1.0 - u) + 1.0))
        p.drawArc(arc, start, int(span * 16))
        p.setPen(_ia_pen(_ia_col(core[0], core[1], core[2], 0.50 * fade * a), 1.0))
        p.drawArc(arc, start, int(span * 16))
        for i in range(14):
            h1, h2 = _ia_hash(i, 81.0), _ia_hash(i, 82.0)
            pt = polar(R + 2.0 + ease * (12.0 + 18.0 * h1), ev_ang + (h2 - 0.5) * (0.3 + 0.9 * ease))
            _ia_dot(p, pt.x(), pt.y(), 0.7 + 0.9 * h1, _ia_col(flame[0], flame[1], flame[2], 0.7 * fade * a))

    # 3. the far side of every disc (the star hides it)
    _sun_discs(p, t, a, False, pal)

    # 4. prominences: slow glowing loops that rise from the limb and settle back
    for i in range(2):
        life = 15.0 + 3.0 * i
        tt = t + i * 7.0
        cyc = int(tt // life)
        env = math.sin(math.pi * ((tt % life) / life)) ** 1.2
        seed = cyc * 5 + i
        a0 = _ia_hash(seed, 61.0) * TAU
        span = 0.30 + 0.26 * _ia_hash(seed, 62.0)
        hgt = (5.0 + 8.0 * _ia_hash(seed, 63.0)) * env
        path = QPainterPath(polar(R - 1.0, a0 - span / 2.0))
        path.quadTo(polar(R + hgt * 1.9, a0), polar(R - 1.0, a0 + span / 2.0))
        p.setBrush(Qt.NoBrush)
        p.setPen(_ia_pen(_ia_col(flame[0], flame[1], flame[2], 0.20 * env * a), 3.8))
        p.drawPath(path)
        p.setPen(_ia_pen(_ia_col(flame[0], flame[1], flame[2], 0.75 * env * a), 1.4))
        p.drawPath(path)
        p.setPen(_ia_pen(_ia_col(core[0], core[1], core[2], 0.70 * env * a), 0.6))
        p.drawPath(path)

    # 5. the star: limb-darkened sphere that slowly rotates, with granulation and sunspots
    g = QRadialGradient(QPointF(0.0, 0.0), R)
    g.setColorAt(0.00, _ia_col(core[0], core[1], core[2], a))
    g.setColorAt(0.40, _ia_col(mid[0], mid[1], mid[2], a))
    g.setColorAt(0.85, _ia_col(rim[0], rim[1], rim[2], a))
    g.setColorAt(1.00, _ia_col(rim[0] * 0.72, rim[1] * 0.72, rim[2] * 0.72, a))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(0.0, 0.0), R, R)

    p.save()
    clip = QPainterPath()
    clip.addEllipse(QPointF(0.0, 0.0), R, R)
    p.setClipPath(clip)
    p.rotate(-12.0)                                        # tilt of the rotation axis
    ROT = 0.13                                             # rad/s: one turn in ~48 s, heavy and slow
    for i in range(46):
        h1, h2, h3 = _ia_hash(i, 71.0), _ia_hash(i, 72.0), _ia_hash(i, 73.0)
        lat = math.asin(2.0 * h1 - 1.0)
        lon = h2 * TAU + t * ROT
        z = math.cos(lat) * math.cos(lon)                  # facing us?
        if z <= 0.04:
            continue
        x, y = R * math.cos(lat) * math.sin(lon), R * math.sin(lat)
        flick = 0.5 + 0.5 * math.sin(t * 0.5 + i * 2.1)
        rad = (2.2 + 2.6 * h3) * (0.55 + 0.45 * z)
        if i % 3 == 0:
            _ia_glow(p, x, y, rad, (rim[0] * 0.5, rim[1] * 0.5, rim[2] * 0.5), 0.20 * z * a)
        else:
            _ia_glow(p, x, y, rad, core, (0.10 + 0.22 * flick) * z * a)
    for lon0, lat0 in ((0.9, 0.35), (3.4, -0.30)):         # sunspots ride the rotation
        lon = lon0 + t * ROT
        z = math.cos(lat0) * math.cos(lon)
        if z <= 0.08:
            continue
        p.save()
        p.translate(R * math.cos(lat0) * math.sin(lon), R * math.sin(lat0))
        p.scale(max(z, 0.12), 1.0)
        _ia_dot(p, 0.0, 0.0, 2.9, _ia_col(rim[0] * 0.6, rim[1] * 0.6, rim[2] * 0.6, 0.45 * z * a))
        _ia_dot(p, 0.0, 0.0, 1.5, _ia_col(rim[0] * 0.25, rim[1] * 0.25, rim[2] * 0.25, 0.85 * z * a))
        p.restore()
    p.restore()

    if storm > 0.01:                                       # the flare itself
        fp = polar(R, ev_ang)
        _ia_glow(p, fp.x(), fp.y(), 6.0 + 10.0 * storm, core, 0.85 * storm * a)
        _ia_sparkle(p, fp.x(), fp.y(), 2.5 + 7.0 * storm, _ia_col(255, 255, 255, 0.9 * storm * a))
        _ia_glow(p, 0.0, 0.0, R * 1.3, core, 0.22 * flash * a)

    # 6. the near side of every disc: it passes over the star and covers part of its glow
    _sun_discs(p, t, a, True, pal)


_ICON_DRAWERS = {
    "dog": _ia_dog, "sakura": _ia_sakura, "crystal": _ia_crystal, "saturn": _ia_saturn,
    "flame": _ia_flame, "rain": _ia_rain, "galaxy": _ia_galaxy, "moon": _ia_moon, "snowflake": _ia_snowflake, "snowFlake": _ia_snowFlake, "sun": _ia_sun,
}

def draw_icon_anim(p, kind, rect, t_in, clock, alpha=1.0):
    """Paint one animated scene into `rect` (a QRectF). t_in is the 0..1 intro, clock is seconds."""
    fn = _ICON_DRAWERS.get(kind)
    if fn is None:
        return
    pop = smoothstep(t_in * 1.5)
    a = alpha * pop
    if a <= 0.003:
        return
    s = min(rect.width() / ICON_W, rect.height() / ICON_H) * (0.72 + 0.28 * pop)
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    p.translate(rect.center())
    p.scale(s, s)
    try:
        fn(p, clock, a)
    finally:
        p.restore()


class IconTile(QWidget):
    """A live, clickable preview card in Settings > Island icon."""
    clicked = Signal(str)

    def __init__(self, key, title, selected=False, parent=None):
        super().__init__(parent)
        self.key, self.title, self.selected = key, title, selected
        self._hover = False
        self.setFixedSize(150, 98)
        self.setCursor(Qt.PointingHandCursor)

    def set_selected(self, v):
        self.selected = v
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.key)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        r = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        if self.selected:
            p.setPen(QPen(COL_CYAN, 1.6))
        else:
            p.setPen(QPen(QColor(255, 255, 255, 64 if self._hover else 28), 1.0))
        p.setBrush(QColor(8, 9, 9))
        p.drawRoundedRect(r, 16, 16)
        art = QRectF(r.left() + 10, r.top() + 8, r.width() - 20, r.height() - 38)
        clock = time.monotonic() % 100000.0
        if self.key == "cube":
            draw_cube(p, art.center().x() - 9.2, art.center().y() - 9.2, 7.0, 4.4, 1.0, clock, None, 1.0)
        else:
            draw_icon_anim(p, self.key, art, 1.0, clock, 1.0)
        p.setPen(QColor(235, 238, 238) if self.selected else QColor(150, 155, 155))
        p.setFont(display_font(11, QFont.Medium, 0.3))
        p.drawText(QRectF(r.left() + 6, r.bottom() - 26, r.width() - 12, 22), Qt.AlignCenter, self.title)
        p.end()


DISPLAY_FAMILIES = ["Segoe UI Variable Display", "Segoe UI"]
GLOW_COLOR = QColor(255, 255, 255)

_FONT_CACHE = {}
_METRICS = {}

def display_font(px, weight=QFont.Normal, spacing=0.0):
    """Cached on purpose: building/matching fonts every frame is what makes painted UI stutter."""
    key = (int(px), getattr(weight, "value", weight), spacing)
    f = _FONT_CACHE.get(key)
    if f is None:
        f = QFont()
        f.setFamilies(DISPLAY_FAMILIES)
        f.setPixelSize(int(px))
        f.setWeight(weight)
        f.setStyleStrategy(QFont.PreferAntialias)
        f.setHintingPreference(QFont.PreferNoHinting)
        if spacing:
            f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
        _FONT_CACHE[key] = f
    return f

def _font_metrics(font):
    m = _METRICS.get(id(font))
    if m is None:
        fm = QFontMetricsF(font)
        dw = max(fm.horizontalAdvance(d) for d in "0123456789")   # tabular: digits never jiggle
        cw = fm.horizontalAdvance(":") + fm.height() * 0.05
        m = (fm, dw, cw)
        _METRICS[id(font)] = m
    return m

def _time_cells(text, font):
    fm, dw, cw = _font_metrics(font)
    return [cw if ch == ":" else dw for ch in text], fm

def time_width(text, font):
    return sum(_time_cells(text, font)[0])

TIME_STYLES = [
    ("roll", "Roll up"), ("drop", "Drop down"), ("fade", "Fade"), ("slide", "Slide"),
    ("zoom", "Zoom"), ("flip", "Flip"), ("bounce", "Bounce"), ("glitch", "Glitch"),
    ("none", "None (instant)"),
]
TIME_STYLE_KEYS = [k for k, _ in TIME_STYLES]

def out_back(x):
    x = clamp(x, 0.0, 1.0)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * (x - 1.0) ** 3 + c1 * (x - 1.0) ** 2

def _glyph(p, ch, x, base, color, alpha, dx=0.0, dy=0.0, sx=1.0, sy=1.0, pivot=None):
    """Draw one character with alpha, offset and optional scale about a pivot."""
    a = clamp(color.alphaF() * alpha, 0.0, 1.0)
    if a <= 0.003:
        return
    c = QColor(color)
    c.setAlphaF(a)
    p.setPen(c)
    if sx == 1.0 and sy == 1.0:
        p.drawText(QPointF(x + dx, base + dy), ch)
        return
    px, py = pivot if pivot else (x, base)
    p.save()
    p.translate(dx, dy)
    p.translate(px, py)
    p.scale(max(sx, 0.001), max(sy, 0.001))
    p.translate(-px, -py)
    p.drawText(QPointF(x, base), ch)
    p.restore()

def _swap_char(p, style, t, pc, ch, ox, nx, base, fm, color, alpha):
    """A digit changes from pc to ch. t runs 0..1, e is the eased version."""
    cap = fm.capHeight()
    travel = cap * 0.85
    e = 1.0 - (1.0 - t) ** 3
    midy = base - cap / 2.0
    ocx = ox + fm.horizontalAdvance(pc) / 2.0
    ncx = nx + fm.horizontalAdvance(ch) / 2.0
    if style == "drop":
        _glyph(p, pc, ox, base, color, alpha * (1.0 - e), dy=travel * e)
        _glyph(p, ch, nx, base, color, alpha * e, dy=-travel * (1.0 - e))
    elif style == "fade":
        _glyph(p, pc, ox, base, color, alpha * (1.0 - e))
        _glyph(p, ch, nx, base, color, alpha * e)
    elif style == "slide":
        run = fm.horizontalAdvance("0") * 1.1
        _glyph(p, pc, ox, base, color, alpha * (1.0 - e), dx=-run * e)
        _glyph(p, ch, nx, base, color, alpha * e, dx=run * (1.0 - e))
    elif style == "zoom":
        _glyph(p, pc, ox, base, color, alpha * (1.0 - e), sx=1.0 + 0.7 * e, sy=1.0 + 0.7 * e, pivot=(ocx, midy))
        k = 0.35 + 0.65 * e
        _glyph(p, ch, nx, base, color, alpha * e, sx=k, sy=k, pivot=(ncx, midy))
    elif style == "flip":
        if t < 0.5:
            _glyph(p, pc, ox, base, color, alpha, sx=1.0, sy=1.0 - 2.0 * t, pivot=(ocx, midy))
        else:
            _glyph(p, ch, nx, base, color, alpha, sx=1.0, sy=2.0 * t - 1.0, pivot=(ncx, midy))
    elif style == "bounce":
        eb = out_back(t)
        _glyph(p, pc, ox, base, color, alpha * (1.0 - e), dy=-travel * 0.6 * e)
        _glyph(p, ch, nx, base, color, alpha * smoothstep(t / 0.35), dy=travel * (1.0 - eb))
    elif style == "glitch":
        if t < 0.62:
            j = math.sin(t * 90.0 + ord(ch)) * (1.0 - t) * 3.5
            if int(t * 22.0) % 2 == 0:
                _glyph(p, pc, ox, base, color, alpha, dx=j)
            else:
                _glyph(p, ch, nx, base, color, alpha, dx=-j)
        else:
            _glyph(p, ch, nx, base, color, alpha)
    else:  # roll (the original look)
        _glyph(p, pc, ox, base, color, alpha * (1.0 - e), dy=-travel * e)
        _glyph(p, ch, nx, base, color, alpha * e, dy=travel * (1.0 - e))

def _time_pass(p, text, prev, t, x, y_center, font, color, alpha, style):
    cells, fm = _time_cells(text, font)
    base = y_center + fm.capHeight() / 2.0
    animating = style != "none" and t < 1.0
    cx = x
    for i, (ch, pc, w) in enumerate(zip(text, prev, cells)):
        # the "D" after a number (days left) is red
        col = COL_RED if (ch == "D" and i > 0 and text[i - 1].isdigit()) else color
        nx = cx + (w - fm.horizontalAdvance(ch)) / 2.0
        if animating and ch != pc:
            ox = cx + (w - fm.horizontalAdvance(pc)) / 2.0
            _swap_char(p, style, t, pc, ch, ox, nx, base, fm, col, alpha)
        else:
            _glyph(p, ch, nx, base, col, alpha)
        cx += w
def draw_time(p, text, prev, t, x, y_center, font, color, alpha=1.0, glow=0.0, style="roll"):
    """Clock / countdown text. A changing digit animates using the chosen style."""
    if alpha <= 0.003:
        return
    p.setFont(font)
    prev = prev if prev and len(prev) == len(text) else text
    _time_pass(p, text, prev, clamp(t, 0.0, 1.0), x, y_center, font, color, alpha,
               style if style in TIME_STYLE_KEYS else "roll")

def draw_glow_text(p, x, base, text, font, color, glow):
    p.setFont(font)
    p.setPen(mix_color(color, QColor(255, 255, 255), glow * 0.9))
    p.drawText(QPointF(x, base), text)

def dist_to_rect(px, py, r):
    dx = max(r.left() - px, 0.0, px - r.right())
    dy = max(r.top() - py, 0.0, py - r.bottom())
    return math.hypot(dx, dy)

# ----------------------------------------------------------------------------
# Dot-matrix art: Nothing-style digits, equaliser, skull, countdowns
# ----------------------------------------------------------------------------

def _draw_points(p, pts, d, color):
    """Batch-draw round dots of diameter d."""
    if not pts:
        return
    try:
        p.setPen(QPen(color, d, Qt.SolidLine, Qt.RoundCap))
        p.drawPoints(QPolygonF(pts))
    except Exception:
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        r = d / 2.0
        for pt in pts:
            p.drawEllipse(pt, r, r)

DOT_GLYPHS = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    ":": ["0", "0", "1", "0", "1", "0", "0"],
    "-": ["000", "000", "000", "111", "000", "000", "000"],
    " ": ["00", "00", "00", "00", "00", "00", "00"],
}

def dot_text_cols(text):
    cols = 0
    for i, ch in enumerate(text):
        g = DOT_GLYPHS.get(ch, DOT_GLYPHS[" "])
        cols += len(g[0]) + (1 if i else 0)
    return cols

def draw_dot_text(p, text, cx, cy, pitch, color, alpha=1.0, unlit_alpha=0.10, accent=None):
    """Text built from a 5x7 dot matrix. A 'D' is drawn in the accent colour if one is given."""
    if alpha <= 0.004 or not text:
        return
    cols = dot_text_cols(text)
    d = pitch * 0.66
    x0 = cx - cols * pitch / 2.0
    y0 = cy - 7 * pitch / 2.0
    lit, lit_accent, off = [], [], []
    col = 0
    for i, ch in enumerate(text):
        g = DOT_GLYPHS.get(ch, DOT_GLYPHS[" "])
        if i:
            col += 1
        for gx in range(len(g[0])):
            for gy in range(7):
                pt = QPointF(x0 + (col + gx + 0.5) * pitch, y0 + (gy + 0.5) * pitch)
                if g[gy][gx] != "1":
                    off.append(pt)
                elif accent is not None and ch == "D":
                    lit_accent.append(pt)
                else:
                    lit.append(pt)
        col += len(g[0])
    c_off = QColor(255, 255, 255); c_off.setAlphaF(clamp(unlit_alpha * alpha, 0, 1))
    c_on = QColor(color); c_on.setAlphaF(clamp(color.alphaF() * alpha, 0, 1))
    _draw_points(p, off, d * 0.8, c_off)
    _draw_points(p, lit, d, c_on)
    if lit_accent:
        c_ac = QColor(accent); c_ac.setAlphaF(clamp(accent.alphaF() * alpha, 0, 1))
        _draw_points(p, lit_accent, d, c_ac)

class VizEngine:
    """Equaliser. Reacts to the audio playing on this PC (WASAPI loopback) when
    pyaudiowpatch + numpy are installed; otherwise it falls back to a simulated beat."""
    BANDS = 24

    def __init__(self):
        self.levels = [0.12] * self.BANDS
        self._t = random.random() * 20.0
        self._last = time.monotonic()
        self._target = [0.0] * self.BANDS
        self.audio_ok = False
        self._stream = None
        self._pa = None
        self._start_audio()

    # ---------------- real audio ----------------
    def _start_audio(self):
        try:
            import numpy as np
            import pyaudiowpatch as pyaudio
            pa = pyaudio.PyAudio()
            wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            dev = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
            if not dev.get("isLoopbackDevice"):
                for lb in pa.get_loopback_device_info_generator():
                    if dev["name"] in lb["name"]:
                        dev = lb
                        break
            channels = max(1, int(dev["maxInputChannels"]))
            rate = int(dev["defaultSampleRate"])
            n = 1024
            window = np.hanning(n)
            # log-spaced band edges, 40 Hz .. 16 kHz
            edges = np.geomspace(40.0, min(16000.0, rate / 2.0 - 1), self.BANDS + 1)
            freqs = np.fft.rfftfreq(n, 1.0 / rate)
            idx = [(int(np.searchsorted(freqs, edges[i])),
                    max(int(np.searchsorted(freqs, edges[i + 1])), int(np.searchsorted(freqs, edges[i])) + 1))
                   for i in range(self.BANDS)]

            def callback(in_data, frame_count, time_info, status):
                try:
                    x = np.frombuffer(in_data, dtype=np.int16).astype(np.float32) / 32768.0
                    x = x.reshape(-1, channels).mean(axis=1)
                    if len(x) >= n:
                        mag = np.abs(np.fft.rfft(x[:n] * window)) / (n / 4.0)
                        out = []
                        for i, (a, b) in enumerate(idx):
                            m = float(mag[a:b].max())
                            db = 20.0 * math.log10(m + 1e-6)
                            tilt = 6.0 * i / (self.BANDS - 1)        # treble carries less energy: lift it
                            out.append(clamp((db + tilt + 55.0) / 50.0, 0.0, 1.0))
                        self._target = out
                except Exception:
                    pass
                return (None, pyaudio.paContinue)

            self._pa = pa
            self._stream = pa.open(format=pyaudio.paInt16, channels=channels, rate=rate,
                                   frames_per_buffer=n, input=True,
                                   input_device_index=dev["index"], stream_callback=callback)
            self.audio_ok = True
        except Exception:
            self.audio_ok = False     # missing library / no loopback device: use the simulation

    # ---------------- per-frame update ----------------
    def update(self):
        now = time.monotonic()
        dt = now - self._last
        if dt < 0.012:
            return
        self._last = now
        dt = min(dt, 0.1)
        self._t += dt
        n = self.BANDS
        if self.audio_ok:
            for i in range(n):
                target = self._target[i]
                cur = self.levels[i]
                k = min(1.0, dt * (22.0 if target > cur else 6.0))   # fast attack, slow fall
                self.levels[i] = max(0.04, cur + (target - cur) * k)
            return
        t = self._t
        kick = max(0.0, math.sin(t * 2.6)) ** 5
        snare = max(0.0, math.sin(t * 1.3 + 1.0)) ** 8
        for i in range(n):
            x = i / (n - 1)
            drift = 0.5 + 0.5 * math.sin(t * (1.9 + 0.31 * i) + i * 1.17)
            drift2 = 0.5 + 0.5 * math.sin(t * (3.7 + 0.17 * i) + i * 0.61)
            punch = (1.0 - x) * 0.60 * kick + (0.25 + 0.5 * x) * 0.35 * snare
            sparkle = 0.14 * max(0.0, math.sin(t * (7.0 + i * 0.9) + i * 2.1))
            target = clamp(0.10 + 0.34 * drift + 0.18 * drift2 + punch + sparkle, 0.05, 1.0)
            cur = self.levels[i]
            k = min(1.0, dt * (18.0 if target > cur else 5.0))
            self.levels[i] = cur + (target - cur) * k
def draw_viz(p, rect, levels, rows, alpha=1.0, aspect=1.25):
    """Dot-matrix equaliser coloured with the same day/night palette as the cube."""
    if alpha <= 0.004 or rect.width() < 4 or rect.height() < 4:
        return
    ch = rect.height() / rows
    cols = max(3, int(rect.width() / (ch * aspect)))
    cw = rect.width() / cols
    d = min(cw, ch) * 0.64
    f = day_factor()
    n = len(levels)
    off_c = QColor(255, 255, 255); off_c.setAlphaF(clamp(0.10 * alpha, 0, 1))
    for c in range(cols):
        lv = levels[min(n - 1, int(c * n / cols))]
        lit = lv * rows
        full = int(lit)
        part = lit - full
        col = cube_dot_color(c / max(1, cols - 1), f)
        on_c = QColor(col); on_c.setAlphaF(clamp(alpha, 0, 1))
        on, off, partial = [], [], None
        for r in range(rows):
            pt = QPointF(rect.left() + (c + 0.5) * cw, rect.bottom() - (r + 0.5) * ch)
            if r < full:
                on.append(pt)
            elif r == full and part > 0.06:
                partial = pt
            else:
                off.append(pt)
        _draw_points(p, off, d * 0.8, off_c)
        _draw_points(p, on, d, on_c)
        if partial is not None:
            pc = QColor(col); pc.setAlphaF(clamp(part * alpha, 0, 1))
            _draw_points(p, [partial], d, pc)

# ---- the deadline skull ------------------------------------------------------
SKULL = [
    "...#####...",
    ".#########.",
    "###########",
    "###########",
    "##..###..##",
    "##..###..##",
    "###########",
    "#####.#####",
    ".#########.",
    "..#.#.#.#..",
    "..#.#.#.#..",
]
SK_FORM = 1.5       # dots appear one by one (white)
SK_RED_AT = 1.95    # the whole skull flashes red
SK_FADE_AT = 2.45   # dots fade away
SK_TOTAL = 3.3

def build_skull_cells(seed=None):
    rng = random.Random(seed)
    cells = []
    for r, row in enumerate(SKULL):
        for c, ch in enumerate(row):
            if ch == "#":
                order = 0.6 * (r / (len(SKULL) - 1)) + 0.4 * rng.random()
                cells.append((r, c, order, rng.random() * 0.45))
    return cells

def skull_cover(t):
    """0..1: how much the skull hides whatever the island normally shows."""
    if t < 0:
        return 0.0
    return min(smoothstep(t / 0.28), 1.0 - smoothstep((t - (SK_TOTAL - 0.6)) / 0.5))

def paint_skull(p, rect, t, cells):
    if t < 0 or not cells:
        return
    rows, cols = len(SKULL), len(SKULL[0])
    pitch = clamp((rect.height() - 12.0) / rows, 2.0, 7.0)
    d = pitch * 0.62
    cx, cy = rect.center().x(), rect.center().y()
    x0 = cx - cols * pitch / 2.0
    y0 = cy - rows * pitch / 2.0
    red_k = smoothstep((t - SK_RED_AT) / 0.12)

    # faint dot grid (the Nothing OS canvas) the skull is drawn on
    grid_a = smoothstep(t / 0.35) * (1.0 - smoothstep((t - SK_FADE_AT) / 0.8))
    if grid_a > 0.01:
        c0 = int(math.floor((rect.left() + 8.0 - x0) / pitch))
        c1 = int(math.ceil((rect.right() - 8.0 - x0) / pitch))
        r0 = int(math.floor((rect.top() + 5.0 - y0) / pitch))
        r1 = int(math.ceil((rect.bottom() - 5.0 - y0) / pitch))
        pts = [QPointF(x0 + (c + 0.5) * pitch, y0 + (r + 0.5) * pitch)
               for r in range(r0, r1) for c in range(c0, c1)]
        _draw_points(p, pts, d * 0.7, QColor(255, 255, 255, int(34 * grid_a)))

    # red flash behind the skull at the moment it turns red
    flash = red_k * (1.0 - smoothstep((t - SK_RED_AT) / 0.55))
    if flash > 0.01:
        g = QRadialGradient(cx, cy, pitch * 9.0)
        g.setColorAt(0.0, QColor(215, 25, 33, int(90 * flash)))
        g.setColorAt(1.0, QColor(215, 25, 33, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, cy), pitch * 9.0, pitch * 9.0)

    dot_col = mix_color(QColor(244, 244, 244), COL_RED, red_k)
    p.setPen(Qt.NoPen)
    for r, c, order, fade_delay in cells:
        k = (t - order * (SK_FORM - 0.4)) / 0.4
        if k <= 0.0:
            continue
        grow = out_back(k)
        a = smoothstep(k / 0.45) * (1.0 - smoothstep((t - SK_FADE_AT - fade_delay) / 0.4))
        if a <= 0.01:
            continue
        col = QColor(dot_col)
        col.setAlphaF(clamp(a, 0.0, 1.0))
        p.setBrush(col)
        rad = d / 2.0 * clamp(grow, 0.0, 1.25)
        p.drawEllipse(QPointF(x0 + (c + 0.5) * pitch, y0 + (r + 0.5) * pitch), rad, rad)

# ---- dates, deadlines -----------------------------------------------------------
def parse_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None

def days_left(s):
    d = parse_date(s or "")
    return None if d is None else (d - datetime.now().date()).days

def countdown_dot_text(s):
    n = days_left(s)
    if n is None:
        return "--"
    return f"{n}D" if n >= 0 else f"-{abs(n)}D"

def countdown_compact_text(s):
    n = days_left(s)
    if n is None:
        return "--D"
    if n == 0:
        return "TODAY"
    if n < 0:
        return "PAST"
    return f"{n}D"

def parse_deadline(task):
    s = task.get("deadline")
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None

def fmt_remaining(seconds):
    s = int(seconds)
    if s < 0:
        return "OVERDUE"
    d, rem = divmod(s, 86400)
    h, rem = divmod(rem, 3600)
    m, sec = divmod(rem, 60)
    if d:
        return f"{d}d {h}h"
    if h:
        return f"{h}h {m:02d}m"
    return f"{m:02d}:{sec:02d}"

# ---- menu boxes ---------------------------------------------------------------------
BOX_UNITS = {"small": 1, "medium": 2, "large": 3}
BOX_GAP = 8.0
BOX_MAX = 4

def layout_boxes(boxes, width, max_h):
    """Pack boxes into rows of three units. Returns ([(box, (x, y, w, h))], total_height)."""
    cw = (width - 2 * BOX_GAP) / 3.0
    rows, cur, used = [], [], 0
    for b in list(boxes)[:BOX_MAX]:
        u = BOX_UNITS.get(b.get("size", "small"), 1)
        if used + u > 3 and cur:
            rows.append(cur); cur, used = [], 0
        cur.append((b, u)); used += u
    if cur:
        rows.append(cur)
    out, y = [], 0.0
    for row in rows:
        rh = 90.0 if any(u == 3 for _, u in row) else 64.0
        if y + rh > max_h + 0.5:
            break
        x = 0.0
        for b, u in row:
            w = u * cw + (u - 1) * BOX_GAP
            out.append((b, (x, y, w, rh)))
            x += w + BOX_GAP
        y += rh + BOX_GAP
    return out, (max(0.0, y - BOX_GAP) if out else 0.0)

REST_KINDS = [("clock", "Current time"), ("timer", "Timer countdown"),
              ("viz", "Music wave visualiser"), ("date", "Days until a date")]
BOX_SIZES = [("small", "Small (1/3 width)"), ("medium", "Medium (2/3 width)"), ("large", "Large (full width)")]
ANIM_ROWS = [
    ("menu_clock", "Menu clock", "The big timer inside the opened menu"),
    ("hover_clock", "Hover clock", "The time on the stage that opens when you hover"),
    ("rest_time", "Resting \u00b7 current time", "Clock digits in the small resting capsule"),
    ("rest_timer", "Resting \u00b7 timer", "Countdown digits in the small resting capsule"),
]


class GlowLabel(QLabel):
    """Text that lights up softly as the cursor approaches it."""
    def __init__(self, text, px, weight, color, spacing=0.0, align=Qt.AlignLeft | Qt.AlignVCenter, parent=None):
        super().__init__(text, parent)
        self._font = display_font(px, weight, spacing)
        self.setFont(self._font)
        self._color = QColor(color)
        self.glow = 0.0
        self.setAlignment(align)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def sizeHint(self):
        fm = QFontMetricsF(self._font)
        return QSize(int(fm.horizontalAdvance(self.text())) + 4, int(fm.height()) + 4)

    def minimumSizeHint(self):
        return self.sizeHint()

    def _text_x(self):
        fm = QFontMetricsF(self._font)
        r = QRectF(self.contentsRect())
        w = fm.horizontalAdvance(self.text())
        al = self.alignment()
        if al & Qt.AlignRight: return r.right() - w, w
        if al & Qt.AlignHCenter: return r.center().x() - w / 2.0, w
        return r.left(), w

    def glow_rect(self):
        x, w = self._text_x()
        return QRectF(x, 0, w, self.height())

    def step_glow(self, target, dt):
        k = min(1.0, dt * (12.0 if target > self.glow else 5.0))
        g = self.glow + (target - self.glow) * k
        if g < 0.01 and target <= 0.0:
            g = 0.0
        if abs(g - self.glow) > 0.003:
            self.glow = g
            self.update()
            return True
        return False

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        fm = QFontMetricsF(self._font)
        x, _ = self._text_x()
        r = QRectF(self.contentsRect())
        base = r.center().y() + (fm.ascent() - fm.descent()) / 2.0
        draw_glow_text(p, x, base, self.text(), self._font, self._color, self.glow)
        p.end()

# ----------------------------------------------------------------------------
# Reusable animated widgets
# ----------------------------------------------------------------------------

class AnimatedButton(QPushButton):
    """Custom-painted pill button with smooth hover/press transitions."""
    def __init__(self, text, kind="ghost", parent=None):
        super().__init__(text, parent)
        self.kind = kind  # ghost | primary | danger | icon
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self._hover = 0.0
        self._press = 0.0
        self._h_anim = QVariantAnimation(self)
        self._h_anim.valueChanged.connect(self._set_hover)
        self._p_anim = QVariantAnimation(self)
        self._p_anim.valueChanged.connect(self._set_press)
        self.setMinimumHeight(34)

    def _set_hover(self, v):
        self._hover = float(v); self.update()

    def _set_press(self, v):
        self._press = float(v); self.update()

    def _go(self, anim, start, to, ms, curve=QEasingCurve.OutCubic):
        anim.stop()
        anim.setStartValue(float(start))
        anim.setEndValue(float(to))
        anim.setDuration(ms)
        anim.setEasingCurve(curve)
        anim.start()

    def enterEvent(self, e):
        self._go(self._h_anim, self._hover, 1.0, 220); super().enterEvent(e)

    def leaveEvent(self, e):
        self._go(self._h_anim, self._hover, 0.0, 320); super().leaveEvent(e)

    def mousePressEvent(self, e):
        self._go(self._p_anim, self._press, 1.0, 90); super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._go(self._p_anim, self._press, 0.0, 380, QEasingCurve.OutBack); super().mouseReleaseEvent(e)

    def sizeHint(self):
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self.text()) + 28, 34)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        sc = 1.0 - 0.035 * self._press
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.translate(r.center()); p.scale(sc, sc); p.translate(-r.center())
        radius = r.height() / 2
        if self.kind == "primary":
            bg = mix_color(QColor(240, 240, 240), QColor(255, 255, 255), self._hover)
            border = QColor(255, 255, 255, 0)
            fg = QColor(8, 8, 8)
        elif self.kind == "overdue":
            bg = mix_color(QColor(215, 25, 33, 46), QColor(215, 25, 33, 96), self._hover)
            border = mix_color(QColor(215, 25, 33, 150), QColor(255, 70, 70, 230), self._hover)
            fg = mix_color(QColor(255, 130, 130), QColor(255, 255, 255), self._hover)
        elif self.kind == "danger":
            bg = mix_color(QColor(255, 255, 255, 0), QColor(215, 25, 33, 70), self._hover)
            border = mix_color(QColor(255, 255, 255, 0), QColor(215, 25, 33, 160), self._hover)
            fg = mix_color(QColor(190, 190, 190), QColor(255, 255, 255), self._hover)
        else:
            bg = mix_color(QColor(255, 255, 255, 14), QColor(255, 255, 255, 40), self._hover)
            border = mix_color(QColor(255, 255, 255, 34), QColor(255, 255, 255, 120), self._hover)
            fg = mix_color(QColor(225, 225, 225), QColor(255, 255, 255), self._hover)
        p.setPen(QPen(border, 1))
        p.setBrush(bg)
        p.drawRoundedRect(r, radius, radius)
        p.setPen(fg)
        p.setFont(display_font(17 if self.text() in ('+', '×', '−') else 12, QFont.Medium, 0.2))
        p.drawText(r, Qt.AlignCenter, self.text())
        p.end()


class SegmentedControl(QWidget):
    """Focus / Short / Long selector with a sliding pill indicator."""
    changed = Signal(str)

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.items = items  # list of (value, label)
        self.index = 0
        self.setFixedHeight(34)
        self.setCursor(Qt.PointingHandCursor)
        self._pos = Spring(0.0, stiffness=360, damping=0.72)
        self._timer = QTimer(self)
        self._timer.setInterval(8)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._clock = QElapsedTimer()

    def current(self):
        return self.items[self.index][0]

    def set_current(self, value, animate=True):
        for i, (v, _) in enumerate(self.items):
            if v == value:
                self.index = i
                self._pos.target = float(i)
                if not animate:
                    self._pos.snap(i)
                    self.update()
                else:
                    self._clock.start()
                    self._timer.start()
                return

    def _tick(self):
        dt = min(0.03, max(0.001, self._clock.restart() / 1000.0))
        self._pos.step(dt)
        self.update()
        if self._pos.at_rest(0.002):
            self._pos.snap(self._pos.target)
            self._timer.stop()

    def mousePressEvent(self, e):
        w = self.width() / len(self.items)
        i = int(clamp(e.position().x() // w, 0, len(self.items) - 1))
        if i != self.index:
            self.set_current(self.items[i][0])
            self.changed.emit(self.items[i][0])

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(QColor(255, 255, 255, 10))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        seg = r.width() / len(self.items)
        pill = QRectF(r.x() + 3 + self._pos.value * seg, r.y() + 3, seg - 6, r.height() - 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(244, 244, 244))
        p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        p.setFont(display_font(12, QFont.Medium, 0.2))
        for i, (_, label) in enumerate(self.items):
            cell = QRectF(r.x() + i * seg, r.y(), seg, r.height())
            # text colour follows the pill as it slides past
            overlap = clamp(1.0 - abs(self._pos.value - i), 0.0, 1.0)
            p.setPen(mix_color(QColor(190, 190, 190), QColor(8, 8, 8), smoothstep(overlap)))
            p.drawText(cell, Qt.AlignCenter, label)
        p.end()


class SmoothProgress(QWidget):
    """Thin progress line that glides instead of stepping once per second."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(4)
        self._value = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(self._set)

    def _set(self, v):
        self._value = float(v); self.update()

    def animate_to(self, v, ms=950, curve=QEasingCurve.Linear):
        self._anim.stop()
        self._anim.setStartValue(self._value)
        self._anim.setEndValue(float(v))
        self._anim.setDuration(ms)
        self._anim.setEasingCurve(curve)
        self._anim.start()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 36))
        p.drawRoundedRect(r, 2, 2)
        if self._value > 0:
            w = max(4.0, r.width() * self._value)
            p.setBrush(QColor(244, 244, 244))
            p.drawRoundedRect(QRectF(r.x(), r.y(), w, r.height()), 2, 2)
        p.end()


class TimeWidget(QWidget):
    """Large countdown in the display face, with rolling digits."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.font_ = display_font(54, QFont.Light)
        self.text = "25:00"
        self.prev = "25:00"
        self._t = 1.0
        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(self._set_t)
        self.glow = 0.0
        self.time_style = "roll"
        self.setFixedHeight(64)
        self._fit()

    def _fit(self):
        self.setFixedWidth(int(time_width(self.text, self.font_)) + 6)

    def _set_t(self, v):
        self._t = float(v); self.update()

    def set_text(self, text):
        if text == self.text:
            return
        self.prev = self.text
        self.text = text
        self._fit()
        self._anim.stop()
        self._anim.setStartValue(0.0); self._anim.setEndValue(1.0)
        self._anim.setDuration(440 if self.time_style in ("bounce", "flip", "glitch") else 340)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.start()

    def glow_rect(self):
        return QRectF(self.rect())

    def step_glow(self, target, dt):
        k = min(1.0, dt * (12.0 if target > self.glow else 5.0))
        g = self.glow + (target - self.glow) * k
        if g < 0.01 and target <= 0.0:
            g = 0.0
        if abs(g - self.glow) > 0.003:
            self.glow = g
            self.update()
            return True
        return False

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        draw_time(p, self.text, self.prev, self._t, 3, self.height() / 2.0, self.font_, COL_WHITE, 1.0, self.glow, self.time_style)
        p.end()

# ----------------------------------------------------------------------------
# Settings / menu widgets
# ----------------------------------------------------------------------------

class ThemedSlider(QWidget):
    """A volume-bar style line. The fill uses the same time-of-day palette as the 3x3 cube.
    0% = effect off, 100% = the original feel, 200% = double."""
    valueChanged = Signal(float)

    def __init__(self, title, value=1.0, parent=None):
        super().__init__(parent)
        self.title = title
        self._v = clamp(float(value), 0.0, 2.0)
        self.setFixedHeight(50)
        self.setMinimumWidth(240)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self._t0 = QElapsedTimer(); self._t0.start()
        self._shimmer = QTimer(self)
        self._shimmer.setInterval(60)
        self._shimmer.timeout.connect(self.update)
        self._shimmer.start()

    def value(self):
        return self._v

    def setValue(self, v, emit=True):
        v = round(clamp(float(v), 0.0, 2.0) * 20.0) / 20.0
        if abs(v - self._v) > 1e-9:
            self._v = v
            self.update()
            if emit:
                self.valueChanged.emit(v)

    def _track(self):
        return QRectF(8.0, 33.0, max(10.0, self.width() - 16.0), 6.0)

    def _from_x(self, x):
        tr = self._track()
        self.setValue((x - tr.left()) / tr.width() * 2.0)

    def mousePressEvent(self, e):
        self.setFocus()
        self._from_x(e.position().x())
        e.accept()

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self._from_x(e.position().x())

    def mouseDoubleClickEvent(self, e):
        self.setValue(1.0)

    def wheelEvent(self, e):
        self.setValue(self._v + (0.05 if e.angleDelta().y() > 0 else -0.05))
        e.accept()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Right, Qt.Key_Up):
            self.setValue(self._v + 0.05)
        elif e.key() in (Qt.Key_Left, Qt.Key_Down):
            self.setValue(self._v - 0.05)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        tr = self._track()
        f = day_factor()
        c0, c1 = cube_dot_color(0.0, f), cube_dot_color(1.0, f)
        cm = cube_dot_color(0.5, f)
        pct = int(round(self._v * 100))
        p.setFont(display_font(12, QFont.Medium, 0.2))
        p.setPen(QColor(222, 226, 226))
        p.drawText(QRectF(8, 4, self.width() - 80, 20), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setPen(cm)
        p.drawText(QRectF(self.width() - 72, 4, 64, 20), Qt.AlignRight | Qt.AlignVCenter, f"{pct}%")
        # groove
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 34))
        p.drawRoundedRect(tr, 3, 3)
        # 100% marker
        mx = tr.left() + tr.width() * 0.5
        p.setBrush(QColor(255, 255, 255, 70))
        p.drawRoundedRect(QRectF(mx - 0.75, tr.top() - 6, 1.5, 6), 0.75, 0.75)
        # fill: palette gradient across the whole line, revealed up to the value
        x = tr.left() + tr.width() * (self._v / 2.0)
        grad = QLinearGradient(tr.left(), 0, tr.right(), 0)
        shift = 0.12 * math.sin(self._t0.elapsed() / 900.0)   # slow flow, like the cube
        grad.setColorAt(0.0, mix_color(c0, c1, clamp(0.0 + shift, 0, 1)))
        grad.setColorAt(0.5, mix_color(c0, c1, clamp(0.5 + shift, 0, 1)))
        grad.setColorAt(1.0, mix_color(c0, c1, clamp(1.0 + shift, 0, 1)))
        if x > tr.left() + 0.5:
            p.save()
            clip = QPainterPath(); clip.addRoundedRect(tr, 3, 3)
            p.setClipPath(clip)
            p.setBrush(grad)
            p.drawRect(QRectF(tr.left(), tr.top(), x - tr.left(), tr.height()))
            p.restore()
        # handle
        hc = mix_color(c0, c1, self._v / 2.0)
        halo = QColor(hc); halo.setAlpha(60 if not self.hasFocus() else 110)
        p.setBrush(halo)
        p.drawEllipse(QPointF(x, tr.center().y()), 11, 11)
        p.setBrush(QColor(244, 244, 244))
        p.drawEllipse(QPointF(x, tr.center().y()), 6.5, 6.5)
        p.end()


class TimePreview(QWidget):
    """Tiny looping demo of a digit animation style, so you can see what you are choosing."""
    def __init__(self, style, parent=None):
        super().__init__(parent)
        self.time_style = style
        self.setFixedSize(100, 34)
        self._texts = ["10:28", "10:29"]
        self._i = 0
        self.text, self.prev, self._t = self._texts[0], self._texts[0], 1.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0); self._anim.setEndValue(1.0)
        self._anim.setDuration(420); self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._set_t)
        self._loop = QTimer(self)
        self._loop.setInterval(1500)
        self._loop.timeout.connect(self._flip)
        self._loop.start()

    def _set_t(self, v):
        self._t = float(v); self.update()

    def set_style(self, style):
        self.time_style = style
        self._flip()

    def _flip(self):
        self.prev = self.text
        self._i = 1 - self._i
        self.text = self._texts[self._i]
        self._anim.stop(); self._anim.start()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.setBrush(QColor(255, 255, 255, 10))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        font = display_font(17, QFont.Medium, 0.4)
        w = time_width(self.text, font)
        p.setClipRect(QRectF(self.rect()).adjusted(2, 2, -2, -2))
        draw_time(p, self.text, self.prev, self._t, (self.width() - w) / 2.0, self.height() / 2.0,
                  font, COL_WHITE, 1.0, 0.0, self.time_style)
        p.end()


class BoxesPanel(QWidget):
    """The extra boxes in the menu: dot-matrix clock, timer, equaliser or days-left countdown."""
    def __init__(self, island, parent=None):
        super().__init__(parent)
        self.island = island
        self._items = []
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedHeight(0)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self):
        if self._items and self.isVisible():
            self.update()

    def set_boxes(self, boxes, width, max_h):
        items, h = layout_boxes(boxes, width, max_h)
        self._items = [(b, QRectF(*r)) for b, r in items]
        has_viz = any(b.get("type") == "viz" for b, _ in self._items)
        self._timer.setInterval(45 if has_viz else 1000)
        self.setFixedWidth(int(width))
        hh = int(math.ceil(h))
        self.setFixedHeight(hh)
        self.setVisible(hh > 0)
        self.update()
        return hh

    def paintEvent(self, e):
        if not self._items:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        self.island.viz.update()
        for b, r in self._items:
            self._paint_box(p, r, b)
        p.end()

    def _paint_box(self, p, r, b):
        isl = self.island
        kind = b.get("type", "clock")
        size = b.get("size", "small")
        p.setPen(QPen(QColor(255, 255, 255, 24), 1))
        p.setBrush(QColor(255, 255, 255, 13))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        inner = r.adjusted(11.0, 9.0, -11.0, -8.0)

        caption, frac, text = None, None, None
        if kind == "clock":
            label, text, frac = "TIME", isl.clock_text(), datetime.now().second / 60.0
        elif kind == "timer":
            label, text = isl.timer_mode.upper(), isl.countdown_value
            frac = 0.0 if not isl.total else (isl.total - isl.remaining) / isl.total
        elif kind == "date":
            label = (b.get("label") or "COUNTDOWN").upper()
            text = countdown_dot_text(b.get("date", ""))
            n = days_left(b.get("date", ""))
            caption = "NOT SET" if n is None else "TODAY" if n == 0 else "DAYS LEFT" if n > 0 else "DAYS AGO"
        else:
            label = "SOUND"

        lab_font = display_font(9, QFont.Medium, 1.6)
        fm = QFontMetricsF(lab_font)
        p.setFont(lab_font)
        p.setPen(QColor(141, 147, 147))
        p.drawText(QRectF(inner.left(), inner.top(), inner.width() * 0.68, 12), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(label, Qt.ElideRight, inner.width() * 0.66))
        if caption and size != "small":
            p.drawText(QRectF(inner.left(), inner.top(), inner.width(), 12), Qt.AlignRight | Qt.AlignVCenter, caption)

        micro = frac is not None and size == "large"
        top = inner.top() + 16.0
        bottom = inner.bottom() - (10.0 if micro else 0.0)
        area = QRectF(inner.left(), top, inner.width(), max(8.0, bottom - top))
        if text is not None:
            cols = dot_text_cols(text)
            pitch = clamp(min(area.width() / cols, area.height() / 7.0), 2.0, 7.0)
            draw_dot_text(p, text, area.center().x(), area.center().y(), pitch, COL_WHITE, 1.0,
                          accent=COL_RED if kind == "date" else None)
        else:
            rows = {"small": 5, "medium": 6, "large": 8}.get(size, 5)
            draw_viz(p, area, isl.viz.levels, rows, 1.0)

        if micro:   # a row of tiny dots: seconds in the minute, or progress through the session
            n = 40
            f = day_factor()
            lit = int(clamp(frac, 0.0, 1.0) * n)
            step = inner.width() / n
            y = inner.bottom() - 3.0
            off = [QPointF(inner.left() + (i + 0.5) * step, y) for i in range(lit, n)]
            _draw_points(p, off, 2.0, QColor(255, 255, 255, 38))
            p.setPen(Qt.NoPen)
            for i in range(lit):
                p.setBrush(cube_dot_color(i / (n - 1), f))
                p.drawEllipse(QPointF(inner.left() + (i + 0.5) * step, y), 1.2, 1.2)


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
QCheckBox { color: #f2f2f2; }
"""


class PillButton(QPushButton):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)


class DeadlineDialog(QDialog):
    """Pick (or clear) a task deadline."""
    def __init__(self, current_iso=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Task deadline")
        self.setModal(True)
        self.setStyleSheet(DIALOG_STYLE)
        self.cleared = False
        self.value_iso = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 14)
        outer.setSpacing(10)
        head = QLabel("DEADLINE")
        head.setObjectName("eyebrow")
        outer.addWidget(head)
        outer.addWidget(QLabel("When the time runs out, the island shows the skull."))

        grid = QGridLayout()
        grid.setSpacing(6)
        presets = [("1 min", 60), ("15 min", 900), ("30 min", 1800), ("1 hour", 3600), ("3 hours", 10800)]
        for i, (name, secs) in enumerate(presets):
            b = PillButton(name)
            b.clicked.connect(lambda checked=False, s=secs: self._set_secs(s))
            grid.addWidget(b, i // 3, i % 3)
        tonight = PillButton("Tonight 9 PM"); tonight.clicked.connect(lambda: self._set_clock(21))
        tomorrow = PillButton("Tomorrow 9 AM"); tomorrow.clicked.connect(lambda: self._set_clock(9, tomorrow=True))
        grid.addWidget(tonight, 1, 2); grid.addWidget(tomorrow, 2, 0)
        outer.addLayout(grid)

        self.edit = QDateTimeEdit()
        self.edit.setCalendarPopup(True)
        self.edit.setDisplayFormat("ddd dd MMM yyyy   HH:mm")
        start = QDateTime.currentDateTime().addSecs(1800)
        try:
            if current_iso:
                d = datetime.fromisoformat(current_iso)
                start = QDateTime(QDate(d.year, d.month, d.day), QTime(d.hour, d.minute, d.second))
        except Exception:
            pass
        self.edit.setDateTime(start)
        outer.addWidget(self.edit)

        row = QHBoxLayout()
        clear = PillButton("Clear deadline"); cancel = PillButton("Cancel"); ok = PillButton("Set deadline")
        row.addWidget(clear); row.addStretch(); row.addWidget(cancel); row.addWidget(ok)
        outer.addLayout(row)
        clear.clicked.connect(self._clear); cancel.clicked.connect(self.reject); ok.clicked.connect(self._accept)
        self.setMinimumWidth(380)

    def _set_secs(self, secs):
        self.edit.setDateTime(QDateTime.currentDateTime().addSecs(secs))

    def _set_clock(self, hour, tomorrow=False):
        now = datetime.now()
        target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if tomorrow or target <= now:
            target += timedelta(days=1)
        self.edit.setDateTime(QDateTime(QDate(target.year, target.month, target.day), QTime(hour, 0)))

    def _accept(self):
        dt = self.edit.dateTime()
        d, t = dt.date(), dt.time()
        self.value_iso = datetime(d.year(), d.month(), d.day(), t.hour(), t.minute(), t.second()).isoformat()
        self.accept()

    def _clear(self):
        self.cleared = True
        self.accept()


class BoxDialog(QDialog):
    """Create / edit one box for the menu."""
    def __init__(self, box, default_date="", default_name="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Menu box")
        self.setModal(True)
        self.setStyleSheet(DIALOG_STYLE)
        box = box or {"type": "clock", "size": "small", "label": default_name, "date": default_date}
        form = QFormLayout(self)
        form.setContentsMargins(18, 16, 18, 14)
        form.setSpacing(10)
        self.kind = QComboBox()
        for k, name in REST_KINDS:
            self.kind.addItem(name, k)
        self.kind.setCurrentIndex(max(0, self.kind.findData(box.get("type", "clock"))))
        self.size = QComboBox()
        for k, name in BOX_SIZES:
            self.size.addItem(name, k)
        self.size.setCurrentIndex(max(0, self.size.findData(box.get("size", "small"))))
        self.label = QLineEdit(box.get("label", ""))
        self.label.setPlaceholderText("Name shown on a countdown box")
        d = parse_date(box.get("date") or default_date) or (datetime.now().date() + timedelta(days=30))
        self.date = QDateEdit(QDate(d.year, d.month, d.day))
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd MMM yyyy")
        form.addRow("Shows", self.kind)
        form.addRow("Size", self.size)
        form.addRow("Name", self.label)
        form.addRow("Target date", self.date)
        self.kind.currentIndexChanged.connect(self._sync)
        self._sync()
        row = QHBoxLayout()
        cancel = PillButton("Cancel"); ok = PillButton("Save box")
        row.addStretch(); row.addWidget(cancel); row.addWidget(ok)
        form.addRow(row)
        cancel.clicked.connect(self.reject); ok.clicked.connect(self.accept)
        self.setMinimumWidth(380)

    def _sync(self):
        on = self.kind.currentData() == "date"
        self.label.setEnabled(on)
        self.date.setEnabled(on)

    def get(self):
        return {"type": self.kind.currentData(), "size": self.size.currentData(),
                "label": self.label.text().strip(), "date": self.date.date().toString("yyyy-MM-dd")}


class SettingsDialog(QDialog):
    OWNED = ("focus_minutes", "short_break_minutes", "long_break_minutes", "sessions_until_long_break",
             "auto_start_breaks", "auto_start_focus", "start_with_windows", "clock_24h", "rest_idle",
             "rest_running", "icon_anim", "countdown_name", "countdown_date", "anim_styles", "reaction", "boxes",
             "shortcuts")

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.cfg = copy.deepcopy(config)
        self.setWindowTitle("Island settings")
        self.setModal(True)
        self.setMinimumSize(560, 500)
        self.setStyleSheet(DIALOG_STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 14)
        outer.setSpacing(10)
        title = QLabel("SETTINGS")
        title.setObjectName("eyebrow")
        outer.addWidget(title)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)
        self.tabs.addTab(self._tab_timer(), "Timer")
        self.tabs.addTab(self._tab_anim(), "Animations")
        self.tabs.addTab(self._tab_icon(), "Island icon")
        self.tabs.addTab(self._tab_widgets(), "Widgets")
        self.tabs.addTab(self._tab_reaction(), "Reaction")
        self.tabs.addTab(self._tab_general(), "General")
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = PillButton("Cancel"); save = PillButton("Save settings")
        buttons.addWidget(cancel); buttons.addWidget(save)
        outer.addLayout(buttons)
        cancel.clicked.connect(self.reject); save.clicked.connect(self.accept)

    # ---- tabs ---------------------------------------------------------------
    def _page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 12)
        lay.setSpacing(10)
        return w, lay

    def _tab_timer(self):
        w, lay = self._page()
        form = QFormLayout()
        form.setSpacing(10)
        c = self.cfg
        self.focus = QSpinBox(); self.focus.setRange(1, 180); self.focus.setValue(c["focus_minutes"])
        self.short = QSpinBox(); self.short.setRange(1, 60); self.short.setValue(c["short_break_minutes"])
        self.long = QSpinBox(); self.long.setRange(1, 90); self.long.setValue(c["long_break_minutes"])
        self.sessions = QSpinBox(); self.sessions.setRange(2, 12); self.sessions.setValue(c["sessions_until_long_break"])
        form.addRow("Focus time (min)", self.focus)
        form.addRow("Short break (min)", self.short)
        form.addRow("Long break (min)", self.long)
        form.addRow("Focus sessions before a long break", self.sessions)
        lay.addLayout(form)
        self.auto_breaks = QCheckBox("Automatically start breaks")
        self.auto_breaks.setChecked(c.get("auto_start_breaks", False))
        self.auto_focus = QCheckBox("Automatically start focus after breaks")
        self.auto_focus.setChecked(c.get("auto_start_focus", False))
        lay.addWidget(self.auto_breaks); lay.addWidget(self.auto_focus)
        hint = QLabel("Tip: in the island menu, the \u2212 / + buttons beside the big timer change the current "
                      "mode by 1 minute (hold Shift for 5).")
        hint.setObjectName("muted"); hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch()
        return w

    def _tab_anim(self):
        w, lay = self._page()
        intro = QLabel("Pick how the digits change for each place the time appears. The preview loops the style.")
        intro.setObjectName("muted"); intro.setWordWrap(True)
        lay.addWidget(intro)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12); grid.setVerticalSpacing(12)
        self.anim_combos = {}
        styles = self.cfg.get("anim_styles", {})
        for i, (key, title, sub) in enumerate(ANIM_ROWS):
            cur = styles.get(key, DEFAULTS["anim_styles"][key])
            lab = QWidget()
            ll = QVBoxLayout(lab); ll.setContentsMargins(0, 0, 0, 0); ll.setSpacing(0)
            ll.addWidget(QLabel(title))
            s = QLabel(sub); s.setObjectName("muted"); s.setWordWrap(True)
            ll.addWidget(s)
            combo = QComboBox()
            for k, name in TIME_STYLES:
                combo.addItem(name, k)
            combo.setCurrentIndex(max(0, combo.findData(cur)))
            prev = TimePreview(cur)
            combo.currentIndexChanged.connect(lambda _i, c=combo, pv=prev: pv.set_style(c.currentData()))
            self.anim_combos[key] = combo
            grid.addWidget(lab, i, 0)
            grid.addWidget(combo, i, 1)
            grid.addWidget(prev, i, 2)
        grid.setColumnStretch(0, 1)
        lay.addLayout(grid)
        lay.addStretch()
        return w

    def _tab_icon(self):
        w, lay = self._page()
        intro = QLabel("Choose what lives at the far left of the island. It replaces the 3x3 dots. "
                       "Every card below is playing live. Click one, then Save settings.")
        intro.setObjectName("muted"); intro.setWordWrap(True)
        lay.addWidget(intro)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10); grid.setVerticalSpacing(10)
        self.icon_choice = self.cfg.get("icon_anim", "cube")
        if self.icon_choice not in ICON_ANIM_KEYS:
            self.icon_choice = "cube"
        self.icon_tiles = []
        for i, (key, title) in enumerate(ICON_ANIMS):
            tile = IconTile(key, title, key == self.icon_choice)
            tile.clicked.connect(self._pick_icon)
            grid.addWidget(tile, i // 3, i % 3)
            self.icon_tiles.append(tile)
        lay.addLayout(grid)
        lay.addStretch()
        self._icon_timer = QTimer(self)
        self._icon_timer.setInterval(33)
        self._icon_timer.timeout.connect(lambda: [t.update() for t in self.icon_tiles])
        self._icon_timer.start()
        self.finished.connect(lambda _r: self._icon_timer.stop())   # no CPU use once the dialog is closed
        return w

    def _pick_icon(self, key):
        self.icon_choice = key
        for t in self.icon_tiles:
            t.set_selected(t.key == key)

    def _kind_combo(self, current):
        cb = QComboBox()
        for k, name in REST_KINDS:
            cb.addItem(name, k)
        cb.setCurrentIndex(max(0, cb.findData(current)))
        return cb

    def _tab_widgets(self):
        w, lay = self._page()
        c = self.cfg
        form = QFormLayout()
        form.setSpacing(10)
        self.rest_idle = self._kind_combo(c.get("rest_idle", "clock"))
        self.rest_running = self._kind_combo(c.get("rest_running", "timer"))
        self.clock24 = QCheckBox("24-hour clock")
        self.clock24.setChecked(bool(c.get("clock_24h", True)))
        self.c_name = QLineEdit(c.get("countdown_name", ""))
        self.c_name.setPlaceholderText("e.g. Exam day")
        d = parse_date(c.get("countdown_date", "")) or (datetime.now().date() + timedelta(days=30))
        self.c_date = QDateEdit(QDate(d.year, d.month, d.day))
        self.c_date.setCalendarPopup(True)
        self.c_date.setDisplayFormat("dd MMM yyyy")
        form.addRow("Resting island \u2013 timer off", self.rest_idle)
        form.addRow("Resting island \u2013 timer running", self.rest_running)
        form.addRow("", self.clock24)
        form.addRow("Countdown name", self.c_name)
        form.addRow("Countdown date", self.c_date)
        lay.addLayout(form)

        head = QLabel("MENU BOXES  /  UP TO 4")
        head.setObjectName("eyebrow")
        lay.addSpacing(4)
        lay.addWidget(head)
        self.boxes = copy.deepcopy(c.get("boxes", []))[:BOX_MAX]
        self.box_list = QListWidget()
        self.box_list.setMaximumHeight(110)
        lay.addWidget(self.box_list)
        row = QHBoxLayout()
        self.b_add = PillButton("+ Add"); self.b_edit = PillButton("Edit"); self.b_del = PillButton("Remove")
        self.b_up = PillButton("\u2191"); self.b_down = PillButton("\u2193")
        for b in (self.b_add, self.b_edit, self.b_del, self.b_up, self.b_down):
            row.addWidget(b)
        lay.addLayout(row)
        self.b_add.clicked.connect(self._box_add); self.b_edit.clicked.connect(self._box_edit)
        self.b_del.clicked.connect(self._box_del)
        self.b_up.clicked.connect(lambda: self._box_move(-1)); self.b_down.clicked.connect(lambda: self._box_move(1))
        self.box_list.itemDoubleClicked.connect(lambda _i: self._box_edit())
        self._refresh_boxes()
        lay.addStretch()
        return w

    def _tab_reaction(self):
        w, lay = self._page()
        intro = QLabel("Drag a line right to intensify the effect, left to reduce it. 100% is the original "
                       "feel, 0% turns it off. Double-click a line to reset it. Changes apply when you save.")
        intro.setObjectName("muted"); intro.setWordWrap(True)
        lay.addWidget(intro)
        r = self.cfg.get("reaction", {})
        base = DEFAULTS["reaction"]
        self.sl_mag = ThemedSlider("Magnetic pull  \u2013  how far and how much it swells toward you", r.get("magnetic", base["magnetic"]))
        self.sl_lx = ThemedSlider("Lean toward cursor  \u2013  left / right", r.get("lean_x", base["lean_x"]))
        self.sl_ly = ThemedSlider("Lean toward cursor  \u2013  up / down", r.get("lean_y", base["lean_y"]))
        self.sl_sp = ThemedSlider("Springy pop  \u2013  the bounce when it opens on hover", r.get("spring", base["spring"]))
        for s in (self.sl_mag, self.sl_lx, self.sl_ly, self.sl_sp):
            lay.addWidget(s)
        reset = PillButton("Reset all to 100%")
        reset.clicked.connect(lambda: [s.setValue(1.0) for s in (self.sl_mag, self.sl_lx, self.sl_ly, self.sl_sp)])
        lay.addWidget(reset, 0, Qt.AlignLeft)
        lay.addStretch()
        return w

    def _tab_general(self):
        w, lay = self._page()
        self.startup = QCheckBox("Launch when Windows starts")
        self.startup.setChecked(self.cfg.get("start_with_windows", False))
        lay.addWidget(self.startup)
        lay.addSpacing(6)
        head = QLabel("QUICK LAUNCH  /  APP OR WEBSITE")
        head.setObjectName("eyebrow")
        lay.addWidget(head)
        self.shortcut_list = QListWidget()
        for item in self.cfg.get("shortcuts", []):
            self.shortcut_list.addItem(f'{item.get("name", "Shortcut")}  \u00b7  {item.get("kind", "app")}  \u00b7  {item.get("target", "")}')
        lay.addWidget(self.shortcut_list, 1)
        row = QHBoxLayout()
        add = PillButton("+ Add"); remove = PillButton("Remove selected")
        row.addWidget(add); row.addWidget(remove)
        lay.addLayout(row)
        add.clicked.connect(self.add_shortcut); remove.clicked.connect(self.remove_shortcut)
        return w

    # ---- boxes ---------------------------------------------------------------
    def _refresh_boxes(self, select=None):
        self.box_list.clear()
        kinds = dict(REST_KINDS); sizes = {"small": "small", "medium": "medium", "large": "large"}
        for b in self.boxes:
            extra = f'  \u00b7  {b["label"]}' if b.get("type") == "date" and b.get("label") else ""
            self.box_list.addItem(f'{kinds.get(b.get("type"), "?")}  \u00b7  {sizes.get(b.get("size"), "small")}{extra}')
        if select is not None and 0 <= select < len(self.boxes):
            self.box_list.setCurrentRow(select)
        self.b_add.setEnabled(len(self.boxes) < BOX_MAX)

    def _box_add(self):
        if len(self.boxes) >= BOX_MAX:
            return
        dlg = BoxDialog(None, self.c_date.date().toString("yyyy-MM-dd"), self.c_name.text().strip(), self)
        if run_dialog(dlg) == QDialog.Accepted:
            self.boxes.append(dlg.get())
            self._refresh_boxes(len(self.boxes) - 1)

    def _box_edit(self):
        i = self.box_list.currentRow()
        if i < 0:
            return
        dlg = BoxDialog(self.boxes[i], "", "", self)
        if run_dialog(dlg) == QDialog.Accepted:
            self.boxes[i] = dlg.get()
            self._refresh_boxes(i)

    def _box_del(self):
        i = self.box_list.currentRow()
        if i >= 0:
            self.boxes.pop(i)
            self._refresh_boxes(min(i, len(self.boxes) - 1))

    def _box_move(self, step):
        i = self.box_list.currentRow()
        j = i + step
        if i < 0 or not (0 <= j < len(self.boxes)):
            return
        self.boxes[i], self.boxes[j] = self.boxes[j], self.boxes[i]
        self._refresh_boxes(j)

    # ---- shortcuts -------------------------------------------------------------
    def add_shortcut(self):
        name, ok = ask_text(self, "New shortcut", "Label:")
        if not ok or not name.strip():
            return
        target, ok = ask_text(self, "New shortcut", "Website URL or app path:")
        if not ok or not target.strip():
            return
        target = target.strip()
        kind = "website" if target.startswith(("https://", "http://")) else "app"
        self.cfg.setdefault("shortcuts", []).append({"name": name.strip(), "target": target, "kind": kind})
        self.shortcut_list.addItem(f"{name.strip()}  \u00b7  {kind}  \u00b7  {target}")

    def remove_shortcut(self):
        row = self.shortcut_list.currentRow()
        if row >= 0:
            self.shortcut_list.takeItem(row)
            if row < len(self.cfg.get("shortcuts", [])):
                self.cfg["shortcuts"].pop(row)

    # ---- result ----------------------------------------------------------------------
    def get_config(self):
        """Only the keys this dialog owns (tasks are left alone: deadlines may fire while it is open)."""
        out = {
            "focus_minutes": self.focus.value(), "short_break_minutes": self.short.value(),
            "long_break_minutes": self.long.value(), "sessions_until_long_break": self.sessions.value(),
            "auto_start_breaks": self.auto_breaks.isChecked(), "auto_start_focus": self.auto_focus.isChecked(),
            "start_with_windows": self.startup.isChecked(), "clock_24h": self.clock24.isChecked(),
            "rest_idle": self.rest_idle.currentData(), "rest_running": self.rest_running.currentData(),
            "icon_anim": self.icon_choice,
            "countdown_name": self.c_name.text().strip(),
            "countdown_date": self.c_date.date().toString("yyyy-MM-dd"),
            "anim_styles": {k: cb.currentData() for k, cb in self.anim_combos.items()},
            "reaction": {"magnetic": self.sl_mag.value(), "lean_x": self.sl_lx.value(),
                         "lean_y": self.sl_ly.value(), "spring": self.sl_sp.value()},
            "boxes": copy.deepcopy(self.boxes),
            "shortcuts": self.cfg.get("shortcuts", []),
        }
        return out


# ----------------------------------------------------------------------------
# The island
# ----------------------------------------------------------------------------

class NothingIsland(QWidget):
    TOP_GAP = 6          # distance from screen top to the resting island
    PAD = 26             # transparent room around the island for glow / overshoot
    COMPACT = QSize(118, 32)
    PREVIEW = QSize(318, 92)
    MENU_W = 380
    PROXIMITY_RADIUS = 230.0   # px: magnetic field radius around the resting island
    PROXIMITY_MAX = 0.72       # fraction of the way to PREVIEW reachable just by approaching

    def __init__(self):
        super().__init__()
        self.config = load_config()
        self.timer_mode = "Focus"
        self.running = False
        self.remaining = self.config["focus_minutes"] * 60
        self.total = self.remaining
        self.completed_sessions = 0
        self.react = self._reaction()          # magnetic / lean / spring multipliers
        self.viz = VizEngine()                 # simulated music equaliser
        self.skull_t = -1.0                    # deadline skull animation clock (-1 = idle)
        self.pending_skull = False
        self._skull_cells = []
        self._skull_red_fired = False
        self._chips = []                       # (task, deadline button) pairs in the task list
        self._pending_deadline = None
        self.rest_kind_now = "clock"

        self.view_state = "compact"      # compact | preview | menu
        self.hovering = False
        self._leave_since = None
        self._press_pos = None

        # Window
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

        screen_h = QGuiApplication.primaryScreen().availableGeometry().height()
        self.menu_h = min(540, max(470, screen_h - 24))

        # Springs: width, height, magnetic offset, hover glow, proximity glow
        # Critically damped: silky, and it comes to a dead stop (no wobble after hover or tap).
        self.sw = Spring(self.COMPACT.width(), 230, 1.0)
        self.sh = Spring(self.COMPACT.height(), 230, 1.0)
        self.sx = Spring(0.0, 220, 1.0)
        self.sy = Spring(0.0, 220, 1.0)
        self.s_glow = Spring(0.0, 260, 1.0)   # was 120
        self.s_near = Spring(0.0, 140, 1.0)
        self.s_squish = Spring(0.0, 420, 0.38)   # tap / complete pulse
        self.s_menu = Spring(0.0, 160, 1.0)      # 0..1 menu reveal (content fade)
        self.s_alert = Spring(0.0, 180, 0.85)    # island swells a little while the skull plays
        self.glow_angle = 0.0
        self.clock_s = 0.0

        # Dot art state
        self.period = day_period()
        self.old_period = self.period
        self.icon_morph = 1.0
        self.icon_intro = 0.0
        self.time_text = "25:00"
        self.time_prev = "25:00"
        self.time_t = 1.0
        self.run_pulse = 0.0

        self._build_ui()
        self.main_time.time_style = self._style("menu_clock")
        self.apply_boxes()
        self._layout_window("compact", reposition=True)

        self.win_level = "compact"

        self.tick = QTimer(self); self.tick.setInterval(1000); self.tick.timeout.connect(self.on_tick)
        self.greet_timer = QTimer(self); self.greet_timer.setInterval(15000); self.greet_timer.timeout.connect(self.update_greeting); self.greet_timer.start()
        self.countdown_value = "25:00"
        self.clock_timer = QTimer(self)
        self.clock_timer.setInterval(1000)
        self.clock_timer.timeout.connect(self._second_tick)
        self.clock_timer.start()

        # Frame loop (8 ms while active, 40 ms while idle)
        self.frame = QTimer(self)
        self.frame.setTimerType(Qt.PreciseTimer)
        self.frame.setInterval(16)
        self.frame.timeout.connect(self._frame)
        self._elapsed = QElapsedTimer(); self._elapsed.start()
        self._idle_frames = 0
        self.frame.start()

        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(self.style().standardIcon(QStyle.SP_ComputerIcon))
        menu = QMenu()
        show_action = QAction("Toggle Island", self); show_action.triggered.connect(self.toggle)
        test_action = QAction("Test skull animation", self); test_action.triggered.connect(self._test_skull)
        quit_action = QAction("Quit", self); quit_action.triggered.connect(QApplication.quit)
        menu.addAction(show_action); menu.addAction(test_action); menu.addSeparator(); menu.addAction(quit_action)
        self._tray_menu = menu
        self.tray.setContextMenu(menu); self.tray.setToolTip("Nothing Island"); self.tray.show()

        self.refresh_tasks(); self.refresh_shortcuts(); self.update_greeting(); self.update_timer_display(initial=True)
        self.content.layout().activate()
        self.content.grab()   # polish + first layout now, not on the first tap

        # Intro: dots wipe in
        self.icon_intro = 0.0
        self._intro_anim = QVariantAnimation(self)
        self._intro_anim.setStartValue(0.0); self._intro_anim.setEndValue(1.0)
        self._intro_anim.setDuration(1100); self._intro_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._intro_anim.valueChanged.connect(lambda v: setattr(self, "icon_intro", float(v)))
        self._intro_anim.start()

    # ------------------------------------------------------------------ UI --
    def _glow(self, text, px, weight, color, spacing=0.0, align=Qt.AlignLeft | Qt.AlignVCenter):
        lbl = GlowLabel(text, px, weight, color, spacing, align)
        self.glow_widgets.append(lbl)
        return lbl

    def _section(self, w):
        """Each block of the menu fades in on its own, one after another, as the island opens."""
        fx = QGraphicsOpacityEffect(w)
        fx.setOpacity(0.0)
        w.setGraphicsEffect(fx)
        self._section_fx.append(fx)
        return w

    def _build_ui(self):
        self.setStyleSheet(STYLE)
        self.glow_widgets = []
        self._section_fx = []
        # Clip + content: content has a fixed (menu) size, the clip reveals it as the island grows.
        self.clip = QWidget(self)
        self.clip.setAttribute(Qt.WA_TranslucentBackground)
        self.content = QWidget(self.clip)
        self.content.setAttribute(Qt.WA_TranslucentBackground)
        self.content.setFixedSize(self.MENU_W, self.menu_h)
        self.clip.hide()

        lay = QVBoxLayout(self.content)
        lay.setContentsMargins(22, 18, 22, 16)
        lay.setSpacing(10)

        # 0 - top bar
        top = QWidget(); tl = QHBoxLayout(top); tl.setContentsMargins(2, 0, 2, 0)
        self.greeting = self._glow("GOOD MORNING", 10, QFont.Medium, "#8d9393", 2.0)
        self.status = self._glow("READY", 10, QFont.Medium, "#8d9393", 2.0, Qt.AlignRight | Qt.AlignVCenter)
        tl.addWidget(self.greeting); tl.addStretch(); tl.addWidget(self.status)
        lay.addWidget(self._section(top))

        # 1 - headline
        self.greeting_big = self._glow("Start clean. Stay sharp.", 26, QFont.Light, "#f4f4f4", -0.3)
        lay.addWidget(self._section(self.greeting_big))

        # 2 - timer card
        card = QFrame(); card.setObjectName("card")
        cl = QVBoxLayout(card); cl.setContentsMargins(14, 14, 14, 14); cl.setSpacing(8)
        self.segment = SegmentedControl([("Focus", "Focus"), ("Short break", "Short"), ("Long break", "Long")])
        self.segment.changed.connect(self.change_mode)
        cl.addWidget(self.segment)
        self.main_time = TimeWidget()
        self.glow_widgets.append(self.main_time)
        tr = QWidget(); trl = QHBoxLayout(tr); trl.setContentsMargins(0, 0, 0, 0); trl.setSpacing(10)
        self.dur_minus = AnimatedButton("\u2212", "ghost"); self.dur_plus = AnimatedButton("+", "ghost")
        for b, tip in ((self.dur_minus, "Shorter  (Shift: 5 min)"), (self.dur_plus, "Longer  (Shift: 5 min)")):
            b.setMinimumHeight(30); b.setFixedSize(30, 30); b.setToolTip(tip)
        trl.addStretch(); trl.addWidget(self.dur_minus); trl.addWidget(self.main_time); trl.addWidget(self.dur_plus); trl.addStretch()
        cl.addWidget(tr)
        self.dur_minus.clicked.connect(lambda: self.adjust_minutes(-1))
        self.dur_plus.clicked.connect(lambda: self.adjust_minutes(1))
        self.progress = SmoothProgress()
        cl.addWidget(self.progress)
        cl.addSpacing(4)
        row = QHBoxLayout(); row.setSpacing(8)
        self.start_btn = AnimatedButton("Start", "primary")
        self.reset_btn = AnimatedButton("Reset")
        self.skip_btn = AnimatedButton("Skip")
        row.addWidget(self.start_btn, 2); row.addWidget(self.reset_btn, 1); row.addWidget(self.skip_btn, 1)
        cl.addLayout(row)
        self.start_btn.clicked.connect(self.toggle_timer)
        self.reset_btn.clicked.connect(self.reset_timer)
        self.skip_btn.clicked.connect(self.skip_timer)
        lay.addWidget(self._section(card))

        # 2b - optional boxes (clock / timer / equaliser / days-left), configured in Settings > Widgets
        self.boxes_panel = BoxesPanel(self)
        lay.addWidget(self._section(self.boxes_panel))

        # 3 - quick launch
        self.shortcuts_row = QHBoxLayout(); self.shortcuts_row.setSpacing(6); self.shortcuts_row.setContentsMargins(0, 0, 0, 0)
        self.shortcut_buttons = QWidget(); self.shortcut_buttons.setLayout(self.shortcuts_row)
        lay.addWidget(self._section(self.shortcut_buttons))

        # 4 - tasks header
        th = QWidget(); thl = QHBoxLayout(th); thl.setContentsMargins(2, 4, 2, 0)
        thl.addWidget(self._glow("TASKS", 10, QFont.Medium, "#8d9393", 2.0))
        thl.addStretch()
        self.task_count = self._glow("0/0 done", 11, QFont.Normal, "#8d9393", 0.2, Qt.AlignRight | Qt.AlignVCenter)
        thl.addWidget(self.task_count)
        lay.addWidget(self._section(th))

        # 5 - add task
        tw = QWidget(); trow = QHBoxLayout(tw); trow.setContentsMargins(0, 0, 0, 0); trow.setSpacing(8)
        self.task_input = QLineEdit(); self.task_input.setObjectName("taskInput")
        self.task_input.setPlaceholderText("Add a task and press Enter")
        self.task_deadline_btn = AnimatedButton("\u23f1", "ghost"); self.task_deadline_btn.setFixedSize(40, 36)
        self.task_deadline_btn.setToolTip("Set a deadline for the next task")
        self.task_deadline_btn.clicked.connect(self.pick_pending_deadline)
        self.task_add = AnimatedButton("+", "ghost"); self.task_add.setFixedSize(36, 36)
        trow.addWidget(self.task_input); trow.addWidget(self.task_deadline_btn); trow.addWidget(self.task_add)
        self.task_input.returnPressed.connect(self.add_task); self.task_add.clicked.connect(self.add_task)
        lay.addWidget(self._section(tw))

        # 6 - task list
        self.task_list = QListWidget(); self.task_list.setObjectName("taskList")
        self.task_list.setMinimumHeight(70)
        self.task_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.task_list.viewport().setAutoFillBackground(False)
        lay.addWidget(self._section(self.task_list), 1)

        # 7 - bottom row
        bw = QWidget(); bottom = QHBoxLayout(bw); bottom.setContentsMargins(0, 0, 0, 0); bottom.setSpacing(8)
        self.settings_btn = AnimatedButton("\u2699  Settings")
        self.collapse_btn = AnimatedButton("Collapse  \u2212")
        bottom.addStretch()
        bottom.addWidget(self.settings_btn); bottom.addWidget(self.collapse_btn)
        lay.addWidget(self._section(bw))
        self.settings_btn.clicked.connect(self.open_settings)
        self.collapse_btn.clicked.connect(self.collapse_island)

    # ------------------------------------------------------------ geometry --
    def _screen(self):
        return QGuiApplication.primaryScreen().availableGeometry()

    def _level_size(self, level):
        if level == "menu":
            return QSize(self.MENU_W + self.PAD * 2, self.menu_h + self.TOP_GAP + self.PAD * 2)
        return QSize(self.PREVIEW.width() + self.PAD * 2 + 20, self.PREVIEW.height() + self.TOP_GAP + self.PAD * 2)

    def _layout_window(self, level, reposition=False):
        size = self._level_size(level)
        screen = self._screen()
        x = screen.x() + (screen.width() - size.width()) // 2
        y = screen.y()
        self.setGeometry(x, y, size.width(), size.height())
        self.win_level = level

    def _rest_rect_global(self):
        """Resting compact island rect in global coordinates (the magnet's anchor)."""
        screen = self._screen()
        w, h = self.COMPACT.width(), self.COMPACT.height()
        return QRectF(screen.x() + (screen.width() - w) / 2.0, screen.y() + self.TOP_GAP, w, h)

    def island_rect(self):
        """Current island rect in window-local coordinates."""
        w, h = self.sw.value, self.sh.value
        cx = self.width() / 2.0 + self.sx.value
        sq = self.s_squish.value
        w *= (1.0 + 0.045 * sq)
        h *= (1.0 - 0.06 * sq)
        top = self.TOP_GAP + self.sy.value
        return QRectF(cx - w / 2.0, top, w, h)

    def _target_rect_global(self):
        screen = self._screen()
        if self.view_state == "menu":
            w, h = self.MENU_W, self.menu_h
        elif self.view_state == "preview":
            w, h = self.PREVIEW.width(), self.PREVIEW.height()
        else:
            w, h = self.COMPACT.width(), self.COMPACT.height()
        return QRectF(screen.x() + (screen.width() - w) / 2.0, screen.y() + self.TOP_GAP, w, h)

    # ------------------------------------------------------------- states ---
    def _set_state(self, state):
        if state == self.view_state:
            return
        self.view_state = state
        if state == "menu":
            self._grow_window("menu")
            self.sw.set_params(215, 1.0); self.sh.set_params(165, 1.0)
            self.clip.show()
            self.setFocus()
        elif state == "preview":
            sp = self.react["spring"]       # 0 = no bounce, 1 = original, 2 = very springy
            self.sw.set_params(520, clamp(1.0 - 0.22 * sp, 0.25, 1.0))
            self.sh.set_params(480, clamp(1.0 - 0.20 * sp, 0.25, 1.0))
            self.sw.velocity += 900.0 * sp     # launch kick: it leaves the capsule fast
            self.sh.velocity += 520.0 * sp
            self.s_squish.velocity += 14.0 * sp   # small elastic "pop" as it lands
        else:
            self.sw.set_params(280, 1.0); self.sh.set_params(280, 1.0)
        self._wake()

    def _grow_window(self, level):
        if level == "menu" and self.win_level != "menu":
            self._layout_window("menu")
        elif level == "compact" and self.win_level == "menu":
            pass  # shrink later, after the island has finished collapsing

    def _maybe_shrink_window(self):
        if self.win_level == "menu" and self.view_state != "menu":
            if self.sh.value < self.PREVIEW.height() + 14 and self.sw.value < self.PREVIEW.width() + 14:
                self._layout_window("compact")

    def toggle(self):
        self._set_state("compact" if self.view_state == "menu" else "menu")

    def _open_menu(self):
        self._set_state("menu")

    def collapse_island(self):
        self._set_state("compact")

    def keyPressEvent(self, e: QKeyEvent):
        if e.key() == Qt.Key_Escape and self.view_state == "menu":
            self.collapse_island(); return
        super().keyPressEvent(e)

    # ------------------------------------------------------------ frame loop --
    def _wake(self):
        self._idle_frames = 0
        if self.frame.interval() != 16:
            self.frame.setInterval(16)

    def _frame(self):
        dt = clamp(self._elapsed.restart() / 1000.0, 0.001, 0.05)
        self.clock_s += dt
        cur = QCursor.pos()
        rest = self._rest_rect_global()
        target = self._target_rect_global()

        # --- deadline skull ----------------------------------------------------
        if self.pending_skull and self.skull_t < 0 and self.view_state != "menu":
            self.pending_skull = False
            self.start_skull()
        if self.skull_t >= 0:
            if self.view_state == "menu":
                self.skull_t = -1.0
            else:
                self.skull_t += dt
                if not self._skull_red_fired and self.skull_t >= SK_RED_AT:
                    self._skull_red_fired = True
                    self.s_squish.velocity += 12.0
                if self.skull_t >= SK_TOTAL:
                    self.skull_t = -1.0
        self.s_alert.target = 1.0 if (0.0 <= self.skull_t < SK_TOTAL - 0.5 and self.view_state == "compact") else 0.0

        # --- magnetic proximity -------------------------------------------------
        # distance from the cursor to the resting pill
        dx = max(rest.left() - cur.x(), 0, cur.x() - rest.right())
        dy = max(rest.top() - cur.y(), 0, cur.y() - rest.bottom())
        dist = math.hypot(dx, dy)
        # Hyperbolic falloff: ~nothing when far, ramps up faster and faster as you close in.
        mag = self.react["magnetic"]                   # Settings > Reaction (1.0 = original)
        R = self.PROXIMITY_RADIUS * (0.5 + 0.5 * mag)  # hard edge: zero reaction beyond this
        fall = 1.0 / (1.0 + (dist / (75.0 * (0.6 + 0.4 * mag))) ** 2.4)   # 1.0 at the capsule, ~0.5 at 75px, ~0.1 at 150px
        near = fall * (1.0 - smoothstep(dist / R))     # fades to exactly 0 at the edge of the field
        # --- hover with hysteresis ---------------------------------------------
        if self.view_state == "menu":
            inside = self.island_rect().translated(self.x(), self.y()).adjusted(-4, -4, 4, 4).contains(QPointF(cur))
            self.hovering = inside
        else:
            pad_in = 20.0
            pad_out = 12.0
            if self.view_state == "compact":
                test = rest.adjusted(-pad_in, -pad_in, pad_in, pad_in)
                inside = test.contains(QPointF(cur))
                if inside:
                    self.hovering = True
                    self._leave_since = None
                    self._set_state("preview")
            else:  # preview
                test = target.adjusted(-pad_out, -pad_out, pad_out, pad_out)
                inside = test.contains(QPointF(cur))
                if inside:
                    self._leave_since = None
                else:
                    if self._leave_since is None:
                        self._leave_since = self.clock_s
                    elif self.clock_s - self._leave_since > 0.16:
                        self.hovering = False
                        self._leave_since = None
                        self._set_state("compact")

        # --- spring targets -----------------------------------------------------
        if self.view_state == "menu":
            tw, th = self.MENU_W, self.menu_h
            pull = 0.0
        elif self.view_state == "preview":
            tw, th = self.PREVIEW.width(), self.PREVIEW.height()
            pull = 0.0
        else:
            g = near * clamp(self.PROXIMITY_MAX * mag, 0.0, 0.95)
            tw = lerp(self.COMPACT.width(), self.PREVIEW.width(), g) + 34.0 * self.s_alert.value
            th = lerp(self.COMPACT.height(), self.PREVIEW.height(), g) + 16.0 * self.s_alert.value
            pull = near
            k = lerp(170.0, 600.0, near)               # slow and lazy far away, snappy up close
            self.sw.set_params(k, 1.0); self.sh.set_params(k, 1.0)
            self.sx.set_params(lerp(120.0, 460.0, near), 1.0)
            self.sy.set_params(lerp(120.0, 460.0, near), 1.0)
            self.s_near.set_params(lerp(100.0, 420.0, near), 1.0)
        self.sw.target = tw
        self.sh.target = th

        # magnetic lean toward the cursor
        cx = target.center().x()
        cy = target.center().y()
        lx, ly = self.react["lean_x"], self.react["lean_y"]
        room = max(0.0, self.width() / 2.0 - 10.0 - self.sw.value / 2.0)   # never lean out of the window
        mx = min(28.0 * lx, room)
        lean_x = clamp((cur.x() - cx) * 0.67 * lx, -mx, mx) * pull
        lean_y = clamp((cur.y() - cy) * 0.12 * ly, 0, 9.0 * ly) * pull
        if self.view_state != "menu":
            self.sx.target = lean_x
            self.sy.target = max(0.0, lean_y)
        else:
            self.sx.target = 0.0
            self.sy.target = 0.0

        self.s_near.target = near if self.view_state == "compact" else 1.0
        self.s_glow.target = 1.0 if self.view_state in ("preview", "menu") else 0.0
        self.s_menu.target = 1.0 if self.view_state == "menu" else 0.0

        # --- integrate ----------------------------------------------------------
        for sp in (self.sw, self.sh, self.sx, self.sy, self.s_glow, self.s_near, self.s_squish, self.s_menu, self.s_alert):
            sp.step(dt)
        self.sw.value = max(self.sw.value, 40.0)
        self.sh.value = max(self.sh.value, 24.0)
        self.s_squish.target = 0.0

        # glow runs faster while hovering, calmer in the menu
        speed = 70.0 + 120.0 * self.s_glow.value if self.view_state != "menu" else 55.0
        self.glow_angle = (self.glow_angle + speed * dt) % 360.0

        # digit / icon morphs
        if self.time_t < 1.0:
            self.time_t = min(1.0, self.time_t + dt / 0.34)
        if self.icon_morph < 1.0:
            self.icon_morph = min(1.0, self.icon_morph + dt / 1.1)
        if self.run_pulse > 0.0:
            self.run_pulse = max(0.0, self.run_pulse - dt / 0.9)

        # --- menu content reveal ------------------------------------------------
        rect = self.island_rect()
        if self.s_menu.value > 0.02 or self.view_state == "menu":
            inset = 2
            self.clip.setGeometry(int(rect.x()) + inset, int(rect.y()) + inset,
                                  max(1, int(rect.width()) - inset * 2), max(1, int(rect.height()) - inset * 2))
            self.content.move(int((self.clip.width() - self.MENU_W) / 2), 0)
            open_p = clamp((self.sh.value - self.PREVIEW.height()) / max(1.0, (self.menu_h - self.PREVIEW.height())), 0, 1)
            base = open_p if self.view_state == "menu" else open_p * clamp(self.s_menu.value * 1.6, 0, 1)
            for i, fx in enumerate(self._section_fx):
                fx.setOpacity(smoothstep((base - (0.20 + i * 0.05)) / 0.40))
            # text lights up as the cursor approaches it
            live = self.view_state == "menu" and base > 0.85
            glow_changed = False
            for w in self.glow_widgets:
                target = 0.0
                if live:
                    gr = w.glow_rect()
                    gp = w.mapToGlobal(gr.topLeft().toPoint())
                    d = dist_to_rect(cur.x(), cur.y(), QRectF(gp.x(), gp.y(), gr.width(), gr.height()))
                    reach = 150.0 if isinstance(w, TimeWidget) else 105.0
                    target = smoothstep(1.0 - d / reach)
                glow_changed |= w.step_glow(target, dt)
            self._glow_dirty = glow_changed
            if not self.clip.isVisible():
                self.clip.show()
        elif self.clip.isVisible():
            self._glow_dirty = False
            self.clip.hide()
            for fx in self._section_fx:
                fx.setOpacity(0.0)
            for w in self.glow_widgets:
                w.glow = 0.0

        self._maybe_shrink_window()

        moving = not all(sp.at_rest(0.05) for sp in (self.sw, self.sh, self.sx, self.sy, self.s_glow, self.s_near, self.s_squish, self.s_menu, self.s_alert))

        # --- repaint ---------------------------------------------------------------
        outer = self.island_rect().adjusted(-40, -40, 40, 40).toAlignedRect()
        if self.view_state == "menu" and not moving and self.clip.isVisible() and not getattr(self, "_glow_dirty", False):
            # Only the glow ring needs to redraw: leave the interior (the menu widgets) alone.
            g = self.clip.geometry()
            r = 36
            cross_h = QRect(g.x() + 3, g.y() + r, g.width() - 6, max(1, g.height() - 2 * r))
            cross_v = QRect(g.x() + r, g.y() + 3, max(1, g.width() - 2 * r), g.height() - 6)
            self.update(QRegion(outer).subtracted(QRegion(cross_h)).subtracted(QRegion(cross_v)))
        else:
            self.update(outer)

        # --- idle throttling ---------------------------------------------------------
        resting = (not moving and near <= 0.001 and self.view_state == "compact" and self.time_t >= 1.0
                   and self.icon_morph >= 1.0 and self.icon_intro >= 1.0 and self.run_pulse <= 0 and self.skull_t < 0)
        if resting:
            self._idle_frames += 1
            if self._idle_frames > 30 and self.frame.interval() != 33:
                self.frame.setInterval(33)   # still ~30 fps: the dot icon is alive at rest
        else:
            self._wake()

    # -------------------------------------------------------------- painting --
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        rect = self.island_rect()
        radius = min(rect.height() / 2.0, 34.0 + 2.0 * self.s_squish.value)
        glow = self.s_glow.value
        near = self.s_near.value if self.view_state == "compact" else 1.0

        # crisp edges at rest: snap to whole pixels once everything has stopped
        if all(sp.at_rest(0.3) for sp in (self.sw, self.sh, self.sx, self.sy)) and abs(self.s_squish.value) < 0.02:
            rect = QRectF(round(rect.x()), round(rect.y()), round(rect.width()), round(rect.height()))
            radius = min(rect.height() / 2.0, 34.0)

        # soft, dark ground shadow only (nothing light ever leaves the outline)
        p.setPen(Qt.NoPen)
        for i in range(4, 0, -1):
            g = i * 3.0
            p.setBrush(QColor(0, 0, 0, int(15 * (1.0 - i / 5.0))))
            p.drawRoundedRect(rect.adjusted(-g, -g * 0.4, g, g * 1.2).translated(0, 2), radius + g, radius + g)

        # body
        path = QPainterPath(); path.addRoundedRect(rect, radius, radius)
        p.setBrush(QColor(7, 8, 8, 252))
        p.drawPath(path)
        # subtle top sheen
        sheen = QRadialGradient(rect.center().x(), rect.top(), rect.width() * 0.7)
        sheen.setColorAt(0.0, QColor(255, 255, 255, int(18 + 10 * glow)))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(sheen); p.drawPath(path)

        # soft white glow behind text the cursor is approaching (menu)
        self._paint_text_glows(p, path)

        # travelling light: white, wide and soft, kept strictly inside the outline
        gi = clamp(glow + 0.55 * near * (1.0 - glow), 0, 1)
        if gi > 0.01:
            p.save()
            p.setClipPath(path)
            c = rect.center()
            for width, k in ((11.0, 0.10), (6.0, 0.17), (2.4, 0.42)):
                g = QConicalGradient(c, self.glow_angle)
                head = int(255 * k * gi)
                g.setColorAt(0.00, QColor(255, 255, 255, head))
                g.setColorAt(0.12, QColor(255, 255, 255, int(head * 0.45)))
                g.setColorAt(0.30, QColor(255, 255, 255, int(head * 0.04)))
                g.setColorAt(0.62, QColor(255, 255, 255, int(head * 0.04)))
                g.setColorAt(0.88, QColor(255, 255, 255, int(head * 0.30)))
                g.setColorAt(1.00, QColor(255, 255, 255, head))
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QBrush(g), width))
                p.drawPath(path)
            p.restore()

        # --- state content (painted, so it morphs perfectly with the shape) -------
        p.save()
        p.setClipPath(path)
        t = clamp((rect.width() - self.COMPACT.width()) / (self.PREVIEW.width() - self.COMPACT.width()), 0.0, 1.0)
        in_menu_fade = 1.0 - clamp(self.s_menu.value * 1.8, 0, 1)
        a_compact = (1.0 - smoothstep(t * 2.2)) * in_menu_fade
        a_preview = smoothstep((t - 0.55) / 0.4) * in_menu_fade
        cover = 1.0 - skull_cover(self.skull_t)      # the skull hides the clock / widget while it plays
        self._paint_compact(p, rect, a_compact * cover, t)
        self._paint_preview(p, rect, a_preview * cover)
        paint_skull(p, rect, self.skull_t, self._skull_cells)
        p.restore()
        p.end()

    def _paint_text_glows(self, p, path):
        if not self.clip.isVisible():
            return
        p.save()
        p.setClipPath(path)
        p.setPen(Qt.NoPen)
        for w in self.glow_widgets:
            g = w.glow
            if g < 0.01:
                continue
            gr = w.glow_rect()
            tl = w.mapTo(self, gr.topLeft().toPoint())
            big = isinstance(w, TimeWidget)
            rx = gr.width() / 2.0 + (46.0 if big else 30.0)
            ry = gr.height() / 2.0 + (30.0 if big else 18.0)
            grad = QRadialGradient(0.0, 0.0, 1.0)
            grad.setColorAt(0.0, QColor(255, 255, 255, int(46 * g)))
            grad.setColorAt(0.45, QColor(255, 255, 255, int(20 * g)))
            grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.save()
            p.translate(tl.x() + gr.width() / 2.0, tl.y() + gr.height() / 2.0)
            p.scale(rx, ry)
            p.setBrush(grad)
            p.drawEllipse(QPointF(0.0, 0.0), 1.0, 1.0)
            p.restore()
        p.restore()

    def _paint_compact(self, p, rect, alpha, t):
        if alpha <= 0.004:
            return
        sc = 1.0 + 0.12 * t
        cpitch, cdot = 3.7 * sc, 2.5 * sc
        cube = 2 * cpitch + cdot
        pad = 13.0 + 3.0 * t
        cy = rect.center().y()
        # the icon lives at the far left of the capsule: the dot cube, or an animated scene
        icon = self._icon_kind()
        if icon == "cube":
            draw_cube(p, rect.left() + pad, cy - cube / 2.0, cpitch, cdot, self.icon_intro, self.clock_s, None, alpha)
            slot_w = cube
        else:
            slot_w = 34.0
            draw_icon_anim(p, icon, QRectF(rect.left() + pad - 1.0, cy - 12.0, slot_w, 24.0),
                           self.icon_intro, self.clock_s, alpha)
        # the chosen resting widget sits centred in the space that is left
        left = rect.left() + pad + slot_w + 8.0
        right = rect.right() - pad
        kind = self._rest_kind()
        if kind == "viz":
            self.viz.update()
            h = 17.0 * sc
            draw_viz(p, QRectF(left + 2.0, cy - h / 2.0, max(10.0, right - left - 4.0), h), self.viz.levels, 5, alpha)
        else:
            font = display_font(15, QFont.Medium, 0.4)
            tw = time_width(self.time_text, font)
            p.save()
            p.translate((left + right) / 2.0, cy)
            p.scale(sc, sc)
            draw_time(p, self.time_text, self.time_prev, self.time_t, -tw / 2.0, 0.0, font, COL_WHITE, alpha,
                      0.0, self._compact_style(kind))
            p.restore()

    def _paint_preview(self, p, rect, alpha):
        if alpha <= 0.004:
            return
        p.save()
        p.setOpacity(alpha)
        pad = 18.0
        # left: icon
        pitch, dot = 7.0, 4.4
        icon_h = 2 * pitch + dot
        icon = self._icon_kind()
        if icon == "cube":
            draw_cube(p, rect.left() + pad, rect.top() + pad + 4, pitch, dot, 1.0, self.clock_s, None, 1.0)
            icon_w, gap = icon_h, 14.0
        else:
            icon_w, gap = 52.0, 8.0
            draw_icon_anim(p, icon, QRectF(rect.left() + pad - 4.0, rect.top() + pad - 2.0, icon_w, 42.0),
                           1.0, self.clock_s, 1.0)
        # mode + greeting next to the icon
        tx = rect.left() + pad + icon_w + gap
        p.setFont(display_font(10, QFont.Medium, 1.8)); p.setPen(QColor(150, 150, 150))
        p.drawText(QRectF(tx, rect.top() + pad - 2, 130, 14), Qt.AlignLeft | Qt.AlignVCenter, self.timer_mode.upper())
        p.setFont(display_font(16, QFont.Medium, 0.2)); p.setPen(QColor(238, 240, 240))
        p.drawText(QRectF(tx, rect.top() + pad + 14, 130, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   getattr(self, "greeting_text", "GOOD DAY").title())
        # right: the chosen resting widget
        if self._rest_kind() == "viz":
            self.viz.update()
            draw_viz(p, QRectF(rect.right() - pad - 118.0, rect.top() + pad - 1.0, 118.0, 30.0), self.viz.levels, 6, 1.0)
        else:
            tfont = display_font(32, QFont.Light)
            tw = time_width(self.time_text, tfont)
            draw_time(p, self.time_text, self.time_prev, self.time_t, rect.right() - pad - tw, rect.top() + pad + 13,
                      tfont, COL_WHITE, 1.0, 0.0, self._style("hover_clock"))
        # bottom: progress hairline + hint
        bar = QRectF(rect.left() + pad, rect.bottom() - 22, rect.width() - 2 * pad, 2.0)
        frac = 0.0 if not self.total else (self.total - self.remaining) / self.total
        if frac > 0:
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 36)); p.drawRoundedRect(bar, 1, 1)
            p.setBrush(QColor(244, 244, 244))
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(2.0, bar.width() * frac), bar.height()), 1, 1)
        p.setFont(display_font(9, QFont.Normal, 1.6)); p.setPen(QColor(130, 136, 136))
        p.drawText(QRectF(rect.left() + pad, rect.bottom() - 18, rect.width() - 2 * pad, 14),
                   Qt.AlignLeft | Qt.AlignVCenter, "TAP TO OPEN")
        p.restore()

    # ---------------------------------------------------------------- mouse --
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.island_rect().contains(event.position()):
            self._press_pos = event.position()
            self._wake()
            event.accept()
        else:
            event.ignore()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._press_pos is not None:
            moved = (event.position() - self._press_pos).manhattanLength()
            self._press_pos = None
            if moved < 6 and self.view_state in ("compact", "preview") and self.island_rect().contains(event.position()):
                self._open_menu()
            event.accept()

    # ----------------------------------------------------- app logic (kept) ---
    def delete_task(self, task):
        tasks = self.config.get("tasks", [])
        if task not in tasks:
            return
        tasks.remove(task)
        save_config(self.config)
        self.refresh_tasks()

    def update_greeting(self):
        text = greeting_for()
        self.greeting_text = text
        self.greeting.setText(text)
        self.greeting_big.setText({
            "GOOD MORNING": "Start clean. Stay sharp.", "GOOD AFTERNOON": "Keep your momentum.",
            "GOOD EVENING": "Finish with intention.", "GOOD NIGHT": "Quiet hours. Deep focus."}[text])
        new_period = day_period()
        if new_period != self.period:
            self.old_period = self.period
            self.period = new_period
            self.icon_morph = 0.0
            self._wake()

    def _mins_for(self, mode):
        return (self.config["focus_minutes"] if mode == "Focus"
                else self.config["short_break_minutes"] if mode == "Short break"
                else self.config["long_break_minutes"])

    def change_mode(self, mode):
        self.running = False; self.tick.stop()
        self.timer_mode = mode
        self.segment.set_current(mode)
        self.remaining = self._mins_for(mode) * 60; self.total = self.remaining
        self.start_btn.setText("Start"); self.status.setText("READY")
        self.progress.animate_to(0.0, 420, QEasingCurve.OutCubic)
        self.update_timer_display()

    def toggle_timer(self):
        if self.running:
            self.running = False; self.tick.stop()
            self.start_btn.setText("Resume"); self.status.setText("PAUSED")
        else:
            self.running = True; self.tick.start()
            self.start_btn.setText("Pause"); self.status.setText("RUNNING")
            self.run_pulse = 1.0
        self.start_btn.update()
        self.start_btn.update()
        self._sync_island_text()
        self._wake()
        self._wake()

    def reset_timer(self):
        self.running = False; self.tick.stop()
        self.remaining = self._mins_for(self.timer_mode) * 60; self.total = self.remaining
        self.start_btn.setText("Start"); self.status.setText("READY")
        self.progress.animate_to(0.0, 420, QEasingCurve.OutCubic)
        self.update_timer_display()
        self._wake()

    def skip_timer(self):
        self.remaining = 0
        self.on_tick()

    def on_tick(self):
        if self.remaining > 0:
            self.remaining -= 1; self.update_timer_display()
        if self.remaining <= 0:
            self.running = False; self.tick.stop(); self.start_btn.setText("Start"); self.status.setText("COMPLETE")
            QApplication.beep()
            # a little celebratory pulse
            self.run_pulse = 1.0
            self.s_squish.velocity += 22.0
            self._wake()
            if self.timer_mode == "Focus":
                self.completed_sessions += 1
                next_mode = "Long break" if self.completed_sessions % self.config["sessions_until_long_break"] == 0 else "Short break"
                self.change_mode(next_mode)
                self.status.setText("COMPLETE")
                if self.config.get("auto_start_breaks"):
                    self.toggle_timer()
            elif self.timer_mode in ("Short break", "Long break"):
                if self.config.get("auto_start_focus"):
                    self.change_mode("Focus"); self.toggle_timer()
            self.tray.showMessage("Nothing Island", "Timer complete. Take a breath.", QSystemTrayIcon.Information, 3500)
    def _is_paused(self):
        # paused = stopped part-way through a session
        return (not self.running) and self.remaining != self.total

    # ------------------------------------------------ resting widget / config --
    def _reaction(self):
        r = dict(DEFAULTS["reaction"])
        try:
            for k, v in self.config.get("reaction", {}).items():
                if k in r:
                    r[k] = clamp(float(v), 0.0, 2.0)
        except Exception:
            pass
        return r

    def _style(self, key):
        v = self.config.get("anim_styles", {}).get(key)
        return v if v in TIME_STYLE_KEYS else DEFAULTS["anim_styles"][key]

    def _rest_kind(self):
        """What the resting capsule shows: clock | timer | viz | date (different while the timer runs)."""
        key = "rest_running" if self.running else "rest_idle"
        k = self.config.get(key, DEFAULTS[key])
        return k if k in ("clock", "timer", "viz", "date") else DEFAULTS[key]

    def _icon_kind(self):
        """Which icon sits at the far left of the island (Settings > Island icon)."""
        k = self.config.get("icon_anim", "cube")
        return k if k in ICON_ANIM_KEYS else "cube"

    def _compact_style(self, kind):
        return self._style("rest_timer" if kind == "timer" else "rest_time")

    def clock_text(self, seconds=False):
        fmt = ("%H:%M" if self.config.get("clock_24h", True) else "%I:%M") + (":%S" if seconds else "")
        return datetime.now().strftime(fmt)

    def _slot_text(self, kind):
        if kind == "clock":
            return self.clock_text()
        if kind == "timer":
            return self.countdown_value
        if kind == "date":
            return countdown_compact_text(self.config.get("countdown_date", ""))
        return None   # visualiser: painted live, no text

    def _sync_island_text(self, initial=False):
        """Capsule / hover stage text follows the widget chosen in Settings > Widgets."""
        kind = self._rest_kind()
        self.rest_kind_now = kind
        text = self._slot_text(kind)
        if text is None:
            self._wake()
            return
        if text != self.time_text:
            self.time_prev = self.time_text if len(text) == len(self.time_text) else text
            self.time_text = text
            animate = (not initial) and (self._compact_style(kind) != "none" or self._style("hover_clock") != "none")
            self.time_t = 0.0 if animate else 1.0
            self._wake()

    def _second_tick(self):
        self._sync_island_text()
        self._check_deadlines()
        self.update_chips()

    def apply_boxes(self):
        """Size the menu for the boxes configured in Settings > Widgets."""
        scr_h = self._screen().height()
        base = min(540, max(470, scr_h - 24))
        avail = max(0.0, (scr_h - 24) - 570.0 - 10.0)
        h = self.boxes_panel.set_boxes(self.config.get("boxes", []), self.MENU_W - 44, avail)
        self.menu_h = min(scr_h - 24, base + (h + 10 if h else 0))
        self.content.setFixedSize(self.MENU_W, self.menu_h)
        if self.view_state == "menu":
            self._layout_window("menu")

    def apply_config(self):
        self.react = self._reaction()
        self.main_time.time_style = self._style("menu_clock")
        self.apply_boxes()
        self.refresh_shortcuts()
        self._sync_island_text(initial=True)
        self.main_time.update()
        self.boxes_panel.update()
        self._wake()

    def adjust_minutes(self, delta):
        """The - / + buttons beside the big timer: change the current mode's length."""
        if self.running:
            return
        key, lo, hi = {"Focus": ("focus_minutes", 1, 180), "Short break": ("short_break_minutes", 1, 60),
                       "Long break": ("long_break_minutes", 1, 90)}[self.timer_mode]
        step = delta * (5 if (QGuiApplication.keyboardModifiers() & Qt.ShiftModifier) else 1)
        self.config[key] = int(clamp(self.config[key] + step, lo, hi))
        save_config(self.config)
        self.reset_timer()

    # ----------------------------------------------------------- deadline skull --
    def start_skull(self):
        self._skull_cells = build_skull_cells()
        self.skull_t = 0.0
        self._skull_red_fired = False
        self.s_squish.velocity += 8.0
        self._wake()

    def _test_skull(self):
        if self.view_state == "menu":
            self.collapse_island()
        self.pending_skull = True
        self._wake()

    def update_timer_display(self, initial=False):
        mins, secs = divmod(max(0, self.remaining), 60)
        value = f"{mins:02d}:{secs:02d}"
        self.countdown_value = value
        self._sync_island_text(initial)
        self.main_time.set_text(value)
        frac = (self.total - self.remaining) / self.total if self.total else 0.0
        if self.running and not initial:
            self.progress.animate_to(frac, 980, QEasingCurve.Linear)
        elif not self.running:
            self.progress.animate_to(frac, 300, QEasingCurve.OutCubic)
        self._wake()

    def refresh_shortcuts(self):
        while self.shortcuts_row.count():
            item = self.shortcuts_row.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        shortcuts = self.config.get("shortcuts", [])[:4]
        for shortcut in shortcuts:
            btn = AnimatedButton(shortcut.get("name", "Open"))
            btn.setToolTip(shortcut.get("target", ""))
            btn.clicked.connect(lambda checked=False, s=shortcut: launch_target(s.get("target", ""), s.get("kind", "app")))
            self.shortcuts_row.addWidget(btn)
        add = AnimatedButton("+")
        add.setFixedWidth(38); add.setToolTip("Add shortcut")
        add.clicked.connect(self.quick_add_shortcut)
        self.shortcuts_row.addWidget(add)

    def quick_add_shortcut(self):
        name, ok = ask_text(self, "Add shortcut", "Label:")
        if not ok or not name.strip(): return
        target, ok = ask_text(self, "Add shortcut", "Website URL or app path:")
        if not ok or not target.strip(): return
        target = target.strip()
        kind = "website" if target.startswith(("http://", "https://")) else "app"
        self.config.setdefault("shortcuts", []).append({"name": name.strip(), "target": target, "kind": kind})
        save_config(self.config); self.refresh_shortcuts()

    def add_task(self):
        text = self.task_input.text().strip()
        if not text: return
        self.config.setdefault("tasks", []).append(
            {"text": text, "done": False, "deadline": self._pending_deadline, "alerted": False})
        self.task_input.clear()
        self._set_pending_deadline(None)
        self.refresh_tasks(); save_config(self.config)
        self.task_list.scrollToBottom()

    def _set_pending_deadline(self, iso):
        self._pending_deadline = iso
        btn = self.task_deadline_btn
        if iso:
            dl = datetime.fromisoformat(iso)
            btn.setText(dl.strftime("%H:%M") if dl.date() == datetime.now().date() else dl.strftime("%d %b"))
            btn.setFixedWidth(66)
            btn.setToolTip(dl.strftime("The next task is due %a %d %b, %H:%M"))
        else:
            btn.setText("\u23f1"); btn.setFixedWidth(40)
            btn.setToolTip("Set a deadline for the next task")
        btn.update()

    def pick_pending_deadline(self):
        dlg = DeadlineDialog(self._pending_deadline, self)
        if run_dialog(dlg) == QDialog.Accepted:
            self._set_pending_deadline(None if dlg.cleared else dlg.value_iso)

    def refresh_tasks(self):
        self.task_list.clear()
        self._chips = []
        for task in self.config.get("tasks", []):
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 48))
            row = QFrame(); row.setObjectName("taskRow")
            rl = QHBoxLayout(row); rl.setContentsMargins(10, 4, 6, 4); rl.setSpacing(8)
            row.setMinimumHeight(44)

            check = QCheckBox()
            check.setChecked(bool(task.get("done", False)))
            check.setToolTip("Mark task complete")
            check.stateChanged.connect(lambda state, t=task: self.update_task_done(t, state != 0))
            rl.addWidget(check)

            text_edit = QLineEdit(task.get("text", ""))
            text_edit.setFrame(False)
            text_edit.setPlaceholderText("Enter task")
            text_edit.setStyleSheet("""
                QLineEdit { background: transparent; color: #f2f5f5; border: none; padding: 1px 3px; min-height: 30px; }
                QLineEdit:focus { border: none; border-bottom: 1px solid rgba(141,238,242,0.9); }
            """)
            text_edit.editingFinished.connect(lambda edit=text_edit, t=task: self.update_task_text(t, edit.text().strip()))
            rl.addWidget(text_edit, 1)

            chip = AnimatedButton("\u23f1", "ghost")      # deadline: click to set / change / clear
            chip.setMinimumHeight(30); chip.setFixedSize(72, 30)
            chip.clicked.connect(lambda checked=False, t=task: self.edit_deadline(t))
            rl.addWidget(chip)
            self._chips.append((task, chip))

            delete_btn = AnimatedButton("\u00d7", "danger")
            delete_btn.setFixedSize(30, 30)
            delete_btn.setMinimumHeight(30)
            delete_btn.setToolTip("Delete this task")
            delete_btn.clicked.connect(lambda checked=False, t=task: self.delete_task(t))
            rl.addWidget(delete_btn)

            self.task_list.addItem(item)
            self.task_list.setItemWidget(item, row)

        tasks = self.config.get("tasks", [])
        done = sum(1 for task in tasks if task.get("done"))
        self.task_count.setText(f"{done}/{len(tasks)} done")
        self.update_chips()

    def update_chips(self):
        """Live countdown on every task's deadline button."""
        now = datetime.now()
        for task, chip in self._chips:
            dl = parse_deadline(task)
            if task.get("done"):
                text, kind, tip = "\u2713", "ghost", "Task complete"
            elif dl is None:
                text, kind, tip = "\u23f1", "ghost", "Set a deadline"
            else:
                secs = (dl - now).total_seconds()
                text = fmt_remaining(secs)
                kind = "overdue" if secs < 0 else "ghost"
                tip = dl.strftime("Due %a %d %b, %H:%M") + "  \u2013  click to change"
            if chip.text() != text or chip.kind != kind:
                chip.kind = kind
                chip.setText(text)
                chip.setToolTip(tip)
                chip.update()

    def edit_deadline(self, task):
        dlg = DeadlineDialog(task.get("deadline"), self)
        if run_dialog(dlg) == QDialog.Accepted:
            task["deadline"] = None if dlg.cleared else dlg.value_iso
            task["alerted"] = False
            save_config(self.config)
            self.update_chips()
            self._check_deadlines()

    def _check_deadlines(self):
        """When a deadline passes (and the task isn't done) the island plays the skull."""
        now = datetime.now()
        fired = []
        for task in self.config.get("tasks", []):
            dl = parse_deadline(task)
            if dl and not task.get("done") and not task.get("alerted") and now >= dl:
                task["alerted"] = True
                fired.append(task)
        if not fired:
            return
        save_config(self.config)
        self.pending_skull = True      # waits for the menu to be closed, then plays on the resting island
        names = ", ".join(t.get("text", "") or "Task" for t in fired)
        self.tray.showMessage("Nothing Island", f"Deadline passed: {names}", QSystemTrayIcon.Information, 4000)
        self.update_chips()
        self._wake()

    def update_task_done(self, task, checked):
        if task not in self.config.get("tasks", []):
            return
        task["done"] = checked
        save_config(self.config)
        tasks = self.config.get("tasks", [])
        done = sum(1 for t in tasks if t.get("done"))
        self.task_count.setText(f"{done}/{len(tasks)} done")
        self.update_chips()

    def update_task_text(self, task, text):
        if task not in self.config.get("tasks", []):
            return
        task["text"] = text
        save_config(self.config)

    def open_settings(self):
        dlg = SettingsDialog(self.config, self)
        if run_dialog(dlg, QSize(640, 620)) != QDialog.Accepted:
            return
        new = dlg.get_config()
        old = self.config
        mins_changed = any(old.get(k) != new[k] for k in ("focus_minutes", "short_break_minutes", "long_break_minutes"))
        previous_startup = old.get("start_with_windows", False)
        old.update(new)
        save_config(old)
        if previous_startup != old["start_with_windows"]:
            try: set_startup(old["start_with_windows"])
            except Exception as e:
                warn_box(self, "Startup setting", str(e))
                old["start_with_windows"] = False
                save_config(old)
        self.apply_config()
        if mins_changed:
            self.reset_timer()
        self.setFocus()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    island = NothingIsland()
    island.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
