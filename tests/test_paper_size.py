# -*- coding: utf-8 -*-
"""
The print sheet must be the printer's own paper, not an assumed Letter.

The preview used to draw a hard-coded 816x1056 sheet, so an A4 or A3 printer
previewed the wrong shape and the size caption was simply wrong.
"""
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtGui import QPageSize
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo


@pytest.fixture
def print_dialog(qapp, sample_pdf):
    from core.pdf_operations import PDFDocument
    from ui.print_dialog import PrintDialog

    doc = PDFDocument(sample_pdf)
    dialog = PrintDialog(doc)

    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 6000 and dialog.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(60):
        qapp.processEvents()

    yield qapp, dialog
    dialog._wait_for_threads()
    dialog.close()
    doc.close()


def printers():
    return QPrinterInfo.availablePrinters()


needs_printer = pytest.mark.skipif(not printers(), reason="no printers installed")


# ------------------------------------------------------------------ defaults
@needs_printer
def test_paper_matches_the_selected_printer(print_dialog):
    """Every printer's own default paper must be the one that is used."""
    qapp, dialog = print_dialog
    mismatches = []
    for i in range(dialog.printer_combo.count()):
        name = dialog.printer_combo.itemText(i)
        dialog.printer_combo.setCurrentIndex(i)
        for _ in range(40):
            qapp.processEvents()

        info = QPrinterInfo.printerInfo(name)
        if info is None or info.isNull():
            continue
        expected = info.defaultPageSize().size(QPageSize.Unit.Point)
        got_w, got_h = dialog._current_paper_inches()
        if (abs(expected.width() - got_w * 72) > 3
                or abs(expected.height() - got_h * 72) > 3):
            mismatches.append(
                f"{name}: expected {expected.width():.0f}x{expected.height():.0f}pt, "
                f"got {got_w * 72:.0f}x{got_h * 72:.0f}pt")
    assert not mismatches, "paper did not follow the printer:\n" + "\n".join(mismatches)


@needs_printer
def test_paper_is_never_the_old_hardcoded_letter(print_dialog):
    """816x1056 px was the hard-coded sheet; nothing should produce it blindly."""
    qapp, dialog = print_dialog
    a4_printers = [
        dialog.printer_combo.itemText(i)
        for i in range(dialog.printer_combo.count())
        if (lambda info: info is not None and not info.isNull()
            and abs(info.defaultPageSize().size(QPageSize.Unit.Point).width() - 595) < 3)(
                QPrinterInfo.printerInfo(dialog.printer_combo.itemText(i)))
    ]
    if not a4_printers:
        pytest.skip("no A4 printer available")

    dialog.printer_combo.setCurrentText(a4_printers[0])
    for _ in range(40):
        qapp.processEvents()
    w, h = dialog._current_paper_inches()
    assert abs(w - 8.5) > 0.1 or abs(h - 11.0) > 0.1, \
        "an A4 printer still reports a Letter sheet"


@needs_printer
def test_paper_picker_is_populated(print_dialog):
    qapp, dialog = print_dialog
    assert dialog.combo_paper.count() > 0
    assert dialog.combo_paper.currentIndex() >= 0


@needs_printer
def test_choosing_another_paper_changes_the_sheet(print_dialog):
    qapp, dialog = print_dialog
    if dialog.combo_paper.count() < 2:
        pytest.skip("printer offers only one paper size")

    before = dialog._current_paper_inches()
    for index in range(dialog.combo_paper.count()):
        dialog.combo_paper.setCurrentIndex(index)
        for _ in range(20):
            qapp.processEvents()
        if dialog._current_paper_inches() != before:
            return
    pytest.fail("no paper choice changed the sheet size")


@needs_printer
def test_size_caption_names_the_paper(print_dialog):
    qapp, dialog = print_dialog
    dialog.update_preview()
    for _ in range(20):
        qapp.processEvents()
    caption = dialog.lbl_doc_size.text()
    # Named the way a sheet is named, "A4 · 210 × 297 mm · Portrait": in
    # millimetres, with the short name first.
    assert " mm" in caption, caption
    assert "Portrait" in caption or "Landscape" in caption, caption
    name = dialog._current_paper_name()
    if name:
        assert caption.startswith(name.split()[0]), \
            f"caption {caption!r} does not start with {name!r}"


# --------------------------------------------------------------- robustness
def test_falls_back_when_the_printer_says_nothing(qapp, sample_pdf, monkeypatch):
    """With no usable printer the sheet must still have a sane size."""
    from core.pdf_operations import PDFDocument
    from ui.print_dialog import PrintDialog

    doc = PDFDocument(sample_pdf)
    dialog = PrintDialog(doc)
    try:
        monkeypatch.setattr(dialog, "printer", None)
        w, h = dialog._current_paper_inches()
        assert w > 0 and h > 0
        assert dialog._current_paper_name() == ""
    finally:
        dialog._wait_for_threads()
        dialog.close()
        doc.close()


@needs_printer
def test_page_size_survives_a_printer_switch(print_dialog):
    """setPageLayout() fails when old margins do not fit the new sheet."""
    qapp, dialog = print_dialog
    names = [dialog.printer_combo.itemText(i)
             for i in range(dialog.printer_combo.count())]
    if len(names) < 2:
        pytest.skip("needs two printers")

    sizes = []
    for name in names:
        dialog.printer_combo.setCurrentText(name)
        for _ in range(40):
            qapp.processEvents()
        sizes.append(dialog._current_paper_inches())

    # If every printer reported the same sheet, the size never actually moved.
    assert len(set(sizes)) > 1, \
        f"the sheet never changed across {len(names)} printers: {sizes[0]}"
