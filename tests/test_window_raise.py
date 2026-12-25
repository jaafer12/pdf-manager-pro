# -*- coding: utf-8 -*-
"""
A minimised program must come forward when it is handed a file.

Windows refuses SetForegroundWindow to a process that does not already own the
foreground, so opening a PDF from Explorer while the program sat minimised only
made the taskbar button blink: the file opened into a window nobody could see.

Design & development: Jaafer Sabah
"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

from core import window_raise


# ------------------------------------------------------------ the permission
def test_allow_foreground_is_safe_to_call(qapp):
    """It either grants the waiver or reports that it could not; never raises."""
    assert window_raise.allow_foreground() in (True, False)


def test_allow_foreground_can_be_called_repeatedly(qapp):
    for _ in range(3):
        window_raise.allow_foreground()


# --------------------------------------------------------------- the raising
def test_a_minimised_window_is_restored(qapp):
    w = QWidget()
    w.show()
    w.setWindowState(Qt.WindowState.WindowMinimized)
    qapp.processEvents()
    assert w.windowState() & Qt.WindowState.WindowMinimized

    window_raise.bring_to_front(w)
    qapp.processEvents()

    assert not (w.windowState() & Qt.WindowState.WindowMinimized)
    w.close()


def test_a_maximised_window_stays_maximised(qapp):
    """Restoring must not shrink a window the user had maximised."""
    w = QWidget()
    w.show()
    w.setWindowState(Qt.WindowState.WindowMaximized)
    qapp.processEvents()
    w.setWindowState(Qt.WindowState.WindowMaximized |
                     Qt.WindowState.WindowMinimized)
    qapp.processEvents()

    window_raise.bring_to_front(w)
    qapp.processEvents()

    assert w.windowState() & Qt.WindowState.WindowMaximized
    assert not (w.windowState() & Qt.WindowState.WindowMinimized)
    w.close()


def test_a_hidden_window_is_shown(qapp):
    w = QWidget()
    w.hide()
    window_raise.bring_to_front(w)
    qapp.processEvents()
    assert w.isVisible()
    w.close()


def test_an_ordinary_window_is_left_alone(qapp):
    """A window already on screen must not be resized or re-stated."""
    w = QWidget()
    w.resize(400, 300)
    w.show()
    qapp.processEvents()
    before = w.windowState()

    window_raise.bring_to_front(w)
    qapp.processEvents()

    assert w.windowState() == before
    assert w.isVisible()
    w.close()


def test_no_window_is_not_an_error(qapp):
    window_raise.bring_to_front(None)


# ------------------------------------------------- wired into the open path
def test_incoming_files_raise_the_window(qapp, monkeypatch):
    """FileBuffer must call bring_to_front, not just showMaximized."""
    import main

    raised = []
    monkeypatch.setattr(main_module_target(), "bring_to_front",
                        lambda w: raised.append(w))

    window = QWidget()
    window.showMaximized = lambda: None
    buffer = main.FileBuffer(window)
    buffer.add_files(["WAKEUP"])

    assert raised == [window], "the window was not brought forward"
    window.close()


def main_module_target():
    """add_files imports the helper at call time, so patch it at the source."""
    return window_raise


def test_wakeup_does_not_force_maximised(qapp, monkeypatch):
    """A window the user had restored must keep its own size."""
    import main
    monkeypatch.setattr(window_raise, "bring_to_front", lambda w: None)

    window = QWidget()
    window.resize(500, 400)
    window.show()
    qapp.processEvents()
    was_maximised = bool(window.windowState() & Qt.WindowState.WindowMaximized)

    main.FileBuffer(window).add_files(["WAKEUP"])
    qapp.processEvents()

    assert bool(window.windowState() & Qt.WindowState.WindowMaximized) == was_maximised
    window.close()
