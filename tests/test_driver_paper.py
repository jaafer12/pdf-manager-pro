# -*- coding: utf-8 -*-
"""
Whether the printer will really use the paper it was given.

Choosing A3 left A4 coming out of the machine, with nothing anywhere saying
so. Setting a page size on a QPrinter records the size and lets Qt work out a
layout from its own tables; it does not ask the driver. Two of the printers
here answer differently when Windows is asked properly:

    HPA6A970 (HP PageWide Pro 452dw)  asked for A3 -> driver says A4
    HP PageWide Pro 577 MFP PCL-6     asked for A3 -> driver says Letter
    EPSON AM-C550 / Brother / Epson   asked for A3 -> driver says A3

and Qt reported A3 for all of them, right up to the moment the job was handed
over. DocumentProperties gives the driver's own answer before any paper moves,
and it is now what decides.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtGui import QPageSize
from PyQt6.QtPrintSupport import QPrinterInfo

from core import win_paper
from core.pdf_operations import PDFDocument

A3 = QPageSize(QPageSize.PageSizeId.A3)
A4 = QPageSize(QPageSize.PageSizeId.A4)
A5 = QPageSize(QPageSize.PageSizeId.A5)


# ==================================================== asking the driver
def test_the_paper_numbers_are_the_windows_ones():
    """Wrong numbers here would be answered confidently and wrongly."""
    assert win_paper.paper_number(A4) == 9
    assert win_paper.paper_number(A5) == 11
    assert win_paper.paper_number(A3) == 8
    assert win_paper.paper_number(QPageSize(QPageSize.PageSizeId.Letter)) == 1
    assert win_paper.paper_number(QPageSize(QPageSize.PageSizeId.Legal)) == 5


def test_an_unusual_size_has_no_number():
    from PyQt6.QtCore import QSizeF
    odd = QPageSize(QSizeF(123, 456), QPageSize.Unit.Millimeter, "Odd")
    assert win_paper.paper_number(odd) is None


def test_a_size_with_no_number_gives_no_verdict():
    from PyQt6.QtCore import QSizeF
    odd = QPageSize(QSizeF(123, 456), QPageSize.Unit.Millimeter, "Odd")
    assert win_paper.driver_keeps("anything", odd) is None


def test_a_printer_that_is_not_there_gives_no_verdict():
    assert win_paper.driver_keeps("", A4) is None
    assert win_paper.driver_keeps("No Such Printer At All", A4) is None


def test_every_printer_here_will_take_a4(qapp):
    names = [p.printerName() for p in QPrinterInfo.availablePrinters()]
    if not names:
        pytest.skip("no printers installed")
    for name in names:
        assert win_paper.driver_keeps(name, A4) is not False, name


def test_the_answer_is_asked_for_once(qapp):
    """Each question loads the driver and costs up to a tenth of a second."""
    cache = {}
    names = [p.printerName() for p in QPrinterInfo.availablePrinters()]
    if not names:
        pytest.skip("no printers installed")
    first = win_paper.driver_keeps(names[0], A3, cache)
    assert cache == {(names[0], 8): first}
    cache[(names[0], 8)] = "kept"          # if it asked again this would go
    assert win_paper.driver_keeps(names[0], A3, cache) == "kept"


def test_a_printer_that_substitutes_is_caught(qapp):
    """There is at least one such printer on this machine; find and check it."""
    swapping = [p.printerName() for p in QPrinterInfo.availablePrinters()
                if win_paper.driver_keeps(p.printerName(), A3) is False]
    if not swapping:
        pytest.skip("no printer here substitutes another paper for A3")
    for name in swapping:
        # Qt, asked the same thing, says yes -- which is the whole problem.
        from PyQt6.QtPrintSupport import QPrinter
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPrinterName(name)
        printer.setPageSize(A3)
        said = printer.pageLayout().pageSize().size(QPageSize.Unit.Millimeter)
        assert round(said.width()) == 297, \
            "%s: Qt no longer claims A3, so this test is out of date" % name


def test_forgetting_an_answer(qapp):
    names = [p.printerName() for p in QPrinterInfo.availablePrinters()]
    if not names:
        pytest.skip("no printers installed")
    win_paper.driver_keeps(names[0], A4)
    win_paper.forget(names[0])
    assert (names[0], 9) not in win_paper._ANSWERS
    win_paper.driver_keeps(names[0], A4)
    win_paper.forget()
    assert win_paper._ANSWERS == {}


# ================================================== through the window
@pytest.fixture
def clean_session():
    from ui.print_state import reset_print_session
    reset_print_session()
    yield
    reset_print_session()


@pytest.fixture
def a_page(tmp_path):
    doc = fitz.open()
    doc.new_page(width=595, height=842)
    path = str(tmp_path / "one.pdf")
    doc.save(path)
    doc.close()
    return path


def open_dialog(qapp, path):
    from ui.print_dialog import PrintDialog
    doc = PDFDocument(path)
    dialog = PrintDialog(doc)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 20000 and dialog.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(80):
        qapp.processEvents()
    return doc, dialog


def settle(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


def pick_paper(dialog, qapp, starts_with):
    for i in range(dialog.combo_paper.count()):
        if dialog.combo_paper.itemText(i).lower().startswith(starts_with):
            dialog.combo_paper.setCurrentIndex(i)
            settle(qapp, 700)
            return True
    return False


def test_a3_is_refused_on_a_printer_that_would_swap_it(qapp, a_page,
                                                       clean_session):
    """The reported fault: A3 chosen, A4 printed, nothing said."""
    swapping = [p.printerName() for p in QPrinterInfo.availablePrinters()
                if win_paper.driver_keeps(p.printerName(), A3) is False]
    if not swapping:
        pytest.skip("no printer here substitutes another paper for A3")

    doc, dialog = open_dialog(qapp, a_page)
    try:
        name = swapping[0]
        dialog.printer_combo.setCurrentIndex(dialog.printer_combo.findText(name))
        settle(qapp, 900)
        before = dialog.combo_paper.currentText()

        assert pick_paper(dialog, qapp, "a3"), "%s offers no A3 row" % name
        assert dialog.combo_paper.currentText() == before, \
            "the window kept a size the printer would not use"
        width, _ = dialog._current_paper_inches()
        assert width < 11.0
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()


def test_it_says_what_would_have_come_out_instead(qapp, a_page, clean_session):
    swapping = [p.printerName() for p in QPrinterInfo.availablePrinters()
                if win_paper.driver_keeps(p.printerName(), A3) is False]
    if not swapping:
        pytest.skip("no printer here substitutes another paper for A3")

    doc, dialog = open_dialog(qapp, a_page)
    try:
        dialog.printer_combo.setCurrentIndex(
            dialog.printer_combo.findText(swapping[0]))
        settle(qapp, 900)
        pick_paper(dialog, qapp, "a3")
        said = dialog.note_paper.text()
        assert "will not print on A3" in said
        assert "instead" in said
        assert dialog.note_paper.isHidden() is False
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()


def test_a3_is_kept_on_a_printer_that_will_take_it(qapp, a_page,
                                                   clean_session):
    keeping = [p.printerName() for p in QPrinterInfo.availablePrinters()
               if win_paper.driver_keeps(p.printerName(), A3) is True]
    if not keeping:
        pytest.skip("no printer here accepts A3")

    doc, dialog = open_dialog(qapp, a_page)
    try:
        dialog.printer_combo.setCurrentIndex(
            dialog.printer_combo.findText(keeping[0]))
        settle(qapp, 900)
        assert pick_paper(dialog, qapp, "a3")
        width, height = dialog._current_paper_inches()
        assert 11.0 < width < 12.5, "the sheet is %.1f in wide" % width
        assert 16.0 < height < 17.0
        assert dialog.note_paper.text() == ""
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()


def test_a5_is_kept_everywhere(qapp, a_page, clean_session):
    """A5 is offered by every driver here and refused by none of them."""
    doc, dialog = open_dialog(qapp, a_page)
    try:
        for i in range(dialog.printer_combo.count()):
            dialog.printer_combo.setCurrentIndex(i)
            settle(qapp, 700)
            name = dialog.printer_combo.itemText(i)
            if not pick_paper(dialog, qapp, "a5"):
                continue
            width, height = dialog._current_paper_inches()
            assert 5.5 < width < 6.2, "%s: A5 came out %.1f in wide" % (name,
                                                                        width)
            assert 8.0 < height < 8.6, "%s: A5 is %.1f in tall" % (name, height)
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()


def test_the_size_chosen_is_the_size_the_job_carries(qapp, a_page,
                                                     clean_session,
                                                     monkeypatch):
    """Nothing between the picker and the job may quietly change it."""
    from core.printer import PDFPrinter
    keeping = [p.printerName() for p in QPrinterInfo.availablePrinters()
               if win_paper.driver_keeps(p.printerName(), A3) is True]
    if not keeping:
        pytest.skip("no printer here accepts A3")

    carried = []
    monkeypatch.setattr(
        PDFPrinter, "print_document",
        lambda self, **kw: carried.append(
            kw["printer"].pageLayout().pageSize().size(
                QPageSize.Unit.Millimeter)) or True)

    doc, dialog = open_dialog(qapp, a_page)
    try:
        dialog.printer_combo.setCurrentIndex(
            dialog.printer_combo.findText(keeping[0]))
        settle(qapp, 900)
        assert pick_paper(dialog, qapp, "a3")
        dialog._print_document()
        settle(qapp, 400)
        assert carried, "no job was sent"
        assert round(carried[0].width()) == 297
        assert round(carried[0].height()) == 420
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()
