"""Custom font: an installed one, or one fetched from Google Fonts (saved for offline use)."""
import re, urllib.parse, urllib.request
from PySide6.QtGui import QFontDatabase
from .core import APP_DIR
from .drawing import DISPLAY_FAMILIES, _FONT_CACHE, _METRICS

DEFAULT = list(DISPLAY_FAMILIES)
_loaded, _failed = {}, set()


def family_from(text):
    """Accepts a font name, a fonts.google.com page link or a fonts.googleapis.com link."""
    text = urllib.parse.unquote(text.strip())
    m = re.search(r"(?:specimen/|family=)([^/?&:]+)", text)
    name = (m.group(1) if m else text).replace("+", " ")
    return name if re.fullmatch(r"[A-Za-z0-9 ]{1,60}", name) else ""


MAX_FONT_BYTES = 8 * 1024 * 1024        # a Google font file is well under this; refuse anything bigger
_ALLOWED_HOSTS = {"fonts.googleapis.com", "fonts.gstatic.com"}


def _get(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in _ALLOWED_HOSTS:     # never fetch anything else
        raise ValueError("Blocked URL")
    with urllib.request.urlopen(url, timeout=8) as r:    # nosec B310
        data = r.read(MAX_FONT_BYTES + 1)
    if len(data) > MAX_FONT_BYTES:
        raise ValueError("Download too large")
    return data


def google(text):
    """Returns the loaded family name, or "" if it could not be fetched."""
    name = family_from(text)
    if not name or name in _failed:
        return ""
    if name in _loaded:
        return _loaded[name]
    folder = APP_DIR / "fonts" / name
    try:
        if not list(folder.glob("*.ttf")):
            base = "https://fonts.googleapis.com/css2?family=" + urllib.parse.quote_plus(name)
            try:
                css = _get(base + ":wght@300;400;500;700").decode()
            except Exception:
                css = _get(base).decode()          # some fonts have only one weight
            urls = re.findall(r"url\((https://fonts\.gstatic\.com/[^)]+\.ttf)\)", css)
            files = [_get(u) for u in urls]
            folder.mkdir(parents=True, exist_ok=True)
            for i, data in enumerate(files):
                (folder / f"{i}.ttf").write_bytes(data)
        for f in folder.glob("*.ttf"):
            fid = QFontDatabase.addApplicationFont(str(f))
            if fid >= 0:
                _loaded[name] = QFontDatabase.applicationFontFamilies(fid)[0]
    except Exception:
        pass            # offline / blocked / bad download: fall back to the default font
    if name not in _loaded:
        _failed.add(name)
    return _loaded.get(name, "")


def retry(text):
    _failed.discard(family_from(text))
    return google(text)


def apply(cfg):
    """Switches the painted text and returns the stylesheet rule for the widgets."""
    link = cfg.get("font_google", "")
    family = (google(link) if link else "") or cfg.get("font_family", "")
    if not re.fullmatch(r"[A-Za-z0-9 \-]{1,60}", str(family)):      # goes into a stylesheet: plain names only
        family = ""
    wanted = [family] + DEFAULT if family else DEFAULT
    if wanted != DISPLAY_FAMILIES:
        DISPLAY_FAMILIES[:] = wanted
        _FONT_CACHE.clear()
        _METRICS.clear()
    return f'\n* {{ font-family: "{family}", "Segoe UI"; }}\n' if family else ""
