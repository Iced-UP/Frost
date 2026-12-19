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

from .core import *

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



__all__ = [n for n in dir() if not n.startswith('__')]
