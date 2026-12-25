# -*- coding: utf-8 -*-
"""
Password-protected files, and two tools that read the saved file instead of
the document on screen. Each fault measured first:

  * Save took the password off a locked file, without a word.
  * Extract Text, Compress, Split, Watermark, Merge, Convert and Protect all
    failed on a locked file that had been opened with its password:
    "document closed or encrypted".
  * Keeping the lock has a trap: after the search had taken its copy of the
    document, a save that kept the lock came out with every page blank.
  * Extract Text copied the text of a page deleted a moment before.
  * Convert turned deleted pages into pictures all the same.

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PyQt6.QtWidgets import QApplication, QMessageBox

from core import locked
from core.pdf_operations import (PDFDocument, compress_pdf, merge_pdfs,
                                 protect_pdf, split_pdf)

PASSWORD = "abc"
OWNER = "owner-only"


def make_pdf(path, pages=3, user=PASSWORD, owner=OWNER):
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 90), "PAGE %d" % (i + 1), fontsize=30)
    doc.set_toc([[1, "Start", 1]])
    if user is None:
        doc.save(path)
    else:
        doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw=user,
                 owner_pw=owner, permissions=fitz.PDF_PERM_PRINT)
    doc.close()
    return path


def on_disk(path, password=PASSWORD):
    """(still locked?, the text of each page) of a file as it now is."""
    with fitz.open(path) as f:
        is_locked = bool(f.needs_pass)
        if is_locked:
            assert f.authenticate(password), "its password no longer opens it"
        return is_locked, [f[i].get_text().strip() for i in range(len(f))]


@pytest.fixture
def locked_pdf(tmp_path):
    return make_pdf(str(tmp_path / "locked.pdf"))


@pytest.fixture
def opened(qapp, locked_pdf):
    doc = PDFDocument(locked_pdf, password=PASSWORD)
    yield doc
    doc.close()


# ============================================================ save keeps it
def test_save_keeps_the_password(opened, locked_pdf):
    opened.rotate_pages([0], 90)
    opened.save()
    assert on_disk(locked_pdf) == (True, ["PAGE 1", "PAGE 2", "PAGE 3"]), \
        "Save took the password off the file"
    with fitz.open(locked_pdf) as f:
        f.authenticate(PASSWORD)
        assert f[0].rotation == 90
        assert f.get_toc() == [[1, "Start", 1]]
    # and the document is still usable after it
    assert opened.page_count == 3
    assert not opened.get_page_thumbnail(1).isNull()


def test_the_owner_password_and_permissions_survive(opened, locked_pdf):
    opened.delete_pages([1])
    opened.save()
    with fitz.open(locked_pdf) as f:
        assert f.authenticate(OWNER) == 4
    with fitz.open(locked_pdf) as f:
        assert f.authenticate(PASSWORD) == 2
        assert f.permissions & fitz.PDF_PERM_PRINT
        assert not f.permissions & fitz.PDF_PERM_MODIFY


def test_opened_with_the_owner_password(locked_pdf):
    doc = PDFDocument(locked_pdf, password=OWNER)
    try:
        doc.rotate_pages([2], 180)
        doc.save()
    finally:
        doc.close()
    assert on_disk(locked_pdf) == (True, ["PAGE 1", "PAGE 2", "PAGE 3"])
    assert on_disk(locked_pdf, OWNER)[0]


def test_save_as_keeps_the_password(opened, tmp_path):
    copy = str(tmp_path / "copy.pdf")
    opened.delete_pages([0])
    opened.save(copy)
    assert on_disk(copy) == (True, ["PAGE 2", "PAGE 3"])
    # the tools follow it to its new name
    assert "PAGE 3" in compress_and_read(copy, tmp_path)


def test_saved_twice_in_a_row(opened, locked_pdf):
    opened.rotate_pages([0], 90)
    opened.save()
    opened.rotate_pages([1], 90)
    opened.save()
    assert on_disk(locked_pdf) == (True, ["PAGE 1", "PAGE 2", "PAGE 3"])


# ------------------------------------------------------------- the trap
def test_a_search_before_saving_does_not_blank_the_pages(opened, locked_pdf):
    """The search takes the document into memory; that used to cost the lock
    its key, and the next save came out with blank pages."""
    data = opened.snapshot()
    with fitz.open("pdf", data) as copy:
        assert [copy[i].get_text().strip() for i in range(len(copy))] == \
            ["PAGE 1", "PAGE 2", "PAGE 3"]
    opened.rotate_pages([1], 90)
    opened.save()
    assert on_disk(locked_pdf) == (True, ["PAGE 1", "PAGE 2", "PAGE 3"])


def test_asking_whether_it_needs_a_password_does_not_blank_it(opened,
                                                               locked_pdf):
    opened.doc.needs_pass           # MuPDF tries an empty password here
    opened.rotate_pages([1], 90)
    opened.save()
    assert on_disk(locked_pdf) == (True, ["PAGE 1", "PAGE 2", "PAGE 3"])


def test_a_save_that_would_come_out_blank_is_refused(locked_pdf, tmp_path):
    doc = fitz.open(locked_pdf)
    doc.authenticate(PASSWORD)
    lock = locked.lock_of(doc)
    doc.tobytes()                   # the trap itself, sprung on purpose
    out = str(tmp_path / "out.pdf")
    with pytest.raises(RuntimeError, match="password could not be kept"):
        locked.save(doc, out, lock, PASSWORD, garbage=4, deflate=True)
    doc.close()
    assert not os.path.exists(out), "a broken file was left behind"


def test_a_refused_save_leaves_the_file_and_the_work_alone(opened, locked_pdf,
                                                           monkeypatch):
    before = open(locked_pdf, "rb").read()
    monkeypatch.setattr(locked, "_check", lambda *a: "made to fail")
    opened.rotate_pages([0], 90)
    with pytest.raises(RuntimeError):
        opened.save()
    assert open(locked_pdf, "rb").read() == before
    assert opened.is_modified and opened.doc[0].rotation == 90


def test_a_file_without_a_password_is_saved_as_before(tmp_path):
    path = make_pdf(str(tmp_path / "plain.pdf"), user=None)
    doc = PDFDocument(path)
    try:
        doc.rotate_pages([0], 90)
        doc.snapshot()
        doc.save()
    finally:
        doc.close()
    assert on_disk(path) == (False, ["PAGE 1", "PAGE 2", "PAGE 3"])


# ======================================================= the tools use it
def compress_and_read(path, tmp_path):
    out = str(tmp_path / ("small-%s" % os.path.basename(path)))
    compress_pdf(path, out)
    return on_disk(out)[1]


def test_extract_text_of_a_locked_file(opened, locked_pdf):
    from core.text_extractor import extract_text_from_pages
    assert "PAGE 2" in extract_text_from_pages(locked_pdf)


def test_compress_keeps_it_locked(opened, locked_pdf, tmp_path):
    out = str(tmp_path / "small.pdf")
    compress_pdf(locked_pdf, out)
    assert on_disk(out) == (True, ["PAGE 1", "PAGE 2", "PAGE 3"])


def test_watermark_keeps_it_locked(opened, locked_pdf, tmp_path):
    from core.watermark import add_image_watermark
    from PyQt6.QtGui import QImage, QColor
    picture = str(tmp_path / "mark.png")
    image = QImage(40, 40, QImage.Format.Format_ARGB32)
    image.fill(QColor(200, 0, 0))
    image.save(picture)
    out = str(tmp_path / "marked.pdf")
    add_image_watermark(locked_pdf, out, picture)
    is_locked, texts = on_disk(out)
    assert is_locked and texts == ["PAGE 1", "PAGE 2", "PAGE 3"]
    with fitz.open(out) as f:
        f.authenticate(PASSWORD)
        assert all(f[i].get_images() for i in range(len(f)))


def test_split_merge_convert_and_protect(opened, locked_pdf, tmp_path):
    from core.converter import pdf_to_images
    pieces = split_pdf(locked_pdf, str(tmp_path / "split"))
    assert [on_disk(p)[1] for p in pieces] == [["PAGE 1"], ["PAGE 2"], ["PAGE 3"]]
    merged = str(tmp_path / "merged.pdf")
    merge_pdfs([locked_pdf, locked_pdf], merged)
    assert len(on_disk(merged)[1]) == 6
    images = pdf_to_images(locked_pdf, str(tmp_path / "img"), dpi=30)
    assert len(images) == 3 and all(os.path.getsize(p) for p in images)
    reprotected = str(tmp_path / "new.pdf")
    protect_pdf(locked_pdf, reprotected, "xyz")
    assert on_disk(reprotected, "xyz") == (True, ["PAGE 1", "PAGE 2", "PAGE 3"])


def test_the_previews_draw_a_locked_file(qapp, opened, locked_pdf):
    from ui.tool_parts import render_page
    image = render_page(locked_pdf, 1, 120)
    assert image is not None and not image.isNull()


def test_the_password_is_let_go_when_the_file_is_closed(locked_pdf, tmp_path):
    doc = PDFDocument(locked_pdf, password=PASSWORD)
    assert locked.password_for(locked_pdf) == PASSWORD
    doc.close()
    assert locked.password_for(locked_pdf) is None
    with pytest.raises(RuntimeError, match="protected with a password"):
        compress_pdf(locked_pdf, str(tmp_path / "x.pdf"))


def test_a_locked_file_never_opened_says_why(tmp_path):
    other = make_pdf(str(tmp_path / "other.pdf"))
    with pytest.raises(ValueError, match="protected with a password"):
        locked.open_pdf(other)


# ============================================ what is on screen, not on disk
@pytest.fixture
def three_pages(tmp_path):
    return make_pdf(str(tmp_path / "three.pdf"), user=None)


def settle(qapp, rounds=200):
    for _ in range(rounds):
        qapp.processEvents()


def test_extract_text_follows_the_screen(qapp, fresh_window, three_pages,
                                         monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.No))
    window = fresh_window
    window.open_file(three_pages)
    settle(qapp)
    window.pdf_doc.delete_pages([1])
    window.extract_text()
    copied = QApplication.clipboard().text()
    assert "PAGE 1" in copied and "PAGE 3" in copied
    assert "PAGE 2" not in copied, "the deleted page's text was copied"
    assert "--- Page 2 ---" in copied and "--- Page 3 ---" not in copied
    window.pdf_doc._is_modified = False


def test_convert_asks_before_using_an_old_file(qapp, fresh_window,
                                               three_pages, monkeypatch):
    import ui.convert_dialog as cd
    made = []
    monkeypatch.setattr(cd.ConvertDialog, "exec",
                        lambda self: made.append(self) or 0)
    window = fresh_window
    window.open_file(three_pages)
    settle(qapp)
    window.pdf_doc.delete_pages([1])

    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Cancel))
    window.show_convert_dialog()
    assert not made, "Convert opened on the file with the deleted page in it"

    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Save))
    window.show_convert_dialog()
    assert made and made[-1].paths() == [three_pages]
    assert on_disk(three_pages)[1] == ["PAGE 1", "PAGE 3"]
    for dialog in made:
        dialog._stop_threads()
        dialog.close()
