# -*- coding: utf-8 -*-
"""
An optional small red 1 at the top of the first printed sheet.

It marks where a file starts in a printed stack, so the stack can be split and
each file stapled without reading any of it. It is an aid used now and then,
not a preference, so every print window opens with it off.

Design & development: Jaafer Sabah
"""
import pytest
from PyQt6.QtCore import QElapsedTimer, QRectF, Qt
from PyQt6.QtGui import QImage, QPainter, QColor

from core.printer import PDFPrinter, MARK_COLOR, FIRST_SHEET_MARK


def redness(image, x, y):
    """How red a pixel is, ignoring how pale antialiasing made it.

    A plain "red > 150 and green < 120" test misses the soft edges of drawn
    text, which stay high in every channel.
    """
    c = QColor(image.pixel(x, y))
    return c.red() - max(c.green(), c.blue())


def red_pixels(image, top=0, bottom=None, threshold=40):
    bottom = image.height() if bottom is None else min(bottom, image.height())
    return [(x, y)
            for y in range(top, bottom)
            for x in range(image.width())
            if redness(image, x, y) > threshold]


@pytest.fixture
def dialog(qapp, multipage_pdf):
    from core.pdf_operations import PDFDocument
    from ui.print_dialog import PrintDialog

    doc = PDFDocument(multipage_pdf)
    dlg = PrintDialog(doc)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 5000 and dlg.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(40):
        qapp.processEvents()
    yield qapp, dlg
    dlg._printing = False
    dlg._wait_for_threads()
    dlg.close()
    doc.close()


# ------------------------------------------------------------------ the switch
def test_it_starts_off(dialog):
    _, dlg = dialog
    assert dlg.chk_first_mark.isChecked() is False


def test_it_is_never_carried_over(qapp, multipage_pdf):
    """Unlike the other print settings, this one must not be remembered."""
    from core.pdf_operations import PDFDocument
    from ui.print_dialog import PrintDialog

    doc = PDFDocument(multipage_pdf)
    first = PrintDialog(doc)
    clock = QElapsedTimer(); clock.start()
    while clock.elapsed() < 5000 and first.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(40):
        qapp.processEvents()
    first.chk_first_mark.setChecked(True)
    first._save_session_settings()
    first._wait_for_threads()
    first.close()

    second = PrintDialog(doc)
    clock.restart()
    while clock.elapsed() < 5000 and second.printer_combo.count() == 0:
        qapp.processEvents()
    for _ in range(60):
        qapp.processEvents()
    try:
        assert second.chk_first_mark.isChecked() is False, \
            "the mark was carried into the next print window"
    finally:
        second._wait_for_threads()
        second.close()
        doc.close()


def test_a_reset_leaves_it_off(dialog):
    qapp, dlg = dialog
    dlg.chk_first_mark.setChecked(True)
    dlg._reset_controls_to_defaults()
    qapp.processEvents()
    assert dlg.chk_first_mark.isChecked() is False


def test_the_label_is_english(dialog):
    _, dlg = dialog
    text = dlg.chk_first_mark.text() + dlg.chk_first_mark.toolTip()
    assert not any("\u0600" <= ch <= "\u06FF" for ch in text)


# ------------------------------------------------------------------ the drawing
def test_the_mark_is_the_digit_one():
    assert FIRST_SHEET_MARK == "1"


def test_the_mark_is_red():
    assert MARK_COLOR.red() > 180
    assert MARK_COLOR.green() < 80 and MARK_COLOR.blue() < 80


def test_the_mark_is_small():
    """A fifth of an inch of band at 300 dpi is about 5 mm."""
    strip = PDFPrinter.mark_strip_height(300)
    assert 40 < strip < 90, strip
    assert PDFPrinter.mark_strip_height(96) < strip


def test_red_pixels_actually_land_on_the_sheet():
    canvas = QImage(600, 200, QImage.Format.Format_RGB32)
    canvas.fill(Qt.GlobalColor.white)
    painter = QPainter(canvas)
    PDFPrinter.draw_first_sheet_mark(painter, 0.0, 0.0, 600, 300)
    painter.end()

    assert len(red_pixels(canvas)) > 20, "nothing red was drawn"


def test_the_mark_stays_inside_its_band():
    """It must never stray down into where the page will be drawn."""
    dpi = 300
    strip = PDFPrinter.mark_strip_height(dpi)
    canvas = QImage(600, 400, QImage.Format.Format_RGB32)
    canvas.fill(Qt.GlobalColor.white)
    painter = QPainter(canvas)
    PDFPrinter.draw_first_sheet_mark(painter, 0.0, 0.0, 600, dpi)
    painter.end()

    stray = red_pixels(canvas, top=int(strip) + 2)
    assert not stray, "the mark reached %s, past the %d band" % (stray[:3], strip)


def test_it_is_centred_across_the_sheet():
    canvas = QImage(600, 120, QImage.Format.Format_RGB32)
    canvas.fill(Qt.GlobalColor.white)
    painter = QPainter(canvas)
    PDFPrinter.draw_first_sheet_mark(painter, 0.0, 0.0, 600, 300)
    painter.end()

    xs = [x for x, _ in red_pixels(canvas)]
    assert xs
    middle = (min(xs) + max(xs)) / 2
    assert abs(middle - 300) < 40, middle


# -------------------------------------------------------------- the print call
def test_printing_passes_the_flag_through(dialog, monkeypatch):
    qapp, dlg = dialog
    seen = {}

    def fake_print(**kwargs):
        seen.update(kwargs)
        return False            # stop before touching a real printer

    monkeypatch.setattr(PDFPrinter, "print_document",
                        lambda self, **kw: fake_print(**kw))

    dlg.chk_first_mark.setChecked(True)
    dlg._print_document()
    qapp.processEvents()
    assert seen.get("mark_first_sheet") is True

    seen.clear()
    dlg.chk_first_mark.setChecked(False)
    dlg._print_document()
    qapp.processEvents()
    assert seen.get("mark_first_sheet") is False


def test_the_preview_shows_it(dialog):
    """The preview must agree with what the paper will carry."""
    qapp, dlg = dialog
    # On A4, not on whatever the first printer in Windows holds. Without real
    # fonts the "1" is a thin box, and at the scale of a Letter preview none
    # of it lands on a pixel; with them it shows on every paper.
    dlg.combo_paper.setCurrentIndex(next(
        i for i in range(dlg.combo_paper.count())
        if dlg.combo_paper.itemText(i).startswith("A4")))
    dlg.chk_first_mark.setChecked(False)
    dlg.update_preview()
    qapp.processEvents()
    before = dlg.lbl_preview.pixmap().toImage()

    dlg.chk_first_mark.setChecked(True)
    dlg.update_preview()
    qapp.processEvents()
    after = dlg.lbl_preview.pixmap().toImage()

    assert before != after, "the preview did not change"

    assert not red_pixels(before), "red appeared with the mark switched off"
    assert red_pixels(after), "the mark is missing from the preview"
