# -*- coding: utf-8 -*-
"""
Vector icon set drawn from inline SVG so icons recolour with the theme and stay
crisp on any display scaling. No external icon files or paid assets involved.

Design & development: Jaafer Sabah
"""

from PyQt6.QtCore import QByteArray, QRectF, QSize, Qt
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor
from PyQt6.QtSvg import QSvgRenderer

# Stroke-based glyphs (24x24 grid), {c} is substituted with the wanted colour.
_PATHS = {
    "home": '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
    "open": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    "star": '<path d="m12 3.5 2.6 5.4 5.9.8-4.3 4.2 1 5.9-5.2-2.8-5.2 2.8 1-5.9L3.5 9.7l5.9-.8z"/>',
    "merge": '<path d="M7 4v6a4 4 0 0 0 4 4h6"/><path d="m14 11 3 3-3 3"/><path d="M7 20v-4"/>',
    "split": '<path d="M17 4h-6a4 4 0 0 0-4 4v8"/><path d="m10 13-3 3 3 3"/><path d="M17 20h-3"/>',
    "convert": '<path d="M4 9h12l-3-3"/><path d="M20 15H8l3 3"/>',
    "compress": '<path d="M4 12h16"/><path d="m9 7 3-3 3 3"/><path d="m9 17 3 3 3-3"/>',
    "protect": '<path d="M12 3l7 3v6c0 4.2-2.9 7.6-7 9-4.1-1.4-7-4.8-7-9V6z"/><path d="M9.5 12.5l1.8 1.8 3.4-3.4"/>',
    "watermark": '<path d="M12 3.5s5.5 5.4 5.5 9.1A5.5 5.5 0 0 1 12 18a5.5 5.5 0 0 1-5.5-5.4C6.5 8.9 12 3.5 12 3.5z"/>',
    "update": '<path d="M12 4v10"/><path d="m8 10.5 4 4 4-4"/><path d="M5 19h14"/>',
    "numbers": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="m10.5 10.5 2-1.5v7"/><path d="M10.5 16h4"/>',
    "blank": '<path d="M13 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9z"/><path d="M12 10v6M9 13h6"/>',
    "rearrange": '<rect x="3" y="4" width="7" height="7" rx="1.5"/><rect x="14" y="4" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><path d="M17.5 14v7M14 17.5h7"/>',
    "print": '<path d="M7 9V4h10v5"/><rect x="4" y="9" width="16" height="7" rx="2"/><path d="M7 14h10v6H7z"/>',
    "save": '<path d="M5 4h11l3 3v13H5z"/><path d="M9 4v5h6V4"/><rect x="8" y="13" width="8" height="7"/>',
    "undo": '<path d="M4 10h9a5 5 0 0 1 0 10h-3"/><path d="m8 6-4 4 4 4"/>',
    "redo": '<path d="M20 10h-9a5 5 0 0 0 0 10h3"/><path d="m16 6 4 4-4 4"/>',
    "zoom_in": '<circle cx="11" cy="11" r="7"/><path d="m16.5 16.5 4 4"/><path d="M11 8v6M8 11h6"/>',
    "zoom_out": '<circle cx="11" cy="11" r="7"/><path d="m16.5 16.5 4 4"/><path d="M8 11h6"/>',
    "sidebar": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9.5 4v16"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-2.7 1.1V21a2 2 0 1 1-4 0v-.1A1.6 1.6 0 0 0 7.9 19l-.1.1A2 2 0 1 1 5 16.3l.1-.1A1.6 1.6 0 0 0 4 13.5H4a2 2 0 1 1 0-4h.1A1.6 1.6 0 0 0 5.5 6.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0 0 0 2.7-1.1V3a2 2 0 1 1 4 0v.1a1.6 1.6 0 0 0 2.7 1.1l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0 1.1 2.7H21a2 2 0 1 1 0 4h-.1a1.6 1.6 0 0 0-1.5 1.3z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "moon": '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "file": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>',
    "chevron": '<path d="m9 6 6 6-6 6"/>',
    "chevron_left": '<path d="m15 6-6 6 6 6"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m16.5 16.5 4 4"/>',
    "shield": '<path d="M12 3l7 3v6c0 4.2-2.9 7.6-7 9-4.1-1.4-7-4.8-7-9V6z"/>',
    "text": '<path d="M5 5h14M5 12h14M5 19h9"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "sort": '<path d="M4 7h11M4 12h8M4 17h5"/><path d="M17 9v9"/><path d="m14 15 3 3 3-3"/>',
    "bulb": '<path d="M9 18h6"/><path d="M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.4.3.5.7.5 1.1h6c0-.4.1-.8.5-1.1A6 6 0 0 0 12 3z"/>',

    # Glyphs for the print window's section headings and its preview controls.
    "eye": '<path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="2.8"/>',
    "copies": '<rect x="8" y="3" width="13" height="13" rx="2"/><path d="M16 20a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2"/>',
    "pages": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
    "resize": '<path d="M4 9V4h5"/><path d="M20 15v5h-5"/><path d="M4 4l6 6"/><path d="M20 20l-6-6"/>',
    "orientation": '<rect x="5" y="3" width="9" height="13" rx="1.5"/><path d="M17 10h3"/><path d="m18 7 3 3-3 3"/>',
    "grid": '<rect x="3" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.5"/>',
    "single": '<rect x="6" y="3" width="12" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h4"/>',
    "expand": '<path d="M4 9V4h5"/><path d="M15 4h5v5"/><path d="M20 15v5h-5"/><path d="M9 20H4v-5"/>',
    "minus": '<path d="M5 12h14"/>',
    "chevron_down": '<path d="m6 9 6 6 6-6"/>',
    "chevron_up": '<path d="m6 15 6-6 6 6"/>',
    "first": '<path d="m17 6-6 6 6 6"/><path d="M7 6v12"/>',
    "last": '<path d="m7 6 6 6-6 6"/><path d="M17 6v12"/>',
    "sliders": '<path d="M4 8h10M18 8h2M4 16h4M12 16h8"/><circle cx="16" cy="8" r="2"/><circle cx="10" cy="16" r="2"/>',
    "receipt": '<path d="M5 3h14v18l-2.5-1.5L14 21l-2-1.5L10 21l-2.5-1.5L5 21z"/><path d="M9 8h6M9 12h6"/>',
    "copy": '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>',
    "trash": '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v5M14 11v5"/>',
    "rotate_right": '<path d="M19 12a7 7 0 1 1-2.5-5.4L20 9"/><path d="M20 4v5h-5"/>',
    "rotate_left": '<path d="M5 12a7 7 0 1 0 2.5-5.4L4 9"/><path d="M4 4v5h5"/>',
    "reverse": '<path d="M4 8h13a4 4 0 0 1 0 8h-3"/><path d="m8 12-4 4 4 4" transform="translate(0,-8)"/>',
}

_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
    'stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    '{p}</svg>'
)

_cache = {}


def screen_scale() -> float:
    """How many screen dots stand behind one of Qt's, e.g. 1.25 at 125%."""
    from PyQt6.QtGui import QGuiApplication
    app = QGuiApplication.instance()
    return max(1.0, app.devicePixelRatio()) if app is not None else 1.0


def make_icon(name: str, color: str = "#6B7280", size: int = 22) -> QIcon:
    """Render a named glyph in the given colour.

    Drawn at the screen's own resolution. It was drawn at 100% and stretched,
    and at the 125% this program is used at every icon in it was soft.
    """
    scale = screen_scale()
    key = (name, color, size, scale)
    if key in _cache:
        return _cache[key]

    path = _PATHS.get(name)
    if not path:
        icon = QIcon()
        _cache[key] = icon
        return icon

    svg = _SVG.format(c=color, p=path)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    dots = max(1, round(size * scale))
    pixmap = QPixmap(dots, dots)
    pixmap.setDevicePixelRatio(dots / size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()

    icon = QIcon(pixmap)
    _cache[key] = icon
    return icon


def tinted_pixmap(name: str, color: str, size: int = 22) -> QPixmap:
    return make_icon(name, color, size).pixmap(QSize(size, size))


def clear_cache():
    """Drop cached renders so icons pick up a new theme colour."""
    _cache.clear()


# Marks a style sheet draws by file: the arrow on a drop-down list, the tick
# in a ticked box and the dot in a chosen round button. Styling those controls
# takes away the ones Windows draws, which left every list looking like a
# box to type in and every ticked box a plain purple square.
_MARKS = {
    "arrow": ('<path d="m6.5 9.5 5.5 5.5 5.5-5.5" fill="none" stroke="{c}" '
              'stroke-width="2.2" stroke-linecap="round" '
              'stroke-linejoin="round"/>'),
    "up": ('<path d="m6.5 14.5 5.5-5.5 5.5 5.5" fill="none" stroke="{c}" '
           'stroke-width="2.6" stroke-linecap="round" '
           'stroke-linejoin="round"/>'),
    "tick": ('<path d="m5.5 12.5 4.2 4.2 8.8-9.2" fill="none" stroke="{c}" '
             'stroke-width="3" stroke-linecap="round" '
             'stroke-linejoin="round"/>'),
    "dot": '<circle cx="12" cy="12" r="5" fill="{c}"/>',
}


def mark_file(name: str, color: str, size: int = 32) -> str:
    """A PNG of one of the marks above, for url() in a style sheet.

    Written once per colour into the program's own folder; the path comes
    back with forward slashes, as a style sheet wants it. Empty when there is
    nowhere to draw it yet (no application object).
    """
    import os
    from PyQt6.QtGui import QGuiApplication
    if QGuiApplication.instance() is None or name not in _MARKS:
        return ""
    from core import app_settings
    folder = os.path.join(app_settings.data_folder(), "Interface")
    path = os.path.join(folder, "%s-%s-%d.png" % (name, color.strip("#"), size))
    if not os.path.exists(path):
        try:
            os.makedirs(folder, exist_ok=True)
            svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
                   + _MARKS[name].format(c=color) + '</svg>')
            renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            if not pixmap.save(path, "PNG"):
                return ""
        except OSError:
            return ""           # the control is still usable without its mark
    return path.replace("\\", "/")
