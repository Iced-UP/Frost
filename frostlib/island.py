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
from .widgets import *
from .dialogs import *
from .notes_store import *
from .theme import *




# ----------------------------------------------------------------------------
# The island
# ----------------------------------------------------------------------------

class FrostIsland(QWidget):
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
        self.notes_store = NotesStore()
        self.notes_dlg = None
        self.timer_mode = "Focus"
        self.running = False
        self.remaining = self.config["focus_minutes"] * 60
        self.total = self.remaining
        self.completed_sessions = 0
        self.react = self._reaction()          # magnetic / lean / spring multipliers
        self._viz = None                       # equaliser starts only when first shown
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
        note_action = QAction("New note", self); note_action.triggered.connect(lambda: self.open_notes(new=True))
        quit_action = QAction("Quit", self); quit_action.triggered.connect(QApplication.quit)
        menu.addAction(show_action); menu.addAction(note_action); menu.addAction(test_action); menu.addSeparator(); menu.addAction(quit_action)
        self._tray_menu = menu
        self.tray.setContextMenu(menu); self.tray.setToolTip("Frost"); self.tray.show()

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
    @property
    def viz(self):
        if self._viz is None:
            self._viz = VizEngine()
        return self._viz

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
        self.setStyleSheet(style_for(self.config))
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
        self.notes_btn = AnimatedButton("\u270e  Notes")
        self.settings_btn = AnimatedButton("\u2699  Settings")
        self.collapse_btn = AnimatedButton("Collapse  \u2212")
        bottom.addStretch()
        bottom.addWidget(self.notes_btn); bottom.addWidget(self.settings_btn); bottom.addWidget(self.collapse_btn)
        lay.addWidget(self._section(bw))
        self.notes_btn.clicked.connect(lambda: self.open_notes())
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
                v = smoothstep((base - (0.20 + i * 0.05)) / 0.40)
                fx.setOpacity(v)
                fx.setEnabled(v < 0.999)   # a finished fade costs nothing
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

        path = QPainterPath(); path.addRoundedRect(rect, radius, radius)
        if is_glass(self.config):
            paint_glass(p, rect, radius, path, glow)
        else:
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
            draw_time(p, self.time_text, self.time_prev, self.time_t, -tw / 2.0, 0.0, font, ink(self.config, "time", COL_WHITE), alpha,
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
        p.setFont(display_font(10, QFont.Medium, 1.8)); p.setPen(ink(self.config, "label", QColor(150, 150, 150)))
        p.drawText(QRectF(tx, rect.top() + pad - 2, 130, 14), Qt.AlignLeft | Qt.AlignVCenter, self.timer_mode.upper())
        p.setFont(display_font(16, QFont.Medium, 0.2)); p.setPen(ink(self.config, "text", QColor(238, 240, 240)))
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
                      tfont, ink(self.config, "time", COL_WHITE), 1.0, 0.0, self._style("hover_clock"))
        # bottom: progress hairline + hint
        bar = QRectF(rect.left() + pad, rect.bottom() - 22, rect.width() - 2 * pad, 2.0)
        frac = 0.0 if not self.total else (self.total - self.remaining) / self.total
        if frac > 0:
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 36)); p.drawRoundedRect(bar, 1, 1)
            p.setBrush(QColor(244, 244, 244))
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(2.0, bar.width() * frac), bar.height()), 1, 1)
        p.setFont(display_font(9, QFont.Normal, 1.6)); p.setPen(ink(self.config, "hint", QColor(130, 136, 136)))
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
            self.tray.showMessage("Frost", "Timer complete. Take a breath.", QSystemTrayIcon.Information, 3500)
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
        self.setStyleSheet(style_for(self.config))
        self.update()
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
        self.tray.showMessage("Frost", f"Deadline passed: {names}", QSystemTrayIcon.Information, 4000)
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

    def open_notes(self, new=False):
        from .notes_dialog import NotesDialog
        """new=True (hotkey / tray): a fresh blank note, ready to type. Otherwise: back to your last note."""
        if self.notes_dlg is None:
            self.notes_dlg = NotesDialog(self.notes_store)
        self.notes_dlg.present(new)

    def flush_notes(self):
        if self.notes_dlg is not None:
            self.notes_dlg.shutdown()

    def open_settings(self):
        from .settings_dialog import SettingsDialog
        dlg = SettingsDialog(self.config, self)
        if run_dialog(dlg, QSize(640, 620)) != QDialog.Accepted:
            return
        new = dlg.get_config()
        old = self.config
        mins_changed = any(old.get(k) != new[k] for k in ("focus_minutes", "short_break_minutes", "long_break_minutes"))
        previous_startup = startup_enabled()          # the real shortcut, which run.bat may also have set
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



__all__ = [n for n in dir() if not n.startswith('__')]
