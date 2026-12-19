"""Classic / liquid glass theme. Glass refracts a live capture of what is behind the island."""
import sys, ctypes
from PySide6.QtCore import Qt, QPointF, QTimer
from PySide6.QtGui import QColor, QPen, QBrush, QLinearGradient, QImage, QTransform, QGuiApplication
from .core import STYLE
from . import fonts

try:
    import numpy as np
except ImportError:
    np = None

INK = {"time": (255, 255, 255), "text": (255, 255, 255), "label": (226, 230, 238), "hint": (208, 214, 224)}
GLASS_STYLE = """
QWidget { color: #ffffff; }
QLabel#eyebrow, QLabel#muted { color: #e2e6ee; }
QFrame#card, QFrame#taskRow { background-color: rgba(255,255,255,0.09); border: 1px solid rgba(255,255,255,0.24); }
QLineEdit#taskInput { background-color: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.30); }
"""

def is_glass(cfg):
    return cfg.get("theme") == "glass"

def style_for(cfg):
    return (STYLE + GLASS_STYLE if is_glass(cfg) else STYLE) + fonts.apply(cfg)

def ink(cfg, key, default):
    return QColor(*INK[key]) if is_glass(cfg) else default


def level(cfg, name):
    """Glass slider value: 0.0 to 2.0, where 1.0 is the default look."""
    return float(cfg.get("glass_" + name, 1.0))


def _exclude_from_capture(widget, on):
    """Hides the island from screen capture, so it can grab what is behind itself."""
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(int(widget.winId()), 0x11 if on else 0))
    except Exception:
        return False


class Backdrop:
    def __init__(self, w):
        self.w, self.img, self.origin, self.serial = w, None, None, 0
        self.live = None
        self.blurred = self.maps = self.out = (None, None)
        self.timer = QTimer(w)
        self.timer.setInterval(80)          # ~12 captures a second
        self.timer.timeout.connect(self.tick)

    def tick(self):
        if not is_glass(self.w.config) or not self.w.isVisible():
            self.timer.stop()
            if self.live:
                _exclude_from_capture(self.w, False)
            self.live, self.img = None, None
            return
        if self.live is None:
            self.live = _exclude_from_capture(self.w, True)
        if self.live:
            self.grab()

    def grab(self):
        g = self.w.geometry()
        screen = self.w.screen() or QGuiApplication.primaryScreen()
        s = screen.geometry()
        pm = screen.grabWindow(0, g.x() - s.x(), g.y() - s.y(), g.width(), g.height())
        if pm.isNull():
            return
        self.store(pm.toImage().scaled(g.width(), g.height(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation))

    def store(self, img):
        img = img.convertToFormat(QImage.Format_RGB32)
        if img != self.img:                 # repaint only when the background changed
            self.img, self.serial = img, self.serial + 1
            self.w.update()

    def pixels(self, soft):
        key = (self.serial, soft)
        if self.blurred[0] != key:
            im = self.img
            small = im.scaled(max(1, int(im.width() / soft)), max(1, int(im.height() / soft)),
                              Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            big = small.scaled(im.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            big = big.convertToFormat(QImage.Format_RGB32)
            a = np.frombuffer(big.constBits(), np.uint8).reshape(big.height(), big.width(), 4).copy()
            self.blurred = (key, a)
        return self.blurred[1]

    def lens(self, W, H, rad):
        """Per pixel sampling offsets of a rounded glass lens: strongest at the rim."""
        strength = level(self.w.config, "refraction")
        key = (W, H, rad, strength)
        if self.maps[0] != key:
            y, x = np.mgrid[0:H, 0:W].astype(np.float32)
            cx, cy = x + 0.5 - W / 2, y + 0.5 - H / 2
            qx, qy = np.abs(cx) - (W / 2 - rad), np.abs(cy) - (H / 2 - rad)
            ox, oy = np.maximum(qx, 0), np.maximum(qy, 0)
            out = np.hypot(ox, oy)
            depth = rad - out - np.minimum(np.maximum(qx, qy), 0)
            bezel = max(6.0, min(34.0, H * 0.42, rad))
            bend = np.clip(1 - depth / bezel, 0, 1) ** 2.4 * bezel * 1.6 * strength   # zero in the centre
            corner = out > 0
            d = np.where(corner, out, 1)
            nx = np.where(corner, ox / d, qx > qy) * np.sign(cx)
            ny = np.where(corner, oy / d, qx <= qy) * np.sign(cy)
            self.maps = (key, (x, y, nx * bend, ny * bend))     # centre stays 1:1
        return self.maps[1]

    def render(self, r, radius, soft):
        W, H = max(2, round(r.width())), max(2, round(r.height()))
        rad = int(min(radius, W / 2, H / 2))
        dx = round(r.x() + self.w.x() - self.w.geometry().x())
        dy = round(r.y() + self.w.y() - self.w.geometry().y())
        key = (W, H, rad, dx, dy, soft, self.serial, level(self.w.config, "refraction"))
        if self.out[0] != key:
            src = self.pixels(soft)
            bx, by, ex, ey = self.lens(W, H, rad)
            out = np.empty((H, W, 4), np.uint8)
            out[..., 3] = 255
            for ch, k in ((2, 1.0), (1, 1.07), (0, 1.14)):   # R, G, B bend differently: colour fringe
                sx = np.clip(bx - ex * k + dx, 0, src.shape[1] - 1).astype(np.intp)
                sy = np.clip(by - ey * k + dy, 0, src.shape[0] - 1).astype(np.intp)
                out[..., ch] = src[sy, sx, ch]
            luma = float(out[::4, ::4, :3].mean()) / 255
            self.out = (key, (QImage(out.data, W, H, W * 4, QImage.Format_RGB32).copy(), luma))
        return self.out[1]


def _linear(a, b, stops):
    g = QLinearGradient(a, b)
    for pos, alpha in stops:
        g.setColorAt(pos, QColor(255, 255, 255, alpha))
    return g

def paint_glass(p, r, radius, path, glow):
    w = p.device()
    glass = getattr(w, "_glass", None)
    if glass is None:
        glass = w._glass = Backdrop(w)
    if not glass.timer.isActive():
        glass.timer.start()
    menu = max(0.0, min(1.0, w.s_menu.value))
    p.setPen(Qt.NoPen)
    if np is not None and glass.img is not None:
        img, luma = glass.render(r, radius, round(1 + 3 * level(w.config, "blur") + menu, 1))
        brush = QBrush(img)
        brush.setTransform(QTransform().translate(r.x(), r.y()).scale(r.width() / img.width(), r.height() / img.height()))
        p.setBrush(brush)
        p.drawPath(path)
        # clear on dark backgrounds; shade only if white text would vanish, or the menu is open
        clear = level(w.config, "clarity")
        shade = (14 + max(0.0, luma - 0.5) * 150 + 65 * menu) * (2 - clear) + max(0.0, 1 - clear) * 150
        p.setBrush(QColor(8, 10, 18, int(max(0.0, min(235.0, shade)))))
    else:
        p.setBrush(QColor(20, 24, 34, 120))  # no capture available: clear glass, no refraction
    p.drawPath(path)

    # specular sheen across the top
    p.setBrush(_linear(r.topLeft(), QPointF(r.left(), r.top() + r.height() * 0.5),
                       ((0.0, int(22 + 14 * glow)), (1.0, 0))))
    p.drawPath(path)

    # light caught on the rim: hot at top-left and bottom-right
    p.setBrush(Qt.NoBrush)
    for width, inset, stops in (
            (1.2, 0.6, ((0.0, 235), (0.28, 45), (0.72, 35), (1.0, 200))),
            (4.0, 2.4, ((0.0, 55), (0.3, 6), (0.7, 6), (1.0, 45)))):
        p.setPen(QPen(QBrush(_linear(r.topLeft(), r.bottomRight(), stops)), width))
        rr = max(1.0, radius - inset)
        p.drawRoundedRect(r.adjusted(inset, inset, -inset, -inset), rr, rr)
    p.setPen(Qt.NoPen)
