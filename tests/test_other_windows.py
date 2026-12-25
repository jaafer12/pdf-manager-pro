# -*- coding: utf-8 -*-
"""
The other tool windows, each fault measured first.

  * Convert: dragging a picture to a new place did nothing (a real mouse
    drag), the same fault the Merge tray had -- and here the order is the
    page order of the PDF made.
  * Rearrange (8.4): a phone photo came in on its side.
  * Watermark: the text was a 72 dpi picture and printed soft; on a page
    turned a quarter it read up the page, off centre, and an image set to
    Top Left landed top right on its side.
  * Search: on a turned page the highlight covered none of the word found.
  * Protect: no save path was offered, and a name typed without a folder
    was saved into whatever folder the program was started from. Saving
    over the original said "No You can protect the File and Save file with
    the same name directly."

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtGui import QColor, QDragEnterEvent, QDragMoveEvent, QDropEvent, QImage
from PyQt6.QtWidgets import QApplication, QMessageBox


def settle(qapp, rounds=30):
    for _ in range(rounds):
        qapp.processEvents()


def picture(folder, name, width, height, colour="red"):
    path = os.path.join(str(folder), name)
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(colour))
    image.save(path)
    return path


def one_page(folder, name="doc.pdf", rotation=0, text="FINDME"):
    path = os.path.join(str(folder), name)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((100, 150), text, fontsize=28, color=(1, 0, 0))
    page.set_rotation(rotation)
    doc.save(path)
    doc.close()
    return path


def box_of(pix, test):
    """The rectangle of the pixels that pass `test`, as seen on screen."""
    xs, ys = [], []
    for y in range(0, pix.height, 2):
        for x in range(0, pix.width, 2):
            if test(pix.pixel(x, y)):
                xs.append(x)
                ys.append(y)
    return fitz.Rect(min(xs), min(ys), max(xs), max(ys)) if xs else None


def red(p):
    return p[0] > 200 and p[1] < 110 and p[2] < 110


def blue(p):
    return p[2] > 200 and p[0] < 90


# ================================================================ convert
@pytest.fixture
def convert(qapp, tmp_path):
    from ui.convert_dialog import ConvertDialog
    pictures = [picture(tmp_path, "%d.png" % i, 60, 80) for i in range(1, 5)]
    dialog = ConvertDialog(initial_files=pictures, mode="img2pdf")
    dialog.resize(900, 700)
    dialog.show()
    settle(qapp)
    yield dialog
    dialog._stop_threads()
    dialog.close()


def names(dialog):
    return [os.path.basename(p) for p in dialog.paths()]


def test_the_convert_tray_takes_a_picture_let_go_over_it(convert):
    assert convert.tray.viewport().acceptDrops(), \
        "a picture dragged within the tray goes past it to the window behind"


def test_a_dragged_picture_lands_where_it_is_let_go(qapp, convert, monkeypatch):
    tray = convert.tray
    monkeypatch.setattr(type(tray), "_own_drag", lambda self, event: True)
    tray.clearSelection()
    tray.item(0).setSelected(True)
    rect = tray.visualItemRect(tray.item(2))
    point = QPoint(rect.left() + 4, rect.center().y())
    data = tray.model().mimeData([tray.model().index(0, 0)])
    actions = Qt.DropAction.MoveAction | Qt.DropAction.CopyAction
    button, none = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    for event in (QDragEnterEvent(point, actions, data, button, none),
                  QDragMoveEvent(point, actions, data, button, none)):
        QApplication.sendEvent(tray.viewport(), event)
    drop = QDropEvent(QPointF(point), actions, data, button, none)
    QApplication.sendEvent(tray.viewport(), drop)
    settle(qapp, 5)
    assert names(convert) == ["2.png", "1.png", "3.png", "4.png"]
    assert drop.dropAction() == Qt.DropAction.CopyAction
    assert os.path.basename(convert.out_path.text()).startswith("2")


def test_pictures_still_come_in_from_outside(convert, tmp_path):
    extra = picture(tmp_path, "5.png", 60, 80)
    convert.tray.files_dropped.emit([extra])
    assert names(convert)[-1] == "5.png"


# ============================================= rearrange: a phone photo
def phone_photo(folder):
    """Stored 400 x 200 with a red corner top-left, and EXIF orientation 6:
    held upright it is 200 x 400 with the red corner top-right."""
    from PIL import Image
    image = Image.new("RGB", (400, 200), (0, 0, 255))
    for x in range(80):
        for y in range(60):
            image.putpixel((x, y), (255, 0, 0))
    exif = Image.Exif()
    exif[0x0112] = 6
    path = os.path.join(str(folder), "phone.jpg")
    image.save(path, exif=exif.tobytes(), dpi=(72, 72))
    return path


def test_a_phone_photo_comes_in_the_right_way_up(qapp, tmp_path):
    from core.pdf_operations import PDFDocument
    from ui.rearrange_dialog import RearrangeDialog
    doc = PDFDocument(one_page(tmp_path))
    dialog = RearrangeDialog(doc)
    try:
        page_doc = dialog._picture_page(phone_photo(tmp_path))
        page = page_doc[0]
        assert page.rect.height > page.rect.width      # an upright page
        pix = page.get_pixmap(dpi=36)
        photo, corner = box_of(pix, blue), box_of(pix, red)
        assert photo.height > photo.width, "the photo lies on its side"
        assert corner.x0 > photo.x0 + photo.width / 2, "the photo is mirrored or turned"
        page_doc.close()
    finally:
        dialog.reject()
        doc.close()


# =============================================================== watermark
@pytest.fixture
def turned(tmp_path):
    """Four A4 pages, turned 0, 90, 180 and 270 degrees."""
    path = os.path.join(str(tmp_path), "turned.pdf")
    doc = fitz.open()
    for rotation in (0, 90, 180, 270):
        doc.new_page().set_rotation(rotation)
    doc.save(path)
    doc.close()
    return path


def test_the_text_is_drawn_sharp_enough_to_print(qapp, turned, tmp_path):
    from core.watermark import add_text_watermark
    out = str(tmp_path / "text.pdf")
    add_text_watermark(turned, out, "DRAFT", font_size=60, opacity=1.0,
                       angle=0, color=(255, 0, 0))
    with fitz.open(out) as f:
        page = f[0]
        xref = page.get_images()[0][0]
        pixels_wide = f.extract_image(xref)["width"]
        dpi = pixels_wide / (page.rect.width / 72)
    assert dpi >= 280, "the watermark text is a %d dpi picture" % dpi


@pytest.mark.parametrize("index", [0, 1, 2, 3])
def test_the_text_picture_sits_upright_on_a_turned_page(qapp, turned, tmp_path,
                                                       monkeypatch, index):
    """The text picture covers the page; its top-left corner must be the
    top-left of the page as it is seen, whichever way the page is turned.
    Drawn with a marked corner instead of letters, which need fonts."""
    import core.watermark as wm

    def marked(text, font_size, color, opacity, angle=0.0, width=595,
               height=842, sharpness=1):
        path = str(tmp_path / ("mark_%dx%d.png" % (width, height)))
        image = QImage(width, height, QImage.Format.Format_ARGB32)
        image.fill(QColor(0, 0, 0, 0))
        for x in range(width // 4):
            for y in range(height // 8):
                image.setPixelColor(x, y, QColor(255, 0, 0))
        image.save(path)
        return path
    monkeypatch.setattr(wm, "_render_text_to_image", marked)
    out = str(tmp_path / "text.pdf")
    wm.add_text_watermark(turned, out, "DRAFT")
    with fitz.open(out) as f:
        pix = f[index].get_pixmap(dpi=40)
    corner = box_of(pix, red)
    assert corner.x0 < pix.width * 0.05 and corner.y0 < pix.height * 0.05,         "the text picture is turned: its corner is at %s of %dx%d" % (
            corner, pix.width, pix.height)
    assert corner.width > corner.height, "the text picture lies on its side"


@pytest.mark.parametrize("index", [0, 1, 2, 3])
def test_top_left_is_top_left_on_a_turned_page(qapp, turned, tmp_path, index):
    from core.watermark import add_image_watermark
    mark = picture(tmp_path, "mark.png", 200, 100, "blue")
    out = str(tmp_path / "image.pdf")
    add_image_watermark(turned, out, mark, opacity=1.0, position="Top Left",
                        scale=0.3)
    with fitz.open(out) as f:
        pix = f[index].get_pixmap(dpi=40)
    placed = box_of(pix, blue)
    assert placed.width > placed.height, "the picture is on its side"
    assert placed.x0 < pix.width * 0.1 and placed.y0 < pix.height * 0.1, \
        "Top Left landed at %s of a %dx%d page" % (placed, pix.width, pix.height)


def test_the_preview_picture_is_unchanged(qapp):
    from core.watermark import text_watermark_image
    assert text_watermark_image("A", 20, (0, 0, 0), 1.0, 0, 300, 400).size().width() == 300
    assert text_watermark_image("A", 20, (0, 0, 0), 1.0, 0, 300, 400,
                                sharpness=4).size().width() == 1200


# ================================================================== search
@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_the_highlight_sits_on_the_word_on_a_turned_page(tmp_path, rotation):
    from core.search import search_page
    with fitz.open(one_page(tmp_path, rotation=rotation)) as doc:
        page = doc[0]
        (x0, y0, x1, y1), = search_page(page, "FINDME")
        ink = box_of(page.get_pixmap(dpi=72), red)
    highlight = fitz.Rect(x0, y0, x1, y1)
    covered = (ink & highlight).get_area() / ink.get_area() if ink.intersects(highlight) else 0
    assert covered > 0.9, "the highlight covers %d%% of the word" % (covered * 100)


def test_case_and_whole_word_still_work_on_a_turned_page(tmp_path):
    from core.search import search_page
    with fitz.open(one_page(tmp_path, rotation=90, text="Find FINDME")) as doc:
        page = doc[0]
        assert len(search_page(page, "FINDME", match_case=True)) == 1
        assert len(search_page(page, "Find", match_case=True)) == 1
        assert len(search_page(page, "find")) == 2


# ================================================================= protect
@pytest.fixture
def protect(qapp, tmp_path, monkeypatch):
    from ui.password_dialog import PasswordDialog
    source = one_page(tmp_path, "report.pdf")
    said = []
    for kind in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, kind, staticmethod(
            lambda *a, _k=kind, **k: said.append((_k, a[2]))))
    started_in = tmp_path / "started_here"
    started_in.mkdir()
    monkeypatch.chdir(started_in)
    dialog = PasswordDialog(source)
    dialog.said = said
    dialog.started_in = str(started_in)
    yield dialog
    dialog._wait_for_threads()
    dialog.close()


def test_protect_offers_a_place_beside_the_original(protect, tmp_path):
    assert protect.t1_out_path.text() == os.path.join(str(tmp_path), "report (protected).pdf")
    assert protect.t2_out_path.text() == os.path.join(str(tmp_path), "report (unlocked).pdf")


def test_a_bare_name_is_saved_beside_the_original(qapp, protect, tmp_path):
    protect.user_pwd.setText("abc")
    protect.confirm_pwd.setText("abc")
    protect.t1_out_path.setText("secret copy")
    protect.protect_file()
    protect.worker.wait()
    settle(qapp, 10)
    assert os.path.exists(os.path.join(str(tmp_path), "secret copy.pdf"))
    assert os.listdir(protect.started_in) == [], \
        "the file went into the folder the program was started from"
    with fitz.open(os.path.join(str(tmp_path), "secret copy.pdf")) as f:
        assert f.needs_pass and f.authenticate("abc")
    assert "secret copy.pdf" in protect.said[-1][1]


def test_saving_over_the_original_is_explained(protect, tmp_path):
    protect.user_pwd.setText("abc")
    protect.confirm_pwd.setText("abc")
    protect.t1_out_path.setText(os.path.join(str(tmp_path), "report.pdf"))
    protect.protect_file()
    assert getattr(protect, "worker", None) is None
    kind, text = protect.said[-1]
    assert kind == "warning" and "different name" in text
    assert "No You" not in text


def test_an_existing_file_is_not_replaced_without_asking(protect, tmp_path,
                                                        monkeypatch):
    existing = os.path.join(str(tmp_path), "taken.pdf")
    open(existing, "wb").write(b"keep me")
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.No))
    protect.user_pwd.setText("abc")
    protect.confirm_pwd.setText("abc")
    protect.t1_out_path.setText(existing)
    protect.protect_file()
    worker = getattr(protect, "worker", None)
    if worker is not None:
        worker.wait()
    assert open(existing, "rb").read() == b"keep me"


# ------------------------------------------------ bare names elsewhere
def test_beside_puts_a_bare_name_next_to_the_source(tmp_path):
    from utils import beside
    source = os.path.join(str(tmp_path), "a.pdf")
    assert beside("out.pdf", source) == os.path.join(str(tmp_path), "out.pdf")
    assert beside("  sub\\out.pdf ", source) == os.path.join(str(tmp_path), "sub", "out.pdf")
    elsewhere = os.path.join(str(tmp_path), "x", "y.pdf")
    assert beside(elsewhere, source) == elsewhere
    assert beside("", source) == ""


def test_split_into_a_bare_folder_name(qapp, tmp_path, monkeypatch):
    from ui.split_dialog import SplitDialog
    source = one_page(tmp_path, "report.pdf")
    started_in = tmp_path / "started_here"
    started_in.mkdir()
    monkeypatch.chdir(started_in)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    dialog = SplitDialog(source, 1)
    try:
        dialog.out_path.setText("pieces")
        dialog.split_file()
        dialog.worker.wait()
        settle(qapp, 10)
    finally:
        dialog._wait_for_threads()
        dialog.close()
    assert os.path.isdir(os.path.join(str(tmp_path), "pieces"))
    assert os.listdir(str(started_in)) == []
