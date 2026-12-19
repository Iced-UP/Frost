import sys
from PySide6.QtWidgets import QApplication, QSystemTrayIcon
from frostlib.core import APP_NAME
from frostlib.notes_store import parse_hotkey, HotkeyFilter
from frostlib.island import FrostIsland

def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    island = FrostIsland()
    island.show()

    # Global "new note" hotkey (Windows). Change it with "notes_hotkey" in settings.json.
    hotkey = None
    spec = parse_hotkey(island.config.get("notes_hotkey", "Ctrl+Alt+N"))
    if spec and sys.platform == "win32":
        hotkey = HotkeyFilter(lambda: island.open_notes(new=True))
        if hotkey.register(1, *spec):
            app.installNativeEventFilter(hotkey)
            app.aboutToQuit.connect(hotkey.unregister)
        else:
            island.tray.showMessage("Frost", "The notes hotkey is already used by another app. "
                                    "Pick another in settings.json (notes_hotkey).", QSystemTrayIcon.Warning, 5000)
    app.aboutToQuit.connect(island.flush_notes)
    sys.exit(app.exec())

if __name__ == "__main__":
    main()

