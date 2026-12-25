# -*- coding: utf-8 -*-
"""
Asking for pages that are not there.

When the page numbers typed came to nothing, the print window put page one in
their place. Typing 99 on a five-page document printed page 1. So did 7-9, so
did a typing slip, and so did asking for the odd pages of page 2. The button
said Print, the preview showed a page, and a sheet nobody had asked for came
out -- once per copy.

Nothing now fills the gap: the job stays empty, the Print button goes quiet,
and the line under the preview says which of the reasons it was.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer

from core.pdf_operations import PDFDocument


@pytest.fixture
def clean_session():
    from ui.print_state import reset_print_session
    reset_print_session()
    yield
    reset_print_session()


def make(tmp_path, pages, name="doc.pdf"):
    doc = fitz.open()
    for i in range(pages):
        doc.new_page(width=595, height=842).insert_text(
            (80, 120), "P%d" % (i + 1), fontsize=60)
    path = str(tmp_path / name)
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


def close(dialog, doc):
    dialog._wait_for_threads()
    dialog.close()
    doc.close()


def choose(dialog, qapp, text):
    dialog.radio_pages.setChecked(True)
    dialog.line_pages.setText(text)
    for _ in range(20):
        qapp.processEvents()
    dialog._update_pages()


# ============================================ pages that are really there
def test_a_range_that_exists_is_printed(qapp, tmp_path, clean_session):
    doc, dialog = open_dialog(qapp, make(tmp_path, 5))
    try:
        choose(dialog, qapp, "2-3")
        assert dialog.pages_to_print == [1, 2]
        assert dialog.btn_print.isEnabled() is True
    finally:
        close(dialog, doc)


def test_separate_pages_are_printed(qapp, tmp_path, clean_session):
    doc, dialog = open_dialog(qapp, make(tmp_path, 5))
    try:
        choose(dialog, qapp, "1,4")
        assert dialog.pages_to_print == [0, 3]
    finally:
        close(dialog, doc)


# ========================================== pages that are not there
@pytest.mark.parametrize("typed", ["99", "7-9", "0", "abc", "2-1"])
def test_nothing_is_printed_in_place_of_pages_that_do_not_exist(
        qapp, tmp_path, clean_session, typed):
    """The reported fault: every one of these used to print page 1."""
    doc, dialog = open_dialog(qapp, make(tmp_path, 5))
    try:
        choose(dialog, qapp, typed)
        assert dialog.pages_to_print == [], \
            "%r printed pages %s" % (typed,
                                     [p + 1 for p in dialog.pages_to_print])
    finally:
        close(dialog, doc)


def test_the_button_goes_quiet(qapp, tmp_path, clean_session):
    doc, dialog = open_dialog(qapp, make(tmp_path, 5))
    try:
        choose(dialog, qapp, "99")
        assert dialog.btn_print.isEnabled() is False
        choose(dialog, qapp, "2")
        assert dialog.btn_print.isEnabled() is True
    finally:
        close(dialog, doc)


def test_it_says_which_document_it_is_talking_about(qapp, tmp_path,
                                                    clean_session):
    doc, dialog = open_dialog(qapp, make(tmp_path, 5))
    try:
        choose(dialog, qapp, "99")
        said = dialog.lbl_job_summary.text()
        assert "99" in said
        assert "5 pages" in said
    finally:
        close(dialog, doc)


def test_an_empty_box_asks_rather_than_complains(qapp, tmp_path,
                                                 clean_session):
    doc, dialog = open_dialog(qapp, make(tmp_path, 5))
    try:
        choose(dialog, qapp, "")
        assert dialog.pages_to_print == []
        assert "Type which pages" in dialog.lbl_job_summary.text()
    finally:
        close(dialog, doc)


# ===================================================== odd and even
def test_the_odd_pages_of_an_even_page_are_none(qapp, tmp_path,
                                                clean_session):
    doc, dialog = open_dialog(qapp, make(tmp_path, 5))
    try:
        choose(dialog, qapp, "2")
        dialog.combo_odd_even.setCurrentIndex(1)        # odd pages only
        for _ in range(20):
            qapp.processEvents()
        dialog._update_pages()
        assert dialog.pages_to_print == [], "page 2 was printed as an odd page"
        assert "no odd pages" in dialog.lbl_job_summary.text()
        assert dialog.btn_print.isEnabled() is False
    finally:
        close(dialog, doc)


def test_a_one_page_document_has_no_even_pages(qapp, tmp_path, clean_session):
    doc, dialog = open_dialog(qapp, make(tmp_path, 1, "one.pdf"))
    try:
        dialog.radio_all.setChecked(True)
        dialog.combo_odd_even.setCurrentIndex(2)        # even pages only
        for _ in range(20):
            qapp.processEvents()
        dialog._update_pages()
        assert dialog.pages_to_print == []
        assert dialog.btn_print.isEnabled() is False
    finally:
        close(dialog, doc)


def test_odd_and_even_still_mean_what_they_say(qapp, tmp_path, clean_session):
    doc, dialog = open_dialog(qapp, make(tmp_path, 6))
    try:
        dialog.radio_all.setChecked(True)
        dialog.combo_odd_even.setCurrentIndex(1)
        for _ in range(20):
            qapp.processEvents()
        dialog._update_pages()
        assert [p + 1 for p in dialog.pages_to_print] == [1, 3, 5]

        dialog.combo_odd_even.setCurrentIndex(2)
        for _ in range(20):
            qapp.processEvents()
        dialog._update_pages()
        assert [p + 1 for p in dialog.pages_to_print] == [2, 4, 6]
    finally:
        close(dialog, doc)


# ======================================================== pressing it anyway
def test_printing_with_nothing_chosen_does_not_start_a_job(
        qapp, tmp_path, clean_session, monkeypatch):
    doc, dialog = open_dialog(qapp, make(tmp_path, 5))
    sent = []
    try:
        from core.printer import PDFPrinter
        monkeypatch.setattr(PDFPrinter, "print_document",
                            lambda self, **kw: sent.append(kw) or True)
        choose(dialog, qapp, "99")
        dialog._print_document()
        assert sent == [], "a job was sent with no pages in it"
    finally:
        close(dialog, doc)
