# -*- coding: utf-8 -*-
"""
The right-click commands take the whole selection.

Measured with Explorer's own commands and 9.2 installed: twelve pictures made
a PDF of one page, twelve PDFs opened two Merge windows with the files split
between them, and with thirty files chosen Windows did nothing at all. It
started one copy of the program per file, and does not do that past fifteen.
The commands are drop targets now: one copy, given every file in one call.

Design & development: Jaafer Sabah
"""
import os
import re
import subprocess
import sys
import uuid

import pytest
from PyQt6.QtCore import QElapsedTimer

import main
from core import shell_drop

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_a_plain_start_is_left_alone():
    assert shell_drop.command_line([]) == []
    assert shell_drop.command_line([r"C:\a.pdf"]) == [r"C:\a.pdf"]
    assert shell_drop.command_line(["--shell-drop", "other"]) == \
        ["--shell-drop", "other"]


def test_the_files_follow_the_command(monkeypatch):
    monkeypatch.setattr(shell_drop, "receive", lambda c: [c + "1", c + "2"])
    assert shell_drop.command_line(["--shell-drop", "combine"]) == \
        ["--combine", "--all", "combine1", "combine2"]


def test_nothing_handed_over_just_opens_the_program(monkeypatch):
    monkeypatch.setattr(shell_drop, "receive", lambda c: [])
    assert shell_drop.command_line(["--shell-drop", "convert"]) == []


SERVER = r"""
import sys
sys.path.insert(0, %r)
from core import shell_drop
shell_drop.CLASSES["combine"] = %r
got = shell_drop.receive("combine", 25)
sys.stdout.buffer.write("\n".join(got).encode("utf-8"))
"""


def test_windows_hands_over_every_file_at_once(tmp_path):
    """The real thing, between two processes: forty files, Arabic names."""
    pythoncom = pytest.importorskip("pythoncom")
    import pywintypes
    from win32com.shell import shell
    names = [str(tmp_path / ("ملف %d.pdf" % i)) for i in range(40)]
    for name in names:
        open(name, "wb").close()
    # A class of this test's own, never the program's.
    clsid = "{%s}" % str(uuid.uuid4()).upper()
    server = subprocess.Popen([sys.executable, "-c", SERVER % (ROOT, clsid)],
                              stdout=subprocess.PIPE)
    try:
        folder = shell.SHGetDesktopFolder()
        _eaten, pidl, _attr = folder.ParseDisplayName(0, None, str(tmp_path))
        folder = folder.BindToObject(pidl, None, shell.IID_IShellFolder)
        items = [folder.ParseDisplayName(0, None, os.path.basename(n))[1]
                 for n in names]
        _, data = folder.GetUIObjectOf(0, items, pythoncom.IID_IDataObject, 0)
        clock = QElapsedTimer()
        clock.start()
        # pytest prints a native trace for every "not there yet".
        import faulthandler
        faulthandler.disable()
        while True:
            try:
                target = pythoncom.CoCreateInstance(
                    pywintypes.IID(clsid), None,
                    pythoncom.CLSCTX_LOCAL_SERVER, pythoncom.IID_IDropTarget)
                break
            except pythoncom.com_error:         # still starting
                if clock.elapsed() > 20000:
                    raise
        assert target.DragEnter(data, 1, (0, 0), 1) == 1
        target.Drop(data, 1, (0, 0), 1)
        out, _ = server.communicate(timeout=20)
    finally:
        server.kill()
    assert out.decode("utf-8").split("\n") == names


# ==================================================== in the running window
class Window:
    def __init__(self):
        self.converted = []

    def convert_dropped_images(self, files):
        self.converted.append(files)


@pytest.fixture
def buffer(monkeypatch):
    monkeypatch.setattr("core.window_raise.bring_to_front", lambda w: None)
    return main.FileBuffer(Window())


def settle(qapp, ms=100):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


def files(folder, count, ending):
    names = [str(folder / ("%d%s" % (i, ending))) for i in range(1, count + 1)]
    for name in names:
        open(name, "wb").close()
    return names


def test_a_whole_selection_is_acted_on_at_once(qapp, buffer, tmp_path):
    names = files(tmp_path, 30, ".jpg")
    buffer.add_files(["--convert", "--all"] + names[::-1])
    settle(qapp)
    assert buffer.window.converted == [names]       # one PDF, in name order


def test_a_file_opened_at_the_same_moment_stays_out_of_it(qapp, buffer,
                                                          tmp_path):
    names = files(tmp_path, 3, ".jpg")
    other = str(tmp_path / "other.jpg")
    open(other, "wb").close()
    buffer.add_files([other])
    buffer.add_files(["--convert", "--all"] + names)
    settle(qapp)
    assert buffer.window.converted == [names]
    buffer.timer.stop()


def test_more_files_join_the_merge_window_already_open(qapp, buffer, tmp_path,
                                                       monkeypatch):
    opened = []

    class Dialog:
        def __init__(self, _window, initial_files):
            opened.append(self)
            self.files = list(initial_files)

        def add_files(self, more):
            self.files.extend(more)

        def exec(self):
            # Late ones, while the window is up.
            buffer._act(names[2:], "--combine")

        def deleteLater(self):
            pass

    names = files(tmp_path, 5, ".pdf")
    monkeypatch.setattr("ui.merge_dialog.MergeDialog", Dialog)
    buffer._act(names[:2], "--combine")
    assert len(opened) == 1, "a second Merge window opened"
    assert opened[0].files == names


# ============================================================ the installer
def test_the_installer_registers_what_the_program_answers():
    text = open(os.path.join(ROOT, "build_installer.iss"),
                encoding="utf-8").read()
    for command, clsid in shell_drop.CLASSES.items():
        assert '"{%s"' % clsid in text, "%s has another class id" % command
        assert "--shell-drop %s" % command in text
    for ending in main.IMAGE_EXTS:
        assert r"SystemFileAssociations\%s\shell\PDFManagerConvert\DropTarget" \
            % ending in text, "no right-click command for %s" % ending
    # One copy per file, and nothing past fifteen: not again.
    assert not re.search(r'--(combine|convert) ""%1""', text)
