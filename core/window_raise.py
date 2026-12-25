# -*- coding: utf-8 -*-
"""
Bring the running window forward when a file is opened from outside it.

Windows refuses SetForegroundWindow to a process that does not already own the
foreground window. A minimised program handed a file by Explorer therefore only
blinked in the taskbar and stayed down, which looked like the file had not
opened at all.

Two halves are needed, one in each process:

  * the newly launched process, which Windows *does* let touch the foreground
    because the user just started it, calls allow_foreground() to waive that
    right in favour of anybody else;
  * the process holding the window calls bring_to_front(), which un-minimises
    it and, should Windows still refuse, briefly joins the foreground thread's
    input queue so that the call becomes legal.

Design & development: Jaafer Sabah
"""

import sys

from PyQt6.QtCore import Qt

ASFW_ANY = 0xFFFFFFFF       # AllowSetForegroundWindow(-1): permit any process
SW_RESTORE = 9

_user32 = None
_kernel32 = None


def _win32():
    """Load user32/kernel32 once, or report that this is not Windows."""
    global _user32, _kernel32
    if sys.platform != "win32":
        return None, None
    if _user32 is None:
        import ctypes
        from ctypes import wintypes

        u = ctypes.WinDLL("user32", use_last_error=True)
        k = ctypes.WinDLL("kernel32", use_last_error=True)

        u.IsIconic.argtypes = [wintypes.HWND]
        u.IsIconic.restype = wintypes.BOOL
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.ShowWindow.restype = wintypes.BOOL
        u.BringWindowToTop.argtypes = [wintypes.HWND]
        u.BringWindowToTop.restype = wintypes.BOOL
        u.SetForegroundWindow.argtypes = [wintypes.HWND]
        u.SetForegroundWindow.restype = wintypes.BOOL
        u.SetActiveWindow.argtypes = [wintypes.HWND]
        u.SetActiveWindow.restype = wintypes.HWND
        u.GetForegroundWindow.restype = wintypes.HWND
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND,
                                               ctypes.POINTER(wintypes.DWORD)]
        u.GetWindowThreadProcessId.restype = wintypes.DWORD
        u.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD,
                                        wintypes.BOOL]
        u.AttachThreadInput.restype = wintypes.BOOL
        u.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
        u.AllowSetForegroundWindow.restype = wintypes.BOOL
        k.GetCurrentThreadId.restype = wintypes.DWORD

        _user32, _kernel32 = u, k
    return _user32, _kernel32


def allow_foreground() -> bool:
    """Waive our claim on the foreground so another process may take it.

    Called by the process that is about to hand its arguments to the running
    window, moments before it exits.
    """
    user32, _ = _win32()
    if not user32:
        return False
    try:
        return bool(user32.AllowSetForegroundWindow(ASFW_ANY))
    except Exception:
        return False


def bring_to_front(window) -> None:
    """Restore, raise and focus a window, whether minimised or merely buried."""
    if window is None:
        return

    # Qt first. Clearing only the minimised bit keeps a maximised window
    # maximised, instead of forcing every window to open maximised.
    state = window.windowState()
    if state & Qt.WindowState.WindowMinimized:
        window.setWindowState(
            (state & ~Qt.WindowState.WindowMinimized) |
            Qt.WindowState.WindowActive)
    if not window.isVisible():
        window.show()
    window.raise_()
    window.activateWindow()

    _force_foreground(window)


def _force_foreground(window) -> None:
    """The Windows half, for when raise_() and activateWindow() are ignored."""
    user32, kernel32 = _win32()
    if not user32:
        return
    try:
        hwnd = int(window.winId())
    except Exception:
        return
    if not hwnd:
        return

    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        user32.BringWindowToTop(hwnd)
        if user32.SetForegroundWindow(hwnd):
            return

        # Refused. Attach to whichever thread owns the foreground window: that
        # puts us in its input queue, which is the one case where Windows
        # allows the change. Detach again straight away — staying attached
        # would tie our event handling to another program's.
        foreground = user32.GetForegroundWindow()
        if not foreground:
            return
        other = user32.GetWindowThreadProcessId(foreground, None)
        ours = kernel32.GetCurrentThreadId()
        if not other or other == ours:
            return
        if user32.AttachThreadInput(ours, other, True):
            try:
                user32.SetForegroundWindow(hwnd)
                user32.SetActiveWindow(hwnd)
            finally:
                user32.AttachThreadInput(ours, other, False)
    except Exception:
        pass        # never let a window-manager quirk break opening a file
