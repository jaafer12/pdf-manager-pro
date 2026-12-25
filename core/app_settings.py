# -*- coding: utf-8 -*-
"""
Where the program keeps its settings and its error log.

Both used to be named in fifteen places, each one opening the same registry
key and the same log file directly. That meant everything that ran this code
wrote there -- including the test suite and every diagnostic script, run on the
same machine the program is used on. The error log held 190 entries and not
one of them came from the program itself: the tests had filled it, and at
512 KB the oldest half is trimmed away, so a real failure would have been
buried and then deleted. The same runs rewrote the Recent Files list and
cleared the printer chosen as this program's default.

Everything now asks here. Normally that is the registry and
%LOCALAPPDATA%\\PDFManagerPro, as before, so nothing already saved is lost.
When PDFMANAGER_SANDBOX names a folder, both live in that folder instead --
which is what the tests set before they import anything.

Design & development: Jaafer Sabah
"""
import os

ORGANISATION = "PDFManagerPro"
APPLICATION = "PDFManager"
SANDBOX_VARIABLE = "PDFMANAGER_SANDBOX"


def sandbox():
    """The folder standing in for the real settings, or None for the real ones."""
    folder = os.environ.get(SANDBOX_VARIABLE, "").strip()
    return folder or None


def settings():
    """The program's settings store."""
    from PyQt6.QtCore import QSettings
    folder = sandbox()
    if folder:
        os.makedirs(folder, exist_ok=True)
        return QSettings(os.path.join(folder, "settings.ini"),
                         QSettings.Format.IniFormat)
    return QSettings(ORGANISATION, APPLICATION)


def data_folder():
    """Where the error log and anything like it belongs."""
    folder = sandbox()
    if folder:
        return folder
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, ORGANISATION)
