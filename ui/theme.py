# -*- coding: utf-8 -*-
"""
The two palettes, and which of them is in force.

Split out of styles.py so the stylesheets could be split up too without
any of them importing each other in a circle. Everything here is
re-exported from styles.py, so no call site had to change.

Design & development: Jaafer Sabah
"""

from core import app_settings

IS_DARK_MODE = False

# --------------------------------------------------------------------------
# Palettes — indigo/violet accent on soft neutral surfaces
# --------------------------------------------------------------------------
LIGHT_THEME = {
    "PRIMARY_COLOR": "#6D5BF7",
    "PRIMARY_HOVER": "#5B48E8",
    "PRIMARY_DARK": "#4A38D0",
    "PRIMARY_LIGHT": "#EEEBFE",
    "ACCENT": "#8B7BFF",
    # Behind white text: buttons, ticked boxes, chosen segments.
    "PRIMARY_FILL": "#6D5BF7",
    "PRIMARY_FILL_HOVER": "#5B48E8",

    "BG_COLOR": "#FFFFFF",
    "BG_DARK": "#F6F7FB",
    "SURFACE_COLOR": "#FFFFFF",
    "SURFACE_ALT": "#FAFAFD",
    "SIDEBAR_BG": "#FFFFFF",
    "CANVAS_BG": "#EEF0F6",

    "TEXT_PRIMARY": "#1A1D2E",
    # 4.5:1 or better on every light surface; hints were 2.4:1.
    "TEXT_SECONDARY": "#5B6270",
    "TEXT_MUTED": "#686E7B",

    "BORDER_COLOR": "#E6E8F0",
    "BORDER_STRONG": "#D4D8E4",
    "HOVER_COLOR": "#F3F4FA",
    "SELECTED_BG": "#EEEBFE",

    "SUCCESS": "#15803D",
    "SUCCESS_LIGHT": "#DCFCE7",
    "DANGER": "#E1483C",
    "DANGER_LIGHT": "#FEE9E7",
    "WARNING": "#F59E0B",
    "WARNING_TEXT": "#92400E",
    "WARNING_LIGHT": "#FEF3C7",
    # Printing on both sides, and nothing else: no other control wears it.
    # White words on it are 5.4:1.
    "BOTH_SIDES": "#0F766E",
    "BOTH_SIDES_HOVER": "#115E59",
    "INFO": "#2563EB",
    "INFO_LIGHT": "#DBEAFE",

    "TAB_INACTIVE": "#EDEFF5",
    "TAB_HOVER": "#E3E6EF",
    "TAB_BAR_BG": "#F6F7FB",
    "SHADOW": "rgba(16, 20, 45, 0.08)",
}

DARK_THEME = {
    "PRIMARY_COLOR": "#8B7BFF",
    "PRIMARY_HOVER": "#9D8FFF",
    "PRIMARY_DARK": "#6D5BF7",
    "PRIMARY_LIGHT": "#2A2545",
    "ACCENT": "#A79AFF",
    # The light accent above is for text on dark grounds; white text on it
    # was 3.3:1. Buttons are filled with the deeper one: 4.7:1.
    "PRIMARY_FILL": "#6D5BF7",
    "PRIMARY_FILL_HOVER": "#5B48E8",

    "BG_COLOR": "#14161F",
    "BG_DARK": "#0E1017",
    "SURFACE_COLOR": "#1B1E2A",
    "SURFACE_ALT": "#202432",
    "SIDEBAR_BG": "#171A24",
    "CANVAS_BG": "#0E1017",

    "TEXT_PRIMARY": "#F2F4F8",
    "TEXT_SECONDARY": "#A0A7B8",
    "TEXT_MUTED": "#8A92A3",

    "BORDER_COLOR": "#2A2F3E",
    "BORDER_STRONG": "#3A4152",
    "HOVER_COLOR": "#232838",
    "SELECTED_BG": "#2A2545",

    "SUCCESS": "#4ADE80",
    "SUCCESS_LIGHT": "#14331F",
    "DANGER": "#F87171",
    "DANGER_LIGHT": "#3B1D1D",
    "WARNING": "#FBBF24",
    "WARNING_TEXT": "#FBBF24",
    "WARNING_LIGHT": "#3A2E10",
    # Printing on both sides, and nothing else: no other control wears it.
    # White words on it are 5.4:1.
    "BOTH_SIDES": "#0F766E",
    "BOTH_SIDES_HOVER": "#115E59",
    "INFO": "#60A5FA",
    "INFO_LIGHT": "#16273F",

    "TAB_INACTIVE": "#1B1E2A",
    "TAB_HOVER": "#232838",
    "TAB_BAR_BG": "#12141C",
    "SHADOW": "rgba(0, 0, 0, 0.45)",
}


def get_current_theme():
    return DARK_THEME if IS_DARK_MODE else LIGHT_THEME


def is_dark() -> bool:
    return IS_DARK_MODE


# "system" means follow Windows; "light"/"dark" pin it.
THEME_MODES = ("system", "light", "dark")


def system_prefers_dark() -> bool:
    """Ask Qt what the desktop is currently set to."""
    try:
        from PyQt6.QtGui import QGuiApplication, Qt as _Qt
        hints = QGuiApplication.styleHints()
        return hints.colorScheme() == _Qt.ColorScheme.Dark
    except Exception:
        return False


def get_theme_mode() -> str:
    try:
        mode = app_settings.settings().value("theme_mode", "system")
        return mode if mode in THEME_MODES else "system"
    except Exception:
        return "system"


def set_theme_mode(mode: str):
    """Pin the theme, or hand control back to the system."""
    global IS_DARK_MODE
    if mode not in THEME_MODES:
        mode = "system"
    try:
        app_settings.settings().setValue("theme_mode", mode)
    except Exception as e:
        from core import crash_guard
        crash_guard.note("saving the theme choice", e)
    IS_DARK_MODE = system_prefers_dark() if mode == "system" else (mode == "dark")
    return IS_DARK_MODE


def load_saved_theme():
    """Apply the stored preference, following the system when asked to."""
    global IS_DARK_MODE
    mode = get_theme_mode()
    IS_DARK_MODE = system_prefers_dark() if mode == "system" else (mode == "dark")
    return IS_DARK_MODE


def toggle_theme():
    """Flip the theme. Doing so pins it, so the system no longer overrides it."""
    global IS_DARK_MODE
    return set_theme_mode("light" if IS_DARK_MODE else "dark")
