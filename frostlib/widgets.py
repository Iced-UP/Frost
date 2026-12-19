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
from .drawing import *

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

__all__ = [n for n in dir() if not n.startswith('__')]
