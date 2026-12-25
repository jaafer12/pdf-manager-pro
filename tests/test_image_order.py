# -*- coding: utf-8 -*-
"""
Pictures converted together come out in the order of their names.

Measured with the built program: twelve pictures, 1.jpg to 12.jpg, chosen
together in Explorer and sent with "Convert to PDF..." -- Explorer starts one
copy of the program per picture, and the copies hand them over in whatever
order they start -- made a PDF of 2, 10, 7, 9, 8, 5, 1, 3, 12, 11, 4, 6. The
same happens to a selection dragged from Explorer. Merge's Sort by Name, a
plain sort, put 10, 11 and 12 between 1 and 2.

Design & development: Jaafer Sabah
"""
import os
import random

import fitz
import pytest
from PIL import Image

NAMES = ["%d.jpg" % n for n in range(1, 13)]


def shuffled(items, seed=4):
    items = list(items)
    random.Random(seed).shuffle(items)
    return items


@pytest.fixture
def pictures(tmp_path):
    """1.jpg .. 12.jpg, each a different width so a page tells which it is."""
    paths = []
    for n, name in enumerate(NAMES, 1):
        path = str(tmp_path / name)
        Image.new("RGB", (100 + n, 140), (200, 200, 200)).save(path)
        paths.append(path)
    return paths


def picture_numbers(pdf_path):
    with fitz.open(pdf_path) as f:
        return [f.extract_image(page.get_images()[0][0])["width"] - 100 for page in f]


# ============================================================ the order
def test_numbers_count_as_numbers():
    from utils import in_name_order
    assert [os.path.basename(p) for p in in_name_order(shuffled(NAMES))] == NAMES
    assert [os.path.basename(p) for p in in_name_order(
        ["scan (21).jpg", "scan (3).jpg", "Scan (10).jpg"])] == \
        ["scan (3).jpg", "Scan (10).jpg", "scan (21).jpg"]
    assert [os.path.basename(p) for p in in_name_order(
        ["IMG_12.png", "img_2.png", "a.png", "10.png"])] == \
        ["10.png", "a.png", "img_2.png", "IMG_12.png"]


def test_arabic_digits_count_as_numbers():
    from utils import in_name_order
    names = ["١٠.jpg", "٣.jpg", "٢.jpg"]      # 10, 3, 2
    assert [os.path.basename(p) for p in in_name_order(names)] == \
        ["٢.jpg", "٣.jpg", "١٠.jpg"]


# ===================================== handed over by Explorer's copies
class Window:
    def __init__(self):
        self.converted, self.opened = [], []

    def convert_dropped_images(self, images):
        self.converted.append([os.path.basename(p) for p in images])

    def open_file(self, path):
        self.opened.append(os.path.basename(path))


def test_the_convert_verb_takes_them_in_name_order(qapp, pictures):
    import main
    buffer = main.FileBuffer.__new__(main.FileBuffer)
    buffer.window = Window()
    buffer.buffer = shuffled(pictures)
    buffer.mode = "--convert"
    buffer.process_buffer()
    assert buffer.window.converted == [NAMES], \
        "made in the order the copies arrived: %s" % buffer.window.converted


def test_the_combine_verb_takes_them_in_name_order(qapp, tmp_path, monkeypatch):
    import main
    files = []
    for n in (3, 1, 10, 2):
        path = str(tmp_path / ("part %d.pdf" % n))
        doc = fitz.open()
        doc.new_page()
        doc.save(path)
        doc.close()
        files.append(path)
    seen = []
    monkeypatch.setattr(main.FileBuffer, "_open_merge_dialog",
                        lambda self, f: seen.append([os.path.basename(p) for p in f]))
    buffer = main.FileBuffer.__new__(main.FileBuffer)
    buffer.window = Window()
    buffer.buffer = files
    buffer.mode = "--combine"
    buffer.process_buffer()
    assert seen == [["part 1.pdf", "part 2.pdf", "part 3.pdf", "part 10.pdf"]]


def test_pictures_dropped_on_the_window_go_in_name_order(qapp, fresh_window,
                                                         pictures, monkeypatch):
    opened = []
    monkeypatch.setattr(type(fresh_window), "open_file",
                        lambda self, path=None: opened.append(path))
    fresh_window.convert_dropped_images(shuffled(pictures))
    assert os.path.basename(opened[0]) == "1 +11.pdf"
    assert picture_numbers(opened[0]) == list(range(1, 13))


# ====================================================== the windows
def drop(qapp, widget, paths):
    """Let files go over a widget, as Explorer hands them over."""
    from PyQt6.QtCore import QMimeData, QPoint, QPointF, QUrl, Qt
    from PyQt6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
    from PyQt6.QtWidgets import QApplication
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(p) for p in paths])
    point = QPoint(20, 20)
    copy = Qt.DropAction.CopyAction
    button, none = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    QApplication.sendEvent(widget, QDragEnterEvent(point, copy, data, button, none))
    QApplication.sendEvent(widget, QDragMoveEvent(point, copy, data, button, none))
    QApplication.sendEvent(widget, QDropEvent(QPointF(point), copy, data, button, none))
    for _ in range(10):
        qapp.processEvents()


def test_pictures_dropped_on_convert_go_in_name_order(qapp, pictures):
    from ui.convert_dialog import ConvertDialog
    dialog = ConvertDialog(mode="img2pdf")
    dialog.show()
    try:
        drop(qapp, dialog.tray.viewport(), shuffled(pictures))
        assert [os.path.basename(p) for p in dialog.paths()] == NAMES
    finally:
        dialog._stop_threads()
        dialog.close()


def test_chosen_in_the_open_dialog_keeps_its_order(qapp, pictures):
    """The open dialog returns the folder's own order -- by date, if that is
    how it is shown -- so that order is kept."""
    from ui.convert_dialog import ConvertDialog
    by_date = list(reversed(pictures))
    dialog = ConvertDialog(initial_files=by_date, mode="img2pdf")
    try:
        assert dialog.paths() == by_date
    finally:
        dialog._stop_threads()
        dialog.close()


@pytest.fixture
def pdfs(tmp_path):
    paths = []
    for n in (1, 2, 3, 10, 11, 12):
        path = str(tmp_path / ("%d.pdf" % n))
        doc = fitz.open()
        doc.new_page()
        doc.save(path)
        doc.close()
        paths.append(path)
    return paths


def test_merge_takes_a_drop_in_name_order_and_sorts_numbers(qapp, pdfs):
    from ui.merge_dialog import MergeDialog
    names = ["1.pdf", "2.pdf", "3.pdf", "10.pdf", "11.pdf", "12.pdf"]
    dialog = MergeDialog()
    dialog.show()
    try:
        drop(qapp, dialog.tray.viewport(), shuffled(pdfs))
        assert [os.path.basename(p) for p in dialog.paths()] == names
        dialog.tray.move_rows_to([0], 6)          # put them out of order
        dialog.sort_by_name()
        assert [os.path.basename(p) for p in dialog.paths()] == names,             "Sort by Name put 10, 11 and 12 between 1 and 2"
    finally:
        dialog._stop_threads()
        dialog.close()


def test_merge_keeps_the_order_files_are_added_in(qapp, pdfs):
    from ui.merge_dialog import MergeDialog
    dialog = MergeDialog(initial_files=list(reversed(pdfs)))
    try:
        assert dialog.paths() == list(reversed(pdfs))
    finally:
        dialog._stop_threads()
        dialog.close()


def test_rearrange_takes_dropped_pictures_in_name_order(qapp, tmp_path, pictures):
    from core.pdf_operations import PDFDocument
    from ui.rearrange_dialog import RearrangeDialog
    base = str(tmp_path / "base.pdf")
    doc = fitz.open()
    doc.new_page()
    doc.save(base)
    doc.close()
    pdf = PDFDocument(base)
    dialog = RearrangeDialog(pdf)
    dialog.show()
    try:
        drop(qapp, dialog.list_widget.viewport(), shuffled(pictures))
        labels = [dialog.list_widget.item(i).text()
                  for i in range(dialog.list_widget.count())]
        assert [l for l in labels if not l.startswith("Page")] ==             [str(n) for n in range(1, 13)]
    finally:
        dialog.discard_added_pages()
        dialog.reject()
        pdf.close()
