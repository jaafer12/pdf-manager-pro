# -*- coding: utf-8 -*-
"""
State the print window shares across the whole program.

These live here rather than in print_dialog.py so that the parts the dialog is
assembled from can reach them without importing the dialog itself, which would
be a circle. Both are mutated in place, never rebound, so every importer sees
the same object.

Design & development: Jaafer Sabah
"""

# Print settings the user typed in stay put for the rest of the session, so
# reopening the dialog does not throw the choices away. Held in memory only:
# closing the program clears them, and picking a different printer resets them
# because another device rarely shares the same duplex/paper/scale setup.
#
# Two settings deliberately do not take part, and the reasons are written where
# they are applied in print_session.py: the copy count, and Multiple pages to
# a sheet. Both describe one job rather than a way of printing.
SESSION_PRINT_SETTINGS = {"printer": None, "values": None, "layout": None,
                          "driver": None, "prefs": None}

# Paper sizes, asked of each printer once. See PaperMixin._paper_sizes_for for
# why asking repeatedly is a hazard rather than merely a cost.
PAPER_SIZE_CACHE = {}


def reset_print_session():
    """Forget the remembered settings. Used between tests, and on demand."""
    SESSION_PRINT_SETTINGS["printer"] = None
    SESSION_PRINT_SETTINGS["values"] = None
    SESSION_PRINT_SETTINGS["layout"] = None
    SESSION_PRINT_SETTINGS["driver"] = None
    SESSION_PRINT_SETTINGS["prefs"] = None
    PAPER_SIZE_CACHE.clear()


# ---------------------------------------------------------------------------
# The printer this program starts on
# ---------------------------------------------------------------------------
# Windows has a default printer, and it is the wrong one here: a counter with
# nine machines on it had a photo printer set as the system default, so every
# print window opened on a postcard-sized sheet. Changing the Windows default
# affects every program on the machine, which is not what anyone wants either.
#
# So this program keeps its own. It is remembered on disk, it survives
# restarts, and nothing outside this program is touched by it.
_PREFERRED_KEY = "preferred_printer"


def _settings():
    from core import app_settings
    return app_settings.settings()


def preferred_printer() -> str:
    """The printer this program opens on, or "" if none has been chosen."""
    try:
        name = _settings().value(_PREFERRED_KEY, "")
        return name if isinstance(name, str) else ""
    except Exception:
        return ""


def set_preferred_printer(name: str) -> None:
    """Choose the printer this program opens on. An empty name clears it."""
    try:
        store = _settings()
        if name:
            store.setValue(_PREFERRED_KEY, name)
        else:
            store.remove(_PREFERRED_KEY)
        store.sync()
    except Exception as e:
        from core import crash_guard
        crash_guard.note("saving the preferred printer", e)


# ------------------------------------------------------------------
# The paper last chosen on each printer
# ------------------------------------------------------------------
# Kept by measurement (millimetres) rather than by name, because the same sheet
# is called "A5", "A5 148 x 210 mm" and "A5 (5.8 x 8.2 in; 148 x 210 mm)" by
# three drivers on this one machine. The printer's name is encoded because a
# network printer is named \\server\\printer, and QSettings reads a backslash
# as the start of a sub-key.
def _paper_key(printer_name: str) -> str:
    from urllib.parse import quote
    return "paper/" + quote(printer_name, safe="")


def _prefs_key(printer_name: str) -> str:
    from urllib.parse import quote
    return "paper_prefs/" + quote(printer_name, safe="")


def remembered_prefs_paper(printer_name: str):
    """The preferences' paper number when the paper was remembered, or None."""
    if not printer_name:
        return None
    try:
        value = _settings().value(_prefs_key(printer_name), None)
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def remembered_paper(printer_name: str):
    """(width_mm, height_mm) last chosen on this printer, or None."""
    if not printer_name:
        return None
    try:
        text = _settings().value(_paper_key(printer_name), "")
        if not isinstance(text, str) or "x" not in text:
            return None
        width, height = (float(part) for part in text.split("x", 1))
        if width > 0 and height > 0:
            return width, height
    except Exception:
        return None
    return None


def remember_paper(printer_name: str, size, prefs_paper=None) -> None:
    """Keep the size chosen on this printer for next time.

    prefs_paper is the paper the printer's Windows preferences were set to at
    the time; if they are changed later, the change wins over this memory.
    """
    if not printer_name:
        return
    try:
        from PyQt6.QtGui import QPageSize
        mm = size.size(QPageSize.Unit.Millimeter)
        store = _settings()
        store.setValue(_paper_key(printer_name),
                       "%.1fx%.1f" % (mm.width(), mm.height()))
        if prefs_paper:
            store.setValue(_prefs_key(printer_name), int(prefs_paper))
        else:
            store.remove(_prefs_key(printer_name))
        store.sync()
    except Exception as e:
        from core import crash_guard
        crash_guard.note("remembering the paper for %r" % printer_name, e)

