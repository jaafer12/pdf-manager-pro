# -*- coding: utf-8 -*-
"""
Closing when the save fails, and searching a document with unsaved changes.

Closing a tab with unsaved changes asks whether to save. Answer Save while the
file is held open by another program and the save fails -- and the tab closed
anyway. 6.9 made a failed save keep the document alive and put a copy of the
work aside; the close then threw both away:

    edited, not saved     : 4 pages, modified = True
    the save said         : Failed to save the File: ...
    the tab is still open : False
    the rescue copy       : (gone)
    on disk               : 5 pages (the edit had 4)

Closing the program did the same. And the search read the file on disk, so
with page 2 deleted and not yet saved, "PAGE 5" was reported on page 5 while
it sat on page 4.

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import QMessageBox


@pytest.fixture
def five_pages(tmp_path):
    doc = fitz.open()
    for i in range(5):
        doc.new_page().insert_text((80, 120), "PAGE %d" % (i + 1), fontsize=40)
    path = str(tmp_path / "held.pdf")
    doc.save(path)
    doc.close()
    return path


def settle(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


@pytest.fixture
def answers(monkeypatch):
    """Yes to deleting pages, Save to closing, and quiet about failures."""
    said = []

    def question(*args, **kwargs):
        text = args[2] if len(args) > 2 else ""
        if "delete" in text.lower():
            return QMessageBox.StandardButton.Yes
        return QMessageBox.StandardButton.Save

    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    for name in ("critical", "warning", "information"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(
            lambda *a, **k: said.append(a[2] if len(a) > 2 else "")))
    return said


def edited(qapp, window, path):
    window.open_file(path)
    settle(qapp, 1200)
    window.delete_pages([1])
    settle(qapp, 300)
    assert window.pdf_doc.page_count == 4 and window.pdf_doc.is_modified


def holds(window, doc):
    return any(getattr(window.tab_widget.widget(i), "pdf_doc", None) is doc
               for i in range(window.tab_widget.count()))


# ================================================ closing when saving fails
def test_a_tab_stays_open_when_its_save_fails(qapp, fresh_window, five_pages,
                                              answers):
    window = fresh_window
    edited(qapp, window, five_pages)
    doc = window.pdf_doc
    holder = open(five_pages, "rb+")
    try:
        window._close_tab(window.tab_widget.currentIndex())
        settle(qapp, 300)
    finally:
        holder.close()

    assert answers, "the failed save was not reported"
    assert holds(window, doc), "the tab closed and took the unsaved pages"
    assert doc.page_count == 4 and doc.is_modified
    assert doc._rescue_path and os.path.exists(doc._rescue_path), \
        "the copy of the work was deleted"


def test_the_program_stays_open_when_the_save_fails(qapp, fresh_window,
                                                    five_pages, answers):
    window = fresh_window
    edited(qapp, window, five_pages)
    doc = window.pdf_doc
    event = QCloseEvent()
    holder = open(five_pages, "rb+")
    try:
        window.closeEvent(event)
        settle(qapp, 300)
    finally:
        holder.close()

    assert not event.isAccepted(), "the program went on closing"
    assert holds(window, doc)
    assert doc.is_modified


def test_a_tab_whose_save_works_still_closes(qapp, fresh_window, five_pages,
                                             answers):
    """The ordinary case must not be held up by the new check."""
    window = fresh_window
    edited(qapp, window, five_pages)
    doc = window.pdf_doc
    window._close_tab(window.tab_widget.currentIndex())
    settle(qapp, 300)
    assert not holds(window, doc)
    reopened = fitz.open(five_pages)
    try:
        assert reopened.page_count == 4, "the save did not reach the file"
    finally:
        reopened.close()


# ============================================================ the search
def search(qapp, window, term):
    window.show_find_bar()
    bar = window._current_tab.search_bar
    bar.input.setText(term)
    bar.run_search()
    settle(qapp, 1200)
    return sorted({hit.page + 1 for hit in bar._hits})


def test_the_search_sees_an_unsaved_deletion(qapp, fresh_window, five_pages,
                                             answers):
    window = fresh_window
    edited(qapp, window, five_pages)
    assert search(qapp, window, "PAGE 5") == [4], \
        "the search is reading the file on disk, not the screen"
    assert search(qapp, window, "PAGE 2") == [], \
        "a deleted page was found"


def test_an_open_search_follows_the_next_edit(qapp, fresh_window, five_pages,
                                              answers):
    window = fresh_window
    window.open_file(five_pages)
    settle(qapp, 1200)
    assert search(qapp, window, "PAGE 5") == [5]

    window.delete_pages([0])            # the search bar is still open
    settle(qapp, 1500)
    bar = window._current_tab.search_bar
    assert sorted({hit.page + 1 for hit in bar._hits}) == [4], \
        "the results still point at where the page used to be"


def test_a_saved_document_is_searched_from_its_file(qapp, fresh_window,
                                                    five_pages, answers,
                                                    monkeypatch):
    """No copy is made when the file is already what is on screen."""
    window = fresh_window
    window.open_file(five_pages)
    settle(qapp, 1200)
    copies = []
    real = type(window.pdf_doc).snapshot
    monkeypatch.setattr(type(window.pdf_doc), "snapshot",
                        lambda self: copies.append(1) or real(self))
    assert search(qapp, window, "PAGE 3") == [3]
    assert copies == []
