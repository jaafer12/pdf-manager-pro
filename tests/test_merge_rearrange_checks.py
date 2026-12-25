# -*- coding: utf-8 -*-
"""
The Merge and Rearrange windows, each fault measured first.

Merge
  * Dragging a card to a new place did nothing, wherever it was let go (a
    real mouse drag, through Windows' own drag loop): the tray's viewport
    did not take drops, so the drag went past it to the window behind.
  * A password-protected or damaged file got a card with no page count,
    Choose Pages said "Still reading that file" for ever, and Merge failed
    only at the end.
  * Cancel while merging waited for the merge and the file was written.
  * The open document was merged as saved: a page deleted a moment before
    was in the result.
  * The suggested name stayed on the first file added after another had
    been moved in front of it.

Rearrange
  * Undo after adding a file left its pages in; after Copy Page it moved
    the copy to the end instead of removing it.
  * A 4000 x 3000 photo came in as a 106 x 79 cm page among A4 pages.

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtGui import QColor, QDropEvent, QDragEnterEvent, QDragMoveEvent, QImage
from PyQt6.QtWidgets import QApplication, QMessageBox

from core.pdf_operations import MergeCancelled, PDFDocument, merge_pdfs


def settle(qapp, rounds=100):
    for _ in range(rounds):
        qapp.processEvents()


def make(folder, name, pages, **save):
    path = os.path.join(str(folder), name)
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 90), "%s %d" % (name[0].upper(), i + 1),
                                   fontsize=30)
    doc.save(path, **save)
    doc.close()
    return path


def texts_of(path):
    with fitz.open(path) as f:
        return [f[i].get_text().strip() for i in range(len(f))]


def page_texts(pdf_doc):
    return [pdf_doc.doc[i].get_text().strip() for i in range(pdf_doc.page_count)]


def wait_for(qapp, test, ms=5000):
    from PyQt6.QtCore import QElapsedTimer
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms and not test():
        qapp.processEvents()
    return test()


# ================================================================== merge
@pytest.fixture
def merge(qapp, tmp_path):
    from ui.merge_dialog import MergeDialog
    made = []

    def open_with(*files):
        dialog = MergeDialog(initial_files=list(files))
        dialog.resize(1000, 740)
        dialog.show()
        settle(qapp, 30)
        made.append(dialog)
        return dialog
    yield open_with
    for dialog in made:
        dialog._stop_threads()
        dialog.close()


def names(dialog):
    return [os.path.basename(p) for p in dialog.paths()]


def test_the_tray_takes_a_card_let_go_over_it(merge, tmp_path):
    """The root of the drag doing nothing: drops went past the tray."""
    dialog = merge(make(tmp_path, "a.pdf", 1), make(tmp_path, "b.pdf", 1))
    assert dialog.tray.viewport().acceptDrops(), \
        "a card dragged within the tray goes past it to the window behind"


def drop_card(qapp, tray, row, point, monkeypatch):
    """Let a card go over the tray, as the drag loop delivers it."""
    # A drop made up in a test has no source; the drag loop gives it the tray.
    monkeypatch.setattr(type(tray), "_own_drag", lambda self, event: True)
    tray.clearSelection()
    tray.item(row).setSelected(True)
    data = tray.model().mimeData([tray.model().index(row, 0)])
    where = QPointF(point)
    viewport = tray.viewport()
    move = Qt.DropAction.MoveAction
    button = Qt.MouseButton.LeftButton
    none = Qt.KeyboardModifier.NoModifier
    enter = QDragEnterEvent(point, move | Qt.DropAction.CopyAction, data, button, none)
    QApplication.sendEvent(viewport, enter)
    over = QDragMoveEvent(point, move | Qt.DropAction.CopyAction, data, button, none)
    QApplication.sendEvent(viewport, over)
    drop = QDropEvent(where, move | Qt.DropAction.CopyAction, data, button, none)
    QApplication.sendEvent(viewport, drop)
    settle(qapp, 10)
    return drop


@pytest.mark.parametrize("where,expected", [
    ("left half of c", ["b.pdf", "a.pdf", "c.pdf", "d.pdf"]),
    ("right half of c", ["b.pdf", "c.pdf", "a.pdf", "d.pdf"]),
    ("after the last", ["b.pdf", "c.pdf", "d.pdf", "a.pdf"]),
])
def test_a_dragged_card_lands_where_it_is_let_go(qapp, merge, tmp_path,
                                                 monkeypatch, where, expected):
    dialog = merge(*[make(tmp_path, n, 1) for n in ("a.pdf", "b.pdf", "c.pdf", "d.pdf")])
    tray = dialog.tray
    rect = tray.visualItemRect(tray.item(2))
    point = {"left half of c": QPoint(rect.left() + 4, rect.center().y()),
             "right half of c": QPoint(rect.right() - 4, rect.center().y()),
             "after the last": QPoint(tray.viewport().width() - 5,
                                      tray.viewport().height() - 5)}[where]
    drop = drop_card(qapp, tray, 0, point, monkeypatch)
    assert names(dialog) == expected
    assert tray.count() == 4
    # Not a Move: on a Move the view would delete the card it moved.
    assert drop.dropAction() == Qt.DropAction.CopyAction
    assert os.path.basename(dialog.out_path.text()).startswith(
        os.path.splitext(expected[0])[0])


def test_moving_several_cards_keeps_their_order(merge, tmp_path):
    dialog = merge(*[make(tmp_path, n, 1) for n in ("a.pdf", "b.pdf", "c.pdf", "d.pdf")])
    dialog.tray.move_rows_to([0, 2], 4)
    assert names(dialog) == ["b.pdf", "d.pdf", "a.pdf", "c.pdf"]
    dialog.tray.move_rows_to([3], 0)
    assert names(dialog) == ["c.pdf", "b.pdf", "d.pdf", "a.pdf"]


# ------------------------------------------------- files it cannot use
@pytest.fixture
def unusable(tmp_path):
    locked_file = make(tmp_path, "locked.pdf", 2,
                       encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="x")
    broken = os.path.join(str(tmp_path), "broken.pdf")
    with open(broken, "wb") as f:
        f.write(b"%PDF-1.4 not really a pdf")
    return locked_file, broken


def test_a_file_it_cannot_use_says_so_on_its_card(qapp, merge, tmp_path, unusable):
    dialog = merge(make(tmp_path, "a.pdf", 3), *unusable)
    tray = dialog.tray
    assert wait_for(qapp, lambda: all(tray.item(i).text().count("\n")
                                      for i in range(3)))
    assert tray.item(0).text().endswith("3 pages")
    assert tray.item(1).text().endswith("Password protected")
    assert tray.item(2).text().endswith("Cannot be read")


def test_choose_pages_says_why_instead_of_still_reading(qapp, merge, tmp_path,
                                                       unusable, monkeypatch):
    said = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(
        lambda *a, **k: said.append(a[2])))
    dialog = merge(make(tmp_path, "a.pdf", 3), *unusable)
    assert wait_for(qapp, lambda: dialog.tray.item(2).text().endswith("read"))
    for row in (1, 2):
        dialog.tray.clearSelection()
        dialog.tray.item(row).setSelected(True)
        dialog._edit_pages()
    assert "password" in said[0] and "Still reading" not in said[0]
    assert "cannot be read" in said[1]


def test_merge_refuses_before_starting(qapp, merge, tmp_path, unusable,
                                       monkeypatch):
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(
        lambda *a, **k: warned.append(a[2])))
    dialog = merge(make(tmp_path, "a.pdf", 3), *unusable)
    assert wait_for(qapp, lambda: dialog.tray.item(2).text().endswith("read"))
    out = os.path.join(str(tmp_path), "out.pdf")
    dialog.out_path.setText(out)
    dialog.merge_files()
    assert dialog._worker is None, "the merge was started anyway"
    assert "locked.pdf" in warned[0] and "broken.pdf" in warned[0]
    assert not os.path.exists(out)


def test_a_locked_file_open_here_merges(qapp, merge, tmp_path):
    locked_file = make(tmp_path, "locked.pdf", 2,
                       encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="x")
    doc = PDFDocument(locked_file, password="x")
    try:
        dialog = merge(make(tmp_path, "a.pdf", 1), locked_file)
        assert wait_for(qapp, lambda: dialog.tray.item(1).text().endswith("2 pages"))
    finally:
        doc.close()


# ---------------------------------------------------------------- cancel
def test_merge_stops_when_told_and_writes_nothing(tmp_path):
    files = [make(tmp_path, "a.pdf", 5), make(tmp_path, "b.pdf", 5)]
    out = os.path.join(str(tmp_path), "out.pdf")
    asked = []

    def stop_on_the_third_question():
        asked.append(1)
        return len(asked) >= 3
    with pytest.raises(MergeCancelled):
        merge_pdfs(files, out, should_cancel=stop_on_the_third_question)
    assert not os.path.exists(out)
    merge_pdfs(files, out, should_cancel=lambda: False)
    assert len(texts_of(out)) == 10


def test_a_cancelled_worker_writes_nothing(qapp, tmp_path):
    from ui.merge_dialog import MergeWorker
    files = [make(tmp_path, "a.pdf", 2), make(tmp_path, "b.pdf", 2)]
    out = os.path.join(str(tmp_path), "out.pdf")
    worker = MergeWorker(files, out, False, [None, None])
    done, failed = [], []
    worker.finished_ok.connect(done.append)
    worker.failed.connect(failed.append)
    worker.cancel()
    worker.run()
    assert not os.path.exists(out) and not done and not failed


def test_cancel_stops_the_merge_and_waits_for_it(merge, tmp_path):
    dialog = merge(make(tmp_path, "a.pdf", 1))

    class Running:
        cancelled = False
        waited = None

        def isRunning(self):
            return True

        def cancel(self):
            self.cancelled = True

        def wait(self, *limit):
            self.waited = limit

    worker = dialog._worker = Running()
    dialog._stop_threads()
    assert worker.cancelled, "Cancel let the merge run on and write the file"
    assert worker.waited == (), "a limited wait can let go of a running thread"
    dialog._worker = None


# ----------------------------------------------------- the suggested name
def test_the_name_follows_the_first_card(merge, tmp_path):
    dialog = merge(make(tmp_path, "a.pdf", 1), make(tmp_path, "b.pdf", 1))
    assert os.path.basename(dialog.out_path.text()) == "a (merged).pdf"
    dialog.tray.clearSelection()
    dialog.tray.item(1).setSelected(True)
    dialog.move_selected(-1)
    assert os.path.basename(dialog.out_path.text()) == "b (merged).pdf"


def test_a_name_typed_by_hand_is_left_alone(merge, tmp_path):
    dialog = merge(make(tmp_path, "a.pdf", 1), make(tmp_path, "b.pdf", 1))
    mine = os.path.join(str(tmp_path), "mine.pdf")
    dialog.out_path.setText(mine)
    dialog._output_typed(mine)          # as textEdited delivers it
    dialog.tray.move_rows_to([1], 0)
    dialog.tray.order_changed.emit()
    dialog.move_selected(1)
    assert dialog.out_path.text() == mine


# ------------------------------------------------- the open document
def test_merge_asks_before_using_an_old_copy(qapp, fresh_window, tmp_path,
                                             monkeypatch):
    import ui.merge_dialog as md
    made = []
    monkeypatch.setattr(md.MergeDialog, "exec", lambda self: made.append(self) or 0)
    a = make(tmp_path, "a.pdf", 3)
    window = fresh_window
    window.open_file(a)
    settle(qapp, 200)
    window.pdf_doc.delete_pages([1])

    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Cancel))
    window.show_merge_dialog()
    assert not made, "Merge opened on the file with the deleted page in it"

    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Save))
    window.show_merge_dialog()
    assert made and texts_of(a) == ["A 1", "A 3"]
    for dialog in made:
        dialog._stop_threads()
        dialog.close()


# ============================================================== rearrange
@pytest.fixture
def rearrange_in(qapp, fresh_window, tmp_path, monkeypatch):
    """Run the Rearrange window on the open document, doing `action` in it
    and pressing Apply."""
    import ui.rearrange_dialog as rd
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.No))

    def run(action, apply=True):
        def exec_(self):
            action(self)
            return 1 if apply else 0
        monkeypatch.setattr(rd.RearrangeDialog, "exec", exec_)
        fresh_window.show_rearrange_dialog()
        settle(qapp, 50)
    yield run
    if fresh_window.pdf_doc:
        fresh_window.pdf_doc._is_modified = False


@pytest.fixture
def small(qapp, fresh_window, tmp_path):
    path = make(tmp_path, "small.pdf", 3)
    fresh_window.open_file(path)
    settle(qapp, 200)
    return fresh_window.pdf_doc


def test_undo_takes_away_pages_added_from_a_file(small, rearrange_in, tmp_path):
    extra = make(tmp_path, "extra.pdf", 2)
    rearrange_in(lambda dlg: dlg._insert_files([extra]))
    assert page_texts(small) == ["S 1", "S 2", "S 3", "E 1", "E 2"]
    assert small.is_modified and small.can_undo
    small.undo()
    assert page_texts(small) == ["S 1", "S 2", "S 3"], \
        "Undo left the added pages in"
    small.redo()
    assert page_texts(small) == ["S 1", "S 2", "S 3", "E 1", "E 2"]


def test_undo_takes_away_a_copied_page(small, rearrange_in):
    def copy_first(dlg):
        dlg.list_widget.item(0).setSelected(True)
        dlg._duplicate_selected()
    rearrange_in(copy_first)
    assert page_texts(small) == ["S 1", "S 1", "S 2", "S 3"]
    small.undo()
    assert page_texts(small) == ["S 1", "S 2", "S 3"], \
        "Undo moved the copy to the end instead of removing it"


def test_copied_pages_reach_the_document_in_order(small, rearrange_in):
    def copy_two(dlg):
        dlg.list_widget.item(0).setSelected(True)
        dlg.list_widget.item(1).setSelected(True)
        dlg._duplicate_selected()
    rearrange_in(copy_two)
    assert page_texts(small) == ["S 1", "S 2", "S 1", "S 2", "S 3"]
    small.undo()
    assert page_texts(small) == ["S 1", "S 2", "S 3"]


def test_one_undo_takes_back_the_whole_visit(small, rearrange_in, tmp_path):
    extra = make(tmp_path, "extra.pdf", 2)

    def busy(dlg):
        dlg._insert_files([extra], drop_row=1)     # E 1, E 2 after S 1
        lw = dlg.list_widget
        lw.item(3).setSelected(True)               # S 2
        dlg._delete_selected()
        lw.clearSelection()
        lw.item(0).setSelected(True)
        dlg._rotate_selected(90)
    rearrange_in(busy)
    assert page_texts(small) == ["S 1", "E 1", "E 2", "S 3"]
    assert small.doc[0].rotation == 90
    small.undo()
    assert page_texts(small) == ["S 1", "S 2", "S 3"]
    assert small.doc[0].rotation == 0
    assert not small.can_undo


def test_an_added_page_dropped_in_the_list_can_be_deleted_again(small,
                                                                rearrange_in,
                                                                tmp_path):
    extra = make(tmp_path, "extra.pdf", 2)

    def add_then_drop_one(dlg):
        dlg._insert_files([extra])
        dlg.list_widget.item(3).setSelected(True)  # E 1
        dlg._delete_selected()
    rearrange_in(add_then_drop_one)
    assert page_texts(small) == ["S 1", "S 2", "S 3", "E 2"]
    small.undo()
    assert page_texts(small) == ["S 1", "S 2", "S 3"]


def test_cancel_still_leaves_nothing_behind(small, rearrange_in, tmp_path):
    extra = make(tmp_path, "extra.pdf", 2)
    rearrange_in(lambda dlg: dlg._insert_files([extra]), apply=False)
    assert page_texts(small) == ["S 1", "S 2", "S 3"]
    assert not small.can_undo


@pytest.mark.parametrize("width,height,landscape", [(4000, 3000, True),
                                                    (1200, 1800, False)])
def test_a_photo_comes_in_the_size_of_the_pages(small, rearrange_in, tmp_path,
                                                width, height, landscape):
    photo = os.path.join(str(tmp_path), "photo.png")
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(120, 160, 200))
    image.save(photo)
    rearrange_in(lambda dlg: dlg._insert_files([photo]))
    first = small.doc[0].rect
    page = small.doc[small.page_count - 1]
    short, long_ = sorted((first.width, first.height))
    expected = (long_, short) if landscape else (short, long_)
    assert (round(page.rect.width), round(page.rect.height)) == \
        (round(expected[0]), round(expected[1])), \
        "a %d x %d photo came in at %.0f x %.0f cm" % (
            width, height, page.rect.width / 72 * 2.54, page.rect.height / 72 * 2.54)
    placed = page.get_image_rects(page.get_images()[0][0])[0]
    assert page.rect.contains(placed)
    # the whole picture, as large as fits, not stretched
    assert abs(placed.width / placed.height - width / height) < 0.01
    assert max(placed.width / page.rect.width, placed.height / page.rect.height) > 0.99


def test_a_locked_file_open_here_can_be_added(small, rearrange_in, tmp_path):
    locked_file = make(tmp_path, "locked.pdf", 2,
                       encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="x")
    other = PDFDocument(locked_file, password="x")
    try:
        rearrange_in(lambda dlg: dlg._insert_files([locked_file]))
    finally:
        other.close()
    assert page_texts(small) == ["S 1", "S 2", "S 3", "L 1", "L 2"]


def test_the_window_title_is_plain(small, qapp):
    from ui.rearrange_dialog import RearrangeDialog
    dialog = RearrangeDialog(small)
    try:
        assert dialog.windowTitle() == "Rearrange Pages"
    finally:
        dialog.reject()
