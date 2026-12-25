# -*- coding: utf-8 -*-
"""
Files handed over from a second copy of the program, and pdfmanager:// links.

A second copy hands its arguments to the running one over a local socket, and
the running one reads them in one go. That was suspected of cutting a long
list short; measured, three thousand names (about 400 KB) arrive whole, so
it is kept as it is and this guards it.

pdfmanager:// is there for the Chrome extension, which sends the PDF it has
just downloaded. Any web page can send one too, and a link to a file on
\\\\server\\share made Windows reach out to that server, with the user's
sign-in, as soon as the path was looked at. Links are now taken only for a PDF
on a drive of this computer.

Every test here listens under a name of its own, never the program's, so a
copy of the program already running is not disturbed.

Design & development: Jaafer Sabah
"""
import os
import threading
import time
import uuid

import pytest
from PyQt6.QtCore import QElapsedTimer

import main


@pytest.fixture
def private_name(monkeypatch):
    name = "PDFManagerPro_test_%s" % uuid.uuid4().hex
    monkeypatch.setattr(main, "IPC_NAME", name)
    return name


def hand_over(qapp, args):
    """A second copy sending args, as forward_to_primary does."""
    receiver = main.SingleInstanceReceiver()
    receiver.start()
    got = []
    receiver.files_received.connect(got.append)

    def send():
        from PyQt6.QtNetwork import QLocalSocket
        sock = QLocalSocket()
        sock.connectToServer(main.IPC_NAME)
        assert sock.waitForConnected(3000)
        sock.write("|||".join(args).encode("utf-8"))
        sock.waitForBytesWritten(5000)
        sock.disconnectFromServer()

    sender = threading.Thread(target=send)
    sender.start()
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 10000 and not got:
        qapp.processEvents()
    sender.join(5)
    for _ in range(20):
        qapp.processEvents()
    receiver.stop()
    return got


def test_a_short_list_arrives(qapp, private_name):
    args = ["--convert", r"C:\pictures\1.jpg", r"C:\pictures\2.jpg"]
    assert hand_over(qapp, args) == [args]


def test_a_long_list_arrives_whole(qapp, private_name):
    """Three thousand files dropped on the icon: about 400 KB of names."""
    args = [r"C:\Users\someone\Documents\Scans\folder %d\scan of page %05d.jpg"
            % (i // 100, i) for i in range(3000)]
    got = hand_over(qapp, args)
    assert got, "nothing arrived"
    assert sum(len(batch) for batch in got) == len(args)
    assert got[-1][-1] == args[-1], "the list was cut short"


# ====================================================== pdfmanager:// links
@pytest.mark.parametrize("path", [
    r"C:\Users\someone\Downloads\invoice.pdf",
    "C:/Users/someone/Downloads/invoice.pdf",
    r"C:\Users\someone\Downloads\فاتورة.PDF",
])
def test_a_downloaded_pdf_is_taken(path):
    assert main.link_path_is_safe(path)


@pytest.mark.parametrize("path", [
    r"\\attacker\share\x.pdf",
    "//attacker/share/x.pdf",
    r"\\?\UNC\attacker\share\x.pdf",
    r"\\.\pipe\x.pdf",
    r"Downloads\x.pdf",
    r"C:\Users\someone\Downloads\..\..\x.pdf",
    r"C:\Users\someone\Downloads\run.exe",
    r"C:\Users\someone\Downloads\picture.jpg",
    "",
])
def test_anything_else_is_refused(path):
    assert not main.link_path_is_safe(path)


def test_a_network_drive_is_refused(monkeypatch):
    import ctypes
    monkeypatch.setattr(ctypes.windll.kernel32, "GetDriveTypeW",
                        lambda root: main.DRIVE_REMOTE)
    assert not main.link_path_is_safe(r"Z:\shared\x.pdf")


def test_a_link_to_a_share_never_touches_the_path(qapp, monkeypatch):
    """os.path.exists on \\\\server\\share is itself what reaches the server."""
    looked_at = []
    real_exists = os.path.exists
    monkeypatch.setattr(main.os.path, "exists",
                        lambda p: looked_at.append(p) or real_exists(p))

    class Window:
        def raise_(self):
            pass

    monkeypatch.setattr("core.window_raise.bring_to_front", lambda w: None)
    buffer = main.FileBuffer(Window())
    buffer.add_files(["pdfmanager://open?path=%5C%5Cattacker%5Cshare%5Cx.pdf"])
    assert not any("attacker" in p for p in looked_at)
    assert buffer.buffer == []


def test_explorer_files_wait_longer_than_a_single_open(qapp, monkeypatch,
                                                       tmp_path):
    monkeypatch.setattr("core.window_raise.bring_to_front", lambda w: None)
    picture = tmp_path / "1.jpg"
    picture.write_bytes(b"x")
    buffer = main.FileBuffer(object())
    buffer.add_files([str(picture)])
    assert buffer.timer.interval() == main.OPEN_WAIT_MS
    buffer.timer.stop()
    buffer.buffer = []
    buffer.add_files(["--convert", str(picture)])
    assert buffer.timer.interval() == main.VERB_WAIT_MS > 1000
    buffer.timer.stop()



SENDER = r"""
import sys
sys.path.insert(0, %r)
from PyQt6.QtWidgets import QApplication
app = QApplication([])
import main
main.IPC_NAME = %r
sys.exit(0 if main.forward_to_primary(sys.argv[1:]) else 3)
"""


def test_many_copies_at_once_all_arrive(qapp, private_name):
    """Explorer starts one copy per picture, all at once.

    Measured with sixty copies started together: every one said its picture
    was handed over, and the PDF had 39, then 41 pages. A copy wrote and hung
    up before the window had taken the connection, and what it wrote was
    lost; and when several connected at once, only one of them was taken.
    Each copy here is a process of its own, as Explorer's are.
    """
    import subprocess
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = SENDER % (root, private_name)
    receiver = main.SingleInstanceReceiver()
    receiver.start()
    got = []

    def take(batch):
        # The window is busy for a moment with each file, as it is when it
        # brings itself to the front: 0.1 to 0.3 s, measured.
        got.append(batch)
        time.sleep(0.2)

    receiver.files_received.connect(take)
    count = 24
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    senders = [subprocess.Popen(
        [sys.executable, "-c", script, "--convert", "C:\pictures\%d.jpg" % n],
        env=env) for n in range(1, count + 1)]
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 60000 and any(s.poll() is None for s in senders):
        qapp.processEvents()
    for _ in range(200):
        qapp.processEvents()
    receiver.stop()
    numbers = set(int(batch[1].split("\\")[-1][:-4]) for batch in got)
    assert numbers == set(range(1, count + 1)),         "missing: %s" % sorted(set(range(1, count + 1)) - numbers)
