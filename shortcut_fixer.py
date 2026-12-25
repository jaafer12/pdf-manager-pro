# -*- coding: utf-8 -*-
"""
Keyboard shortcut support that is independent of the active keyboard layout.

Qt resolves a shortcut like Ctrl+S from the *character* the key produces. When
the Arabic layout is active the physical S key produces "س", so none of the
Latin shortcuts match and every accelerator in the program goes dead.

This filter resolves the physical letter behind a key press using three
independent strategies (native virtual key, Qt key code, produced text) and then
dispatches to the matching action, so the shortcuts behave identically whether
the user is typing in Arabic or English.
"""

from PyQt6.QtCore import QObject, QEvent, Qt
from PyQt6.QtWidgets import (
    QApplication, QLineEdit, QTextEdit, QPlainTextEdit,
    QAbstractSpinBox, QComboBox,
)

# Arabic (101) layout: the character each physical Latin key produces.
# Used to translate an Arabic character back to the physical key the user hit.
ARABIC_TO_LATIN = {
    # top row
    "ض": "Q", "ص": "W", "ث": "E", "ق": "R", "ف": "T",
    "غ": "Y", "ع": "U", "ه": "I", "خ": "O", "ح": "P",
    # home row
    "ش": "A", "س": "S", "ي": "D", "ب": "F", "ل": "G",
    "ا": "H", "ت": "J", "ن": "K", "م": "L",
    # bottom row
    "ئ": "Z", "ء": "X", "ؤ": "C", "ر": "V", "لا": "B",
    "ى": "N", "ة": "M",
    # shifted / ligature forms that sit on the same physical keys
    # Shift+T gives lam-alef with hamza below and Shift+G lam-alef with
    # hamza above; both used to be listed under B, where only the plain and
    # madda forms belong.
    "أ": "H", "إ": "Y", "آ": "N", "ﻵ": "B", "ﻻ": "B",
    "ﻹ": "T", "ﻷ": "G",
    "َ": "Q", "ً": "W", "ُ": "E", "ٌ": "R",
    "ذ": "`", "ز": ".", "ظ": "/", "و": ",", "ط": "'", "ك": ";",
    "ج": "[", "د": "]",
}

# Widgets where a Ctrl chord belongs to the widget itself (copy/paste/select-all)
# and must never be hijacked into an application command.
TEXT_INPUT_TYPES = (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox)

# Ctrl chords that text inputs own. Everything else may still be intercepted.
EDITING_LETTERS = {"C", "V", "X", "A", "Z", "Y"}


class UniversalShortcutFilter(QObject):
    """Application-wide filter that makes shortcuts work on any keyboard layout."""

    def __init__(self, main_window):
        super().__init__()
        self.window = main_window

    # ------------------------------------------------------------------
    # Key resolution
    # ------------------------------------------------------------------
    @staticmethod
    def _resolve_letter(event):
        """Return the physical Latin letter/symbol behind a key press, or None."""
        # 1. Native virtual key is layout independent on Windows and is the most
        #    reliable signal when the platform reports it.
        vk = event.nativeVirtualKey()
        if 0x41 <= vk <= 0x5A:          # VK_A .. VK_Z
            return chr(vk)
        if vk == 0xBB:                  # VK_OEM_PLUS
            return "+"
        if vk == 0xBD:                  # VK_OEM_MINUS
            return "-"

        # 2. Qt already gives a Latin key code on Latin layouts.
        key = event.key()
        if 0x41 <= key <= 0x5A:
            return chr(key)
        if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            return "+"
        if key == Qt.Key.Key_Minus:
            return "-"

        # 3. Fall back to translating the produced character / key code through
        #    the Arabic layout table.
        for candidate in (event.text(), chr(key) if 0 < key <= 0x10FFFF else ""):
            if not candidate:
                continue
            mapped = ARABIC_TO_LATIN.get(candidate)
            if mapped:
                return mapped
        return None

    @staticmethod
    def _focus_is_text_input():
        widget = QApplication.focusWidget()
        if widget is None:
            return False
        if isinstance(widget, QComboBox):
            return widget.isEditable()
        return isinstance(widget, TEXT_INPUT_TYPES)

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------
    def _action_for(self, letter, shift):
        """The action bound to Ctrl(+Shift)+letter, read from the actions.

        This used to be a table of its own, kept by hand beside the real
        shortcuts, and the two had drifted apart. Find (Ctrl+F), Go to Page
        (Ctrl+G) and Redo (Ctrl+Y) were never added to it, so on the Arabic
        keyboard they did nothing; and it ignored Shift for everything but
        Save, so Ctrl+Shift+P printed and Ctrl+Shift+O opened a file on the
        Arabic keyboard while doing nothing at all on the English one. Asking
        the actions themselves makes both keyboards behave the same, including
        for any shortcut added later.
        """
        from PyQt6.QtGui import QAction, QKeySequence
        wanted = QKeySequence(("Ctrl+Shift+" if shift else "Ctrl+") + letter)
        exact = QKeySequence.SequenceMatch.ExactMatch
        for action in self.window.findChildren(QAction):
            for sequence in action.shortcuts():
                if sequence.matches(wanted) == exact:
                    return action
        return None

    def eventFilter(self, obj, event):
        if event.type() != QEvent.Type.KeyPress:
            return super().eventFilter(obj, event)

        mods = event.modifiers()
        if not (mods & Qt.KeyboardModifier.ControlModifier):
            return super().eventFilter(obj, event)
        if mods & Qt.KeyboardModifier.AltModifier:
            return super().eventFilter(obj, event)

        # A modal dialog owns the keyboard while it is up.
        if QApplication.activeModalWidget() is not None:
            return super().eventFilter(obj, event)

        letter = self._resolve_letter(event)
        if letter is None:
            return super().eventFilter(obj, event)

        # Let text fields keep their own editing chords (Ctrl+C/V/X/A/Z...).
        if letter in EDITING_LETTERS and self._focus_is_text_input():
            return super().eventFilter(obj, event)

        action = self._action_for(letter, bool(mods & Qt.KeyboardModifier.ShiftModifier))
        if action is None or not action.isEnabled():
            return super().eventFilter(obj, event)

        action.trigger()
        return True
