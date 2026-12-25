# -*- coding: utf-8 -*-
"""
Sidebar navigation must never look like it closed the open document.

Visiting Home or Recent Files switches the view only; the document stays open,
the window title keeps naming it, and the sidebar offers a way back.
"""
import os


def open_doc(qapp, window, path):
    window.open_file(path)
    for _ in range(120):
        qapp.processEvents()
    return window


# ------------------------------------------------------------- the reported bug
def test_recent_files_does_not_close_the_document(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    assert window.pdf_doc is not None

    window._on_sidebar_navigate("recent")
    qapp.processEvents()

    # The document must still be open and still be the current file.
    assert window.pdf_doc is not None
    assert window.pdf_doc.page_count == 5
    assert os.path.basename(window.current_file) == os.path.basename(multipage_pdf)


def test_recent_files_keeps_the_window_title(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    title_before = window.windowTitle()
    assert os.path.basename(multipage_pdf) in title_before

    window._on_sidebar_navigate("recent")
    qapp.processEvents()

    assert window.windowTitle() == title_before


def test_home_keeps_the_document_open(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window._on_sidebar_navigate("home")
    qapp.processEvents()
    assert window.pdf_doc is not None
    assert os.path.basename(multipage_pdf) in window.windowTitle()


# ------------------------------------------------------------- the way back
def test_document_entry_appears_when_a_file_is_open(qapp, fresh_window, multipage_pdf):
    window = fresh_window
    entry = window.sidebar._nav_buttons["document"]
    assert entry.isVisible() is False        # nothing open yet

    open_doc(qapp, window, multipage_pdf)
    assert entry.isVisible() is True
    # The rail is narrow, so the label may be elided; the tooltip carries the
    # full name and is what the test should rely on.
    assert entry.toolTip() == os.path.basename(multipage_pdf)
    assert entry.text().strip() not in ("", "Document")


def test_document_entry_returns_to_the_viewer(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)

    window._on_sidebar_navigate("recent")
    qapp.processEvents()
    assert window.stack.currentIndex() == 0      # home screen

    window._on_sidebar_navigate("document")
    qapp.processEvents()
    assert window.stack.currentIndex() == 1      # back on the document
    assert window.pdf_doc.page_count == 5


def test_recent_selects_itself_not_home(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window._on_sidebar_navigate("recent")
    qapp.processEvents()
    assert window.sidebar._nav_buttons["recent"].isChecked() is True
    assert window.sidebar._nav_buttons["home"].isChecked() is False


# ------------------------------------------------------------- closing for real
def test_closing_the_file_hides_the_document_entry(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    assert window.sidebar._nav_buttons["document"].isVisible() is True

    window.close_file(confirm=False)
    for _ in range(30):
        qapp.processEvents()

    assert window.pdf_doc is None
    assert window.sidebar._nav_buttons["document"].isVisible() is False
    assert window.windowTitle() == "PDF Manager Pro"


def test_title_resets_only_when_nothing_is_open(qapp, fresh_window, multipage_pdf):
    window = open_doc(qapp, fresh_window, multipage_pdf)
    window.close_file(confirm=False)
    for _ in range(30):
        qapp.processEvents()
    window.show_home()
    assert window.windowTitle() == "PDF Manager Pro"
