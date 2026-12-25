# -*- coding: utf-8 -*-
"""
The 7.5 changes: paper remembered per printer, the print window's choices kept
apart, a caption that names the sheet, the error log in the Help menu, and
thumbnails that are only redrawn when their page changed.

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer
from PyQt6.QtGui import QPageSize
from PyQt6.QtPrintSupport import QPrinterInfo

from core.pdf_operations import PDFDocument


def settle(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


@pytest.fixture
def clean_session():
    from ui.print_state import reset_print_session
    reset_print_session()
    yield
    reset_print_session()


@pytest.fixture
def five_pages(tmp_path):
    doc = fitz.open()
    for i in range(5):
        doc.new_page(width=595, height=842).insert_text(
            (80, 120), "PAGE %d" % (i + 1), fontsize=50)
    path = str(tmp_path / "five.pdf")
    doc.save(path)
    doc.close()
    return path


def open_dialog(qapp, path):
    from ui.print_dialog import PrintDialog
    doc = PDFDocument(path)
    dialog = PrintDialog(doc)
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 20000 and dialog.printer_combo.count() == 0:
        qapp.processEvents()
    settle(qapp, 600)
    return doc, dialog


def close(dialog, doc):
    dialog._wait_for_threads()
    dialog.close()
    doc.close()


def pick(dialog, qapp, starts_with):
    for i in range(dialog.combo_paper.count()):
        if dialog.combo_paper.itemText(i).lower().startswith(starts_with):
            dialog.combo_paper.setCurrentIndex(i)
            settle(qapp, 500)
            return True
    return False


# ================================================ one choice per question
def test_landscape_does_not_untick_the_pages(qapp, five_pages, clean_session):
    """Six radio buttons shared a parent and were treated as one choice."""
    doc, dialog = open_dialog(qapp, five_pages)
    try:
        dialog.radio_landscape.setChecked(True)
        settle(qapp, 150)
        assert dialog.radio_all.isChecked(), "All pages was unticked"
        assert not dialog.radio_auto_orient.isChecked()
    finally:
        close(dialog, doc)


def test_a_range_then_landscape_prints_the_range(qapp, five_pages,
                                                 clean_session, monkeypatch):
    """The reported shape of it: pages 2-3 in landscape went out as all five."""
    from core.printer import PDFPrinter
    sent = []
    monkeypatch.setattr(PDFPrinter, "print_document",
                        lambda self, **kw: sent.append(kw) or True)
    doc, dialog = open_dialog(qapp, five_pages)
    try:
        dialog.radio_pages.setChecked(True)
        dialog.line_pages.setText("2-3")
        settle(qapp, 150)
        dialog.radio_landscape.setChecked(True)
        settle(qapp, 150)
        dialog._print_document()
        settle(qapp, 200)
        assert sent, "nothing was sent"
        assert sent[0]["page_numbers"] == [1, 2]
        assert sent[0]["orientation"] == "landscape"
    finally:
        close(dialog, doc)


def test_portrait_survives_choosing_the_current_page(qapp, five_pages,
                                                     clean_session,
                                                     monkeypatch):
    """And the other way round: Portrait went out as landscape."""
    from core.printer import PDFPrinter
    sent = []
    monkeypatch.setattr(PDFPrinter, "print_document",
                        lambda self, **kw: sent.append(kw) or True)
    # A job printed first, so the second window opens by restoring it --
    # the order a person works in, and the one that went wrong.
    doc, dialog = open_dialog(qapp, five_pages)
    try:
        dialog._print_document()
        settle(qapp, 200)
    finally:
        close(dialog, doc)
    sent.clear()

    doc, dialog = open_dialog(qapp, five_pages)
    try:
        if dialog.printer_combo.count() < 2:
            pytest.skip("needs a second printer to switch to")
        # Choosing another printer resets the window, which is what left the
        # six shared buttons in the state that sent Portrait out in landscape.
        dialog.printer_combo.setCurrentIndex(
            (dialog.printer_combo.currentIndex() + 1)
            % dialog.printer_combo.count())
        settle(qapp, 600)
        dialog.radio_portrait.setChecked(True)
        settle(qapp, 150)
        dialog.radio_current.setChecked(True)
        settle(qapp, 150)
        dialog._print_document()
        settle(qapp, 200)
        assert sent[0]["orientation"] == "portrait"
        assert len(sent[0]["page_numbers"]) == 1
    finally:
        close(dialog, doc)


def test_exactly_one_button_of_each_set_is_ever_ticked(qapp, five_pages,
                                                       clean_session):
    doc, dialog = open_dialog(qapp, five_pages)
    sets = [
        (dialog.radio_all, dialog.radio_current, dialog.radio_pages),
        (dialog.radio_auto_orient, dialog.radio_portrait,
         dialog.radio_landscape),
        (dialog.radio_fit, dialog.radio_actual, dialog.radio_shrink,
         dialog.radio_custom),
    ]
    try:
        for group in sets:
            for button in group:
                button.setChecked(True)
                settle(qapp, 60)
                for other in sets:
                    ticked = [b.text() for b in other if b.isChecked()]
                    assert len(ticked) == 1, ticked
    finally:
        close(dialog, doc)


# ================================================== the paper remembered
def a_printer_that_keeps(size_id):
    from core import win_paper
    for info in QPrinterInfo.availablePrinters():
        if win_paper.driver_keeps(info.printerName(),
                                  QPageSize(size_id)) is not False:
            return info.printerName()
    return None


def test_the_paper_is_remembered_between_openings(qapp, five_pages,
                                                  clean_session):
    """Reopening the window used to show A4 in the list over an A5 sheet."""
    name = a_printer_that_keeps(QPageSize.PageSizeId.A5)
    if not name:
        pytest.skip("no printer here takes A5")
    doc, dialog = open_dialog(qapp, five_pages)
    try:
        dialog.printer_combo.setCurrentIndex(dialog.printer_combo.findText(name))
        settle(qapp, 800)
        assert pick(dialog, qapp, "a5")
        dialog._save_session_settings()
    finally:
        close(dialog, doc)

    doc, dialog = open_dialog(qapp, five_pages)
    try:
        dialog.printer_combo.setCurrentIndex(dialog.printer_combo.findText(name))
        settle(qapp, 800)
        width, _ = dialog._current_paper_inches()
        assert 5.5 < width < 6.2, "the sheet is %.1f in wide" % width
        assert dialog.combo_paper.currentText().lower().startswith("a5"), \
            "the list says %r over an A5 sheet" % dialog.combo_paper.currentText()
    finally:
        close(dialog, doc)


def test_the_paper_is_remembered_after_a_restart(qapp, five_pages,
                                                 clean_session):
    """A fresh session has nothing in memory but what was saved to disk."""
    name = a_printer_that_keeps(QPageSize.PageSizeId.A5)
    if not name:
        pytest.skip("no printer here takes A5")
    doc, dialog = open_dialog(qapp, five_pages)
    try:
        dialog.printer_combo.setCurrentIndex(dialog.printer_combo.findText(name))
        settle(qapp, 800)
        assert pick(dialog, qapp, "a5")
    finally:
        close(dialog, doc)

    from ui.print_state import reset_print_session
    reset_print_session()                       # as a new start of the program

    doc, dialog = open_dialog(qapp, five_pages)
    try:
        dialog.printer_combo.setCurrentIndex(dialog.printer_combo.findText(name))
        settle(qapp, 800)
        assert dialog.combo_paper.currentText().lower().startswith("a5")
    finally:
        close(dialog, doc)


def test_each_printer_keeps_its_own_paper():
    from ui.print_state import remember_paper, remembered_paper
    remember_paper("Printer One", QPageSize(QPageSize.PageSizeId.A5))
    remember_paper("Printer Two", QPageSize(QPageSize.PageSizeId.A3))
    one = remembered_paper("Printer One")
    two = remembered_paper("Printer Two")
    assert round(one[0]) == 148 and round(one[1]) == 210
    assert round(two[0]) == 297 and round(two[1]) == 420
    assert remembered_paper("Never Used") is None


def test_a_network_printer_name_is_safe_to_keep():
    """\\\\server\\printer: a backslash is a sub-key to QSettings."""
    from ui.print_state import remember_paper, remembered_paper
    name = "\\\\office-server\\HP LaserJet (Floor 2)"
    remember_paper(name, QPageSize(QPageSize.PageSizeId.A5))
    kept = remembered_paper(name)
    assert kept is not None and round(kept[0]) == 148


# ============================================================ the caption
def test_the_caption_names_the_sheet(qapp, five_pages, clean_session):
    """A4, A5 and A3 are the same shape; only the caption tells them apart."""
    name = a_printer_that_keeps(QPageSize.PageSizeId.A5)
    if not name:
        pytest.skip("no printer here takes A5")
    doc, dialog = open_dialog(qapp, five_pages)
    try:
        dialog.printer_combo.setCurrentIndex(dialog.printer_combo.findText(name))
        settle(qapp, 800)
        pick(dialog, qapp, "a5")
        said = dialog.lbl_doc_size.text()
        assert said.startswith("A5"), said
        assert "148 × 210 mm" in said, said
        assert "Portrait" in said

        dialog.radio_landscape.setChecked(True)
        settle(qapp, 300)
        said = dialog.lbl_doc_size.text()
        assert "210 × 148 mm" in said and "Landscape" in said, said
    finally:
        close(dialog, doc)


# ========================================================== the error log
def test_the_error_log_is_in_the_help_menu(qapp, fresh_window):
    titles = [a.text() for a in fresh_window.menuBar().actions()]
    help_menu = [a.menu() for a in fresh_window.menuBar().actions()
                 if a.text() == "Help"][0]
    assert "Open Error Log" in [a.text() for a in help_menu.actions()], titles


def test_an_empty_log_is_said_to_be_empty(qapp, fresh_window, monkeypatch):
    from core import crash_guard
    from PyQt6.QtWidgets import QMessageBox
    said = []
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: said.append(a[2])))
    path = crash_guard.log_path()
    kept = open(path, "rb").read() if os.path.exists(path) else None
    try:
        open(path, "w").close()
        fresh_window.show_error_log()
        assert said and "empty" in said[0]
    finally:
        if kept is not None:
            open(path, "wb").write(kept)


def test_a_log_with_something_in_it_is_opened(qapp, fresh_window, monkeypatch):
    from core import crash_guard
    from PyQt6.QtGui import QDesktopServices
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl",
                        staticmethod(lambda url: opened.append(url) or True))
    crash_guard.write_entry("\n" + "=" * 72 + "\nsomething went wrong\n")
    fresh_window.show_error_log()
    assert opened, "the log was not opened"
    assert opened[0].toLocalFile().endswith("crash.log")


# ================================================ thumbnails kept, not redrawn
@pytest.fixture
def forty_pages(tmp_path):
    doc = fitz.open()
    for i in range(40):
        doc.new_page(width=595, height=842).insert_text(
            (80, 120), "PAGE %d" % (i + 1), fontsize=50)
    path = str(tmp_path / "forty.pdf")
    doc.save(path)
    doc.close()
    return path


def open_fully(qapp, window, path):
    window.open_file(path)
    wait_loaded(qapp, window)
    return window._current_tab


def wait_loaded(qapp, window):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < 20000:
        qapp.processEvents()
        tab = window._current_tab
        loader = getattr(tab, "thumbnail_loader", None)
        if tab.thumbnail_view.count() >= window.pdf_doc.page_count and \
                (loader is None or not loader.isRunning()):
            break
    settle(qapp, 200)


def keys_shown(tab):
    from ui.window_thumbnails import _KEY_ROLE
    return [tab.thumbnail_view.item(i).data(_KEY_ROLE)
            for i in range(tab.thumbnail_view.count())]


def keys_of(window):
    doc = window.pdf_doc.doc
    return [(doc[i].xref, doc[i].rotation) for i in range(doc.page_count)]


def count_drawing(monkeypatch):
    from ui.window_thumbnails import ThumbnailLoader
    drawn = []
    real = ThumbnailLoader._draw

    def counting(page, *sharpness):
        drawn.append(page.number)
        return real(page, *sharpness)

    monkeypatch.setattr(ThumbnailLoader, "_draw", staticmethod(counting))
    return drawn


def test_turning_one_page_draws_one_page(qapp, fresh_window, forty_pages,
                                         monkeypatch):
    window = fresh_window
    tab = open_fully(qapp, window, forty_pages)
    drawn = count_drawing(monkeypatch)
    window.rotate_pages([39], 90)
    wait_loaded(qapp, window)
    assert drawn == [39], "drew pages %s for one turned page" % drawn
    assert keys_shown(tab) == keys_of(window)


def test_deleting_a_page_draws_nothing(qapp, fresh_window, forty_pages,
                                       monkeypatch):
    window = fresh_window
    tab = open_fully(qapp, window, forty_pages)
    drawn = count_drawing(monkeypatch)
    window.delete_pages([0])
    wait_loaded(qapp, window)
    assert drawn == []
    assert tab.thumbnail_view.count() == 39
    assert keys_shown(tab) == keys_of(window), \
        "a thumbnail is showing a different page from the one under it"


def test_every_thumbnail_still_shows_its_own_page(qapp, fresh_window,
                                                  forty_pages):
    """The whole point of reusing pictures is lost if one lands in the wrong place."""
    window = fresh_window
    tab = open_fully(qapp, window, forty_pages)
    window.rotate_pages([5, 6], 90)
    wait_loaded(qapp, window)
    window.delete_pages([2])
    wait_loaded(qapp, window)
    window.undo()
    wait_loaded(qapp, window)
    assert keys_shown(tab) == keys_of(window)
    for row in range(tab.thumbnail_view.count()):
        assert tab.thumbnail_view.item(row).text() == "Page %d" % (row + 1)


def test_nothing_is_reused_after_saving(qapp, fresh_window, forty_pages,
                                        monkeypatch):
    """Saving renumbers the file's objects, so old numbers mean nothing."""
    window = fresh_window
    tab = open_fully(qapp, window, forty_pages)
    window.rotate_pages([0], 90)
    wait_loaded(qapp, window)
    window.save_file()
    settle(qapp, 300)
    drawn = count_drawing(monkeypatch)
    window.rotate_pages([1], 90)
    wait_loaded(qapp, window)
    assert len(drawn) == 40, "pictures from before the save were reused"
    assert keys_shown(tab) == keys_of(window)
