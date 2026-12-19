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



__all__ = [n for n in dir() if not n.startswith('__')]
