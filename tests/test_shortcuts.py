# -*- coding: utf-8 -*-
"""
Keyboard shortcuts must work on the Arabic layout as well as the Latin one.

The physical key is resolved three ways (native virtual key, Qt key code,
produced character), so each is covered here.
"""
import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QLineEdit

CTRL = Qt.KeyboardModifier.ControlModifier
CTRL_SHIFT = CTRL | Qt.KeyboardModifier.ShiftModifier

# label, Arabic char code, Windows virtual key, expected action attribute
ARABIC_CASES = [
    ("Ctrl+خ  Open",       0x062E, 0x4F, "open_action"),
    ("Ctrl+س  Save",       0x0633, 0x53, "save_action"),
    ("Ctrl+ص  Close",      0x0635, 0x57, "close_action"),
    ("Ctrl+ح  Print",      0x062D, 0x50, "print_action"),
    ("Ctrl+لا Sidebar",    0xFEFB, 0x42, "toggle_sidebar_action"),
    ("Ctrl+ف  Theme",      0x0641, 0x54, "toggle_theme_action"),
    ("Ctrl+ئ  Undo",       0x0626, 0x5A, "undo_action"),
    ("Ctrl+ة  Merge",      0x0629, 0x4D, "merge_action"),
    ("Ctrl+ث  Split",      0x062B, 0x45, "split_action"),
    ("Ctrl+ن  Convert",    0x0646, 0x4B, "convert_action"),
    ("Ctrl+ق  Rearrange",  0x0642, 0x52, "rearrange_action"),
    ("Ctrl+ت  Compress",   0x062A, 0x4A, "compress_action"),
    ("Ctrl+م  Protect",    0x0645, 0x4C, "protect_action"),
    ("Ctrl+ع  Watermark",  0x0639, 0x55, "watermark_action"),
    ("Ctrl+ا  Numbers",    0x0627, 0x48, "numbers_action"),
]

ACTION_NAMES = [c[3] for c in ARABIC_CASES] + ["save_as_action"]


@pytest.fixture
def wired_window(qapp):
    """A main window whose actions only record that they fired."""
    from ui.main_window import MainWindow
    from shortcut_fixer import UniversalShortcutFilter

    window = MainWindow()
    filt = UniversalShortcutFilter(window)
    qapp.installEventFilter(filt)

    fired = []
    for name in ACTION_NAMES:
        action = getattr(window, name)
        try:
            action.triggered.disconnect()
        except TypeError:
            pass
        action.setEnabled(True)
        action.triggered.connect(lambda checked=False, n=name: fired.append(n))

    yield qapp, window, fired, filt
    qapp.removeEventFilter(filt)
    window.close()


def send(qapp, target, key, vk, mods=CTRL, text=""):
    qapp.sendEvent(target, QKeyEvent(QEvent.Type.KeyPress, key, mods, 0, vk, 0, text))


@pytest.mark.parametrize("label,key,vk,expected", ARABIC_CASES,
                         ids=[c[0] for c in ARABIC_CASES])
def test_arabic_shortcut_with_virtual_key(wired_window, label, key, vk, expected):
    """The normal Windows path: the native virtual key identifies the key."""
    qapp, window, fired, _ = wired_window
    fired.clear()
    send(qapp, window, key, vk)
    assert fired == [expected]


@pytest.mark.parametrize("label,key,vk,expected", ARABIC_CASES,
                         ids=[c[0] for c in ARABIC_CASES])
def test_arabic_shortcut_without_virtual_key(wired_window, label, key, vk, expected):
    """Fallback path: no virtual key, so the Arabic character must resolve it."""
    qapp, window, fired, _ = wired_window
    fired.clear()
    send(qapp, window, key, 0, text=chr(key) if key < 0x10000 else "")
    assert fired == [expected]


@pytest.mark.parametrize("key,vk,expected", [
    (0x4F, 0x4F, "open_action"),
    (0x53, 0x53, "save_action"),
    (0x50, 0x50, "print_action"),
])
def test_latin_layout_still_works(wired_window, key, vk, expected):
    qapp, window, fired, _ = wired_window
    fired.clear()
    send(qapp, window, key, vk, text=chr(key).lower())
    assert fired == [expected]


def test_shift_variant_maps_to_save_as(wired_window):
    qapp, window, fired, _ = wired_window
    fired.clear()
    send(qapp, window, 0x0633, 0x53, mods=CTRL_SHIFT)
    assert fired == ["save_as_action"]


@pytest.mark.parametrize("label,key,vk", [
    ("Ctrl+ش select-all", 0x0634, 0x41),
    ("Ctrl+ؤ copy",       0x0624, 0x43),
    ("Ctrl+ر paste",      0x0631, 0x56),
])
def test_editing_chords_are_not_hijacked_in_text_fields(wired_window, label, key, vk):
    """Typing in a field must keep its own Ctrl chords."""
    qapp, window, fired, _ = wired_window
    field = QLineEdit(window)
    field.setFocus()
    fired.clear()
    send(qapp, field, key, vk)
    assert fired == []
