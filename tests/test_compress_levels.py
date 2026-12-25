# -*- coding: utf-8 -*-
"""
Compress makes scans smaller; Delete and Extract ask the right things.

Compress only tidied the file and squeezed its streams. The pictures are
where a scan's size is, and they were left alone: a 3.0 MB scanned file came
out at 3.0 MB, "Space Saved: 0.0%". Balanced (150 dpi) made it 1.8 MB and
Smallest (100 dpi) 0.4 MB. It also ran on the window's own thread, so the
window stopped answering for as long as it took.

Selecting every page and pressing Delete asked "Do you want to delete
Page/Pages: 1, 2, 3?" and only then refused, with "No All pages of the
document can be deleted." Extract Pages and Compress opened their save
dialog wherever the last dialog had been, with no name filled in.

Design & development: Jaafer Sabah
"""
import io
import os

import fitz
import pytest
from PIL import Image, ImageDraw
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtWidgets import QFileDialog, QMessageBox

from core.pdf_operations import COMPRESS_LEVELS, compress_pdf


@pytest.fixture
def scan(tmp_path):
    """Two A4 pages, each a 300 dpi photograph of a page."""
    path = str(tmp_path / "scan.pdf")
    doc = fitz.open()
    for n in range(2):
        image = Image.new("RGB", (2480, 3508), (245, 242, 235))
        draw = ImageDraw.Draw(image)
        for y in range(200, 3300, 60):
            draw.text((150, y), "Scanned line %d on page %d " % (y, n) * 4,
                      fill=(30, 30, 30))
        data = io.BytesIO()
        image.save(data, "JPEG", quality=92)
        page = doc.new_page(width=595, height=842)
        page.insert_image(page.rect, stream=data.getvalue())
    doc.save(path)
    doc.close()
    return path


def test_lossless_leaves_the_pictures_alone(scan, tmp_path):
    original, compressed = compress_pdf(scan, str(tmp_path / "l.pdf"),
                                        "lossless")
    assert compressed > original * 0.9


@pytest.mark.parametrize("level, at_most", [("balanced", 0.8),
                                            ("smallest", 0.4)])
def test_the_other_levels_make_a_scan_smaller(scan, tmp_path, level, at_most):
    out = str(tmp_path / ("%s.pdf" % level))
    original, compressed = compress_pdf(scan, out, level)
    assert compressed <= original * at_most, \
        "%s: %d -> %d bytes" % (level, original, compressed)
    with fitz.open(out) as f:
        assert f.page_count == 2
        assert f[0].get_images(), "the picture is gone"


def test_a_picture_already_small_enough_is_not_redrawn(tmp_path):
    """A page at 100 dpi is not made worse by Balanced (150 dpi)."""
    path = str(tmp_path / "small.pdf")
    doc = fitz.open()
    image = Image.new("RGB", (827, 1169), (200, 100, 50))      # 100 dpi
    data = io.BytesIO()
    image.save(data, "JPEG", quality=92)
    page = doc.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=data.getvalue())
    doc.save(path)
    doc.close()
    out = str(tmp_path / "out.pdf")
    compress_pdf(path, out, "balanced")
    with fitz.open(out) as f:
        xref = f[0].get_images()[0][0]
        assert f.extract_image(xref)["width"] == 827


def test_the_copy_cannot_replace_its_own_file(scan):
    with pytest.raises(RuntimeError):
        compress_pdf(scan, scan.upper() if os.name == "nt" else scan,
                     "balanced")


# ============================================================ in the window
def settle(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


def test_the_window_answers_while_it_compresses(qapp, fresh_window, scan,
                                                tmp_path, monkeypatch):
    window = fresh_window
    window.open_file(scan)
    settle(qapp, 800)
    offered = []
    started_in = []
    from ui.compress_dialog import CompressDialog
    monkeypatch.setattr(CompressDialog, "exec", lambda self: (
        offered.extend(self.cards), self.cards["balanced"].click(), 1)[-1])
    out = str(tmp_path / "smaller.pdf")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(
        lambda parent, caption, start, *a, **k: (started_in.append(start),
                                                 (out, ""))[1]))
    said = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(
        lambda *a, **k: said.append(a[2])))

    window.compress_file()
    assert window._compress_worker is not None, "it ran on the window's thread"
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 30000 and window._compress_worker is not None:
        qapp.processEvents()

    assert len(offered) == 3
    assert started_in[0] == os.path.join(os.path.dirname(scan),
                                         "scan (compressed).pdf")
    assert os.path.getsize(out) < os.path.getsize(scan) * 0.8
    assert said and "smaller" in said[0]


def test_deleting_every_page_is_refused_before_asking(qapp, fresh_window, scan,
                                                       monkeypatch):
    window = fresh_window
    window.open_file(scan)
    settle(qapp, 800)
    asked, told = [], []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: asked.append(a[2]) or QMessageBox.StandardButton.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(
        lambda *a, **k: told.append(a[2])))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(
        lambda *a, **k: told.append(a[2])))
    window.delete_pages([0, 1])
    assert asked == [], "it asked first: %s" % asked
    assert told and "at least one page" in told[0]
    assert window.pdf_doc.page_count == 2


def test_extract_starts_beside_the_file(qapp, fresh_window, scan, monkeypatch):
    window = fresh_window
    window.open_file(scan)
    settle(qapp, 800)
    started_in = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(
        lambda parent, caption, start, *a, **k: (started_in.append(start),
                                                 ("", ""))[1]))
    window.extract_pages([1])
    assert started_in == [os.path.join(os.path.dirname(scan),
                                       "scan (page 2).pdf")]
