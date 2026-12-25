# -*- coding: utf-8 -*-
"""
Every menu item, pressed once, with no document and with one open.

Help > About and Tools > Compress both stopped with NameError in the shipped
program: splitting the main window into several files had left three imports
behind, and nothing runs a menu item's code until somebody presses it. This
presses all of them. Every window that would wait for a person answers at
once instead -- Cancel, or nothing chosen -- so what is exercised is the code
between the menu and the first question it asks.

Design & development: Jaafer Sabah
"""
import sys
import traceback

import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtPrintSupport import QPageSetupDialog, QPrintDialog
from PyQt6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

# Items that would end the run itself.
SKIP = ("Exit", "Quit", "Close Window")


@pytest.fixture
def nothing_waits_for_a_person(monkeypatch):
    for name in ("warning", "critical", "information", "question", "about"):
        monkeypatch.setattr(
            QMessageBox, name,
            staticmethod(lambda *a, **k: QMessageBox.StandardButton.Cancel))
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: ([], "")))
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                        staticmethod(lambda *a, **k: ""))
    monkeypatch.setattr(QInputDialog, "getText",
                        staticmethod(lambda *a, **k: ("", False)))
    monkeypatch.setattr(QInputDialog, "getInt",
                        staticmethod(lambda *a, **k: (0, False)))
    monkeypatch.setattr(QInputDialog, "getItem",
                        staticmethod(lambda *a, **k: ("", False)))
    for cls in (QDialog, QMessageBox, QPrintDialog, QPageSetupDialog):
        monkeypatch.setattr(cls, "exec", lambda self: 0)
    # Nor does anything open outside the program (a folder, the error log).
    from PyQt6.QtGui import QDesktopServices
    monkeypatch.setattr(QDesktopServices, "openUrl",
                        staticmethod(lambda *a, **k: True))


@pytest.fixture
def three_pages(tmp_path):
    doc = fitz.open()
    for i in range(3):
        doc.new_page().insert_text((80, 120), "P%d" % (i + 1), fontsize=40)
    path = str(tmp_path / "menus.pdf")
    doc.save(path)
    doc.close()
    return path


def settle(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


def every_item(window):
    def walk(menu, trail):
        for action in menu.actions():
            if action.isSeparator():
                continue
            name = trail + " > " + action.text().replace("&", "")
            if action.menu() is not None:
                yield from walk(action.menu(), name)
            elif not any(word in name for word in SKIP):
                yield name, action
    for top in window.menuBar().actions():
        if top.menu() is not None:
            yield from walk(top.menu(), top.text().replace("&", ""))


def press_all(qapp, window, before_each, monkeypatch):
    crashed = []

    def hook(kind, value, tb):
        crashed.append((pressing[0], "%s: %s" % (kind.__name__, value)))

    monkeypatch.setattr(sys, "excepthook", hook)
    pressing = [""]
    pressed = 0
    for name, action in list(every_item(window)):
        before_each()
        if not action.isEnabled():
            continue
        pressing[0] = name
        try:
            action.trigger()
            settle(qapp, 80)
        except Exception as e:
            crashed.append((name, "%s: %s" % (type(e).__name__, e)))
        pressed += 1
    return pressed, crashed


def test_every_item_with_no_document(qapp, fresh_window,
                                     nothing_waits_for_a_person, monkeypatch):
    window = fresh_window
    pressed, crashed = press_all(qapp, window, lambda: None, monkeypatch)
    assert pressed >= 10, "only %d items could be pressed" % pressed
    assert not crashed, crashed


def test_every_item_with_a_document_open(qapp, fresh_window, three_pages,
                                         nothing_waits_for_a_person,
                                         monkeypatch):
    """A fresh, unedited copy before each item, so none is skipped.

    Items earlier in the menus rotate and delete pages; left edited, the
    document would make the tools ask to save first, the stand-in answer is
    Cancel, and they would never reach the code after the question.
    """
    window = fresh_window

    def fresh_copy():
        if window.pdf_doc is not None and not window.pdf_doc.is_modified:
            return
        if window.pdf_doc is not None:
            window.close_file(confirm=False)
            settle(qapp, 100)
        doc = fitz.open()
        for i in range(3):
            doc.new_page().insert_text((80, 120), "P%d" % (i + 1), fontsize=40)
        doc.save(three_pages)
        doc.close()
        window.open_file(three_pages)
        settle(qapp, 700)

    pressed, crashed = press_all(qapp, window, fresh_copy, monkeypatch)
    assert pressed >= 25, "only %d items could be pressed" % pressed
    assert not crashed, crashed


# ================================================= one key, one command
def test_no_key_belongs_to_two_commands(qapp, fresh_window):
    """Two commands on one key in one window: Qt calls it ambiguous and runs
    neither. F3 and Shift+F3 were bound both to Find Next / Find Previous and
    to the search bar's own shortcuts, so with results on screen F3 did
    nothing at all. The same command listing a key twice is harmless and not
    counted.
    """
    from PyQt6.QtGui import QAction, QShortcut
    owners = {}
    for action in fresh_window.findChildren(QAction):
        for key in action.shortcuts():
            if key.toString():
                owners.setdefault(key.toString(), set()).add(id(action))
    for shortcut in fresh_window.findChildren(QShortcut):
        # A window of its own (Rearrange, Merge) may use the same key: it
        # is only ambiguous within one window.
        owner = shortcut.parent()
        if hasattr(owner, 'window') and owner.window() is not fresh_window:
            continue
        if shortcut.key().toString():
            owners.setdefault(shortcut.key().toString(), set()).add(id(shortcut))
    shared = sorted(key for key, who in owners.items() if len(who) > 1)
    assert not shared, "keys with two owners: %s" % shared
