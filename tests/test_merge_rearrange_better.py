# -*- coding: utf-8 -*-
"""
Merge and Rearrange made faster and better, each change measured first.

Rearrange
  * It drew every page before it appeared: 1.6-2.2 s frozen on 100 pages.
    It now opens at once and draws behind the window.
  * Rotate and Reset All drew the pages again (1.0 s and 1.9 s).
  * It was not modal: it showed itself before exec(), so the main window
    stayed usable behind it and Ctrl+Z, Ctrl+S and Ctrl+M reached through.
  * A copy of page 6 read "Page 9"; an added file's pages "Page 10".
  * The Delete key did nothing.

Merge
  * The files' bookmarks were dropped: three in, none out.
  * The merged file went to whatever program Windows opens PDFs with.
  * The Delete key did nothing; Choose Pages was a box to type numbers in.

Both: the drawing thread kept Python's lock, so the window froze for up to a
second at a time while pages were drawn.

Design & development: Jaafer Sabah
"""
import os
import threading

import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QMessageBox


def settle(qapp, rounds=30):
    for _ in range(rounds):
        qapp.processEvents()


def wait_for(qapp, test, ms=10000):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms and not test():
        qapp.processEvents()
    return test()


def make(folder, name, pages, toc=None):
    path = os.path.join(str(folder), name)
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 90), "%s %d" % (name[0].upper(), i + 1))
    if toc:
        doc.set_toc(toc)
    doc.save(path)
    doc.close()
    return path


# ============================================================= rearrange
@pytest.fixture
def document(qapp, tmp_path):
    from core.pdf_operations import PDFDocument
    doc = PDFDocument(make(tmp_path, "doc.pdf", 12))
    yield doc
    doc.close()


@pytest.fixture
def rearrange(qapp, document, monkeypatch):
    import ui.rearrange_dialog as rd
    calls = []
    real = rd.draw_page

    def counting(page, size=rd.DRAW_SIZE):
        calls.append(threading.current_thread() is threading.main_thread())
        return real(page, size)
    monkeypatch.setattr(rd, "draw_page", counting)
    dialog = rd.RearrangeDialog(document)
    dialog.calls = calls
    yield dialog
    dialog.reject()


def test_the_window_opens_without_drawing_the_pages(qapp, rearrange, document):
    assert rearrange.list_widget.count() == document.page_count
    assert not any(rearrange.calls), "pages were drawn on the window's thread"
    assert wait_for(qapp, lambda: len(rearrange._pictures) == document.page_count)
    assert rearrange.calls and not any(rearrange.calls)


def test_turning_and_resetting_draw_nothing_again(qapp, rearrange, document):
    assert wait_for(qapp, lambda: len(rearrange._pictures) == document.page_count)
    drawn = len(rearrange.calls)
    rearrange.list_widget.selectAll()
    rearrange._rotate_selected(90)
    rearrange._reset_all()
    settle(qapp)
    assert len(rearrange.calls) == drawn, "pages were drawn again"


def test_a_turned_card_shows_the_page_on_its_side(qapp, rearrange, document):
    assert wait_for(qapp, lambda: len(rearrange._pictures) == document.page_count)
    item = rearrange.list_widget.item(0)
    upright = item.icon().availableSizes()[0]
    item.setSelected(True)
    rearrange._rotate_selected(90)
    turned = item.icon().availableSizes()[0]
    assert turned.width() > turned.height() and upright.height() > upright.width()


def test_the_window_is_not_shown_before_it_is_run(rearrange):
    """Shown in __init__, exec() could not make it modal."""
    assert not rearrange.isVisible()
    assert rearrange.windowState() & Qt.WindowState.WindowMaximized


def test_the_main_window_cannot_be_used_behind_it(qapp, fresh_window, tmp_path,
                                                   monkeypatch):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtGui import QGuiApplication
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.No))
    window = fresh_window
    window.open_file(make(tmp_path, "a.pdf", 6))
    settle(qapp, 200)
    window.pdf_doc.delete_pages([5])
    window._reload_thumbnails()
    settle(qapp, 100)
    seen = {}

    def inside():
        dialog = QGuiApplication.modalWindow()
        seen["modal"] = dialog is not None
        widget = qapp.activeModalWidget() or qapp.focusWidget()
        target = getattr(widget, "list_widget", widget) or window
        for key in (Qt.Key.Key_Z, Qt.Key.Key_S):
            QTest.keyClick(target, key, Qt.KeyboardModifier.ControlModifier)
        settle(qapp, 20)
        seen["pages"] = window.pdf_doc.page_count
        seen["modified"] = window.pdf_doc.is_modified
        for top in qapp.topLevelWidgets():
            if top.__class__.__name__ == "RearrangeDialog" and top.isVisible():
                top.reject()
    QTimer.singleShot(300, inside)
    window.show_rearrange_dialog()
    assert seen["modal"], "Rearrange is not modal"
    assert seen["pages"] == 5, "Ctrl+Z undid an edit underneath the window"
    assert seen["modified"], "Ctrl+S saved underneath the window"
    window.pdf_doc._is_modified = False


def test_copies_and_added_pages_say_what_they_are(qapp, rearrange, tmp_path):
    lw = rearrange.list_widget
    lw.item(5).setSelected(True)
    rearrange._duplicate_selected()
    lw.clearSelection()
    lw.item(6).setSelected(True)
    rearrange._duplicate_selected()                 # a copy of the copy
    rearrange._insert_files([make(tmp_path, "report.pdf", 2),
                             make(tmp_path, "cover.pdf", 1)])
    labels = [lw.item(i).text() for i in range(lw.count())]
    assert labels[5:8] == ["Page 6", "Page 6 · copy", "Page 6 · copy"]
    assert labels[-3:] == ["report · p.1", "report · p.2", "cover"]
    rearrange.discard_added_pages()


def test_a_copy_shows_its_page_at_once(qapp, rearrange, document):
    assert wait_for(qapp, lambda: len(rearrange._pictures) == document.page_count)
    drawn = len(rearrange.calls)
    rearrange.list_widget.item(2).setSelected(True)
    rearrange._duplicate_selected()
    settle(qapp)
    assert len(rearrange.calls) == drawn
    rearrange.discard_added_pages()


def test_the_delete_key_deletes(qapp, rearrange):
    rearrange.show()
    rearrange.activateWindow()
    QTest.qWaitForWindowActive(rearrange)
    lw = rearrange.list_widget
    lw.item(0).setSelected(True)
    lw.item(1).setSelected(True)
    lw.setFocus()
    QTest.keyClick(lw, Qt.Key.Key_Delete)
    assert lw.count() == 10
    assert rearrange.lbl_status.text().startswith("10 pages")


def test_closing_stops_the_drawing(qapp, rearrange):
    drawers = list(rearrange._drawers)
    rearrange.reject()
    assert not rearrange._drawers
    assert not any(d.isRunning() for d in drawers)


def test_the_caption_follows_the_theme(qapp, rearrange):
    import ui.styles as styles
    from PyQt6.QtWidgets import QLabel
    caption = [l for l in rearrange.findChildren(QLabel) if l.text().startswith("Drag")][0]
    before = qapp.styleSheet()
    try:
        for mode in ("dark", "light"):
            styles.set_theme_mode(mode)
            qapp.setStyleSheet(styles.get_main_stylesheet())
            caption.ensurePolished()
            shown = caption.palette().color(caption.foregroundRole()).name()
            assert shown.upper() == styles.get_current_theme()["TEXT_SECONDARY"].upper()
    finally:
        styles.set_theme_mode("light")
        qapp.setStyleSheet(before)


# ================================================================= merge
def test_the_bookmarks_come_along(tmp_path):
    from core.pdf_operations import merge_pdfs
    a = make(tmp_path, "first.pdf", 3, [[1, "Intro", 1], [2, "Detail", 2], [1, "Results", 3]])
    b = make(tmp_path, "second.pdf", 2, [[1, "Appendix", 2]])
    out = str(tmp_path / "out.pdf")
    merge_pdfs([a, b], out)
    with fitz.open(out) as f:
        assert f.get_toc(simple=True) == [[1, "Intro", 1], [2, "Detail", 2],
                                          [1, "Results", 3], [1, "Appendix", 5]]
    merge_pdfs([a, b], out, file_bookmarks=True)
    with fitz.open(out) as f:
        assert f.get_toc(simple=True) == [
            [1, "first", 1], [2, "Intro", 1], [3, "Detail", 2], [2, "Results", 3],
            [1, "second", 4], [2, "Appendix", 5]]


def test_bookmarks_follow_the_chosen_pages(tmp_path):
    from core.pdf_operations import merge_pdfs
    a = make(tmp_path, "first.pdf", 3, [[1, "Intro", 1], [2, "Detail", 2], [1, "Results", 3]])
    b = make(tmp_path, "second.pdf", 2)
    out = str(tmp_path / "out.pdf")
    # Page 1 left out: "Intro" goes, and "Detail" under it moves up.
    merge_pdfs([b, a], out, page_selections=[None, [1, 2]])
    with fitz.open(out) as f:
        assert f.get_toc(simple=True) == [[1, "Detail", 3], [1, "Results", 4]]
    merge_pdfs([a, b], out, interleave=True)
    with fitz.open(out) as f:
        # interleaved: first 1, second 1, first 2, second 2, first 3
        assert f.get_toc(simple=True) == [[1, "Intro", 1], [2, "Detail", 3],
                                          [1, "Results", 5]]


def test_runs_of_pages_keep_their_order():
    from core.pdf_operations import _runs
    assert _runs([0, 1, 2, 7, 8, 4]) == [(0, 2), (7, 8), (4, 4)]
    assert _runs([3, 2, 1]) == [(3, 3), (2, 2), (1, 1)]
    assert _runs([]) == []


def test_chosen_pages_in_any_order_are_merged_in_that_order(tmp_path):
    from core.pdf_operations import merge_pdfs
    a = make(tmp_path, "a.pdf", 5)
    out = str(tmp_path / "out.pdf")
    merge_pdfs([a, a], out, page_selections=[[4, 0, 1], [2]])
    with fitz.open(out) as f:
        assert [f[i].get_text().strip() for i in range(len(f))] == ["A 5", "A 1", "A 2", "A 3"]


@pytest.fixture
def merge(qapp, tmp_path):
    from ui.merge_dialog import MergeDialog, ROLE_TOTAL
    made = []

    def open_with(*files, parent=None):
        dialog = MergeDialog(parent, initial_files=list(files))
        dialog.show()
        wait_for(qapp, lambda: all(dialog.tray.item(i).data(ROLE_TOTAL)
                                   for i in range(dialog.tray.count())))
        made.append(dialog)
        return dialog
    yield open_with
    for dialog in made:
        dialog._stop_threads()
        dialog.close()


def test_merge_delete_key(qapp, merge, tmp_path):
    dialog = merge(make(tmp_path, "a.pdf", 1), make(tmp_path, "b.pdf", 1))
    dialog.activateWindow()
    QTest.qWaitForWindowActive(dialog)
    dialog.tray.item(0).setSelected(True)
    dialog.tray.setFocus()
    QTest.keyClick(dialog.tray, Qt.Key.Key_Delete)
    assert [os.path.basename(p) for p in dialog.paths()] == ["b.pdf"]


def test_the_result_opens_in_this_program(qapp, merge, tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QWidget
    opened, handed = [], []

    class Window(QWidget):
        def open_file(self, path):
            opened.append(path)
    host = Window()
    monkeypatch.setattr(os, "startfile", lambda p: handed.append(p), raising=False)
    dialog = merge(make(tmp_path, "a.pdf", 1), make(tmp_path, "b.pdf", 1), parent=host)
    out = str(tmp_path / "out.pdf")
    dialog.out_path.setText(out)
    dialog.chk_open_after.setChecked(True)
    dialog.merge_files()
    dialog._worker.wait()
    assert wait_for(qapp, lambda: opened, 5000)
    assert opened == [out] and not handed


def test_the_bookmark_box_reaches_the_merge(qapp, merge, tmp_path):
    dialog = merge(make(tmp_path, "a.pdf", 1), make(tmp_path, "b.pdf", 1))
    out = str(tmp_path / "out.pdf")
    dialog.out_path.setText(out)
    dialog.chk_open_after.setChecked(False)
    assert dialog.chk_bookmarks.isChecked()
    dialog.merge_files()
    dialog._worker.wait()
    with fitz.open(out) as f:
        assert [e[1] for e in f.get_toc()] == ["a", "b"]


# ------------------------------------------------------------ page picker
@pytest.fixture
def picker(qapp, tmp_path):
    from ui.page_picker import PagePicker
    made = []

    def open_with(pages, chosen=None):
        dialog = PagePicker(make(tmp_path, "p.pdf", pages), pages, chosen)
        dialog.show()
        made.append(dialog)
        return dialog
    yield open_with
    for dialog in made:
        dialog.reject()


def test_the_picker_shows_the_pages(qapp, picker):
    dialog = picker(6)
    drawn = []
    dialog._drawer.drawn.connect(lambda i, image: drawn.append(i))
    assert wait_for(qapp, lambda: not dialog._drawer.isRunning())
    settle(qapp)
    assert dialog.pages.count() == 6
    assert dialog.chosen() is None and dialog.range_edit.text() == ""
    assert dialog.lbl_count.text() == "6 of 6 pages"


def test_clicking_a_page_leaves_it_out(qapp, picker):
    dialog = picker(6)
    dialog._toggle_clicked(dialog.pages.item(1))
    dialog._toggle_clicked(dialog.pages.item(4))
    assert dialog.chosen() == [0, 2, 3, 5]
    assert dialog.range_edit.text() == "1, 3-4, 6"
    dialog._toggle_clicked(dialog.pages.item(4))
    assert dialog.chosen() == [0, 2, 3, 4, 5]


def test_quick_buttons_and_space(qapp, picker):
    dialog = picker(6)
    dialog._set_all(lambda i: i % 2 == 0)          # Odd
    assert dialog.chosen() == [0, 2, 4]
    dialog._set_all(lambda i: False)               # None
    assert not dialog.btn_ok.isEnabled()
    dialog.activateWindow()
    QTest.qWaitForWindowActive(dialog)
    dialog.pages.item(3).setSelected(True)
    dialog.pages.setFocus()
    QTest.keyClick(dialog.pages, Qt.Key.Key_Space)
    assert dialog.chosen() == [3] and dialog.btn_ok.isEnabled()


def test_typing_a_range_sets_the_pages(qapp, picker):
    dialog = picker(10, chosen=[0, 1])
    assert dialog.range_edit.text() == "1-2"
    dialog.range_edit.setText("3-5, 9")
    dialog._range_typed("3-5, 9")
    assert dialog.chosen() == [2, 3, 4, 8]
    assert dialog.range_edit.text() == "3-5, 9", "the text was rewritten while typing"
    dialog._range_typed("3-")                        # half typed: nothing moves
    assert dialog.chosen() == [2, 3, 4, 8]


def test_choose_pages_uses_the_picker(qapp, merge, tmp_path, monkeypatch):
    import ui.page_picker as pp
    from ui.merge_dialog import ROLE_PAGES
    monkeypatch.setattr(pp.PagePicker, "exec",
                        lambda self: (self._set_all(lambda i: i < 2), 1)[1])
    dialog = merge(make(tmp_path, "a.pdf", 5), make(tmp_path, "b.pdf", 1))
    dialog.tray.item(0).setSelected(True)
    dialog._edit_pages()
    assert dialog.tray.item(0).data(ROLE_PAGES) == [0, 1]
    assert dialog.tray.item(0).text().endswith("2 / 5 pages")


# ============================================================ breathing
def test_the_drawing_thread_rests_by_the_clock(monkeypatch):
    import ui.breathing as breathing
    rests = []
    clock = [0.0]
    monkeypatch.setattr(breathing.time, "perf_counter", lambda: clock[0])
    monkeypatch.setattr(breathing.time, "sleep", lambda s: rests.append(s))
    breathe = breathing.Breather(every=0.03, pages=25)
    clock[0] += 0.005
    breathe()
    assert len(rests) == 1, "no rest after the first page"
    for _ in range(4):               # four more quick pages, 5 ms each
        clock[0] += 0.005
        breathe()
    assert len(rests) == 1
    clock[0] += 0.2                  # one slow page
    breathe()
    assert len(rests) == 2
    for _ in range(19):              # pages 7-25, no time at all
        breathe()
    assert len(rests) == 2
    breathe()                        # page 26
    assert len(rests) == 3, "no rest after 25 pages"
