# -*- coding: utf-8 -*-
"""
Saving a file that is not on drive C:.

Save wrote the new version into the Windows temporary folder, on C:, and then
moved it over the original. Windows does not move a file from one drive to
another, so every file on D: or on a USB stick failed to save, every time:

    report.pdf could not be written over.
    [WinError 17] The system cannot move the file to a different disk drive

and the message went on to blame another program for holding the file open.
Measured with the program's own save on D: and on a USB stick: rotation on
disk 0 before, 90 after. The other drive is stood in for here by a move that
is refused between folders, as Windows refuses it between drives.

Save As to the open file, named with other capitals ("REPORT.PDF" for
"report.pdf"), was taken for a different file and failed with "cannot remove
file ... Permission denied".

Design & development: Jaafer Sabah
"""
import glob
import os
import tempfile

import fitz
import pytest

from core import pdf_operations
from core.pdf_operations import PDFDocument


@pytest.fixture
def a_pdf(tmp_path):
    folder = tmp_path / "stick"
    folder.mkdir()
    doc = fitz.open()
    for i in range(3):
        doc.new_page(width=595, height=842).insert_text(
            (80, 120), "PAGE %d" % (i + 1), fontsize=40)
    path = str(folder / "report.pdf")
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def other_drive(monkeypatch):
    """Every folder its own drive: a move between two folders is refused."""
    real_replace = os.replace
    refused = []

    def replace(src, dst, *a, **k):
        if os.path.dirname(os.path.abspath(src)) != \
                os.path.dirname(os.path.abspath(dst)):
            refused.append((src, dst))
            raise OSError(None, "The system cannot move the file to a "
                          "different disk drive", src, 17, dst)
        return real_replace(src, dst, *a, **k)

    monkeypatch.setattr(os, "replace", replace)
    return refused


def rotation_on_disk(path):
    with fitz.open(path) as f:
        return f[0].rotation


def leftovers(path):
    folder = os.path.dirname(path)
    return sorted(set(os.listdir(folder)) - {os.path.basename(path)})


# ======================================================== the reported fault
def test_a_file_on_another_drive_saves(a_pdf, other_drive):
    doc = PDFDocument(a_pdf)
    try:
        doc.rotate_pages([0], 90)
        doc.save()                               # raised WinError 17
        assert doc.is_modified is False
        assert doc._rescue_path is None
    finally:
        doc.close()
    assert rotation_on_disk(a_pdf) == 90


def test_it_saves_again_and_again(a_pdf, other_drive):
    doc = PDFDocument(a_pdf)
    try:
        for angle in (90, 180, 270):
            doc.rotate_pages([0], 90)
            doc.save()
            assert rotation_on_disk(a_pdf) == angle
    finally:
        doc.close()


def test_the_new_version_is_written_beside_the_file(a_pdf, monkeypatch):
    made = []
    real_mkstemp = tempfile.mkstemp

    def mkstemp(*a, **k):
        fd, path = real_mkstemp(*a, **k)
        made.append(path)
        return fd, path

    monkeypatch.setattr(tempfile, "mkstemp", mkstemp)
    doc = PDFDocument(a_pdf)
    try:
        doc.rotate_pages([0], 90)
        doc.save()
    finally:
        doc.close()
    assert made and all(os.path.dirname(p) == os.path.dirname(a_pdf)
                        for p in made), made


def test_nothing_is_left_in_the_folder(a_pdf, other_drive):
    in_temp = set(glob.glob(os.path.join(tempfile.gettempdir(), "*.pdf")))
    doc = PDFDocument(a_pdf)
    try:
        doc.rotate_pages([0], 90)
        doc.save()
    finally:
        doc.close()
    assert leftovers(a_pdf) == []
    assert set(glob.glob(os.path.join(tempfile.gettempdir(), "*.pdf"))) \
        - in_temp == set()


# ================================== a folder that cannot take the new version
def test_a_folder_that_cannot_be_written_to_still_saves(a_pdf, other_drive,
                                                        monkeypatch):
    """The new version then has to go to the temporary folder, on another
    drive, and is copied over the original rather than moved."""
    real_mkstemp = tempfile.mkstemp

    def mkstemp(*a, **k):
        if k.get("dir"):
            raise PermissionError(13, "Access is denied", k["dir"])
        return real_mkstemp(*a, **k)

    monkeypatch.setattr(tempfile, "mkstemp", mkstemp)
    in_temp = set(glob.glob(os.path.join(tempfile.gettempdir(), "*.pdf")))
    doc = PDFDocument(a_pdf)
    try:
        doc.rotate_pages([0], 90)
        doc.save()
        assert other_drive, "the move between drives was not even tried"
        assert doc.is_modified is False
    finally:
        doc.close()
    assert rotation_on_disk(a_pdf) == 90
    assert set(glob.glob(os.path.join(tempfile.gettempdir(), "*.pdf"))) \
        - in_temp == set()


def test_any_other_refusal_still_keeps_the_work(a_pdf):
    """Held open by another program: nothing is copied over, the work stays."""
    doc = PDFDocument(a_pdf)
    try:
        doc.rotate_pages([0], 90)
        with open(a_pdf, "rb+"):
            with pytest.raises(RuntimeError) as raised:
                doc.save()
        assert "Nothing has been lost" in str(raised.value)
        assert doc.is_modified is True
        assert doc.page_count == 3
        assert os.path.exists(doc._rescue_path)
        doc.save()
        assert doc._rescue_path is None
    finally:
        doc.close()
    assert rotation_on_disk(a_pdf) == 90
    assert leftovers(a_pdf) == []


# ======================================================= other capitals
def test_save_as_the_same_file_in_other_capitals(a_pdf):
    doc = PDFDocument(a_pdf)
    try:
        doc.rotate_pages([0], 90)
        doc.save(os.path.join(os.path.dirname(a_pdf), "REPORT.PDF"))
        assert doc.is_modified is False
    finally:
        doc.close()
    assert rotation_on_disk(a_pdf) == 90
    assert leftovers(a_pdf) == []
