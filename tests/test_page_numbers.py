# -*- coding: utf-8 -*-
"""
Page numbers, and blank pages in the Rearrange window.

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PyQt6.QtCore import QEventLoop, Qt, QTimer

from core.page_numbers import add_page_numbers


def make(path, pages=6, size=(400, 600), rotation=0, crop=None, content=None):
    doc = fitz.open()
    for _ in range(pages):
        page = doc.new_page(width=size[0], height=size[1])
        if crop:
            page.set_cropbox(fitz.Rect(crop))
        if content:
            page.insert_text((60, 100), "x")
            doc.update_stream(page.get_contents()[0], content)
        page.set_rotation(rotation)
    doc.save(str(path))
    doc.close()
    return str(path)


def ink(page):
    """The box of what is drawn on the page as seen, in points."""
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY)
    dark = [(i % pix.stride, i // pix.stride)
            for i, value in enumerate(pix.samples) if value < 128]
    xs, ys = [x for x, _ in dark], [y for _, y in dark]
    return min(xs) / 2, min(ys) / 2, max(xs) / 2, max(ys) / 2


def texts(path):
    with fitz.open(path) as doc:
        return [page.get_text().strip() for page in doc]


def test_every_page_gets_its_number(tmp_path):
    out = str(tmp_path / "out.pdf")
    add_page_numbers(make(tmp_path / "a.pdf"), out)
    assert texts(out) == ["1", "2", "3", "4", "5", "6"]


def test_starting_later_leaves_the_first_pages_alone(tmp_path):
    out = str(tmp_path / "out.pdf")
    add_page_numbers(make(tmp_path / "a.pdf"), out, look="of",
                     from_page=3, first=5)
    assert texts(out) == ["", "", "5 / 8", "6 / 8", "7 / 8", "8 / 8"]


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("crop", [None, (30, 50, 330, 500)])
def test_it_sits_where_asked_and_upright_on_turned_pages(tmp_path, rotation, crop):
    source = make(tmp_path / "a.pdf", 1, rotation=rotation, crop=crop)
    out = str(tmp_path / "out.pdf")
    add_page_numbers(source, out, look="word", size=20, side="right", edge_mm=10)
    edge = 10 * 72 / 25.4
    with fitz.open(out) as doc:
        x0, y0, x1, y1 = ink(doc[0])
        assert abs(doc[0].rect.width - x1 - edge) < 6     # the room beside a "1"
        assert abs(doc[0].rect.height - y1 - edge) < 7      # the tail of "g"
        assert x1 - x0 > 2 * (y1 - y0), "it reads up the page"
    add_page_numbers(source, out, size=20, top=True, side="left", edge_mm=10)
    with fitz.open(out) as doc:
        x0, y0, _x1, _y1 = ink(doc[0])
        assert abs(x0 - edge) < 6 and abs(y0 - edge) < 3


def test_outside_changes_sides(tmp_path):
    out = str(tmp_path / "out.pdf")
    add_page_numbers(make(tmp_path / "a.pdf", 2), out, side="outside")
    with fitz.open(out) as doc:
        assert ink(doc[0])[0] > 300 and ink(doc[1])[2] < 100


def test_a_page_that_leaves_its_drawing_scaled(tmp_path):
    """Its content shrinks everything after it to a quarter."""
    out = str(tmp_path / "out.pdf")
    add_page_numbers(make(tmp_path / "a.pdf", 1, content=b"0.25 0 0 0.25 0 0 cm"),
                     out, size=20)
    with fitz.open(out) as doc:
        x0, y0, _x1, y1 = ink(doc[0])
        assert y1 > 560 and 180 < x0 < 220 and y1 - y0 > 11


def test_one_page_listed_twice_gets_two_numbers(tmp_path):
    source = str(tmp_path / "a.pdf")
    doc = fitz.open()
    doc.new_page()
    doc.new_page()
    doc.copy_page(0, 1)
    doc.save(source)
    assert len({doc.page_xref(i) for i in range(3)}) == 2
    doc.close()
    out = str(tmp_path / "out.pdf")
    add_page_numbers(source, out)
    assert texts(out) == ["1", "2", "3"]


def test_a_locked_file_stays_locked(tmp_path):
    from core import locked
    source = str(tmp_path / "a.pdf")
    doc = fitz.open()
    doc.new_page()
    doc.save(source, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="abc",
             owner_pw="abc")
    doc.close()
    locked.remember(source, "abc")
    out = str(tmp_path / "out.pdf")
    try:
        add_page_numbers(source, out)
    finally:
        locked.forget(source)
    with fitz.open(out) as doc:
        assert doc.needs_pass and doc.authenticate("abc")
        assert doc[0].get_text().strip() == "1"


# ============================================================ the window
def settle(ms=250):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


@pytest.fixture
def numbers(qapp, tmp_path):
    from ui.page_numbers_dialog import PageNumbersDialog
    window = PageNumbersDialog(make(tmp_path / "Book.pdf"), 6)
    window.show()
    settle()
    yield window
    window.close()


def test_the_preview_is_what_the_file_gets(qapp, numbers, tmp_path):
    numbers.sides["right"].setChecked(True)
    numbers.size.setValue(30)
    numbers.update_preview()
    picture = numbers.preview.pixmap().toImage()
    dark = [(x, y) for y in range(picture.height()) for x in range(picture.width())
            if picture.pixelColor(x, y).lightness() < 100]
    scale = picture.width() / 400
    out = str(tmp_path / "out.pdf")
    add_page_numbers(numbers.pdf_path, out, **numbers.settings())
    with fitz.open(out) as doc:
        x0, y0, x1, y1 = ink(doc[0])
    assert abs(min(x for x, _ in dark) / scale - x0) < 4
    assert abs(max(y for _, y in dark) / scale - y1) < 4


def test_it_writes_a_new_file_beside_yours(qapp, numbers):
    source = numbers.pdf_path
    before = open(source, "rb").read()
    numbers.spin_from.setValue(2)
    numbers.btn_apply.click()
    for _ in range(40):
        if numbers.saved_to:
            break
        settle(50)
    assert os.path.basename(numbers.saved_to) == "Book (numbered).pdf"
    assert texts(numbers.saved_to) == ["", "1", "2", "3", "4", "5"]
    assert open(source, "rb").read() == before
    from ui.page_numbers_dialog import free_name
    assert os.path.basename(free_name(source)) == "Book (numbered 2).pdf"


# ============================================================ blank pages
@pytest.fixture
def rearrange(qapp, tmp_path):
    from core.pdf_operations import PDFDocument
    from ui.rearrange_dialog import RearrangeDialog
    pdf = PDFDocument(make(tmp_path / "a.pdf", 4))
    window = RearrangeDialog(pdf)
    window.setWindowState(Qt.WindowState.WindowNoState)
    window.show()
    qapp.processEvents()
    yield window
    window._stop_drawing()
    window.close()
    pdf.close()


def test_a_blank_page_goes_after_the_chosen_one(rearrange):
    rearrange.list_widget.item(1).setSelected(True)
    rearrange.btn_blank.click()
    assert rearrange.get_new_order() == [0, 1, 4, 2, 3]
    assert rearrange._chosen_rows() == [2]
    assert rearrange.list_widget.item(2).text() == "Blank page"


def test_before_the_chosen_one_and_at_the_end(rearrange):
    rearrange.list_widget.item(2).setSelected(True)
    rearrange._add_blank_before()
    rearrange.list_widget.clearSelection()
    rearrange._add_blank()
    assert rearrange.get_new_order() == [0, 1, 4, 2, 3, 5]


def test_it_has_the_shape_the_page_is_seen_in(rearrange):
    rearrange.list_widget.item(0).setSelected(True)
    rearrange._rotate_selected(90)
    rearrange._add_blank()
    rect = rearrange.pdf_doc.doc[4].rect
    assert (rect.width, rect.height) == (600, 400)


def test_cancel_and_reset_take_it_away(rearrange):
    rearrange._add_blank()
    rearrange._reset_all()
    assert rearrange.get_new_order() == [0, 1, 2, 3]
    rearrange._add_blank()
    rearrange.discard_added_pages()
    assert rearrange.pdf_doc.page_count == 4


def test_apply_puts_it_in_the_file_and_undo_takes_it_out(
        qapp, fresh_window, tmp_path, monkeypatch):
    from ui.rearrange_dialog import RearrangeDialog
    source = str(tmp_path / "a.pdf")
    doc = fitz.open()
    for number in range(3):
        doc.new_page().insert_text((70, 100), "P%d" % (number + 1))
    doc.save(source)
    doc.close()
    fresh_window.open_file(source)
    settle()

    def use(dialog):
        dialog.list_widget.item(0).setSelected(True)
        dialog._add_blank()
        dialog._stop_drawing()
        return 1

    monkeypatch.setattr(RearrangeDialog, "exec", use)
    fresh_window.show_rearrange_dialog()
    settle()

    def words():
        return [p.get_text().strip() for p in fresh_window.pdf_doc.doc]
    assert words() == ["P1", "", "P2", "P3"]
    fresh_window.undo()
    settle()
    assert words() == ["P1", "P2", "P3"]
