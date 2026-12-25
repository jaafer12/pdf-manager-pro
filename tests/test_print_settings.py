# -*- coding: utf-8 -*-
"""
Print settings entered by hand must survive reopening the dialog, and must be
dropped when the user switches to a different printer.
"""
import pytest


@pytest.fixture
def pdf_doc(sample_pdf):
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(sample_pdf)
    yield doc
    doc.close()


def open_dialog(qapp, pdf_doc):
    """Build a print dialog and wait for its printer list to populate."""
    from ui.print_dialog import PrintDialog
    dialog = PrintDialog(pdf_doc)
    # By the clock: a count of turns runs out on a busy machine before
    # Windows has named the printers.
    from PyQt6.QtCore import QElapsedTimer
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 10000 and not dialog.printer_combo.count():
        qapp.processEvents()
    for _ in range(30):
        qapp.processEvents()
    return dialog


@pytest.fixture
def clean_session():
    import ui.print_dialog as pd
    pd.reset_print_session()
    yield pd
    pd.reset_print_session()


def test_settings_survive_reopening(qapp, pdf_doc, clean_session):
    first = open_dialog(qapp, pdf_doc)
    if not first.printer_combo.count():
        pytest.skip("no printers installed")

    first.spin_copies.setValue(7)      # checked separately: it must NOT persist
    first.chk_grayscale.setChecked(True)
    first.btn_multi_tab.setChecked(True)   # checked separately: must NOT persist
    first.combo_pps.setCurrentText("4")
    first.combo_direction.setCurrentText("Horizontal")   # not the default
    first.chk_page_border.setChecked(False)
    first.radio_landscape.setChecked(True)
    first.combo_duplex.setCurrentIndex(2)
    first.radio_custom.setChecked(True)
    first.spin_scale.setValue(85)
    printer = first.printer_combo.currentText()
    qapp.processEvents()

    first._save_session_settings()      # what a successful print does
    first._wait_for_threads()
    first.close()

    second = open_dialog(qapp, pdf_doc)
    try:
        assert second.printer_combo.currentText() == printer
        assert second.chk_grayscale.isChecked() is True
        # Multiple deliberately does not carry over; see test_print_output.
        # What it was set to is remembered for when it is chosen again.
        assert second.btn_multi_tab.isChecked() is False
        assert second.combo_pps.currentText() == "4"
        assert second.combo_direction.currentText() == "Horizontal"
        assert second.chk_page_border.isChecked() is False
        assert second.radio_landscape.isChecked() is True
        assert second.combo_duplex.currentIndex() == 2
        assert second.radio_custom.isChecked() is True
        assert second.spin_scale.value() == 85
        assert second.spin_scale.isEnabled() is True
    finally:
        second._wait_for_threads()
        second.close()


def test_switching_printer_resets_settings(qapp, pdf_doc, clean_session):
    dialog = open_dialog(qapp, pdf_doc)
    names = [dialog.printer_combo.itemText(i)
             for i in range(dialog.printer_combo.count())]
    if len(names) < 2:
        dialog._wait_for_threads()
        dialog.close()
        pytest.skip("needs at least two printers")

    dialog.spin_copies.setValue(5)
    dialog.chk_grayscale.setChecked(True)
    dialog.combo_duplex.setCurrentIndex(2)
    dialog.radio_landscape.setChecked(True)
    dialog._save_session_settings()
    qapp.processEvents()

    other = next(n for n in names if n != dialog.printer_combo.currentText())
    dialog.printer_combo.setCurrentText(other)
    qapp.processEvents()

    # Colour and sides start as the new printer's own preferences have them
    # (7.10); before, they were forced to colour and one side.
    from core import printer_settings
    prefs = printer_settings.describe(printer_settings.read_devmode(other))
    sides = {"none": 0, "long": 1, "short": 2}.get(prefs.get("duplex"), 0)
    try:
        assert dialog.spin_copies.value() == 1
        assert dialog.chk_grayscale.isChecked() is bool(prefs.get("grayscale", False))
        assert dialog.combo_duplex.currentIndex() == sides
        assert dialog.radio_auto_orient.isChecked() is True
        assert dialog.radio_fit.isChecked() is True
        assert clean_session._SESSION_PRINT_SETTINGS["values"] is None
    finally:
        dialog._wait_for_threads()
        dialog.close()


def test_page_range_from_another_document_is_discarded(qapp, pdf_doc, clean_session):
    """A range like 40-50 cannot apply to a one-page file and must not stick."""
    first = open_dialog(qapp, pdf_doc)
    if not first.printer_combo.count():
        pytest.skip("no printers installed")
    first.radio_pages.setChecked(True)
    first.line_pages.setText("40-50")
    first._save_session_settings()
    first._wait_for_threads()
    first.close()

    second = open_dialog(qapp, pdf_doc)
    try:
        assert second.radio_all.isChecked() is True
        assert second.line_pages.text() == ""
    finally:
        second._wait_for_threads()
        second.close()


# ---------------------------------------------------------------- copies
# Every setting above describes how to print and holds good for any document.
# The number of copies describes one job, so it is the one thing that does not
# carry over: printing thirty of one file then opening another used to leave
# the thirty in place, and a quick click on Print sent thirty of that too.

def test_the_copy_count_does_not_follow_the_next_file(qapp, pdf_doc,
                                                      clean_session):
    first = open_dialog(qapp, pdf_doc)
    if not first.printer_combo.count():
        pytest.skip("no printers installed")

    first.spin_copies.setValue(30)
    first.chk_grayscale.setChecked(True)
    first._save_session_settings()
    first._wait_for_threads()
    first.close()

    second = open_dialog(qapp, pdf_doc)
    try:
        assert second.spin_copies.value() == 1,             "thirty copies followed the job into the next file"
        # and the settings that should persist still do
        assert second.chk_grayscale.isChecked() is True
    finally:
        second._wait_for_threads()
        second.close()


def test_the_copy_count_is_never_written_down(qapp, pdf_doc, clean_session):
    dialog = open_dialog(qapp, pdf_doc)
    try:
        dialog.spin_copies.setValue(12)
        assert "copies" not in dialog._capture_session_settings()
    finally:
        dialog._wait_for_threads()
        dialog.close()


def test_the_driver_can_still_set_the_copy_count(qapp, pdf_doc, clean_session):
    """Asking the printer's own sheet for 5 copies must still work."""
    dialog = open_dialog(qapp, pdf_doc)
    try:
        dialog._apply_printer_settings({"copies": 5})
        assert dialog.spin_copies.value() == 5
    finally:
        dialog._wait_for_threads()
        dialog.close()


def test_a_reset_puts_the_copy_count_back_to_one(qapp, pdf_doc, clean_session):
    dialog = open_dialog(qapp, pdf_doc)
    try:
        dialog.spin_copies.setValue(9)
        dialog._reset_controls_to_defaults()
        qapp.processEvents()
        assert dialog.spin_copies.value() == 1
    finally:
        dialog._wait_for_threads()
        dialog.close()
