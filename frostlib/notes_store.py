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



# ----------------------------------------------------------------------------
# Notes: titled notes, pasted screenshots / photos, audio. Everything is saved to disk.
#   %APPDATA%/Frost/notes/notes.json        the notes (titles + text + attachment list)
#   %APPDATA%/Frost/notes/media/<note id>/  that note's images + audio (deleted with the note)
# ----------------------------------------------------------------------------

NOTES_DIR = APP_DIR / "notes"
NOTES_PATH = NOTES_DIR / "notes.json"
NOTES_MEDIA = NOTES_DIR / "media"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".wma", ".opus"}
# In the saved text an inline picture is the marker [[img:<attachment id>]] on its own spot in the text
IMG_MARK = re.compile(r"\[\[img:([0-9a-f]{8})\]\]")

def _now_iso():
    return datetime.now().isoformat(timespec="seconds")

_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SAFE_FILE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")

def _safe_file(name):
    """A bare file name only: no folders, no '..', so a tampered notes.json can't reach outside the notes folder."""
    return isinstance(name, str) and bool(_SAFE_FILE.match(name)) and name not in (".", "..")


class NotesStore:
    """Loads / saves the notes and owns their attachment files."""
    def __init__(self):
        NOTES_MEDIA.mkdir(parents=True, exist_ok=True)
        self.notes = []
        self.load()

    def load(self):
        try:
            data = json.loads(NOTES_PATH.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        raw = data.get("notes", []) if isinstance(data, dict) else []
        self.notes = []
        for n in raw:
            if not isinstance(n, dict) or not _SAFE_ID.match(str(n.get("id", ""))):
                continue
            n["id"] = str(n["id"])
            n.setdefault("title", ""); n.setdefault("text", "")
            n.setdefault("created", _now_iso()); n.setdefault("updated", n["created"])
            n["attachments"] = [a for a in n.get("attachments", []) if isinstance(a, dict) and _safe_file(a.get("file"))]
            self.notes.append(n)

    def save(self):
        NOTES_DIR.mkdir(parents=True, exist_ok=True)
        tmp = NOTES_PATH.with_suffix(".tmp")          # write then swap: a crash can't leave half a file
        tmp.write_text(json.dumps({"notes": self.notes}, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, NOTES_PATH)

    def get(self, nid):
        for n in self.notes:
            if n["id"] == nid:
                return n
        return None

    def new(self):
        now = _now_iso()
        note = {"id": uuid.uuid4().hex[:12], "title": "", "text": "", "created": now, "updated": now, "attachments": []}
        self.notes.insert(0, note)
        return note

    def media_dir(self, note):
        return NOTES_MEDIA / note["id"]

    def path_of(self, note, att):
        if not _safe_file(att.get("file")):
            raise ValueError("Invalid attachment name")
        return self.media_dir(note) / att["file"]

    def _register(self, note, kind, fname, name):
        att = {"id": uuid.uuid4().hex[:8], "kind": kind, "file": fname, "name": name}
        note["attachments"].append(att)
        note["updated"] = _now_iso()
        return att

    def add_image(self, note, image):
        d = self.media_dir(note); d.mkdir(parents=True, exist_ok=True)
        fname = f"img_{datetime.now():%Y%m%d_%H%M%S_%f}.png"
        if not image.save(str(d / fname), "PNG"):
            return None
        return self._register(note, "image", fname, f"Screenshot {datetime.now():%H:%M:%S}")

    def add_file(self, note, src):
        src = Path(src)
        ext = src.suffix.lower()
        kind = "image" if ext in IMAGE_EXTS else "audio" if ext in AUDIO_EXTS else None
        if kind is None or not src.is_file():
            return None
        d = self.media_dir(note); d.mkdir(parents=True, exist_ok=True)
        fname = f"{kind[:3]}_{datetime.now():%Y%m%d_%H%M%S_%f}{ext}"
        shutil.copy2(src, d / fname)                   # a copy: your original file is never touched
        return self._register(note, kind, fname, src.name)

    def add_existing(self, note, path, kind, name):
        if not _safe_file(Path(path).name):
            return None
        return self._register(note, kind, Path(path).name, name)

    def remove_attachment(self, note, att):
        try: self.path_of(note, att).unlink(missing_ok=True)
        except (OSError, ValueError): pass
        if att in note["attachments"]:
            note["attachments"].remove(att)
        note["updated"] = _now_iso()

    def delete(self, note):
        shutil.rmtree(self.media_dir(note), ignore_errors=True)   # images + audio go with the note
        if note in self.notes:
            self.notes.remove(note)
        self.save()


def parse_hotkey(spec):
    """'Ctrl+Alt+N' -> (modifier bits, virtual-key code) for RegisterHotKey, or None."""
    mods, vk = 0, None
    for part in (p.strip().lower() for p in str(spec).split("+")):
        if part in ("ctrl", "control"): mods |= 0x2
        elif part == "alt": mods |= 0x1
        elif part == "shift": mods |= 0x4
        elif part in ("win", "meta"): mods |= 0x8
        elif len(part) == 1 and part.isalnum(): vk = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            vk = 0x70 + int(part[1:]) - 1
    return (mods, vk) if mods and vk else None


class HotkeyFilter(QAbstractNativeEventFilter):
    """System-wide hotkey (Windows): works even when another app is in front."""
    WM_HOTKEY = 0x0312

    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.hid = None

    def register(self, hid, mods, vk):
        if sys.platform != "win32":
            return False
        try:
            ok = bool(ctypes.windll.user32.RegisterHotKey(None, hid, mods | 0x4000, vk))   # 0x4000 = no auto-repeat
        except Exception:
            ok = False
        if ok:
            self.hid = hid
        return ok

    def unregister(self):
        if self.hid is not None and sys.platform == "win32":
            try: ctypes.windll.user32.UnregisterHotKey(None, self.hid)
            except Exception: pass
            self.hid = None

    def nativeEventFilter(self, event_type, message):
        try:
            if self.hid is not None and bytes(event_type) == b"windows_generic_MSG":
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == self.WM_HOTKEY and msg.wParam == self.hid:
                    QTimer.singleShot(0, self.callback)
        except Exception:
            pass
        return False, 0


def force_foreground(widget):
    """Windows refuses to focus a window opened by a background hotkey unless asked firmly."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.SetForegroundWindow(int(widget.winId()))
    except Exception:
        pass



__all__ = [n for n in dir() if not n.startswith('__')]
