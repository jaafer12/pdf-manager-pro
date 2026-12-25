# -*- coding: utf-8 -*-
"""
Split, Compress, Protect and Watermark on a document with unsaved changes.

All four read the file from disk, so they silently worked on the old version.
With page 2 deleted and page 1 turned, not yet saved:

    on screen, not saved yet: 4 pages ['P1@90', 'P3@0', 'P4@0', 'P5@0']
    Compress           -> 5 pages ['P1@0', 'P2@0', 'P3@0', 'P4@0', 'P5@0']
    Protect            -> 5 pages ['P1@0', 'P2@0', 'P3@0', 'P4@0', 'P5@0']
    Watermark          -> 5 pages ['P1@0', 'P2@0', 'P3@0', 'P4@0', 'P5@0']
    Split (each page)  -> 5 files

They now ask to save the changes first. A temporary copy of the screen was
the alternative, and it was rejected: Compress and Protect refuse to write over
the file they read, and a copy would slip past that and let them overwrite the
original while it is open.

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtWidgets import QFileDialog, QMessageBox


@pytest.fixture
def five_pages(tmp_path):
    doc = fitz.open()
    for i in range(5):
        doc.new_page(width=595, height=842).insert_text(
            (80, 120), "PAGE %d" % (i + 1), fontsize=50)
    path = str(tmp_path / "report.pdf")
    doc.save(path)
    doc.close()
    return path


def settle(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


def edited(qapp, window, path):
    """Open, delete page 2, turn page 1 -- and do not save."""
    window.open_file(path)
    settle(qapp, 1200)
    window.delete_pages([1])
    settle(qapp, 300)
    window.rotate_pages([0], 90)
    settle(qapp, 300)
    assert window.pdf_doc.is_modified


def answer(monkeypatch, button):
    asked = []

    def question(*args, **kwargs):
        asked.append(args[2] if len(args) > 2 else "")
        return button
    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    return asked


def compress_into(monkeypatch, out):
    """Answer Compress's questions: the lossless level, then where to save.

    The result is shown in a message once the work, done on a thread of its
    own, is finished; that message answers itself.
    """
    from ui.compress_dialog import CompressDialog
    monkeypatch.setattr(CompressDialog, "exec", lambda self: (
        self.cards["lossless"].click(), 1)[-1])
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (out, "")))
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: None))


def compressed(qapp, window):
    """Wait for Compress to finish its work."""
    settle(qapp, 300)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 20000 and getattr(window, "_compress_worker", None):
        qapp.processEvents()


def pages_of(path):
    doc = fitz.open(path)
    try:
        return [(doc[i].get_text().strip(), doc[i].rotation)
                for i in range(doc.page_count)]
    finally:
        doc.close()


# ============================================================ saving first
def test_compress_includes_the_changes_once_saved(qapp, fresh_window,
                                                  five_pages, tmp_path,
                                                  monkeypatch):
    """The reported shape of it: the tool's output must match the screen."""
    window = fresh_window
    edited(qapp, window, five_pages)
    asked = answer(monkeypatch, QMessageBox.StandardButton.Save)
    out = str(tmp_path / "small.pdf")
    compress_into(monkeypatch, out)

    window.compress_file()
    compressed(qapp, window)

    assert asked, "the unsaved changes were not mentioned"
    assert "not been saved" in asked[0]
    result = pages_of(out)
    assert len(result) == 4, "the deleted page is back: %s" % result
    assert result[0] == ("PAGE 1", 90), "the turned page came out upright"
    assert "PAGE 2" not in [text for text, _ in result]
    assert window.pdf_doc.is_modified is False


def test_cancelling_leaves_everything_as_it_was(qapp, fresh_window,
                                               five_pages, tmp_path,
                                               monkeypatch):
    window = fresh_window
    before = open(five_pages, "rb").read()
    edited(qapp, window, five_pages)
    answer(monkeypatch, QMessageBox.StandardButton.Cancel)
    out = str(tmp_path / "small.pdf")
    compress_into(monkeypatch, out)

    window.compress_file()
    compressed(qapp, window)

    assert not os.path.exists(out), "the tool ran after Cancel"
    assert window.pdf_doc.is_modified is True, "the changes were saved anyway"
    assert open(five_pages, "rb").read() == before


def test_a_saved_document_is_not_asked_about(qapp, fresh_window, five_pages,
                                             tmp_path, monkeypatch):
    window = fresh_window
    window.open_file(five_pages)
    settle(qapp, 1200)
    asked = answer(monkeypatch, QMessageBox.StandardButton.Cancel)
    out = str(tmp_path / "small.pdf")
    compress_into(monkeypatch, out)

    window.compress_file()
    compressed(qapp, window)

    assert asked == [], "asked about changes there were none of"
    assert len(pages_of(out)) == 5


def test_a_save_that_fails_stops_the_tool(qapp, fresh_window, five_pages,
                                          tmp_path, monkeypatch):
    """The file held open by another program: the old file must not be used."""
    window = fresh_window
    edited(qapp, window, five_pages)
    answer(monkeypatch, QMessageBox.StandardButton.Save)
    monkeypatch.setattr(QMessageBox, "critical",
                        staticmethod(lambda *a, **k: None))
    out = str(tmp_path / "small.pdf")
    compress_into(monkeypatch, out)

    holder = open(five_pages, "rb+")
    try:
        window.compress_file()
        compressed(qapp, window)
    finally:
        holder.close()

    assert not os.path.exists(out), "the tool went on with the unsaved file"
    assert window.pdf_doc.is_modified is True


# ================================================== the other three tools
@pytest.mark.parametrize("opener,dialog_module,dialog_class", [
    ("show_split_dialog", "ui.split_dialog", "SplitDialog"),
    ("show_password_dialog", "ui.password_dialog", "PasswordDialog"),
    ("show_watermark_dialog", "ui.watermark_dialog", "WatermarkDialog"),
    ("show_page_numbers_dialog", "ui.page_numbers_dialog", "PageNumbersDialog"),
])
def test_every_tool_asks_before_it_opens(qapp, fresh_window, five_pages,
                                         monkeypatch, opener, dialog_module,
                                         dialog_class):
    import importlib
    window = fresh_window
    edited(qapp, window, five_pages)
    asked = answer(monkeypatch, QMessageBox.StandardButton.Cancel)
    module = importlib.import_module(dialog_module)
    opened = []
    monkeypatch.setattr(getattr(module, dialog_class), "exec",
                        lambda self: opened.append(self) or 0)

    getattr(window, opener)()
    settle(qapp, 200)

    assert asked, "%s did not mention the unsaved changes" % opener
    assert opened == [], "%s opened after Cancel" % opener


@pytest.mark.parametrize("opener,dialog_module,dialog_class", [
    ("show_split_dialog", "ui.split_dialog", "SplitDialog"),
    ("show_password_dialog", "ui.password_dialog", "PasswordDialog"),
    ("show_watermark_dialog", "ui.watermark_dialog", "WatermarkDialog"),
    ("show_page_numbers_dialog", "ui.page_numbers_dialog", "PageNumbersDialog"),
])
def test_every_tool_works_on_the_saved_changes(qapp, fresh_window, five_pages,
                                              monkeypatch, opener,
                                              dialog_module, dialog_class):
    import importlib
    window = fresh_window
    edited(qapp, window, five_pages)
    answer(monkeypatch, QMessageBox.StandardButton.Save)
    module = importlib.import_module(dialog_module)
    seen = []
    monkeypatch.setattr(getattr(module, dialog_class), "exec",
                        lambda self: seen.append(pages_of(self.pdf_path)) or 0)

    getattr(window, opener)()
    settle(qapp, 200)

    assert seen, "%s did not open" % opener
    assert len(seen[0]) == 4, "%s was handed %s" % (opener, seen[0])
    assert seen[0][0] == ("PAGE 1", 90)
