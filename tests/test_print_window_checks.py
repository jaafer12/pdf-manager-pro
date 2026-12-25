# -*- coding: utf-8 -*-
"""
Four faults found going through the print window, each measured first.

  * "Current page" printed page 1 whatever page was on screen: the window
    was never told which page that was. Page 4 of 6 showing -> page 1 out.
  * Two sides by hand, reverse order (the default), an odd number of
    sheets: the last sheet is the first fed back in, and nothing was sent
    for its empty back, so every back landed a sheet early -- page 2 on the
    back of page 3, page 4 on the back of page 5.
  * The same with several pages to a sheet and a half-full last sheet: the
    second pass was regrouped, 7 and 3 on one sheet, 4 alone on the next.
  * Landscape chosen in Page Setup was undone when printing, because the
    job follows the Auto / Portrait / Landscape buttons, which Page Setup
    never moved.

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer, QMarginsF
from PyQt6.QtGui import QPageLayout, QPageSize
from PyQt6.QtPrintSupport import QPrinter

from core import duplex


def settle(qapp, rounds=60):
    for _ in range(rounds):
        qapp.processEvents()


@pytest.fixture
def six_pages(tmp_path):
    doc = fitz.open()
    for i in range(6):
        doc.new_page().insert_text((72, 90), "PAGE %d" % (i + 1), fontsize=30)
    path = str(tmp_path / "six.pdf")
    doc.save(path)
    doc.close()
    return path


# ======================================================== current page
def test_current_page_is_the_page_on_screen(qapp, fresh_window, six_pages,
                                            monkeypatch):
    import ui.print_dialog as pd
    opened = []
    monkeypatch.setattr(pd.PrintDialog, "exec",
                        lambda self: opened.append(self) or 0)
    window = fresh_window
    window.open_file(six_pages)
    settle(qapp, 300)
    window.go_to_page(3)
    settle(qapp)
    assert window.page_counter_label.text() == "Page 4 / 6"

    window.show_print_dialog()
    dialog = opened[0]
    try:
        assert dialog.radio_current.text() == "Current page (4)"
        dialog.radio_current.setChecked(True)
        settle(qapp, 20)
        assert dialog.pages_to_print == [3], \
            "Current page would print page %s" % [p + 1 for p in dialog.pages_to_print]
    finally:
        dialog._wait_for_threads()
        dialog.close()


# ================================================= two sides by hand
def paper_after_both_passes(count, per_sheet, reverse):
    """Model the stack: which pages end up on each side of each sheet."""
    pages = list(range(count))
    fronts, backs = duplex.split_sides(pages, per_sheet)
    front_sheets = duplex.sheets_of(fronts, per_sheet)
    paper = [{"front": sheet, "back": []} for sheet in front_sheets]
    sent = duplex.backs_in_feed_order(backs, reverse, per_sheet,
                                      len(front_sheets))
    # The printer groups what it is sent in fixed runs, one run a sheet.
    runs = [sent[i:i + per_sheet] for i in range(0, len(sent), per_sheet)]
    # Reversed: the sheet printed last is the first one fed back in.
    order = (list(reversed(range(len(paper)))) if reverse
             else list(range(len(paper))))
    for sheet, run in zip(order, runs):
        paper[sheet]["back"] = [p for p in run if p is not None]
    return paper


def as_meant(count, per_sheet):
    sheets = duplex.sheets_of(list(range(count)), per_sheet)
    return [{"front": sheets[i],
             "back": sheets[i + 1] if i + 1 < len(sheets) else []}
            for i in range(0, len(sheets), 2)]


@pytest.mark.parametrize("count,per_sheet", [
    (4, 1), (5, 1), (7, 1), (1, 1), (3, 1),
    (7, 2), (5, 2), (8, 2), (9, 4), (17, 4), (10, 6), (20, 9)])
@pytest.mark.parametrize("reverse", [True, False])
def test_every_back_lands_on_its_own_sheet(count, per_sheet, reverse):
    assert paper_after_both_passes(count, per_sheet, reverse) == \
        as_meant(count, per_sheet)


def test_the_odd_sheet_gets_a_blank_back_first():
    fronts, backs = duplex.split_sides([0, 1, 2, 3, 4])
    assert duplex.backs_in_feed_order(backs, True, 1, 3) == [None, 3, 1]


def test_a_half_full_sheet_keeps_its_own_pages():
    fronts, backs = duplex.split_sides(list(range(7)), 2)
    assert duplex.backs_in_feed_order(backs, True, 2, 2) == [6, None, 2, 3]


def test_the_old_calls_are_unchanged():
    assert duplex.backs_in_feed_order([1, 3, 5], True) == [5, 3, 1]
    assert duplex.backs_in_feed_order([1, 3, 5], False) == [1, 3, 5]


# --------------------------------------- and the blank really goes out
def print_to_pdf(source, out, pages, per_sheet=1):
    from core.pdf_operations import PDFDocument
    from core.printer import PDFPrinter
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(out)
    layout = printer.pageLayout()
    layout.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    layout.setUnits(QPageLayout.Unit.Point)
    layout.setMargins(QMarginsF(0, 0, 0, 0))
    printer.setPageLayout(layout)
    doc = PDFDocument(source)
    try:
        return PDFPrinter(doc).print_document(
            printer=printer, page_numbers=pages, pages_per_sheet=per_sheet)
    finally:
        doc.close()


def test_a_blank_place_is_a_blank_sheet(qapp, tmp_path, six_pages):
    out = str(tmp_path / "backs.pdf")
    assert print_to_pdf(six_pages, out, [None, 3, 1]) is True
    with fitz.open(out) as printed:
        assert len(printed) == 3, "the blank sheet was not sent"
        images = [len(page.get_images()) for page in printed]
    assert images[0] == 0 and images[1] > 0 and images[2] > 0


def test_a_blank_place_on_a_shared_sheet(qapp, tmp_path, six_pages):
    out = str(tmp_path / "backs2.pdf")
    assert print_to_pdf(six_pages, out, [5, None, 1, 2], per_sheet=2) is True
    with fitz.open(out) as printed:
        assert len(printed) == 2
        images = [len(page.get_images()) for page in printed]
    assert images == [1, 2]


def test_nothing_but_blanks_prints_nothing(qapp, tmp_path, six_pages):
    assert print_to_pdf(six_pages, str(tmp_path / "none.pdf"), [None]) is False


# ========================================================= page setup
@pytest.fixture
def dialog(qapp, six_pages):
    import ui.print_dialog as pd
    from core.pdf_operations import PDFDocument
    pd.reset_print_session()
    doc = PDFDocument(six_pages)
    dlg = pd.PrintDialog(doc)
    dlg.show()
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 6000 and dlg.printer_combo.count() == 0:
        qapp.processEvents()
    settle(qapp, 100)
    if not dlg.printer_combo.count():
        dlg.close()
        pytest.skip("no printers installed")
    yield dlg
    dlg._wait_for_threads()
    dlg.close()
    doc.close()
    pd.reset_print_session()


def page_setup_answers(monkeypatch, orientation=None, size=None):
    """Page Setup as if a person chose these and pressed OK."""
    from PyQt6 import QtPrintSupport

    class Chosen(QtPrintSupport.QPageSetupDialog):
        def exec(self):
            if size is not None:
                self.printer().setPageSize(size)
            if orientation is not None:
                self.printer().setPageOrientation(orientation)
            return 1

    monkeypatch.setattr(QtPrintSupport, "QPageSetupDialog", Chosen)


def test_landscape_from_page_setup_is_kept(dialog, monkeypatch):
    assert dialog.radio_auto_orient.isChecked()
    page_setup_answers(monkeypatch, QPageLayout.Orientation.Landscape)
    dialog._open_setup()
    assert dialog.radio_landscape.isChecked(), \
        "the window stayed on Auto, and the job would go out upright"


def test_a_page_setup_that_changes_nothing_leaves_auto_alone(dialog,
                                                            monkeypatch):
    page_setup_answers(monkeypatch)
    dialog._open_setup()
    assert dialog.radio_auto_orient.isChecked()


def test_paper_from_page_setup_is_checked_and_remembered(qapp, dialog,
                                                         monkeypatch):
    from ui.print_state import remembered_paper
    ids = None
    for i in range(dialog.printer_combo.count()):
        dialog.printer_combo.setCurrentIndex(i)
        settle(qapp, 30)
        ids = [s.windowsId() for s in dialog._paper_sizes[:dialog._paper_from_driver]]
        if 11 in ids and 9 in ids:
            break
    else:
        pytest.skip("no printer lists both A4 and A5")
    dialog.combo_paper.setCurrentIndex(ids.index(9))
    page_setup_answers(monkeypatch, size=QPageSize(QPageSize.PageSizeId.A5))
    dialog._open_setup()
    assert dialog._paper_sizes[dialog.combo_paper.currentIndex()].windowsId() == 11
    kept = remembered_paper(dialog.printer_combo.currentText())
    assert kept is not None and round(kept[0]) == 148
