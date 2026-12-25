# -*- coding: utf-8 -*-
"""
The right tray for the paper, one job per press, and a clean end.

Read out of the job itself, with an HP PageWide P57750 driver writing to a
file: A5 chosen in the print window was sent as "MediaSize A5, MediaSource
Tray 2", because the printer's preferences name Tray 2 and only the paper was
changed. Tray 2 holds A4, so the page came out small on A4, or the printer
stopped and asked for paper. It is now sent as "A5, AUTO SELECT", while A4
still comes from Tray 2.

The program also ended in an access violation about one time in four: 135 in
two months in this machine's event log. The keyboard filter was still on the
application while it was being torn down.

Nothing is printed here: the drivers are asked questions, and jobs stop at a
stand-in for print_document.

Design & development: Jaafer Sabah
"""
import os
import subprocess
import sys
import textwrap

import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtGui import QPageSize
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo

from core import printer_settings, win_paper
from core.pdf_operations import PDFDocument

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A4, A5 = 9, 11
AUTOMATIC = (win_paper.TRAY_AUTO, win_paper.TRAY_BY_PAPER)


@pytest.fixture
def window(qapp, tmp_path):
    from ui.print_dialog import PrintDialog
    from ui.print_state import reset_print_session
    reset_print_session()
    path = str(tmp_path / "one.pdf")
    doc = fitz.open()
    doc.new_page()
    doc.save(path)
    doc.close()
    pdf = PDFDocument(path)
    dialog = PrintDialog(pdf)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 20000 and not dialog.printer_combo.count():
        qapp.processEvents()
    if not dialog.printer_combo.count():
        pytest.skip("no printers installed")
    yield dialog
    dialog._wait_for_threads()
    dialog.close()
    pdf.close()
    reset_print_session()


@pytest.fixture
def jobs(monkeypatch):
    """What each job would have been sent with."""
    from core.printer import PDFPrinter
    sent = []
    monkeypatch.setattr(PDFPrinter, "print_document", lambda self, **kw:
                        sent.append(kw["printer"].paperSource()) or True)
    return sent


def tray_two_for_a4(monkeypatch, asked=None):
    """Preferences as both HP PageWides here have them: A4 from Tray 2."""
    real = printer_settings.describe
    monkeypatch.setattr(printer_settings, "describe", lambda mode: (
        {"paper_size": A4, "tray": 3} if mode == b"prefs" else
        {"paper_size": A5, "tray": 4} if mode == b"picked" else real(mode)))
    from ui.print_dialog import PrintDialog
    monkeypatch.setattr(PrintDialog, "_printer_prefs",
                        lambda self, name: b"prefs")
    monkeypatch.setattr(win_paper, "automatic_tray",
                        lambda name, paper: win_paper.TRAY_AUTO)


# ================================================================ the tray
def test_another_paper_is_looked_for_in_every_tray(window, jobs, monkeypatch):
    tray_two_for_a4(monkeypatch)
    window.printer.setPageSize(QPageSize(QPageSize.PageSizeId.A5))
    window.printer.setPaperSource(QPrinter.PaperSource.Middle)
    window._print_document()
    assert jobs == [QPrinter.PaperSource.Auto]


def test_the_usual_paper_keeps_its_usual_tray(window, monkeypatch):
    tray_two_for_a4(monkeypatch)
    window.printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    assert window._tray_for_paper() is None


def test_a_tray_picked_in_printer_settings_is_kept(window, monkeypatch):
    tray_two_for_a4(monkeypatch)
    window.printer.setPageSize(QPageSize(QPageSize.PageSizeId.A5))
    assert window._tray_for_paper() is not None
    window._driver_devmode = b"picked"
    assert window._tray_for_paper() is None


def test_the_window_says_where_the_paper_will_come_from(window, monkeypatch):
    tray_two_for_a4(monkeypatch)
    window.printer.setPageSize(QPageSize(QPageSize.PageSizeId.A5))
    assert "A5" in window._where_the_paper_comes_from()
    window.printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    assert window._where_the_paper_comes_from() == ""


def test_every_fixed_tray_here_can_be_let_go_of(qapp):
    """Asked of the real drivers: one takes 7, another only 15."""
    fixed = []
    for info in QPrinterInfo.availablePrinters():
        name = info.printerName()
        tray = printer_settings.describe(
            printer_settings.read_devmode(name)).get("tray")
        if name.startswith("HP") and tray and tray not in AUTOMATIC:
            fixed.append(name)
    if not fixed:
        pytest.skip("no HP here is set to one tray")
    for name in fixed:
        assert win_paper.automatic_tray(name, A5) in AUTOMATIC, name


# ==================================== a paper with no room to print on
def test_a_paper_kept_in_name_only_is_refused(window, monkeypatch):
    """A3 on the A4 P57750: "A3", says the driver, and gives 8 mm of it."""
    from core import paper_sizes
    monkeypatch.setattr(win_paper, "driver_keeps", lambda name, size: True)
    monkeypatch.setattr(paper_sizes, "printable_area_is_usable",
                        lambda *a, **k: False)
    window._paper_sizes = [QPageSize(QPageSize.PageSizeId.A4),
                           QPageSize(QPageSize.PageSizeId.A3)]
    window._paper_from_driver = 1
    assert window._paper_fits_the_printer(0) is True      # listed by it
    assert window._paper_fits_the_printer(1) is False     # white paper


def test_actual_size_uses_the_dots_of_this_paper(qapp):
    from core.printer import PDFPrinter

    class A3OnAnEpson:
        def outputFormat(self):
            return QPrinter.OutputFormat.NativeFormat

        def resolution(self):
            return 600

        def physicalDpiX(self):
            return 420

    assert PDFPrinter.true_dpi(A3OnAnEpson()) == 420


# ============================================================= one job each
def test_a_second_press_does_not_print_again(window, jobs):
    window._print_document()
    window._print_document()
    assert len(jobs) == 1


# ================================================= Auto stays Auto
@pytest.mark.parametrize("answer, auto", [(False, True), (True, False)])
def test_a_visit_to_printer_settings_does_not_fix_the_orientation(
        window, monkeypatch, answer, auto):
    """The sheet opened upright. Upright again is no choice; sideways is."""
    monkeypatch.setattr(printer_settings, "adopt", lambda *a: True)
    monkeypatch.setattr(printer_settings, "describe",
                        lambda mode: {"landscape": answer})
    window.radio_auto_orient.setChecked(True)
    window._sheet_opened_on = {"landscape": False}
    window._use_driver_settings(window.printer_combo.currentText(), b"x")
    window._driver_devmode = None
    assert window.radio_auto_orient.isChecked() is auto
    assert window.radio_landscape.isChecked() is not auto


# ============================================================ a clean end
LIFE = """
import sys, uuid
sys.path.insert(0, {root!r})
import main
main.IPC_NAME = "pm_test_" + uuid.uuid4().hex
main.MUTEX_NAME = main.IPC_NAME + "_m"
from core import app_settings
app_settings.settings().setValue("app_version", main.APP_VERSION)
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
left = []
def close():
    app = QApplication.instance()
    real = app.removeEventFilter
    app.removeEventFilter = lambda f: (left.append(type(f).__name__), real(f))
    for w in app.topLevelWidgets():
        if type(w).__name__ == "MainWindow":
            w.close()
real_exit = sys.exit
def ending(code=0):
    print("taken off:", left, flush=True)
    real_exit(code)
sys.exit = ending
real_exec = QApplication.exec
QApplication.exec = staticmethod(
    lambda *a: (QTimer.singleShot(1500, close), real_exec())[1])
sys.argv = ["main.py"]
main.main()
"""


def test_the_program_ends_cleanly(tmp_path):
    runs = []
    for n in range(4):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
                   PDFMANAGER_SANDBOX=str(tmp_path / str(n)))
        runs.append(subprocess.Popen(
            [sys.executable, "-c", textwrap.dedent(LIFE.format(root=ROOT))],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT))
    for run in runs:
        out = run.communicate(timeout=60)[0].decode("utf-8", "replace")
        assert run.returncode == 0, out[-600:]
        assert "UniversalShortcutFilter" in out, \
            "the keyboard filter was still on at the end: " + out[-300:]
