# -*- coding: utf-8 -*-
"""
Asking for landscape and getting it.

The sheet was turned by taking the printer's whole page layout, setting the
orientation on it and handing it back. Four of the nine printers on this
machine refuse that -- an HP PageWide Pro 452dw, an HP PageWide Pro 577,
OneNote and a Canon SELPHY all answer False and stay upright -- while
setPageOrientation() is accepted by every one of them. It is the lesson the
paper size already taught: hand the driver the one thing that changed, not a
whole layout it has to validate.

Nothing downstream knew the sheet had stayed upright either, so a page asked
for in landscape was drawn upright on a tall sheet and came out small. It is
now turned to fit whenever the paper could not be.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import QMarginsF
from PyQt6.QtGui import QPageLayout, QPageSize
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo

from core.pdf_operations import PDFDocument
from core.printer import PDFPrinter

LANDSCAPE = QPageLayout.Orientation.Landscape
PORTRAIT = QPageLayout.Orientation.Portrait


@pytest.fixture
def wide_page(tmp_path):
    """A landscape page with a ruled box over nearly all of it."""
    doc = fitz.open()
    page = doc.new_page(width=842, height=595)          # A4 on its side
    page.draw_rect(fitz.Rect(20, 20, 822, 575), color=(0, 0, 0), width=2)
    for i in range(8):
        y = 60 + i * 60
        page.draw_line(fitz.Point(40, y), fitz.Point(802, y),
                       color=(0, 0, 0), width=1)
    path = str(tmp_path / "wide.pdf")
    doc.save(path)
    doc.close()
    return path


def pdf_printer(out_path, orientation=PORTRAIT):
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(out_path)
    layout = printer.pageLayout()
    layout.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    layout.setOrientation(orientation)
    layout.setUnits(QPageLayout.Unit.Point)
    layout.setMargins(QMarginsF(0, 0, 0, 0))
    printer.setPageLayout(layout)
    return printer


def send(source, printer, **kwargs):
    doc = PDFDocument(source)
    try:
        return PDFPrinter(doc).print_document(
            printer=printer, page_numbers=[0], **kwargs)
    finally:
        doc.close()


def ink_box(path):
    """Where the ink sits, and how the sheet is shaped."""
    out = fitz.open(path)
    page = out[0]
    sheet = (page.rect.width, page.rect.height)
    pix = page.get_pixmap(matrix=fitz.Matrix(0.5, 0.5))
    w, h, n, data = pix.width, pix.height, pix.n, pix.samples
    left, top, right, bottom = w, h, -1, -1
    for y in range(0, h, 2):
        row = y * pix.stride
        for x in range(0, w, 2):
            if data[row + x * n] < 200:
                left = min(left, x); right = max(right, x)
                top = min(top, y); bottom = max(bottom, y)
    out.close()
    if right < 0:
        return None, sheet
    return {"w%": (right - left) / w * 100,
            "h%": (bottom - top) / h * 100}, sheet


# ================================================ turning the sheet itself
def test_the_sheet_turns_on_a_file(qapp, tmp_path):
    printer = pdf_printer(str(tmp_path / "x.pdf"))
    assert PDFPrinter.turn_sheet(printer, LANDSCAPE) is True
    assert printer.pageLayout().orientation() == LANDSCAPE


def test_turning_it_back_works_too(qapp, tmp_path):
    printer = pdf_printer(str(tmp_path / "x.pdf"), orientation=LANDSCAPE)
    assert PDFPrinter.turn_sheet(printer, PORTRAIT) is True
    assert printer.pageLayout().orientation() == PORTRAIT


def test_asking_for_what_it_already_is_is_not_a_failure(qapp, tmp_path):
    printer = pdf_printer(str(tmp_path / "x.pdf"), orientation=LANDSCAPE)
    assert PDFPrinter.turn_sheet(printer, LANDSCAPE) is True


def test_every_printer_here_turns_its_paper(qapp):
    """The reported fault, measured against the real drivers.

    Nothing here starts a job: only the page layout is read, so no paper moves.
    """
    names = [p.printerName() for p in QPrinterInfo.availablePrinters()]
    if not names:
        pytest.skip("no printers installed")
    for name in names:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPrinterName(name)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        assert PDFPrinter.turn_sheet(printer, LANDSCAPE) is True, name
        sheet = printer.pageLayout().fullRectPixels(printer.resolution())
        assert sheet.width() > sheet.height(), \
            "%s reports a tall sheet after being turned" % name


def test_the_old_way_is_what_used_to_fail(qapp):
    """Kept so the reason for the change stays on the record."""
    refused = []
    for info in QPrinterInfo.availablePrinters():
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPrinterName(info.printerName())
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        layout = printer.pageLayout()
        layout.setOrientation(LANDSCAPE)
        if not printer.setPageLayout(layout):
            refused.append(info.printerName())
    if not refused:
        pytest.skip("no printer here refuses a whole layout")
    # Whatever refuses the layout must still be turned by the new way.
    for name in refused:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPrinterName(name)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        assert PDFPrinter.turn_sheet(printer, LANDSCAPE) is True, name


# ============================================== what lands on the paper
def test_a_wide_page_asked_for_in_landscape_fills_the_sheet(qapp, wide_page,
                                                            tmp_path):
    out = str(tmp_path / "out.pdf")
    printer = pdf_printer(out)                       # starts upright
    assert send(wide_page, printer, scale_mode="fit", orientation="landscape")

    box, sheet = ink_box(out)
    assert box is not None, "nothing was printed"
    assert sheet[0] > sheet[1], "the sheet came out tall"
    assert box["w%"] > 90, "the page covers %.0f%% of the width" % box["w%"]
    assert box["h%"] > 90, "the page covers %.0f%% of the height" % box["h%"]


def test_a_wide_page_left_to_us_fills_the_sheet(qapp, wide_page, tmp_path):
    out = str(tmp_path / "auto.pdf")
    printer = pdf_printer(out)
    assert send(wide_page, printer, scale_mode="fit", orientation="auto")
    box, _ = ink_box(out)
    assert box["w%"] > 90 and box["h%"] > 90


def test_a_wide_page_forced_upright_is_still_whole(qapp, wide_page, tmp_path):
    """Portrait asked for on purpose: it must fit, not be cut off."""
    out = str(tmp_path / "upright.pdf")
    printer = pdf_printer(out)
    assert send(wide_page, printer, scale_mode="fit", orientation="portrait")
    box, sheet = ink_box(out)
    assert sheet[1] > sheet[0], "the sheet turned when it was told not to"
    assert box["w%"] > 90, "the page does not reach across the sheet"
    assert box["h%"] < 80, "a wide page should not fill a tall sheet"


def test_a_sheet_that_will_not_turn_turns_the_page_instead(qapp, wide_page,
                                                           tmp_path,
                                                           monkeypatch):
    """A driver that refuses landscape must not print the page small.

    This is the fault as it reached the paper: the sheet stayed upright, and
    because an orientation had been asked for the page was not turned either.
    """
    monkeypatch.setattr(PDFPrinter, "turn_sheet",
                        staticmethod(lambda printer, wanted: False))
    out = str(tmp_path / "stubborn.pdf")
    printer = pdf_printer(out)                       # stays upright
    assert send(wide_page, printer, scale_mode="fit", orientation="landscape")

    box, sheet = ink_box(out)
    assert sheet[1] > sheet[0], "the sheet was supposed to stay upright"
    assert box["w%"] > 90 and box["h%"] > 90, \
        "the page came out %.0f%% x %.0f%% of the sheet" % (box["w%"],
                                                            box["h%"])
