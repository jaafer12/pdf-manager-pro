# -*- coding: utf-8 -*-
"""
How much of the sheet the printer actually gives us to draw on.

A document kept coming out of the printer shrunk into the top-left corner of
the paper. It happened on every printer that was tried, at every paper size,
and the preview always looked correct. The cause was one argument:

    self.printer = QPrinter()                       # ScreenResolution

A bare QPrinter runs in ScreenResolution mode, and on Windows that mode
reports a paint area far smaller than the sheet it is on -- for A4 on a 600 dpi
device it claims 373 x 660 dots where the page is 992 x 1403. The printing code
fits the page into the area it is given, so the page came out at about a third
of its size, anchored to the corner Qt started from.

The reason it survived three attempts at diagnosis is in test_print_output.py:
every test there builds its own QPrinter in HighResolution mode. Not one of
them used the printer this window prints with, so the one thing that was wrong
was the one thing never measured. These tests read the dialog's own printer,
and nothing else.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtGui import QPageSize
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo

from core.pdf_operations import PDFDocument

# Below this, a page no longer looks like a page that was printed slightly
# small; it looks like the fault that was reported. The honest floor is the
# unprintable border of the widest-margined printer here, which is 83%.
MIN_SHARE = 0.75


@pytest.fixture
def clean_session():
    from ui.print_state import reset_print_session
    reset_print_session()
    yield
    reset_print_session()


@pytest.fixture
def a4_pdf(tmp_path):
    doc = fitz.open()
    for i in range(3):
        page = doc.new_page(width=595, height=842)
        page.draw_rect(fitz.Rect(30, 30, 565, 812), color=(0, 0, 0), width=1)
    path = str(tmp_path / "a4.pdf")
    doc.save(path)
    doc.close()
    return path


def open_dialog(qapp, path):
    from ui.print_dialog import PrintDialog
    doc = PDFDocument(path)
    dialog = PrintDialog(doc)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 8000 and dialog.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(80):
        qapp.processEvents()
    return doc, dialog


def paint_share(printer):
    """How much of the sheet's width the device offers, 0 to 1."""
    layout = printer.pageLayout()
    dpi = printer.resolution()
    assert dpi > 0
    paper = layout.pageSize().size(QPageSize.Unit.Inch)
    rect = layout.paintRectPixels(dpi)
    return (rect.width() / dpi) / paper.width()


# ====================================================== the printer itself
def dpi_pair(printer):
    """What the printer draws at, and what the device really is."""
    return printer.resolution(), printer.physicalDpiX()


def test_the_dialog_prints_at_device_resolution(qapp, a4_pdf, clean_session):
    """ScreenResolution is what shrank the page. It must not come back."""
    doc, dialog = open_dialog(qapp, a4_pdf)
    if not dialog.printer_combo.count():
        pytest.skip("no printers installed")
    try:
        drawn, real = dpi_pair(dialog.printer)
        assert drawn == real, (
            "the window draws at %d dpi on a %d dpi device; everything it "
            "prints lands at %.0f%% of its size" % (drawn, real,
                                                    drawn / real * 100))
        assert drawn >= 300, "printing at %d dpi" % drawn
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()


def test_every_installed_printer_gets_its_own_resolution(qapp, a4_pdf,
                                                         clean_session):
    """The fault showed on every printer tried, so every one is checked."""
    doc, dialog = open_dialog(qapp, a4_pdf)
    if dialog.printer_combo.count() < 2:
        pytest.skip("needs more than one printer")
    try:
        checked = 0
        for info in QPrinterInfo.availablePrinters():
            index = dialog.printer_combo.findText(info.printerName())
            if index < 0:
                continue
            dialog.printer_combo.setCurrentIndex(index)
            for _ in range(60):
                qapp.processEvents()
            drawn, real = dpi_pair(dialog.printer)
            assert drawn == real, "%s: drawing at %d dpi on a %d dpi device" % (
                info.printerName(), drawn, real)
            checked += 1
        assert checked >= 2, "only %d printer(s) were reached" % checked
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()


def test_a_bare_printer_is_what_goes_wrong(qapp):
    """Proof that the assertion above separates the two cases.

    Without this, the test before it is a rule nobody can argue with. With it,
    the broken case is measured and named: a bare QPrinter reports a fraction
    of the device's real resolution, and that fraction is the fraction of the
    sheet the page came out at.
    """
    if not QPrinterInfo.availablePrinters():
        pytest.skip("no printers installed")
    name = QPrinterInfo.availablePrinters()[0].printerName()

    good = QPrinter(QPrinter.PrinterMode.HighResolution)
    good.setPrinterName(name)
    bad = QPrinter()                       # the mode that caused the fault
    bad.setPrinterName(name)

    assert dpi_pair(good)[0] == dpi_pair(good)[1]
    drawn, real = dpi_pair(bad)
    assert drawn < real, (
        "ScreenResolution now reports the device resolution, so this test no "
        "longer describes the fault it was written for")
    assert drawn / real < 0.5, (
        "the shrink was five-fold; this measures %.0f%%" % (drawn / real * 100))


def test_the_sheet_is_not_mostly_margin(qapp, a4_pdf, clean_session):
    """A sanity check on the paper itself, separate from the resolution.

    This one passed while the page was still printing into a corner, which is
    exactly why it is not the guard above: the sheet was never the problem.
    """
    doc, dialog = open_dialog(qapp, a4_pdf)
    if not dialog.printer_combo.count():
        pytest.skip("no printers installed")
    try:
        share = paint_share(dialog.printer)
        assert share > MIN_SHARE, (
            "the sheet is %.0f%% margin" % ((1 - share) * 100))
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()


# ============================================ a half-built window cannot raise
def test_the_page_set_exists_before_anything_is_built():
    """Qt paints a widget whose __init__ failed; that must not raise.

    The reported error was "'PrintDialog' object has no attribute
    'pages_to_print'", which is what a repaint of a half-built window used to
    produce -- on top of, and hiding, whatever had really gone wrong.
    """
    from ui.print_dialog import PrintDialog
    assert PrintDialog.pages_to_print == ()
    assert PrintDialog.total_sheets == 1
    assert PrintDialog.total_pages == 0


def test_a_half_built_window_has_nothing_to_draw(qapp):
    """An instance that never ran __init__ still answers the preview's first
    question, and the preview leaves on the answer."""
    from ui.print_dialog import PrintDialog
    half_built = PrintDialog.__new__(PrintDialog)
    assert not half_built.pages_to_print


# ================================ nothing is drawn before there is a window
# The second report was the same failure one line further on: with the page
# list defaulted, update_preview reached the next name it needed and the
# message changed from 'pages_to_print' to 'lbl_preview'. Defaults on the
# class were treating the symptom. What was wrong is that the preview ran at
# all before the window existed.

def test_the_window_starts_out_not_ready():
    from ui.print_dialog import PrintDialog
    assert PrintDialog._ui_ready is False


def test_the_preview_refuses_to_draw_an_unbuilt_window(qapp, a4_pdf,
                                                      clean_session):
    """The exact call that failed, on a window put back into that state.

    A real dialog is built and then returned to the condition it is in while
    _init_ui is still running: not ready, and without the label the preview
    reaches for. That is what raised "'PrintDialog' object has no attribute
    'lbl_preview'".
    """
    doc, dialog = open_dialog(qapp, a4_pdf)
    try:
        label = dialog.lbl_preview
        dialog._ui_ready = False
        del dialog.lbl_preview
        dialog.update_preview()                      # must not raise
        assert not hasattr(dialog, "lbl_preview"), "it drew anyway"
        dialog.lbl_preview = label
        dialog._ui_ready = True
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()


def test_a_resize_before_the_window_is_built_schedules_nothing(qapp, a4_pdf,
                                                               clean_session):
    """The window sets its size on the first line it runs.

    That resize is what scheduled a repaint of a window with no widgets in it.
    """
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import QResizeEvent

    doc, dialog = open_dialog(qapp, a4_pdf)
    try:
        if hasattr(dialog, "_resize_timer"):
            del dialog._resize_timer
        dialog._ui_ready = False
        dialog.resizeEvent(QResizeEvent(QSize(900, 700), QSize(800, 600)))
        assert not hasattr(dialog, "_resize_timer"),             "a repaint was scheduled while the window was still being built"
        dialog._ui_ready = True
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()


def test_the_window_is_ready_once_it_is_open(qapp, a4_pdf, clean_session):
    doc, dialog = open_dialog(qapp, a4_pdf)
    try:
        assert dialog._ui_ready is True
        assert dialog.lbl_preview is not None
        assert dialog.pages_to_print, "an open window has pages to print"
    finally:
        dialog._wait_for_threads(); dialog.close(); doc.close()
