# -*- coding: utf-8 -*-
"""
Asking for a paper size the driver does not list.

The paper list was whatever Windows said the printer takes. That is right for
a printer installed with its maker's driver and wrong for one installed with a
generic one: the EPSON AM-C550 on this machine -- an A3 machine -- is on the
Microsoft IPP Class Driver and reports fourteen sizes with no A3 among them.
Windows reports the same fourteen, so nothing was being dropped along the way;
A3 simply could not be asked for.

It can be set, though: that printer answers A3 with a printable area of
3437 x 4891 dots at 300 dpi, which is A3 less its margins. So the common sizes
a driver leaves out are added to the end of the list, marked as such, and
checked when chosen -- an HP PageWide P57750, an A4 machine, answers A3 with a
printable area 196 dots tall, and that is caught in the window.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer, QRect, QSizeF
from PyQt6.QtGui import QPageLayout, QPageSize
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo

from core import paper_sizes
from core.pdf_operations import PDFDocument


# ================================================== matching sizes by measure
def test_the_same_sheet_under_three_names():
    """A3 is called three different things by three printers here."""
    plain = QPageSize(QPageSize.PageSizeId.A3)
    spelled = QPageSize(QSizeF(297, 420), QPageSize.Unit.Millimeter,
                        "A3 297 x 420 mm")
    inches = QPageSize(QSizeF(11.69, 16.54), QPageSize.Unit.Inch,
                       "A3 (11.7 x 16.5 in)")
    assert paper_sizes.same_size(plain, spelled)
    assert paper_sizes.same_size(plain, inches)


def test_different_sheets_are_not_confused():
    a3 = QPageSize(QPageSize.PageSizeId.A3)
    a4 = QPageSize(QPageSize.PageSizeId.A4)
    tabloid = QPageSize(QPageSize.PageSizeId.Tabloid)
    assert paper_sizes.same_size(a3, a4) is False
    assert paper_sizes.same_size(a3, tabloid) is False, \
        "A3 and 11x17 are within 20 mm of each other but are not the same"


def test_a_millimetre_of_rounding_is_still_the_same_sheet():
    a3 = QPageSize(QPageSize.PageSizeId.A3)
    rounded = QPageSize(QSizeF(297.5, 419.2), QPageSize.Unit.Millimeter, "A3")
    assert paper_sizes.same_size(a3, rounded)


# ======================================================== what gets added
def test_a3_is_added_when_the_driver_forgets_it():
    listed = [QPageSize(QPageSize.PageSizeId.A4),
              QPageSize(QPageSize.PageSizeId.Letter)]
    added = [s.name() for s in paper_sizes.missing_sizes(listed)]
    assert "A3" in added


def test_nothing_is_added_twice():
    listed = [QPageSize(QPageSize.PageSizeId.A4)]
    added = paper_sizes.missing_sizes(listed)
    assert not any(paper_sizes.same_size(s, listed[0]) for s in added), \
        "a size the printer already offers was offered again"
    names = [s.name() for s in added]
    assert len(names) == len(set(names))


def test_a_size_spelled_differently_is_still_recognised():
    """The reason names cannot be compared."""
    listed = [QPageSize(QSizeF(297, 420), QPageSize.Unit.Millimeter,
                        "A3 297 x 420 mm")]
    added = paper_sizes.missing_sizes(listed)
    assert not any(paper_sizes.same_size(s, listed[0]) for s in added), \
        "A3 was added to a printer that already has it under another name"


def test_a_printer_that_lists_everything_gets_nothing_added():
    listed = [QPageSize(i) for i in paper_sizes.COMMON_SIZE_IDS]
    assert paper_sizes.missing_sizes(listed) == []


def test_a_printer_that_lists_nothing_gets_the_common_sizes():
    added = paper_sizes.missing_sizes([])
    assert len(added) == len(paper_sizes.COMMON_SIZE_IDS)
    assert "A3" in [s.name() for s in added]


def test_no_driver_is_loaded_to_work_this_out():
    """It has to be arithmetic: loading one costs up to the best part of a
    minute on a sleeping network printer, and this runs while the window opens.
    """
    import time
    listed = [QPageSize(QPageSize.PageSizeId.A4)]
    start = time.perf_counter()
    for _ in range(200):
        paper_sizes.missing_sizes(listed)
    assert (time.perf_counter() - start) < 1.0


# ============================================== is there room to print on it
def _layout_with(size, margins_mm):
    from PyQt6.QtCore import QMarginsF
    layout = QPageLayout(size, QPageLayout.Orientation.Portrait,
                         QMarginsF(*margins_mm), QPageLayout.Unit.Millimeter)
    return layout


def test_a_sheet_the_printer_can_hold_is_usable():
    a3 = QPageSize(QPageSize.PageSizeId.A3)
    layout = _layout_with(a3, (5, 5, 5, 5))
    assert paper_sizes.printable_area_is_usable(layout, 300, a3) is True


def test_margins_larger_than_the_paper_are_caught():
    """What an A4 printer answers when it is asked for A3."""
    a3 = QPageSize(QPageSize.PageSizeId.A3)
    layout = _layout_with(a3, (5, 220, 5, 220))
    assert paper_sizes.printable_area_is_usable(layout, 300, a3) is False


def test_a_sliver_of_a_sheet_is_no_better_than_none():
    a3 = QPageSize(QPageSize.PageSizeId.A3)
    layout = _layout_with(a3, (5, 150, 5, 150))
    assert paper_sizes.printable_area_is_usable(layout, 300, a3) is False


# ============================================== the printers on this machine
def test_every_printer_here_ends_up_offering_a3_or_saying_why(qapp):
    """Read against the real drivers rather than a stand-in for them."""
    names = [p.printerName() for p in QPrinterInfo.availablePrinters()]
    if not names:
        pytest.skip("no printers installed")
    for name in names:
        info = QPrinterInfo.printerInfo(name)
        listed = info.supportedPageSizes()
        combined = list(listed) + paper_sizes.missing_sizes(listed)
        a3 = [s for s in combined
              if paper_sizes.same_size(s, QPageSize(QPageSize.PageSizeId.A3))]
        assert a3, "%s ends up with no way to ask for A3" % name


# ====================================================== the window itself
@pytest.fixture
def clean_session():
    from ui.print_state import reset_print_session
    reset_print_session()
    yield
    reset_print_session()


@pytest.fixture
def an_a3_pdf(tmp_path):
    doc = fitz.open()
    doc.new_page(width=842, height=1191)            # A3 in points
    path = str(tmp_path / "a3.pdf")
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
    for _ in range(120):
        qapp.processEvents()
    return doc, dialog


def settle(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


def a3_row(dialog):
    for i in range(dialog.combo_paper.count()):
        if dialog.combo_paper.itemText(i).lower().startswith("a3"):
            return i
    return None


def test_the_paper_list_always_has_an_a3_row(qapp, an_a3_pdf, clean_session):
    doc, dialog = open_dialog(qapp, an_a3_pdf)
    try:
        if dialog.printer_combo.count() == 0:
            pytest.skip("no printers installed")
        assert a3_row(dialog) is not None, \
            "%s offers no A3 row" % dialog.printer_combo.currentText()
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()


def test_an_added_size_says_it_came_from_us(qapp, an_a3_pdf, clean_session):
    """So nobody reads it as something the printer promised."""
    doc, dialog = open_dialog(qapp, an_a3_pdf)
    try:
        if dialog.printer_combo.count() == 0:
            pytest.skip("no printers installed")
        for i in range(dialog.combo_paper.count()):
            text = dialog.combo_paper.itemText(i)
            if i >= dialog._paper_from_driver:
                assert "not listed by this printer" in text
            else:
                assert "not listed by this printer" not in text
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()


def test_choosing_a3_reaches_the_printer_that_can_take_it(qapp, an_a3_pdf,
                                                          clean_session):
    with_a3 = [p.printerName() for p in QPrinterInfo.availablePrinters()
               if any(paper_sizes.same_size(s, QPageSize(QPageSize.PageSizeId.A3))
                      for s in p.supportedPageSizes())]
    if not with_a3:
        pytest.skip("no printer here lists A3")

    doc, dialog = open_dialog(qapp, an_a3_pdf)
    try:
        dialog.printer_combo.setCurrentIndex(
            dialog.printer_combo.findText(with_a3[0]))
        settle(qapp, 1200)
        row = a3_row(dialog)
        assert row is not None
        dialog.combo_paper.setCurrentIndex(row)
        settle(qapp, 900)

        width, height = dialog._current_paper_inches()
        assert 11.0 < width < 12.5, "the sheet is %.1f in wide" % width
        assert 16.0 < height < 17.0, "the sheet is %.1f in tall" % height
        assert dialog.note_paper.text() == ""
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()


def test_a_size_the_printer_cannot_hold_is_put_back(qapp, an_a3_pdf,
                                                    clean_session):
    """An A4 machine asked for A3: the window says so and the paper stays A4."""
    from PyQt6.QtCore import QMarginsF
    doc, dialog = open_dialog(qapp, an_a3_pdf)
    try:
        if dialog.printer_combo.count() == 0:
            pytest.skip("no printers installed")

        # Find one whose driver reports no room for the A3 it was given.
        chosen = None
        for i in range(dialog.printer_combo.count()):
            dialog.printer_combo.setCurrentIndex(i)
            settle(qapp, 900)
            row = a3_row(dialog)
            if row is None or row < dialog._paper_from_driver:
                continue
            before = dialog.combo_paper.currentText()
            dialog.combo_paper.setCurrentIndex(row)
            settle(qapp, 900)
            if dialog.note_paper.text():
                chosen = (dialog.printer_combo.itemText(i), before)
                break
        if chosen is None:
            pytest.skip("no printer here refuses A3")

        name, before = chosen
        # Either wording is a refusal: the driver said it would substitute
        # another sheet, or it reported no room to print on this one.
        said = dialog.note_paper.text()
        assert ("will not print on" in said or "no room to print" in said),             "%s refused A3 without saying why: %r" % (name, said)
        assert dialog.note_paper.isHidden() is False
        assert dialog.combo_paper.currentText() == before, \
            "%s was left on a sheet it cannot print" % name
        width, _ = dialog._current_paper_inches()
        assert width < 11.0, "%s kept the A3 it refused" % name
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()


def test_the_note_goes_away_once_a_good_size_is_chosen(qapp, an_a3_pdf,
                                                       clean_session):
    doc, dialog = open_dialog(qapp, an_a3_pdf)
    try:
        if dialog.printer_combo.count() == 0:
            pytest.skip("no printers installed")
        dialog._say_about_paper("something was wrong")
        assert dialog.note_paper.isHidden() is False
        dialog._apply_paper_size(0)
        settle(qapp, 400)
        assert dialog.note_paper.text() == ""
        assert dialog.note_paper.isHidden() is True
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()
