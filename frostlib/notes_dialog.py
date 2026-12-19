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

try:
    from PySide6.QtMultimedia import (
        QMediaPlayer, QAudioOutput, QMediaCaptureSession, QAudioInput, QMediaRecorder, QMediaDevices
    )
    HAVE_AUDIO = True
except Exception:          # QtMultimedia missing: audio falls back to the default Windows player
    HAVE_AUDIO = False



def open_attachment(path):
    """Opens a note attachment with the default app - only image/audio files that live in the notes folder."""
    p = Path(path).resolve()
    if NOTES_MEDIA.resolve() not in p.parents or p.suffix.lower() not in (IMAGE_EXTS | AUDIO_EXTS) or not p.is_file():
        raise ValueError("That file is not a note attachment.")
    os.startfile(str(p))

class ClickLabel(QLabel):
    clicked = Signal()
    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class PasteEdit(QTextEdit):
    """Plain-text editor. Pasting (Ctrl+V) or dropping an image / audio file attaches it to the note."""
    attach_requested = Signal(object)      # [("image", QImage) | ("file", path), ...]
    image_activated = Signal(str)          # double-clicked picture (attachment id)
    resized = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptRichText(False)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.resized.emit()

    def mouseDoubleClickEvent(self, e):
        name = self._image_at(e.position())
        if name:
            self.image_activated.emit(name)
            return
        super().mouseDoubleClickEvent(e)

    def _image_at(self, pos):
        doc = self.document()
        pt = QPointF(pos.x() + self.horizontalScrollBar().value(), pos.y() + self.verticalScrollBar().value())
        p = doc.documentLayout().hitTest(pt, Qt.ExactHit)
        if p < 0:
            return None
        c = QTextCursor(doc)
        for k in (p, p - 1):
            if k < 0:
                continue
            c.setPosition(k + 1)
            f = c.charFormat()
            if f.isImageFormat():
                return f.toImageFormat().name()
        return None

    def canInsertFromMimeData(self, src):
        return src.hasImage() or src.hasUrls() or super().canInsertFromMimeData(src)

    @staticmethod
    def items_from_mime(src, prefer_text=True):
        """Pictures / audio files carried by a clipboard or drop. Copied text wins over a picture
        (copying a spreadsheet cell gives both) unless prefer_text is off."""
        items = []
        if src.hasUrls():
            for u in src.urls():
                if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in (IMAGE_EXTS | AUDIO_EXTS):
                    items.append(("file", u.toLocalFile()))
        if not items and src.hasImage() and not (prefer_text and src.hasText()):
            img = src.imageData()
            if isinstance(img, QPixmap):
                img = img.toImage()
            if isinstance(img, QImage) and not img.isNull():
                items.append(("image", img))
        return items

    def insertFromMimeData(self, src):
        items = self.items_from_mime(src)
        if items:
            self.attach_requested.emit(items)
        elif src.hasText():
            self.insertPlainText(src.text())


NOTES_STYLE = """
QTextEdit { background: #171717; color: #f2f2f2; border: 1px solid #303030; border-radius: 12px; padding: 8px; font-size: 14px; selection-background-color: #38575a; }
QTextEdit:focus { border: 1px solid rgba(141,238,242,0.7); }
QLineEdit#noteTitle { font-size: 19px; font-weight: 600; background: transparent; border: none; border-bottom: 1px solid #333; border-radius: 0; padding: 6px 2px; }
QLineEdit#noteTitle:focus { border-bottom: 1px solid rgba(141,238,242,0.9); }
QLineEdit#noteSearch { border-radius: 14px; padding: 6px 12px; }
QListWidget#noteList { background: transparent; border: none; outline: none; padding: 0px; }
QListWidget#noteList::item { background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.06); border-radius: 12px; padding: 8px 10px; margin: 2px 0px; }
QListWidget#noteList::item:selected { background: rgba(141,238,242,0.12); border: 1px solid rgba(141,238,242,0.45); color: #fff; }
QFrame#att { background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.09); border-radius: 12px; }
QWidget#attInner { background: transparent; }
QScrollArea { background: transparent; border: none; }
QScrollBar:horizontal { background: transparent; height: 6px; margin: 0 4px; }
QScrollBar::handle:horizontal { background: rgba(255,255,255,0.22); border-radius: 3px; min-width: 24px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QPushButton#recOn { background: #4a1216; border: 1px solid #d71921; color: #ff9a9a; }
QPushButton#attX { padding: 0px; border-radius: 11px; background: transparent; border: 1px solid #444; color: #bbb; }
QPushButton#attX:hover { background: rgba(215,25,33,0.35); border-color: #d71921; color: #fff; }
QPushButton#attPlay { font-size: 22px; border-radius: 10px; }
"""


class NotesDialog(QDialog):
    """Notes window: list of titled notes on the left, editor + attachments on the right."""
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.current_id = None
        self._loading = False
        self._img_dims = {}
        self._play_buttons = {}
        self._playing = None
        self._rec_on = False
        self._recorder = self._rec_session = self._rec_input = None
        self._rec_note_id = None
        self._rec_clock = QElapsedTimer()

        self.setWindowTitle("Notes")
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint
                            | Qt.WindowCloseButtonHint | Qt.WindowMinMaxButtonsHint)
        self.setStyleSheet(DIALOG_STYLE + NOTES_STYLE)
        self.setMinimumSize(660, 440)

        self._save_timer = QTimer(self); self._save_timer.setSingleShot(True); self._save_timer.setInterval(450)
        self._save_timer.timeout.connect(self._flush)
        self._rec_timer = QTimer(self); self._rec_timer.setInterval(300); self._rec_timer.timeout.connect(self._tick_rec)

        if HAVE_AUDIO:
            self.player = QMediaPlayer(self)
            self.audio_out = QAudioOutput(self)
            self.player.setAudioOutput(self.audio_out)
            self.player.playbackStateChanged.connect(self._on_play_state)

        root = QHBoxLayout(self); root.setContentsMargins(14, 14, 14, 14); root.setSpacing(14)

        # ---- left: search + list + new
        left = QVBoxLayout(); left.setSpacing(8)
        self.search = QLineEdit(); self.search.setObjectName("noteSearch")
        self.search.setPlaceholderText("Search notes"); self.search.textChanged.connect(lambda _t: self.refresh_list())
        self.listw = QListWidget(); self.listw.setObjectName("noteList")
        self.listw.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.listw.currentItemChanged.connect(self._on_row_changed)
        self.btn_new = QPushButton("+  New note"); self.btn_new.setCursor(Qt.PointingHandCursor)
        self.btn_new.clicked.connect(lambda: self.new_note())
        left.addWidget(self.search); left.addWidget(self.listw, 1); left.addWidget(self.btn_new)
        lw = QWidget(); lw.setLayout(left); lw.setFixedWidth(230)
        root.addWidget(lw)

        # ---- right: title, text, attachments, actions
        right = QVBoxLayout(); right.setSpacing(8)
        self.title_edit = QLineEdit(); self.title_edit.setObjectName("noteTitle")
        self.title_edit.setPlaceholderText("Title")
        self.title_edit.textEdited.connect(self._on_title_edited)
        self.editor = PasteEdit()
        self.editor.setPlaceholderText("Type here.  Ctrl+V pastes a screenshot or photo right into the note (double-click it to enlarge).")
        self.editor.textChanged.connect(self._on_text_changed)
        self.editor.attach_requested.connect(self.attach_items)
        self.editor.image_activated.connect(self._preview_att)
        self._refit_timer = QTimer(self); self._refit_timer.setSingleShot(True); self._refit_timer.setInterval(120)
        self._refit_timer.timeout.connect(self._refit_images)
        self.editor.resized.connect(self._refit_timer.start)

        self.strip = QScrollArea(); self.strip.setWidgetResizable(True)
        self.strip.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.strip.setFixedHeight(128); self.strip.hide()   # audio notes only
        self.strip_inner = QWidget(); self.strip_inner.setObjectName("attInner")
        self.strip_lay = QHBoxLayout(self.strip_inner); self.strip_lay.setContentsMargins(0, 0, 0, 0); self.strip_lay.setSpacing(8)
        self.strip.setWidget(self.strip_inner)

        actions = QHBoxLayout(); actions.setSpacing(8)
        self.btn_paste = QPushButton("Paste image"); self.btn_paste.setToolTip("Attach the picture on your clipboard  (same as Ctrl+V)")
        self.btn_rec = QPushButton("\u25cf  Record"); self.btn_rec.setToolTip("Record a voice note")
        self.btn_audio = QPushButton("Add audio"); self.btn_audio.setToolTip("Attach an audio file")
        self.btn_del = QPushButton("Delete note"); self.btn_del.setToolTip("Deletes the note and all its images / audio")
        for b in (self.btn_paste, self.btn_rec, self.btn_audio, self.btn_del):
            b.setCursor(Qt.PointingHandCursor)
        self.status = QLabel(""); self.status.setObjectName("muted")
        actions.addWidget(self.btn_paste); actions.addWidget(self.btn_rec); actions.addWidget(self.btn_audio)
        actions.addStretch(); actions.addWidget(self.status); actions.addWidget(self.btn_del)
        self.btn_paste.clicked.connect(lambda: self.paste_from_clipboard(images_only=True))
        self.btn_rec.clicked.connect(self.toggle_record)
        self.btn_audio.clicked.connect(self.pick_audio_files)
        self.btn_del.clicked.connect(self.delete_current)

        right.addWidget(self.title_edit); right.addWidget(self.editor, 1)
        right.addWidget(self.strip); right.addLayout(actions)
        root.addLayout(right, 1)

        # Ctrl+V anywhere in the window (when a text box isn't focused, those paste text themselves)
        QShortcut(QKeySequence("Ctrl+V"), self, activated=self._shortcut_paste)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=lambda: self.new_note())
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: (self.search.setFocus(), self.search.selectAll()))
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self._flush)

    # ---------------------------------------------------------------- showing --
    def present(self, new=False):
        self._flush()
        if new or self.store.get(self.current_id) is None:
            if new or not self.store.notes:
                self.new_note(show=False)
            else:
                self.current_id = max(self.store.notes, key=lambda n: n.get("updated", ""))["id"]
        self.search.blockSignals(True); self.search.clear(); self.search.blockSignals(False)
        self.refresh_list(self.current_id)
        self._load_current()
        if not self.isVisible():
            place_dialog(self, QSize(820, 560))
            self.show()
        self.raise_(); self.activateWindow(); force_foreground(self)
        self.editor.setFocus()
        QTimer.singleShot(0, self._refit_images)

    def reject(self):
        self._flush()
        if HAVE_AUDIO:
            self.player.stop()
        if self._rec_on:
            self._stop_record()
        self._drop_orphan_images(self.current_note())
        super().reject()
        self._prune_empty(include_current=True)

    def shutdown(self):
        """App is quitting: make sure nothing typed is lost."""
        self._flush()
        self._drop_orphan_images(self.current_note())
        self._prune_empty(include_current=True)

    # ------------------------------------------------------------------ list --
    def current_note(self):
        return self.store.get(self.current_id)

    @staticmethod
    def _plain(n):
        return IMG_MARK.sub("", n["text"])

    @staticmethod
    def _is_empty(n):
        return not n["title"].strip() and not n["text"].strip() and not n["attachments"]

    def _label_for(self, n):
        title = n["title"].strip()
        if not title:
            first = next((ln.strip() for ln in self._plain(n).splitlines() if ln.strip()), "")
            title = first[:42] or "Untitled note"
        try:
            stamp = datetime.fromisoformat(n["updated"]).strftime("%d %b, %H:%M")
        except Exception:
            stamp = ""
        extra = f"   \u00b7   {len(n['attachments'])} \U0001F4CE" if n["attachments"] else ""
        return f"{title}\n{stamp}{extra}"

    def refresh_list(self, select_id=None):
        q = self.search.text().strip().lower()
        want = select_id or self.current_id
        self.listw.blockSignals(True)
        self.listw.clear()
        row = -1
        for n in sorted(self.store.notes, key=lambda n: n.get("updated", ""), reverse=True):
            if q and q not in (n["title"] + " " + self._plain(n)).lower():
                continue
            item = QListWidgetItem(self._label_for(n))
            item.setData(Qt.UserRole, n["id"])
            item.setSizeHint(QSize(0, 56))
            self.listw.addItem(item)
            if n["id"] == want:
                row = self.listw.count() - 1
        self.listw.blockSignals(False)
        if row >= 0:
            self.listw.setCurrentRow(row)

    def _update_current_label(self):
        n = self.current_note()
        it = self.listw.currentItem()
        if n and it and it.data(Qt.UserRole) == n["id"]:
            it.setText(self._label_for(n))

    def _on_row_changed(self, cur, _prev):
        if cur is None:
            return
        nid = cur.data(Qt.UserRole)
        if nid == self.current_id:
            return
        self._flush()
        self._drop_orphan_images(self.current_note())
        self.current_id = nid
        self._load_current()
        if self._prune_empty():
            QTimer.singleShot(0, lambda: self.refresh_list(self.current_id))

    def _prune_empty(self, include_current=False):
        """Blank notes you never typed in don't pile up."""
        keep = None if include_current else self.current_id
        gone = [n for n in self.store.notes if n["id"] != keep and self._is_empty(n)]
        for n in gone:
            self.store.notes.remove(n)
            shutil.rmtree(self.store.media_dir(n), ignore_errors=True)
        if gone:
            self.store.save()
        return bool(gone)

    # ----------------------------------------------------------------- notes --
    def new_note(self, show=True):
        self._flush()
        blank = next((n for n in self.store.notes if self._is_empty(n)), None)   # reuse an untouched blank note
        note = blank or self.store.new()
        if not blank:
            self.store.save()
        self.current_id = note["id"]
        if show:
            self.search.blockSignals(True); self.search.clear(); self.search.blockSignals(False)
            self.refresh_list(note["id"])
            self._load_current()
            self.editor.setFocus()

    def delete_current(self):
        n = self.current_note()
        if not n:
            return
        name = n["title"].strip() or "this note"
        k = len(n["attachments"])
        extra = f"\n\nIts {k} attachment{'s' if k != 1 else ''} will be deleted too." if k else ""
        box = QMessageBox(QMessageBox.Question, "Delete note", f"Delete \u201c{name}\u201d?{extra}",
                          QMessageBox.Yes | QMessageBox.No, self)
        box.setDefaultButton(QMessageBox.No)
        box.setStyleSheet(DIALOG_STYLE)
        if run_dialog(box) != QMessageBox.Yes:
            return
        self._save_timer.stop()
        if HAVE_AUDIO:
            self.player.stop(); self.player.setSource(QUrl())    # release the file so Windows lets it go
        self.store.delete(n)
        self.current_id = None
        rest = sorted(self.store.notes, key=lambda x: x.get("updated", ""), reverse=True)
        if rest:
            self.current_id = rest[0]["id"]
        else:
            self.new_note(show=False)
        self.refresh_list(self.current_id)
        self._load_current()

    def _load_current(self):
        n = self.current_note()
        self._loading = True
        self.title_edit.setText(n["title"] if n else "")
        self.editor.clear()
        self._img_dims = {}
        if n:
            self._build_document(n)
        self.editor.moveCursor(QTextCursor.End)
        self._loading = False
        if n:
            n["text"] = self._serialize()      # normalises older notes (their pictures now sit under the text)
        self.rebuild_strip()
        self.status.setText("")

    # ---- pictures inside the text ------------------------------------------------
    def _img_width(self, aid):
        ow, oh = self._img_dims.get(aid, (0, 0))
        vw = self.editor.viewport().width()
        maxw = (vw - 34) if vw > 160 else 520
        w = max(60, min(ow, maxw)) if ow else 60
        return w, (int(w * oh / ow) if ow else 60)

    def _img_format(self, aid):
        fmt = QTextImageFormat()
        fmt.setName(aid)
        w, h = self._img_width(aid)
        fmt.setWidth(w); fmt.setHeight(h)
        return fmt

    def _insert_img(self, cur, att):
        """Put one attachment's picture at cursor `cur`. False if its file can't be read."""
        img = QImage(str(self.store.path_of(self.current_note(), att)))
        if img.isNull():
            return False
        self.editor.document().addResource(QTextDocument.ResourceType.ImageResource, QUrl(att["id"]), img)
        self._img_dims[att["id"]] = (img.width(), img.height())
        cur.insertImage(self._img_format(att["id"]))
        return True

    def _build_document(self, n):
        imgs = {a["id"]: a for a in n["attachments"] if a["kind"] == "image"}
        used = set()
        cur = self.editor.textCursor()
        for i, line in enumerate(n["text"].split("\n")):
            if i:
                cur.insertBlock()
            pos = 0
            for m in IMG_MARK.finditer(line):
                cur.insertText(line[pos:m.start()])
                pos = m.end()
                att = imgs.get(m.group(1))
                if att and self._insert_img(cur, att):
                    used.add(att["id"])
            cur.insertText(line[pos:])
        for aid, att in imgs.items():           # pictures with no place in the text yet: below it
            if aid in used:
                continue
            if not self.editor.document().isEmpty():
                cur.insertBlock()
            if self._insert_img(cur, att):
                cur.insertBlock()
        self.editor.setTextCursor(cur)

    def _serialize(self):
        """Editor -> saved text, each picture written as its [[img:id]] marker."""
        doc = self.editor.document()
        text = doc.toPlainText()
        if "\ufffc" not in text:
            return text
        out, last = [], 0
        c = QTextCursor(doc)
        i = text.find("\ufffc")
        while i != -1:
            c.setPosition(i + 1)
            f = c.charFormat()
            name = f.toImageFormat().name() if f.isImageFormat() else ""
            out.append(text[last:i]); out.append(f"[[img:{name}]]" if name else "")
            last = i + 1
            i = text.find("\ufffc", last)
        out.append(text[last:])
        return "".join(out)

    def _refit_images(self):
        """Window resized: keep pictures inside the text width."""
        doc = self.editor.document()
        text = doc.toPlainText()
        if "\ufffc" not in text:
            return
        self._loading = True
        doc.setUndoRedoEnabled(False)
        c = QTextCursor(doc)
        i = text.find("\ufffc")
        while i != -1:
            c.setPosition(i + 1)
            f = c.charFormat()
            if f.isImageFormat():
                aid = f.toImageFormat().name()
                if aid in self._img_dims:
                    c.setPosition(i); c.setPosition(i + 1, QTextCursor.KeepAnchor)
                    c.mergeCharFormat(self._img_format(aid))
            i = text.find("\ufffc", i + 1)
        doc.setUndoRedoEnabled(True)
        self._loading = False

    def _drop_orphan_images(self, note):
        """Picture deleted from the text (Backspace / Delete)? Then its file goes too. Done on close or
        note switch, not per keystroke, so Ctrl+Z can still bring a picture back."""
        if not note:
            return
        refs = set(IMG_MARK.findall(note["text"]))
        gone = [a for a in note["attachments"] if a["kind"] == "image" and a["id"] not in refs]
        for a in gone:
            self.store.remove_attachment(note, a)
        if gone:
            self.store.save()

    def _preview_att(self, aid):
        n = self.current_note()
        att = next((a for a in (n["attachments"] if n else []) if a["id"] == aid), None)
        if att:
            self.preview_image(str(self.store.path_of(n, att)))

    # --------------------------------------------------------------- editing --
    def _touch(self):
        self.status.setText("Saving\u2026")
        self._save_timer.start()

    def _on_title_edited(self, text):
        n = self.current_note()
        if self._loading or not n:
            return
        n["title"] = text
        n["updated"] = _now_iso()
        self._update_current_label(); self._touch()

    def _on_text_changed(self):
        n = self.current_note()
        if self._loading or not n:
            return
        n["text"] = self._serialize()
        n["updated"] = _now_iso()
        self._update_current_label(); self._touch()

    def _flush(self):
        if self._save_timer.isActive():
            self._save_timer.stop()
        try:
            self.store.save()
            if self.status.text().startswith("Saving"):
                self.status.setText("Saved")
        except Exception as e:
            self.status.setText("Could not save")
            warn_box(self, "Notes", f"Could not save your notes:\n{e}")

    # ------------------------------------------------------------ attachments --
    def _shortcut_paste(self):
        # a focused text box already handles its own Ctrl+V; this covers focus on the list / buttons
        if self.focusWidget() in (self.editor, self.title_edit, self.search):
            return
        self.paste_from_clipboard()

    def paste_from_clipboard(self, images_only=False):
        md = QGuiApplication.clipboard().mimeData()
        if md is None:
            return
        items = PasteEdit.items_from_mime(md, prefer_text=not images_only)
        if items:
            self.attach_items(items)
        elif images_only:
            self.status.setText("No image on the clipboard")
        elif md.hasText():
            self.editor.insertPlainText(md.text()); self.editor.setFocus()

    def attach_items(self, items):
        n = self.current_note()
        if not n:
            return
        added = 0
        for kind, val in items:
            try:
                att = self.store.add_image(n, val) if kind == "image" else self.store.add_file(n, val)
            except Exception as e:
                warn_box(self, "Notes", f"Could not attach that:\n{e}")
                att = None
            if not att:
                continue
            added += 1
            if att["kind"] == "image":
                self._insert_image_at_cursor(att)
        if added:
            n["text"] = self._serialize()
            self.store.save()
            self.rebuild_strip(); self._update_current_label()
            self.status.setText("Attached")
            self.editor.setFocus()

    def _insert_image_at_cursor(self, att):
        cur = self.editor.textCursor()
        if cur.positionInBlock() > 0:
            cur.insertBlock()                    # picture gets its own line
        if self._insert_img(cur, att):
            cur.insertBlock()                    # and the cursor lands on a fresh line below it
        self.editor.setTextCursor(cur)
        self.editor.ensureCursorVisible()

    def pick_audio_files(self):
        exts = " ".join("*" + e for e in sorted(AUDIO_EXTS))
        files, _ = QFileDialog.getOpenFileNames(self, "Attach audio", "", f"Audio ({exts})")
        if files:
            self.attach_items([("file", f) for f in files])

    def rebuild_strip(self):
        while self.strip_lay.count():
            it = self.strip_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self._play_buttons = {}
        n = self.current_note()
        atts = [a for a in (n["attachments"] if n else []) if a["kind"] == "audio"]   # pictures are in the text
        self.strip.setVisible(bool(atts))
        for att in atts:
            self.strip_lay.addWidget(self._make_attachment(n, att))
        self.strip_lay.addStretch(1)

    def _make_attachment(self, note, att):
        path = self.store.path_of(note, att)
        fr = QFrame(); fr.setObjectName("att"); fr.setFixedWidth(126)
        v = QVBoxLayout(fr); v.setContentsMargins(8, 8, 8, 6); v.setSpacing(4)
        pb = QPushButton("\u25b6"); pb.setObjectName("attPlay"); pb.setFixedSize(108, 70)
        pb.setCursor(Qt.PointingHandCursor); pb.setToolTip("Play / stop")
        pb.clicked.connect(lambda _c=False, a=att["id"], p=str(path): self.toggle_play(a, p))
        self._play_buttons[att["id"]] = pb
        v.addWidget(pb)
        row = QHBoxLayout(); row.setSpacing(4); row.setContentsMargins(0, 0, 0, 0)
        cap = QLabel(); cap.setObjectName("muted"); cap.setToolTip(att.get("name", ""))
        cap.setText(QFontMetricsF(cap.font()).elidedText(att.get("name", ""), Qt.ElideMiddle, 76))
        x = QPushButton("\u00d7"); x.setObjectName("attX"); x.setFixedSize(22, 22)
        x.setCursor(Qt.PointingHandCursor); x.setToolTip("Remove this attachment")
        x.clicked.connect(lambda _c=False, a=att: self.remove_attachment(a))
        row.addWidget(cap, 1); row.addWidget(x)
        v.addLayout(row)
        return fr

    def remove_attachment(self, att):
        n = self.current_note()
        if not n or att not in n["attachments"]:
            return
        if HAVE_AUDIO and self._playing == att["id"]:
            self.player.stop(); self.player.setSource(QUrl())
        self.store.remove_attachment(n, att)
        self.store.save()
        self.rebuild_strip(); self._update_current_label()

    def preview_image(self, path):
        pm = QPixmap(path)
        if pm.isNull():
            return
        scr = QGuiApplication.primaryScreen().availableGeometry()
        mw, mh = int(scr.width() * 0.8), int(scr.height() * 0.78)
        shown = pm if pm.width() <= mw and pm.height() <= mh else pm.scaled(
            mw, mh, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        dlg = QDialog(self); dlg.setWindowTitle("Preview"); dlg.setStyleSheet(DIALOG_STYLE)
        lay = QVBoxLayout(dlg); lay.setContentsMargins(12, 12, 12, 12); lay.setSpacing(10)
        lbl = QLabel(); lbl.setPixmap(shown); lbl.setAlignment(Qt.AlignCenter); lay.addWidget(lbl, 1)
        row = QHBoxLayout()
        b_copy = QPushButton("Copy image"); b_open = QPushButton("Open"); b_close = QPushButton("Close")
        b_copy.clicked.connect(lambda: QGuiApplication.clipboard().setPixmap(pm))
        b_open.clicked.connect(lambda: open_attachment(path))
        b_close.clicked.connect(dlg.accept)
        row.addStretch(); row.addWidget(b_copy); row.addWidget(b_open); row.addWidget(b_close)
        lay.addLayout(row)
        run_dialog(dlg)

    # ------------------------------------------------------------------ audio --
    def toggle_play(self, att_id, path):
        if not HAVE_AUDIO:
            try: open_attachment(path)
            except Exception as e: warn_box(self, "Notes", str(e))
            return
        playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        if playing and self._playing == att_id:
            self.player.stop(); return
        self.player.stop()
        self.player.setSource(QUrl.fromLocalFile(path))
        self._playing = att_id
        self.player.play()

    def _on_play_state(self, state):
        on = state == QMediaPlayer.PlaybackState.PlayingState
        for aid, btn in list(self._play_buttons.items()):
            try: btn.setText("\u25a0" if (on and aid == self._playing) else "\u25b6")
            except RuntimeError: pass

    def toggle_record(self):
        if self._rec_on:
            self._stop_record(); return
        n = self.current_note()
        if not n:
            return
        if not HAVE_AUDIO or not QMediaDevices.audioInputs():
            warn_box(self, "Record", "No microphone found (or QtMultimedia isn't available).\n"
                                     "You can still attach an audio file with \u201cAdd audio\u201d.")
            return
        d = self.store.media_dir(n); d.mkdir(parents=True, exist_ok=True)
        try:
            self._rec_session = QMediaCaptureSession(self)
            self._rec_input = QAudioInput(self)
            self._rec_session.setAudioInput(self._rec_input)
            self._recorder = QMediaRecorder(self)
            self._rec_session.setRecorder(self._recorder)
            # no extension: Qt adds the right one for the format this PC supports
            self._recorder.setOutputLocation(QUrl.fromLocalFile(str(d / f"rec_{datetime.now():%Y%m%d_%H%M%S}")))
            self._recorder.recorderStateChanged.connect(self._on_rec_state)
            self._recorder.errorOccurred.connect(self._on_rec_error)
            self._rec_note_id = n["id"]
            self._rec_on = True
            self._recorder.record()
        except Exception as e:
            self._rec_on = False
            warn_box(self, "Record", f"Could not start recording:\n{e}")
            return
        self._rec_clock.start(); self._rec_timer.start(); self._tick_rec()
        self._set_rec_style("recOn")

    def _set_rec_style(self, name):
        self.btn_rec.setObjectName(name)
        st = self.btn_rec.style()
        st.unpolish(self.btn_rec); st.polish(self.btn_rec)

    def _tick_rec(self):
        s = int(self._rec_clock.elapsed() / 1000)
        self.btn_rec.setText(f"\u25a0  Stop  {s // 60}:{s % 60:02d}")

    def _stop_record(self):
        if self._recorder is not None:
            self._recorder.stop()      # _on_rec_state picks the file up once it is finalised

    def _reset_rec_button(self):
        self._rec_timer.stop()
        self.btn_rec.setText("\u25cf  Record")
        self._set_rec_style("")

    def _on_rec_state(self, state):
        if state != QMediaRecorder.RecorderState.StoppedState or not self._rec_on:
            return
        self._rec_on = False
        self._reset_rec_button()
        rec, self._recorder = self._recorder, None
        path = rec.actualLocation().toLocalFile() if rec else ""
        note = self.store.get(self._rec_note_id)
        if note and path and Path(path).is_file() and Path(path).stat().st_size > 0:
            self.store.add_existing(note, path, "audio", f"Voice note {datetime.now():%H:%M}")
            self.store.save()
            if note["id"] == self.current_id:
                self.rebuild_strip()
            self._update_current_label()
            self.status.setText("Recording saved")
        if rec:
            rec.deleteLater()
        if self._rec_session:
            self._rec_session.deleteLater(); self._rec_session = None
        if self._rec_input:
            self._rec_input.deleteLater(); self._rec_input = None

    def _on_rec_error(self, _err, msg):
        if self._rec_on:
            self._rec_on = False
            self._reset_rec_button()
            warn_box(self, "Record", f"Recording failed:\n{msg}")

__all__ = [n for n in dir() if not n.startswith('__')]
