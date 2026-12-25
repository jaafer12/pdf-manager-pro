# -*- coding: utf-8 -*-
"""
Multiple pages to a sheet starts with Page order: Vertical.

It started on Horizontal, the first entry in the list, so every job with
several pages to a sheet needed the order changing by hand first. Vertical
-- down the first column, then the next -- is now where it starts: in a new
print window, after Reset, and on the sheet that is printed. A choice made
by hand is still remembered for the next window.

Design & development: Jaafer Sabah
"""
import pytest
from PyQt6.QtCore import QElapsedTimer


@pytest.fixture
def pdf_doc(sample_pdf):
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(sample_pdf)
    yield doc
    doc.close()


@pytest.fixture
def clean_session():
    from ui.print_state import reset_print_session
    reset_print_session()
    yield
    reset_print_session()


def open_dialog(qapp, pdf_doc):
    from ui.print_dialog import PrintDialog
    dialog = PrintDialog(pdf_doc)
    # By the clock: 300 turns of the loop passed, on a busy machine, before
    # Windows had named the printers, and nothing had been restored yet.
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 10000 and not dialog.printer_combo.count():
        qapp.processEvents()
    for _ in range(30):
        qapp.processEvents()
    return dialog


def test_a_new_print_window_starts_on_vertical(qapp, pdf_doc, clean_session):
    dialog = open_dialog(qapp, pdf_doc)
    try:
        dialog.btn_multi_tab.setChecked(True)
        qapp.processEvents()
        assert dialog.combo_direction.currentText() == "Vertical"
    finally:
        dialog._wait_for_threads()
        dialog.close()


def test_reset_goes_back_to_vertical(qapp, pdf_doc, clean_session):
    dialog = open_dialog(qapp, pdf_doc)
    try:
        dialog.combo_direction.setCurrentText("Horizontal")
        dialog._reset_controls_to_defaults()
        assert dialog.combo_direction.currentText() == "Vertical"
    finally:
        dialog._wait_for_threads()
        dialog.close()


def test_the_job_is_laid_out_vertically(qapp, pdf_doc, clean_session,
                                        monkeypatch):
    from core.printer import PDFPrinter
    sent = []
    monkeypatch.setattr(PDFPrinter, "print_document",
                        lambda self, **kw: sent.append(kw) or True)
    dialog = open_dialog(qapp, pdf_doc)
    if not dialog.printer_combo.count():
        dialog.close()
        pytest.skip("no printers installed")
    try:
        dialog.btn_multi_tab.setChecked(True)
        dialog.combo_pps.setCurrentText("4")
        qapp.processEvents()
        dialog._print_document()
        assert sent, "no job was sent"
        assert sent[0]["pages_per_sheet"] == 4
        assert sent[0]["layout_direction"] == "vertical"
    finally:
        dialog._wait_for_threads()
        dialog.close()


def test_a_choice_made_by_hand_is_still_remembered(qapp, pdf_doc,
                                                   clean_session):
    first = open_dialog(qapp, pdf_doc)
    if not first.printer_combo.count():
        first.close()
        pytest.skip("no printers installed")
    first.combo_direction.setCurrentText("Horizontal")
    first._save_session_settings()
    first._wait_for_threads()
    first.close()
    second = open_dialog(qapp, pdf_doc)
    try:
        assert second.combo_direction.currentText() == "Horizontal"
    finally:
        second._wait_for_threads()
        second.close()
