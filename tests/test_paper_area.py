# -*- coding: utf-8 -*-
"""
The area the page is drawn in is the area of the paper chosen.

On Windows the area a printer hands the painter lagged one paper behind the
paper itself. Measured through the print window, with nothing printed:

    Brother MFC-T4500DW   A3 chosen -> 206 x 293 mm to draw in (A4's)   small
                          A5 chosen -> 202 x 289 mm (A4's)              cut off
    EPSON AM-C550         A5 chosen -> 201 x 289 mm (A4's)              cut off

against 291 x 414 for A3 and 142 x 204 for A5, what the drivers report. The
paper was right, and so was the preview, which measures the paper; only the
printed page was the wrong size. Turning the sheet to landscape happened to
bring the area up to date, so upright pages were the ones affected.

These ask real printers, so they run only where one is installed; nothing is
printed -- no painter is begun on a printer.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtGui import QPageSize
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo

from core import win_paper
from core.pdf_operations import PDFDocument

A3 = QPageSize(QPageSize.PageSizeId.A3)
A4 = QPageSize(QPageSize.PageSizeId.A4)
A5 = QPageSize(QPageSize.PageSizeId.A5)
SIZES = {"a3": A3, "a4": A4, "a5": A5}
# Printers that really feed A3. The EPSON WF-C5890 is an A4 machine whose
# driver lists A3 and keeps the A3 number, yet only ever offers A4's area.
A3_MACHINES = ("Brother MFC-T4500DW",)


def listed(info, size):
    return any(abs(s.size(QPageSize.Unit.Millimeter).width()
                   - size.size(QPageSize.Unit.Millimeter).width()) < 2 and
               abs(s.size(QPageSize.Unit.Millimeter).height()
                   - size.size(QPageSize.Unit.Millimeter).height()) < 2
               for s in info.supportedPageSizes())


def printers_taking(*sizes):
    """Printers whose own driver lists these sizes and will print on them."""
    found = []
    for info in QPrinterInfo.availablePrinters():
        name = info.printerName()
        if all(listed(info, s) and win_paper.driver_keeps(name, s) is True
               for s in sizes):
            found.append(name)
    return found


def area_mm(printer):
    dpi = printer.resolution()
    return printer.width() / dpi * 25.4, printer.height() / dpi * 25.4


def assert_drawn_on(printer, size, label):
    """The area lies on the sheet, and is most of it: margins, no more."""
    paper = size.size(QPageSize.Unit.Millimeter)
    w, h = area_mm(printer)
    assert w <= paper.width() + 1 and h <= paper.height() + 1, \
        "%s: %.0f x %.0f mm to draw in on %.0f x %.0f paper -- cut off" % (
            label, w, h, paper.width(), paper.height())
    assert w >= paper.width() * 0.85 and h >= paper.height() * 0.85, \
        "%s: %.0f x %.0f mm to draw in on %.0f x %.0f paper -- small" % (
            label, w, h, paper.width(), paper.height())


# ====================================================== the printer object
def test_every_paper_brings_its_own_area(qapp):
    from core.printer import PDFPrinter
    names = printers_taking(A4, A5)
    if not names:
        pytest.skip("no printer here takes A4 and A5")
    for name in names:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPrinterName(name)
        order = [A4, A5, A4, A5]
        if name.startswith(A3_MACHINES) and name in printers_taking(A3):
            order = [A4, A3, A5, A4, A3]
        for size in order:
            assert PDFPrinter.set_paper(printer, size)
            assert_drawn_on(printer, size, "%s, %s" % (name, size.key()))


def test_a_paper_set_some_other_way_is_brought_up_to_date(qapp):
    """Page Setup sets the paper itself; the job brings the area up to date."""
    from core.printer import PDFPrinter
    names = printers_taking(A4, A5)
    if not names:
        pytest.skip("no printer here takes A4 and A5")
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setPrinterName(names[0])
    printer.setPageSize(A4)
    printer.setPageSize(A5)                  # the area is still A4's here
    PDFPrinter.refresh_area(printer)
    assert_drawn_on(printer, A5, names[0])


def test_the_job_brings_the_area_up_to_date_before_drawing(qapp, tmp_path,
                                                           monkeypatch):
    from core.printer import PDFPrinter
    path = str(tmp_path / "one.pdf")
    doc = fitz.open()
    doc.new_page(width=595, height=842)
    doc.save(path)
    doc.close()

    order = []
    real_refresh = PDFPrinter.refresh_area.__func__
    monkeypatch.setattr(PDFPrinter, "refresh_area", classmethod(
        lambda cls, p: (order.append("refresh"), real_refresh(cls, p))))
    real_turn = PDFPrinter.turn_sheet
    monkeypatch.setattr(PDFPrinter, "turn_sheet", staticmethod(
        lambda p, w: (order.append("turn"), real_turn(p, w))[1]))

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(tmp_path / "out.pdf"))
    pdf = PDFDocument(path)
    try:
        assert PDFPrinter(pdf).print_document(printer, [0])
    finally:
        pdf.close()
    assert order[:2] == ["refresh", "turn"]


# ====================================================== through the window
@pytest.fixture
def clean_session():
    from ui.print_state import reset_print_session
    reset_print_session()
    yield
    reset_print_session()


def settle(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


def test_the_paper_chosen_in_the_window_is_the_area_drawn_in(qapp, tmp_path,
                                                             clean_session):
    """The reported fault: A3 printed small, A5 cut off."""
    from ui.print_dialog import PrintDialog
    names = printers_taking(A4, A5)
    if not names:
        pytest.skip("no printer here takes A4 and A5")
    name = next((n for n in names if n.startswith(A3_MACHINES)), names[0])

    path = str(tmp_path / "one.pdf")
    doc = fitz.open()
    doc.new_page(width=595, height=842)
    doc.save(path)
    doc.close()
    pdf = PDFDocument(path)
    dialog = PrintDialog(pdf)
    try:
        clock = QElapsedTimer()
        clock.start()
        while clock.elapsed() < 20000 and dialog.printer_combo.count() == 0:
            qapp.processEvents()
        dialog.printer_combo.setCurrentIndex(dialog.printer_combo.findText(name))
        settle(qapp, 900)
        for key in ("a4", "a3", "a5", "a4", "a5"):
            index = next((i for i in range(dialog.combo_paper.count())
                          if dialog.combo_paper.itemText(i).lower()
                          .startswith(key)), None)
            if index is None or (key == "a3" and not name.startswith(A3_MACHINES)):
                continue
            dialog.combo_paper.setCurrentIndex(index)
            settle(qapp, 500)
            assert_drawn_on(dialog.printer, SIZES[key], "%s, %s" % (name, key))
    finally:
        dialog._wait_for_threads()
        dialog.close()
        pdf.close()
