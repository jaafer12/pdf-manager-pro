# -*- coding: utf-8 -*-
"""
The sheet must follow the printer that is chosen.

Reported: with a photo printer as the Windows default, switching to an A4
printer printed the document into one corner of the sheet. The window opened on
the photo printer and took its postcard page size; picking the printer the
remembered settings belonged to left _on_printer_changed on its first line, so
the page size never followed, and an A4 printer was sent a 3.9 x 5.8 in page.

Design & development: Jaafer Sabah
"""
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtGui import QPageSize
from PyQt6.QtPrintSupport import QPrinterInfo

INCH = QPageSize.Unit.Inch


@pytest.fixture
def clean_session():
    from ui.print_state import reset_print_session
    reset_print_session()
    yield
    reset_print_session()


@pytest.fixture
def pdf_doc(sample_pdf):
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(sample_pdf)
    yield doc
    doc.close()


def open_dialog(qapp, doc):
    from ui.print_dialog import PrintDialog
    dialog = PrintDialog(doc)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 6000 and dialog.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(80):
        qapp.processEvents()
    return dialog


def sheet_width(dialog):
    return dialog.printer.pageLayout().pageSize().size(INCH).width()

# Reported: with a photo printer as the Windows default, switching to an A4
# printer printed the document into one corner of the sheet. The window opened
# on the photo printer and took its postcard page size; picking the printer the
# remembered settings belonged to left _on_printer_changed on its first line,
# so the page size never followed, and an A4 printer was sent a 3.9 x 5.8 in
# page.

def small_and_large_printers():
    """A printer whose paper is small, and one that does A4."""
    from PyQt6.QtPrintSupport import QPrinterInfo
    from PyQt6.QtGui import QPageSize
    small = large = None
    for info in QPrinterInfo.availablePrinters():
        size = info.defaultPageSize().size(QPageSize.Unit.Inch)
        if size.width() < 6 and small is None:
            small = info.printerName()
        elif size.width() >= 8 and large is None:
            large = info.printerName()
    return small, large


def test_the_sheet_follows_the_printer_that_is_chosen(qapp, pdf_doc,
                                                      clean_session):
    from PyQt6.QtGui import QPageSize
    small, large = small_and_large_printers()
    if not small or not large:
        pytest.skip("needs both a small-paper printer and an A4 one")

    dialog = open_dialog(qapp, pdf_doc)
    try:
        for name in (small, large, small, large):
            dialog.printer_combo.setCurrentIndex(
                dialog.printer_combo.findText(name))
            for _ in range(150):
                qapp.processEvents()
            chosen = dialog.printer.pageLayout().pageSize().size(
                QPageSize.Unit.Inch)
            expected = QPrinterInfo.printerInfo(name).defaultPageSize().size(
                QPageSize.Unit.Inch)
            assert abs(chosen.width() - expected.width()) < 0.2, (
                "%s was left holding a %.2f in sheet, not its own %.2f in"
                % (name, chosen.width(), expected.width()))
    finally:
        dialog._wait_for_threads()
        dialog.close()


def test_returning_to_the_remembered_printer_still_updates_the_paper(
        qapp, pdf_doc, clean_session):
    """The exact reported sequence, in the order it happened."""
    from PyQt6.QtGui import QPageSize
    import ui.print_dialog as pd

    small, large = small_and_large_printers()
    if not small or not large:
        pytest.skip("needs both a small-paper printer and an A4 one")

    first = open_dialog(qapp, pdf_doc)
    try:
        first.printer_combo.setCurrentIndex(first.printer_combo.findText(large))
        for _ in range(150):
            qapp.processEvents()
        first._save_session_settings()      # what a successful print does
        assert pd._SESSION_PRINT_SETTINGS["printer"] == large
    finally:
        first._wait_for_threads()
        first.close()

    second = open_dialog(qapp, pdf_doc)
    try:
        # The window opens on the small printer, the way it would if that were
        # the Windows default: the combo moves with its signal suppressed.
        second._loading_printers = True
        second.printer_combo.setCurrentIndex(
            second.printer_combo.findText(small))
        second._refresh_paper_sizes()
        second._loading_printers = False
        for _ in range(120):
            qapp.processEvents()
        assert second.printer.pageLayout().pageSize().size(
            QPageSize.Unit.Inch).width() < 6

        # Now the printer the settings belong to is chosen again.
        second.printer_combo.setCurrentIndex(
            second.printer_combo.findText(large))
        for _ in range(200):
            qapp.processEvents()

        width = second.printer.pageLayout().pageSize().size(
            QPageSize.Unit.Inch).width()
        assert width > 6, (
            "the A4 printer is holding a %.2f in sheet; a page that size "
            "prints into one corner of A4" % width)
    finally:
        second._wait_for_threads()
        second.close()


def test_the_preview_caption_agrees_with_the_printer(qapp, pdf_doc,
                                                     clean_session):
    """A caption still naming the old paper is how this went unnoticed."""
    small, large = small_and_large_printers()
    if not small or not large:
        pytest.skip("needs both a small-paper printer and an A4 one")

    dialog = open_dialog(qapp, pdf_doc)
    try:
        for name in (small, large):
            dialog.printer_combo.setCurrentIndex(
                dialog.printer_combo.findText(name))
            for _ in range(150):
                qapp.processEvents()
            # The box names the sheet the way the caption does, "A4 · 210 ×
            # 297 mm", without the driver's own "(8.2 x 11.7 in; ...)".
            expected = QPrinterInfo.printerInfo(name).defaultPageSize().name()
            expected = expected.split(" (")[0].split(" / ")[0].strip()
            assert expected in dialog.combo_paper.currentText(), (
                "paper box says %r for %s" % (dialog.combo_paper.currentText(),
                                              name))
    finally:
        dialog._wait_for_threads()
        dialog.close()
