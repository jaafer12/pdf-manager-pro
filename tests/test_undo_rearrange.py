# -*- coding: utf-8 -*-
"""
Undoing a visit to the Rearrange window.

Everything that window did came back as one list of page numbers, and that
list was journalled as a reorder. A reorder records an order and nothing else,
so it can describe a shuffle but not a deletion: a page that is gone cannot be
selected back into the document, because undo would need its bytes and a
reorder keeps none.

Handed a short list all the same, undo did one of two things. Usually it raised

    IndexError: list assignment index out of range

from core/history.py, so Ctrl+Z simply failed. When the page deleted happened
to be the last one, it raised nothing and did nothing -- the page stayed gone,
and undo looked like it had worked.

Deletions are now journalled as deletions, which do keep the bytes, and
everything done in one visit goes on as a single step so one press of undo
takes the whole visit back.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import Qt, QElapsedTimer
from PyQt6.QtWidgets import QDialog

from core.history import (CombinedEdit, DeletePages, History, ReorderPages,
                          RotatePages)
from core.pdf_operations import PDFDocument


@pytest.fixture
def five_pages(tmp_path):
    doc = fitz.open()
    for i in range(5):
        doc.new_page(width=595, height=842).insert_text(
            (80, 120), "PAGE %d" % (i + 1), fontsize=60)
    path = str(tmp_path / "five.pdf")
    doc.save(path)
    doc.close()
    return path


def pages_of(doc):
    return [doc.doc[i].get_text().strip() for i in range(doc.page_count)]


def turns_of(doc):
    return [doc.doc[i].rotation for i in range(doc.page_count)]


# ================================================== the journal on its own
def test_a_reorder_must_be_a_permutation():
    """The list that caused this is refused where it is made, not at undo."""
    with pytest.raises(ValueError):
        ReorderPages([0, 2, 3, 4], 5)          # page 2 deleted
    with pytest.raises(ValueError):
        ReorderPages([0, 1, 2, 3], 5)          # the last page deleted


def test_a_real_permutation_is_still_accepted():
    operation = ReorderPages([1, 2, 3, 4, 0], 5)
    assert operation.new_order == [1, 2, 3, 4, 0]


def test_several_edits_undo_as_one(five_pages):
    doc = PDFDocument(five_pages)
    try:
        before = pages_of(doc)
        doc.push_combined([DeletePages([1]), ReorderPages([3, 0, 1, 2], 4)])
        assert pages_of(doc) == ["PAGE 5", "PAGE 1", "PAGE 3", "PAGE 4"]
        doc.history.undo(doc.doc)
        assert pages_of(doc) == before, "one undo did not take it all back"
    finally:
        doc.close()


def test_and_redo_puts_them_all_back(five_pages):
    doc = PDFDocument(five_pages)
    try:
        doc.push_combined([DeletePages([1]), ReorderPages([3, 0, 1, 2], 4)])
        after = pages_of(doc)
        doc.history.undo(doc.doc)
        doc.history.redo(doc.doc)
        assert pages_of(doc) == after
    finally:
        doc.close()


def test_the_pieces_are_undone_in_the_right_order(five_pages):
    """Later operations were applied to what the earlier ones left behind."""
    doc = PDFDocument(five_pages)
    try:
        before = pages_of(doc)
        doc.push_combined([DeletePages([0]),
                           ReorderPages([3, 2, 1, 0], 4),
                           RotatePages([0], 90)])
        assert turns_of(doc)[0] == 90
        doc.history.undo(doc.doc)
        assert pages_of(doc) == before
        assert turns_of(doc) == [0, 0, 0, 0, 0]
    finally:
        doc.close()


def test_an_empty_combination_is_not_journalled(five_pages):
    doc = PDFDocument(five_pages)
    try:
        doc.push_combined([])
        assert doc.can_undo is False
        assert doc.is_modified is False
    finally:
        doc.close()


# ============================================== through the window itself
def settle(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


def open_in_window(qapp, window, path):
    window.open_file(path)
    for _ in range(400):
        qapp.processEvents()
        tab = window._current_tab
        if tab and tab.pdf_doc and \
                tab.thumbnail_view.count() >= tab.pdf_doc.page_count:
            break
    settle(qapp, 400)
    return window._current_tab


def rearrange_with(qapp, window, edit, monkeypatch):
    from ui.rearrange_dialog import RearrangeDialog

    def stand_in(self):
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.show()
        settle(qapp, 900)
        edit(self)
        settle(qapp, 400)
        return QDialog.DialogCode.Accepted.value

    monkeypatch.setattr(RearrangeDialog, "exec", stand_in)
    window.show_rearrange_dialog()
    settle(qapp, 1300)


def delete_row(row):
    def edit(dialog):
        dialog.list_widget.setCurrentRow(row)
        dialog._delete_selected()
    return edit


@pytest.mark.parametrize("row,label", [(0, "the first page"),
                                       (2, "a middle page"),
                                       (4, "the last page")])
def test_undo_brings_a_deleted_page_back(qapp, fresh_window, five_pages,
                                         monkeypatch, row, label):
    """With the last page it used to fail silently, which is the worse half."""
    window = fresh_window
    open_in_window(qapp, window, five_pages)
    before = [window.pdf_doc.doc[i].get_text().strip()
              for i in range(window.pdf_doc.page_count)]

    rearrange_with(qapp, window, delete_row(row), monkeypatch)
    assert window.pdf_doc.page_count == len(before) - 1
    assert window.pdf_doc.can_undo is True, "there is nothing to undo"

    window.undo()
    settle(qapp, 900)
    after = [window.pdf_doc.doc[i].get_text().strip()
             for i in range(window.pdf_doc.page_count)]
    assert after == before, "deleting %s could not be undone" % label


def test_one_undo_takes_back_a_delete_and_a_move_together(qapp, fresh_window,
                                                          five_pages,
                                                          monkeypatch):
    window = fresh_window
    open_in_window(qapp, window, five_pages)
    before = [window.pdf_doc.doc[i].get_text().strip()
              for i in range(window.pdf_doc.page_count)]

    def delete_then_move(dialog):
        dialog.list_widget.setCurrentRow(1)
        dialog._delete_selected()
        settle(qapp, 200)
        dialog.list_widget.setCurrentRow(0)
        dialog._move_right()

    rearrange_with(qapp, window, delete_then_move, monkeypatch)
    window.undo()
    settle(qapp, 900)
    after = [window.pdf_doc.doc[i].get_text().strip()
             for i in range(window.pdf_doc.page_count)]
    assert after == before, "one press left half the visit in place"


def test_the_thumbnails_follow_the_undo(qapp, fresh_window, five_pages,
                                        monkeypatch):
    window = fresh_window
    tab = open_in_window(qapp, window, five_pages)
    rearrange_with(qapp, window, delete_row(1), monkeypatch)
    window.undo()
    settle(qapp, 1200)
    assert tab.thumbnail_view.count() == window.pdf_doc.page_count
