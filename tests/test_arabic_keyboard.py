# -*- coding: utf-8 -*-
"""
Shortcuts on the Arabic keyboard do what they do on the English one.

With the Arabic layout active the physical F key produces an Arabic letter, not
"F", and the shortcut filter in shortcut_fixer.py translates it back. It used
to send the result through a table of its own, kept by hand beside the real
shortcuts, and the two had drifted:

    English only - nothing on the Arabic keyboard:
        Ctrl+F (Find...)   Ctrl+G (Go to Page...)   Ctrl+Y (Redo)
    Arabic only: 15 Ctrl+Shift combinations that did the plain Ctrl command
        (Ctrl+Shift+P printed, Ctrl+Shift+O opened a file, ...)

It now asks the actions themselves which one owns the key.

Design & development: Jaafer Sabah
"""
import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QAction, QKeyEvent

from shortcut_fixer import ARABIC_TO_LATIN, UniversalShortcutFilter

CTRL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier

# What the physical key produces on the Windows Arabic (101) layout.
ARABIC_ON = {"F": "ب", "G": "ل", "Y": "غ", "S": "س",
             "P": "ح", "O": "خ", "Z": "ئ"}


def arabic_press(letter, shift=False, native=True):
    """A key press as Windows delivers it with the Arabic layout active."""
    text = ARABIC_ON[letter]
    mods = CTRL | (SHIFT if shift else Qt.KeyboardModifier.NoModifier)
    return QKeyEvent(QEvent.Type.KeyPress, ord(text), mods,
                     0, ord(letter) if native else 0, 0, text)


def action_named(window, text):
    for action in window.findChildren(QAction):
        if action.text().replace("&", "").startswith(text):
            return action
    raise LookupError(text)


def bindings(window):
    owners = {}
    for action in window.findChildren(QAction):
        for key in action.shortcuts():
            owners.setdefault(key.toString(), set()).add(id(action))
    return owners


# ======================================================== the same on both
def test_every_ctrl_shortcut_is_the_same_on_both_keyboards(qapp, fresh_window):
    shortcuts = UniversalShortcutFilter(fresh_window)
    owners = bindings(fresh_window)
    differ = []
    for letter in [chr(c) for c in range(65, 91)] + ["+", "-"]:
        for shift in (False, True):
            combo = ("Ctrl+Shift+" if shift else "Ctrl+") + letter
            english = owners.get(combo, set())
            arabic = shortcuts._action_for(letter, shift)
            if english and (arabic is None or id(arabic) not in english):
                differ.append("%s works in English only" % combo)
            elif arabic is not None and not english:
                differ.append("%s works in Arabic only" % combo)
    assert not differ, differ


@pytest.mark.parametrize("letter,command", [
    ("F", "Find"), ("G", "Go to Page"), ("Y", "Redo")])
def test_the_three_that_were_missing(qapp, fresh_window, letter, command):
    shortcuts = UniversalShortcutFilter(fresh_window)
    assert shortcuts._action_for(letter, False) is \
        action_named(fresh_window, command)


def test_shift_is_not_ignored(qapp, fresh_window):
    """Ctrl+Shift+P used to print on the Arabic keyboard only."""
    shortcuts = UniversalShortcutFilter(fresh_window)
    assert shortcuts._action_for("P", True) is None
    assert shortcuts._action_for("S", True) is \
        action_named(fresh_window, "Save As")


# =============================================== a real Arabic key press
def test_an_arabic_ctrl_f_opens_find(qapp, fresh_window):
    window = fresh_window
    fired = []
    find = action_named(window, "Find")
    was_enabled = find.isEnabled()
    find.setEnabled(True)

    def counted(*_):
        fired.append("find")

    find.triggered.connect(counted)
    try:
        handled = UniversalShortcutFilter(window).eventFilter(
            window, arabic_press("F"))
        assert handled is True
        assert fired == ["find"]
    finally:
        find.triggered.disconnect(counted)
        find.setEnabled(was_enabled)


def test_the_letter_is_found_from_the_character_alone(qapp):
    """When Windows gives no key number, the Arabic letter is translated."""
    event = arabic_press("F", native=False)
    assert UniversalShortcutFilter._resolve_letter(event) == "F"


def test_the_shifted_lam_alef_forms_are_on_their_own_keys():
    assert ARABIC_TO_LATIN["ﻹ"] == "T"      # lam-alef, hamza below
    assert ARABIC_TO_LATIN["ﻷ"] == "G"      # lam-alef, hamza above
    assert ARABIC_TO_LATIN["ﻵ"] == "B"      # lam-alef, madda
    assert ARABIC_TO_LATIN["ﻻ"] == "B"      # lam-alef


def test_every_home_row_letter_is_on_its_key():
    """The Windows Arabic (101) layout, checked key by key."""
    layout = {
        "Q": "ض", "W": "ص", "E": "ث", "R": "ق",
        "T": "ف", "Y": "غ", "U": "ع", "I": "ه",
        "O": "خ", "P": "ح", "A": "ش", "S": "س",
        "D": "ي", "F": "ب", "G": "ل", "H": "ا",
        "J": "ت", "K": "ن", "L": "م", "Z": "ئ",
        "X": "ء", "C": "ؤ", "V": "ر", "N": "ى",
        "M": "ة",
    }
    wrong = [(key, char) for key, char in layout.items()
             if ARABIC_TO_LATIN.get(char) != key]
    assert not wrong, wrong
