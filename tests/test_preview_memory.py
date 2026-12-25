# -*- coding: utf-8 -*-
"""
Zooming in on large drawings without running out of memory.

Measured with eight A0 drawings: at 400% the preview held 4.6 GB, 6.2 GB at
the peak. Each page was drawn as a 9536 x 13480 picture, a QLabel kept a
stretched copy of it, the drop shadow painted the whole card into a picture
of its own, and sixty such pages could be kept. Now a page is drawn at no
more than 16 million pixels and stretched as it is painted, the shadow goes
on cards that large, and what is kept is limited by memory: 477 MB, 660 MB at
the peak. An A4 page is drawn at full sharpness at every zoom.

Design & development: Jaafer Sabah
"""
import fitz
import pytest

from core.pdf_operations import PDFDocument


@pytest.fixture
def drawings(tmp_path):
    path = str(tmp_path / "a0.pdf")
    doc = fitz.open()
    for i in range(3):
        page = doc.new_page(width=2384, height=3370)          # A0
        page.insert_text((100, 200), "Drawing %d" % (i + 1), fontsize=120)
    doc.new_page(width=595, height=842)                       # and an A4
    doc.save(path)
    doc.close()
    pdf = PDFDocument(path)
    yield pdf
    pdf.close()


@pytest.fixture
def preview(qapp, drawings):
    from ui.page_preview import PagePreview
    view = PagePreview()
    view.resize(1200, 800)
    view.show()
    view.set_document(drawings)
    for _ in range(20):
        qapp.processEvents()
    yield view
    view.close()


def test_a_large_page_is_drawn_no_bigger_than_the_ceiling(qapp, preview):
    from ui.page_preview import MAX_PAGE_PIXELS
    preview.set_zoom(4.0)
    for _ in range(40):
        qapp.processEvents()
    preview._render_visible_pages()
    assert preview._pixmap_cache, "nothing was drawn"
    for (index, _), pixmap in preview._pixmap_cache.items():
        assert pixmap.width() * pixmap.height() <= MAX_PAGE_PIXELS * 1.01, \
            "page %d drawn at %d x %d" % (index + 1, pixmap.width(),
                                          pixmap.height())


def test_it_is_still_shown_at_full_size(qapp, preview):
    preview.set_zoom(4.0)
    for _ in range(40):
        qapp.processEvents()
    preview._render_visible_pages()
    for index, (container, card, label) in preview._active_widgets.items():
        w, h = preview._page_sizes[index]
        assert abs(card.width() - w * 4.0) <= 2
        assert abs(card.height() - h * 4.0) <= 2


def test_an_a4_page_is_drawn_at_full_sharpness(qapp, preview):
    preview.set_zoom(4.0)
    assert preview._drawing_zoom(3) == pytest.approx(4.0)
    assert preview._drawing_zoom(0) < 4.0


def test_what_is_kept_is_limited_by_memory(qapp, preview, monkeypatch):
    import ui.page_preview as page_preview
    from PyQt6.QtGui import QPixmap
    monkeypatch.setattr(page_preview, "MAX_CACHE_BYTES", 3 * 1000 * 1000 * 4)
    for n in range(10):
        preview._cache_pixmap((n, 400), QPixmap(1000, 1000))
    held = sum(p.width() * p.height() * 4
               for p in preview._pixmap_cache.values())
    assert held <= 3 * 1000 * 1000 * 4
    assert (9, 400) in preview._pixmap_cache, "the newest was dropped"


def test_the_shadow_goes_on_a_huge_card(qapp):
    from PyQt6.QtGui import QPixmap
    from ui.page_preview import PageCard
    card = PageCard(0)
    card.set_pixmap(QPixmap(100, 140), 595, 842)
    assert card.shadow.isEnabled()
    card.set_pixmap(QPixmap(100, 140), 9536, 13480)
    assert not card.shadow.isEnabled()
