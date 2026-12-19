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

from PySide6.QtGui import QFontDatabase
from . import fonts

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
        self.tabs.addTab(self._tab_glass(), "Glass")
        self.tabs.addTab(self._tab_font(), "Font")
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

    def _tab_glass(self):
        w, lay = self._page()
        note = QLabel("Used by the Liquid glass theme. 100% is the default look.")
        note.setObjectName("muted"); note.setWordWrap(True)
        lay.addWidget(note)
        self.glass_sliders = {}
        for key, title in (("blur", "Blur"), ("clarity", "Transparency"), ("refraction", "Refraction")):
            slider = ThemedSlider(title, self.cfg.get("glass_" + key, 1.0))
            self.glass_sliders[key] = slider
            lay.addWidget(slider)
        lay.addStretch()
        return w

    def _tab_font(self):
        w, lay = self._page()
        lay.addWidget(QLabel("Installed font"))
        self.font_family = QComboBox()
        self.font_family.addItem("Default (Segoe UI)", "")
        for name in QFontDatabase.families():
            self.font_family.addItem(name, name)
        self.font_family.setCurrentIndex(max(0, self.font_family.findData(self.cfg.get("font_family", ""))))
        lay.addWidget(self.font_family)
        lay.addSpacing(8)
        lay.addWidget(QLabel("Or a Google Fonts link / name (used instead if filled)"))
        self.font_google = QLineEdit(self.cfg.get("font_google", ""))
        self.font_google.setPlaceholderText("https://fonts.google.com/specimen/Poppins")
        lay.addWidget(self.font_google)
        check = PillButton("Download and check")
        status = QLabel(""); status.setObjectName("muted"); status.setWordWrap(True)
        def run():
            name = fonts.retry(self.font_google.text())
            status.setText(f"Ready: {name}. Press Save settings." if name else
                           "Couldn't get that font. Check the link and your internet.")
        check.clicked.connect(run)
        lay.addWidget(check)
        lay.addWidget(status)
        lay.addStretch()
        return w

    def _tab_general(self):
        w, lay = self._page()
        self.startup = QCheckBox("Launch when Windows starts")
        self.startup.setChecked(startup_enabled())
        lay.addWidget(self.startup)
        lay.addSpacing(6)
        th = QLabel("THEME"); th.setObjectName("eyebrow"); lay.addWidget(th)
        self.theme = QComboBox()
        self.theme.addItem("Classic (black)", "classic"); self.theme.addItem("Liquid glass", "glass")
        self.theme.setCurrentIndex(max(0, self.theme.findData(self.cfg.get("theme", "classic"))))
        lay.addWidget(self.theme)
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
            "theme": self.theme.currentData(),
            "font_family": self.font_family.currentData(),
            "font_google": self.font_google.text().strip(),
            **{"glass_" + k: s.value() for k, s in self.glass_sliders.items()},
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

__all__ = [n for n in dir() if not n.startswith('__')]
