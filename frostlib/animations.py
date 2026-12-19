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

# ---------------------------------------------------------------- calm scenes
def _h(i, k=0.0):
    return (math.sin(i * 127.1 + k * 311.7) * 43758.5453) % 1.0

def _c(r, g, b, a=255):
    return QColor(r, g, b, max(0, min(255, int(a))))

def _orb(p, x, y, rx, col, ry=None):
    """Soft light: full colour in the middle, fading to nothing."""
    ry = ry or rx
    g = QRadialGradient(0, 0, 1)
    edge = QColor(col); edge.setAlpha(0)
    g.setColorAt(0, col); g.setColorAt(1, edge)
    p.save(); p.translate(x, y); p.scale(rx, ry); p.setPen(Qt.NoPen); p.setBrush(g)
    p.drawEllipse(QPointF(0, 0), 1, 1); p.restore()

def _fill(p, col, path):
    p.setPen(Qt.NoPen); p.setBrush(col); p.drawPath(path)

def _disc(p, x, y, r, col):
    p.setPen(Qt.NoPen); p.setBrush(col); p.drawEllipse(QPointF(x, y), r, r)

def _line(p, col, w, x1, y1, x2, y2):
    p.setPen(QPen(col, w, Qt.SolidLine, Qt.RoundCap)); p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

def _shape(*pts):
    """Start point, then (cx, cy, x, y) curves."""
    path = QPainterPath(QPointF(*pts[0]))
    for cx, cy, x, y in pts[1:]:
        path.quadTo(cx, cy, x, y)
    return path

_CACHE = {}

def _tree():
    """The cherry tree is painted once, then only swayed."""
    if "tree" not in _CACHE:
        img = QImage(400, 320, QImage.Format_ARGB32_Premultiplied); img.fill(0)
        q = QPainter(img); q.setRenderHint(QPainter.Antialiasing); q.scale(4, 4); q.translate(50, 40)
        tips = []
        def branch(x, y, ang, length, width, depth):
            x2, y2 = x + math.cos(ang) * length, y + math.sin(ang) * length
            q.setBrush(Qt.NoBrush)
            q.setPen(QPen(_c(92, 62, 58), width, Qt.SolidLine, Qt.RoundCap))
            q.drawPath(_shape((x, y), ((x + x2) / 2 + (_h(depth, x) - .5) * 7, (y + y2) / 2, x2, y2)))
            if depth < 3:
                tips.append((x2, y2))
            if depth:
                for k, turn in enumerate((-.75, .1, .8)):
                    branch(x2, y2, ang + turn + (_h(k, x2 + depth) - .5) * .4, length * .74, width * .58, depth - 1)
        branch(-3, 37, -1.5, 21, 7.5, 3)
        shades = ((196, 92, 132), (236, 140, 170), (250, 182, 202), (255, 222, 232))
        for layer, shade in enumerate(shades):
            for i, (x, y) in enumerate(tips):
                for j in range(5):
                    r, an = 6.5 * _h(i, j + layer * 9), 6.283 * _h(j, i + layer)
                    _disc(q, x + r * math.cos(an), y + r * math.sin(an) * .8 - layer * .9,
                          2.6 - layer * .42, _c(*shade, 215))
        q.end()
        _CACHE["tree"] = img
    return _CACHE["tree"]

def _sakura(p, t):
    _orb(p, 8, -12, 46, _c(255, 170, 200, 70))
    _orb(p, -2, 37, 40, _c(240, 150, 180, 90), 5)
    p.save(); p.translate(0, 37); p.shear(.018 * math.sin(t * .7), 0); p.translate(0, -37)
    p.drawImage(QRectF(-50, -40, 100, 80), _tree()); p.restore()
    for i in range(16):
        f = (t * (.055 + .03 * _h(i)) + _h(i, 1)) % 1.0
        x = -34 + 68 * _h(i, 2) + 7 * math.sin(t * .8 + i) + 12 * f
        fade = min(1.0, f * 8, (1 - f) * 4)
        p.save(); p.translate(x, -20 + 57 * f); p.rotate(40 * math.sin(t * .9 + i * 2) + i * 50)
        p.scale(.35 + .65 * abs(math.cos(t * 1.1 + i)), 1)
        _fill(p, _c(255, 196, 214, 240 * fade), _shape((0, -2.4), (2.6, -.6, 0, 2.4), (-2.6, -.6, 0, -2.4)))
        p.restore()

def _flame(p, t):
    for i in range(14):
        _disc(p, -46 + 92 * _h(i), -38 + 28 * _h(i, 1), .55, _c(220, 230, 255, 90 + 80 * math.sin(t * .7 + i * 2)))
    flick = .5 * math.sin(t * 3.1) + .3 * math.sin(t * 5.3 + 1) + .2 * math.sin(t * 8.7)
    _orb(p, 0, 14, 50, _c(255, 130, 40, 85 + 18 * flick), 38)
    _orb(p, 0, 33, 46, _c(255, 150, 60, 130 + 20 * flick), 8)
    # family: two grown-ups and a child sitting in the firelight
    for x, s, face in ((-31, 1.1, 1), (31, 1.15, -1), (-18, .72, 1)):
        p.save(); p.translate(x, 34); p.scale(s * face, s + .012 * math.sin(t * 1.2 + x))
        body = _shape((-10, 0), (-11, -18, -1, -20), (7, -18, 6, -8), (15, -9, 13, 0))
        _fill(p, _c(46, 28, 40), body)
        _disc(p, 1, -25, 5.6, _c(46, 28, 40))
        p.setBrush(Qt.NoBrush); p.setPen(QPen(_c(255, 160, 80, 170), 1.1))
        p.drawPath(_shape((-1, -20), (7, -18, 6, -8), (15, -9, 13, 0)))
        p.drawArc(QRectF(-4.6, -30.6, 11.2, 11.2), -70 * 16, 140 * 16)
        p.restore()
    _line(p, _c(94, 52, 32), 4.5, -12, 35, 9, 29)
    _line(p, _c(112, 64, 38), 4.5, 12, 35, -9, 29)
    for k, (w, h, col) in enumerate(((10, 36, _c(226, 68, 20, 225)), (7, 27, _c(255, 145, 30, 240)),
                                     (4, 17, _c(255, 228, 140, 250)))):
        sway = 2.6 * math.sin(t * 2.3 + k * 1.7) + 1.2 * math.sin(t * 4.1 + k)
        tall = h * (1 + .09 * math.sin(t * 3.4 + k * 2) + .05 * flick)
        _fill(p, col, _shape((0, 33), (-w * 1.5, 30, -w * .8, 33 - tall * .4), (-w * .1, 33 - tall * .6, sway, 33 - tall),
                             (w * .2, 33 - tall * .55, w * .8, 33 - tall * .38), (w * 1.5, 30, 0, 33)))
    for i in range(7):
        _disc(p, -15 + 5 * i, 36.5 + _h(i), 2.6, _c(92, 76, 78))
    for i in range(10):
        f = (t * (.16 + .1 * _h(i)) + _h(i, 3)) % 1.0
        _disc(p, (_h(i, 4) - .5) * 14 + 6 * math.sin(f * 7 + i) * f, 18 - 52 * f, .9 * (1 - f) + .2,
              _c(255, 180, 70, 255 * (1 - f)))

def _rain(p, t):
    _orb(p, 0, 33, 40, _c(90, 140, 210, 80), 7)
    for i in range(3):
        f = (t * .5 + i / 3) % 1.0
        p.setBrush(Qt.NoBrush); p.setPen(QPen(_c(170, 205, 255, 150 * (1 - f)), .8))
        p.drawEllipse(QPointF(-18 + 18 * i, 33), 2 + 11 * f, .6 + 3 * f)
    for i in range(22):
        f = (t * (.55 + .25 * _h(i)) + _h(i, 1)) % 1.0
        x, y = -28 + 58 * _h(i, 2) - 5 * f, -8 + 40 * f
        _line(p, _c(175, 208, 255, (70 + 130 * _h(i)) * min(1, (1 - f) * 4)), .9, x, y, x - .8, y + 5)
    for x, y, r in ((-20, -13, 17), (19, -12, 16), (-4, -22, 21), (8, -13, 22)):
        x += 2 * math.sin(t * .25 + r)
        _orb(p, x, y, r, _c(128, 144, 176, 245), r * .72)
        _orb(p, x - 3, y - 5, r * .6, _c(214, 224, 244, 130), r * .35)

def _moon(p, t):
    for i in range(16):
        _disc(p, -46 + 92 * _h(i), -38 + 52 * _h(i, 1), .5 + .5 * _h(i, 2),
              _c(235, 240, 255, 120 + 100 * math.sin(t * .6 + i * 2.3)))
    _orb(p, 6, -10, 36, _c(190, 208, 255, 90))
    disc = QPainterPath(); disc.addEllipse(QPointF(6, -10), 17, 17)
    bite = QPainterPath(); bite.addEllipse(QPointF(15, -15), 15, 15)
    _fill(p, _c(255, 244, 214), disc.subtracted(bite))
    for k, (y, speed) in enumerate(((2, 2.0), (-20, 1.3))):
        _orb(p, ((t * speed + k * 60) % 130) - 65, y, 24, _c(150, 165, 205, 85), 5)
    _fill(p, _c(34, 40, 70), _shape((-50, 40), (-30, 14, -6, 27), (22, 12, 50, 29), (50, 36, 50, 40), (0, 42, -50, 40)))
    _orb(p, -22, 24, 7, _c(255, 185, 90, 150))
    p.fillRect(QRectF(-23.5, 22.5, 3, 3), _c(255, 210, 130))

def _galaxy(p, t):
    p.save(); p.rotate(-18); p.scale(1, .55)
    _orb(p, 0, 0, 46, _c(120, 100, 220, 80))
    for i in range(170):
        r = 3 + 42 * _h(i) ** 1.2
        an = (i % 2) * math.pi + r * .12 - t * .12 + (_h(i, 1) - .5) * .8
        mix = r / 45
        _disc(p, r * math.cos(an), r * math.sin(an), .5 + 1.1 * _h(i, 2),
              _c(255 - 110 * mix, 225 - 60 * mix, 205 + 50 * mix, 230 - 120 * mix))
    _orb(p, 0, 0, 15, _c(255, 236, 205, 255))
    p.restore()

def _saturn(p, t):
    for i in range(12):
        _disc(p, -47 + 94 * _h(i), -38 + 76 * _h(i, 1), .6, _c(230, 235, 255, 90 + 70 * math.sin(t * .5 + i)))
    _orb(p, 0, 0, 38, _c(230, 190, 140, 55))
    p.save(); p.rotate(-17 + 1.5 * math.sin(t * .3))
    def ring(start):
        for rx, col in ((44, 90), (39, 210), (34, 150)):
            p.setBrush(Qt.NoBrush); p.setPen(QPen(_c(222, 196, 158, col), 3.2))
            p.drawArc(QRectF(-rx, -rx * .27, rx * 2, rx * .54), start * 16, 180 * 16)
    ring(0)
    g = QRadialGradient(-8, -10, 34)
    for pos, col in ((0, _c(255, 232, 192)), (.55, _c(205, 150, 100)), (1, _c(60, 38, 52))):
        g.setColorAt(pos, col)
    _disc(p, 0, 0, 21, g)
    for y, a in ((-8, 60), (1, 85), (9, 45)):
        p.setBrush(Qt.NoBrush); p.setPen(QPen(_c(130, 82, 62, a), 2.6, Qt.SolidLine, Qt.RoundCap))
        half = math.sqrt(400 - y * y)
        p.drawPath(_shape((-half, y), (0, y + 5, half, y)))
    ring(180)
    p.restore()

def _flake(p, t, fine):
    _orb(p, 0, 0, 40, _c(140, 190, 255, 75))
    for i in range(18):
        f = (t * (.05 + .05 * _h(i)) + _h(i, 1)) % 1.0
        _disc(p, -45 + 90 * _h(i, 2) + 4 * math.sin(t * .7 + i), -40 + 80 * f, .6 + .9 * _h(i),
              _c(235, 245, 255, 200 * min(1, f * 6, (1 - f) * 6)))
    p.save(); p.rotate(t * 7)
    col = _c(225, 242, 255, 245)
    for _ in range(6):
        _line(p, col, 1.7, 0, 0, 0, -31)
        for y, n in ((-11, 8), (-20, 10), (-27, 5))[:3 if fine else 2]:
            _line(p, col, 1.1, 0, y, -n * .7, y - n * .6)
            _line(p, col, 1.1, 0, y, n * .7, y - n * .6)
        _disc(p, 0, -32, 1.6, col)
        p.rotate(60)
    _disc(p, 0, 0, 4, col); p.restore()

def _crystal(p, t):
    bob = 2 * math.sin(t * .8)
    _orb(p, 0, 34, 22 - bob, _c(120, 200, 255, 110), 4)
    _orb(p, 0, bob, 38, _c(130, 180, 255, 70 + 20 * math.sin(t)))
    top, mid, low = (0, -31 + bob), (0, -6 + bob), (0, 27 + bob)
    ring = [(-19, -10 + bob), (-7, -3 + bob), (12, -5 + bob), (19, -12 + bob)]
    for i in range(3):
        lit = .5 + .5 * math.sin(t * .9 - i * 1.6)
        for end, base in ((top, 180), (low, 105)):
            path = QPainterPath(QPointF(*end)); path.lineTo(*ring[i]); path.lineTo(*ring[i + 1]); path.closeSubpath()
            p.setPen(QPen(_c(230, 248, 255, 170), .6))
            p.setBrush(_c(base * .55 + 70 * lit, base * .8 + 60 * lit, 255, 215)); p.drawPath(path)
    for i in range(5):
        _orb(p, -34 + 68 * _h(i), -28 + 56 * _h(i, 1), 4, _c(235, 248, 255, 230 * max(0, math.sin(t * .8 + i * 1.9)) ** 4))

def _dog(p, t):
    """A puppy asleep, breathing slowly, with a butterfly drifting over it."""
    _orb(p, -4, 24, 48, _c(255, 180, 110, 90), 22)
    _orb(p, 0, 32, 42, _c(160, 70, 70, 190), 9)
    br = 1 + .035 * math.sin(t * 1.6)
    p.save(); p.translate(0, 31); p.scale(1, br); p.translate(0, -31)
    _fill(p, _c(206, 140, 82), _shape((-27, 30), (-30, 1, 0, 2), (30, 3, 29, 23), (28, 34, 8, 33), (-10, 34, -27, 30)))
    p.restore()
    p.setBrush(Qt.NoBrush); p.setPen(QPen(_c(178, 112, 66), 6, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(_shape((26, 25), (31, 38, 2, 33)))
    _disc(p, -18, 21, 12.5, _c(224, 162, 100))
    _fill(p, _c(140, 82, 52), _shape((-15, 9), (0, 14, -8, 27), (-17, 24, -15, 9)))
    _orb(p, -27, 26, 8, _c(250, 215, 170, 255), 6)
    _disc(p, -33, 25, 2.1, _c(56, 34, 30))
    p.setBrush(Qt.NoBrush); p.setPen(QPen(_c(70, 40, 32), 1.2, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(_shape((-27, 18), (-23.5, 21.5, -20, 18.5)))
    p.translate(12 + 22 * math.sin(t * .4), -16 + 8 * math.sin(t * .9))
    flap = .25 + .75 * abs(math.sin(t * 3))
    for side in (-1, 1):
        p.save(); p.scale(side * flap, 1)
        _fill(p, _c(150, 200, 255, 235), _shape((0, 0), (9, -11, 10, -3), (9, 1, 0, 1), (8, 3, 5, 7), (1, 6, 0, 1)))
        p.restore()
    _line(p, _c(60, 50, 80), 1.2, 0, -2, 0, 5)

def _calm(fn, *extra):
    def draw(p, t, a):
        p.setOpacity(p.opacity() * a)
        fn(p, t, *extra)
    return draw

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

SUN_SPEED = 0.6     # 1.0 = slow and heavy.  0.5 = even calmer, 2.0 = livelier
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
    "dog": _calm(_dog), "sakura": _calm(_sakura), "crystal": _calm(_crystal), "saturn": _calm(_saturn),
    "flame": _calm(_flame), "rain": _calm(_rain), "galaxy": _calm(_galaxy), "moon": _calm(_moon),
    "snowflake": _calm(_flake, False), "snowFlake": _calm(_flake, True), "sun": _ia_sun,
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



__all__ = [n for n in dir() if not n.startswith('__')]
