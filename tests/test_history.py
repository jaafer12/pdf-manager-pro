# -*- coding: utf-8 -*-
"""Undo/redo journal: every operation must round-trip exactly."""
import fitz
import pytest


def page_labels(doc):
    """The identifying text of each page, in order."""
    return [doc[i].get_text().strip() for i in range(doc.page_count)]


@pytest.fixture
def doc(multipage_pdf):
    from core.pdf_operations import PDFDocument
    d = PDFDocument(multipage_pdf)
    yield d
    d.close()


# ----------------------------------------------------------------- delete
def test_delete_then_undo_restores_pages_and_order(doc):
    before = page_labels(doc.doc)
    doc.delete_pages([1, 3])
    assert doc.page_count == 3
    assert doc.undo() is True
    assert doc.page_count == 5
    assert page_labels(doc.doc) == before


def test_delete_undo_redo(doc):
    doc.delete_pages([0])
    after_delete = page_labels(doc.doc)
    doc.undo()
    assert doc.page_count == 5
    assert doc.redo() is True
    assert doc.page_count == 4
    assert page_labels(doc.doc) == after_delete


def test_delete_restores_content_not_blank_pages(doc):
    doc.delete_pages([2])
    doc.undo()
    assert "Page number 3" in doc.doc[2].get_text()


# ----------------------------------------------------------------- rotate
def test_rotate_then_undo(doc):
    doc.rotate_pages([0, 1], 90)
    assert doc.doc[0].rotation == 90
    doc.undo()
    assert doc.doc[0].rotation == 0
    assert doc.doc[1].rotation == 0


def test_rotate_redo(doc):
    doc.rotate_pages([0], 180)
    doc.undo()
    doc.redo()
    assert doc.doc[0].rotation == 180


# ----------------------------------------------------------------- reorder
def test_reorder_then_undo_restores_original_order(doc):
    before = page_labels(doc.doc)
    doc.reorder_pages([4, 3, 2, 1, 0])
    assert page_labels(doc.doc) != before
    doc.undo()
    assert page_labels(doc.doc) == before


def test_reorder_undo_with_non_trivial_permutation(doc):
    before = page_labels(doc.doc)
    doc.reorder_pages([2, 0, 4, 1, 3])
    doc.undo()
    assert page_labels(doc.doc) == before


def test_reorder_redo(doc):
    doc.reorder_pages([1, 0, 2, 3, 4])
    after = page_labels(doc.doc)
    doc.undo()
    doc.redo()
    assert page_labels(doc.doc) == after


# ----------------------------------------------------------------- stacks
def test_undo_on_empty_history_returns_false(doc):
    assert doc.undo() is False


def test_redo_on_empty_history_returns_false(doc):
    assert doc.redo() is False


def test_new_edit_clears_the_redo_branch(doc):
    doc.rotate_pages([0], 90)
    doc.undo()
    assert doc.can_redo is True
    doc.rotate_pages([1], 90)          # a fresh edit
    assert doc.can_redo is False


def test_can_undo_flags_track_the_stack(doc):
    assert doc.can_undo is False
    doc.rotate_pages([0], 90)
    assert doc.can_undo is True
    assert doc.can_redo is False
    doc.undo()
    assert doc.can_undo is False
    assert doc.can_redo is True


def test_multiple_edits_unwind_in_reverse(doc):
    before = page_labels(doc.doc)
    doc.rotate_pages([0], 90)
    doc.delete_pages([4])
    doc.reorder_pages([1, 0, 2, 3])

    doc.undo()
    doc.undo()
    doc.undo()

    assert doc.page_count == 5
    assert page_labels(doc.doc) == before
    assert doc.doc[0].rotation == 0


def test_history_is_bounded(multipage_pdf):
    from core.history import History, RotatePages
    history = History(limit=5)
    with fitz.open(multipage_pdf) as d:
        for _ in range(12):
            history.push(RotatePages([0], 90), d)
        assert len(history._undo) == 5


# ----------------------------------------------------------------- efficiency
def test_undo_does_not_write_snapshot_files(doc, tmp_path, monkeypatch):
    """The old design wrote a full copy of the PDF per edit."""
    import tempfile
    calls = []
    real_mkstemp = tempfile.mkstemp

    def counting_mkstemp(*a, **k):
        calls.append(k.get("suffix", ""))
        return real_mkstemp(*a, **k)

    monkeypatch.setattr(tempfile, "mkstemp", counting_mkstemp)
    doc.rotate_pages([0], 90)
    doc.delete_pages([1])
    doc.reorder_pages([0, 1, 2, 3])
    doc.undo()
    doc.undo()
    doc.undo()
    assert calls == [], f"unexpected temp files created: {calls}"
