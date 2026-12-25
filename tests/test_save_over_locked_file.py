# -*- coding: utf-8 -*-
"""
Saving over a file another program is holding open.

Replacing the original means writing everything to a temporary file, closing
the document so Windows will let the original be moved aside, and then putting
the temporary file in its place. If that last step failed -- the file open in
another viewer, on a share, or read-only -- the document had already been
closed and the temporary file, which was the only copy of the work, was
deleted with it:

    save raised: [WinError 5] Access is denied
    page_count   : ValueError: document closed
    edit         : RuntimeError: document closed
    save as      : RuntimeError: document closed or encrypted

Everything done since the file was opened was gone, and there was no way back:
not Save, not Save As, not even reading the page count. The kept ".bak" is the
file as it was *before* editing, so it rescues nothing here.

Design & development: Jaafer Sabah
"""
import glob
import os
import tempfile

import fitz
import pytest

from core.pdf_operations import PDFDocument


@pytest.fixture
def a_pdf(tmp_path):
    doc = fitz.open()
    for i in range(3):
        doc.new_page(width=595, height=842).insert_text(
            (80, 120), "PAGE %d" % (i + 1), fontsize=40)
    path = str(tmp_path / "held.pdf")
    doc.save(path)
    doc.close()
    return path


class held_open:
    """Another program with the file open, as a PDF viewer keeps it."""

    def __init__(self, path):
        self.path = path

    def __enter__(self):
        self.handle = open(self.path, "rb+")
        return self

    def __exit__(self, *exc):
        self.handle.close()


def edited(path):
    doc = PDFDocument(path)
    doc.rotate_pages([0], 90)
    return doc


# ===================================================== the document survives
def test_the_save_fails_rather_than_pretending(a_pdf):
    doc = edited(a_pdf)
    try:
        with held_open(a_pdf):
            with pytest.raises(RuntimeError):
                doc.save()
    finally:
        doc.close()


def test_the_document_is_still_there_afterwards(a_pdf):
    """The reported fault: every one of these used to raise 'document closed'."""
    doc = edited(a_pdf)
    try:
        with held_open(a_pdf):
            with pytest.raises(RuntimeError):
                doc.save()
        assert doc.page_count == 3
        assert doc.get_page_text(0).strip() != ""
    finally:
        doc.close()


def test_the_edits_are_still_in_it(a_pdf):
    doc = edited(a_pdf)
    try:
        with held_open(a_pdf):
            with pytest.raises(RuntimeError):
                doc.save()
        assert doc.doc[0].rotation == 90, "the rotation done before saving is gone"
    finally:
        doc.close()


def test_it_can_still_be_edited(a_pdf):
    doc = edited(a_pdf)
    try:
        with held_open(a_pdf):
            with pytest.raises(RuntimeError):
                doc.save()
        doc.delete_pages([2])
        assert doc.page_count == 2
    finally:
        doc.close()


def test_it_can_still_be_saved_somewhere_else(a_pdf, tmp_path):
    """Save As is the way out when the original cannot be written over."""
    doc = edited(a_pdf)
    other = str(tmp_path / "rescued.pdf")
    try:
        with held_open(a_pdf):
            with pytest.raises(RuntimeError):
                doc.save()
            doc.save(other)
    finally:
        doc.close()

    written = fitz.open(other)
    try:
        assert written.page_count == 3
        assert written[0].rotation == 90
    finally:
        written.close()


def test_it_is_still_marked_unsaved(a_pdf):
    """Otherwise closing would throw the work away without asking."""
    doc = edited(a_pdf)
    try:
        with held_open(a_pdf):
            with pytest.raises(RuntimeError):
                doc.save()
        assert doc.is_modified is True
    finally:
        doc.close()


def test_the_original_on_disk_is_untouched(a_pdf):
    """A save that did not happen must not have half-happened either."""
    before = open(a_pdf, "rb").read()
    doc = edited(a_pdf)
    try:
        with held_open(a_pdf):
            with pytest.raises(RuntimeError):
                doc.save()
    finally:
        doc.close()
    assert open(a_pdf, "rb").read() == before


# ============================================================== trying again
def test_saving_again_works_once_the_file_is_let_go(a_pdf):
    doc = edited(a_pdf)
    try:
        with held_open(a_pdf):
            with pytest.raises(RuntimeError):
                doc.save()
        doc.save()                       # the other program has let go
        assert doc.is_modified is False
    finally:
        doc.close()

    written = fitz.open(a_pdf)
    try:
        assert written.page_count == 3
        assert written[0].rotation == 90
    finally:
        written.close()


def test_a_second_failure_does_not_pile_up_copies(a_pdf):
    """Each attempt keeps its own copy; only the newest one is worth keeping."""
    doc = edited(a_pdf)
    kept = []
    try:
        for _ in range(3):
            with held_open(a_pdf):
                with pytest.raises(RuntimeError):
                    doc.save()
            kept.append(doc._rescue_path)
        assert len(set(kept)) == 3, "the same copy was reused"
        assert not os.path.exists(kept[0])
        assert not os.path.exists(kept[1])
        assert os.path.exists(kept[2])
    finally:
        doc.close()


def test_the_copy_is_cleared_away_when_the_save_finally_lands(a_pdf):
    doc = edited(a_pdf)
    try:
        with held_open(a_pdf):
            with pytest.raises(RuntimeError):
                doc.save()
        left_behind = doc._rescue_path
        assert os.path.exists(left_behind)
        doc.save()
        assert doc._rescue_path is None
        assert not os.path.exists(left_behind)
    finally:
        doc.close()


def test_the_copy_is_cleared_away_on_closing(a_pdf):
    doc = edited(a_pdf)
    with held_open(a_pdf):
        with pytest.raises(RuntimeError):
            doc.save()
    left_behind = doc._rescue_path
    doc.close()
    assert not os.path.exists(left_behind)


def test_saving_elsewhere_also_clears_the_copy(a_pdf, tmp_path):
    doc = edited(a_pdf)
    try:
        with held_open(a_pdf):
            with pytest.raises(RuntimeError):
                doc.save()
            left_behind = doc._rescue_path
            doc.save(str(tmp_path / "elsewhere.pdf"))
        assert doc._rescue_path is None
        assert not os.path.exists(left_behind)
    finally:
        doc.close()


# ============================================ the ordinary save is unchanged
def test_an_ordinary_save_leaves_no_temporary_files(a_pdf):
    pattern = os.path.join(tempfile.gettempdir(), "tmp*.pdf")
    before = set(glob.glob(pattern))
    doc = edited(a_pdf)
    try:
        doc.save()
        assert doc.is_modified is False
        assert doc._rescue_path is None
    finally:
        doc.close()
    assert set(glob.glob(pattern)) - before == set()


def test_an_ordinary_save_reaches_the_file(a_pdf):
    doc = edited(a_pdf)
    try:
        doc.delete_pages([0])
        doc.save()
    finally:
        doc.close()
    written = fitz.open(a_pdf)
    try:
        assert written.page_count == 2
    finally:
        written.close()


def test_the_message_says_what_to_do(a_pdf):
    """It is read by someone in the middle of losing an afternoon's work."""
    doc = edited(a_pdf)
    try:
        with held_open(a_pdf):
            with pytest.raises(RuntimeError) as raised:
                doc.save()
        said = str(raised.value)
        assert "held.pdf" in said
        assert "Nothing has been lost" in said
        assert "press Save again" in said
        assert doc._rescue_path in said, "it does not say where the copy is"
    finally:
        doc.close()
