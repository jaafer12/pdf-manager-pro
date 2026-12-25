# -*- coding: utf-8 -*-
"""
Saving, each fault measured first on a 150-page scan:

  * After deleting 50 pages and saving, the status bar still said
    "150 Page - 55.0 MB"; the file held 100 pages and 38.5 MB.
  * The first save of every session left "scan150.pdf.bak" beside the file:
    a second full copy, 57.7 MB, that a double click would not open.
  * Save with nothing changed wrote the whole file again.
  * Save As started in whatever folder the last dialog had used, with no
    name; afterwards the title lost "Pro", the status bar kept the old name
    and size, and the new file was not in the recent list.
  * Save As onto a file open in another tab: "cannot remove file ...
    Permission denied".
  * After Save As the search went on reading the old file, and found the
    text of a page deleted before saving.

Design & development: Jaafer Sabah
"""
import os

import fitz
import pytest
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox


def settle(qapp, rounds=150):
    for _ in range(rounds):
        qapp.processEvents()


def make(folder, name, pages=5):
    path = os.path.join(str(folder), name)
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 90), "WORD%d" % (i + 1), fontsize=20)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def window(qapp, fresh_window, monkeypatch):
    said = []
    for kind in ("warning", "critical", "information"):
        monkeypatch.setattr(QMessageBox, kind, staticmethod(
            lambda *a, _k=kind, **k: said.append((_k, a[2]))))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Discard))
    fresh_window.said = said
    yield fresh_window
    for i in range(fresh_window.tab_widget.count()):
        tab = fresh_window.tab_widget.widget(i)
        if getattr(tab, "pdf_doc", None):
            tab.pdf_doc._is_modified = False


def open_in(qapp, window, path):
    window.open_file(path)
    settle(qapp)


# ================================================================== Save
def test_the_status_bar_follows_edits_and_saves(qapp, window, tmp_path):
    path = make(tmp_path, "a.pdf", 6)
    open_in(qapp, window, path)
    assert "6 Page" in window.file_info_label.text()
    window.pdf_doc.delete_pages([0, 1])
    window._reload_thumbnails()
    settle(qapp, 50)
    assert "4 Page" in window.file_info_label.text()
    window.save_file()
    from utils import format_file_size
    assert window.file_info_label.text().endswith(format_file_size(os.path.getsize(path)))


def test_no_copy_is_left_beside_the_file(qapp, window, tmp_path):
    from core import backups
    path = make(tmp_path, "report.pdf", 4)
    open_in(qapp, window, path)
    before = set(backups.all_copies())
    window.pdf_doc.delete_pages([0])
    window.save_file()
    assert sorted(os.listdir(str(tmp_path))) == ["report.pdf"]
    kept = [p for p in backups.all_copies() if p not in before]
    assert len(kept) == 1
    assert os.path.basename(kept[0]).startswith("report (before ")
    assert kept[0].endswith(".pdf")
    with fitz.open(kept[0]) as copy:
        assert copy.page_count == 4, "the copy is not the file as it was"
    assert "Backups" in window.statusbar.currentMessage()


def test_only_the_newest_copies_are_kept(tmp_path, monkeypatch):
    from core import backups
    monkeypatch.setattr(backups, "folder", lambda: str(tmp_path / "Backups"))
    source = make(tmp_path, "s.pdf", 1)
    for n in range(5):
        path = backups.keep_copy(source)
        stamp = 1_000_000 + n
        os.utime(path, (stamp, stamp))
    backups.prune(keep=3)
    left = backups.all_copies()
    assert len(left) == 3
    assert [os.path.getmtime(p) for p in left] == [1_000_004, 1_000_003, 1_000_002]


def test_nothing_changed_nothing_written(qapp, window, tmp_path):
    path = make(tmp_path, "same.pdf", 3)
    open_in(qapp, window, path)
    before = open(path, "rb").read()
    stamp = os.path.getmtime(path)
    window.save_file()
    assert open(path, "rb").read() == before
    assert os.path.getmtime(path) == stamp
    assert window.statusbar.currentMessage() == "No changes to save"


def test_a_failed_save_gives_the_cursor_back(qapp, window, tmp_path, monkeypatch):
    open_in(qapp, window, make(tmp_path, "a.pdf", 3))
    window.pdf_doc.delete_pages([0])

    def refuse(*a, **k):
        raise RuntimeError("made to fail")
    monkeypatch.setattr(window.pdf_doc, "save", refuse)
    window.save_file()
    assert QApplication.overrideCursor() is None
    assert window.said[-1][0] == "critical"
    assert window.pdf_doc.is_modified


# =============================================================== Save As
def test_save_as_starts_at_the_file_and_updates_everything(qapp, window, tmp_path,
                                                          monkeypatch):
    path = make(tmp_path, "a.pdf", 5)
    open_in(qapp, window, path)
    window.pdf_doc.delete_pages([1])
    asked = {}
    copy = os.path.join(str(tmp_path), "copy.pdf")

    def dialog(parent, caption, directory, *rest, **kw):
        asked["start"] = directory
        return copy, ""
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(dialog))
    window.save_file_as()
    assert asked["start"] == path
    assert window.windowTitle() == "PDF Manager Pro — copy.pdf"
    assert window.file_info_label.text().startswith("copy.pdf")
    assert "4 Page" in window.file_info_label.text()
    assert os.path.abspath(copy) in window._recent_files
    assert window.tab_widget.tabText(window.tab_widget.currentIndex()) == "copy.pdf"
    assert not window.pdf_doc.is_modified


def test_search_follows_the_new_file(qapp, window, tmp_path, monkeypatch):
    path = make(tmp_path, "a.pdf", 4)
    open_in(qapp, window, path)
    window.show_find_bar()
    bar = window._current_tab.search_bar
    window.pdf_doc.delete_pages([1])                    # WORD2 goes
    window._reload_thumbnails()
    settle(qapp, 50)
    copy = os.path.join(str(tmp_path), "copy.pdf")
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (copy, "")))
    window.save_file_as()
    bar.input.setText("WORD2")
    bar.run_search()
    while bar._worker is not None and bar._worker.isRunning():
        qapp.processEvents()
    settle(qapp, 50)
    assert bar._hits == [], "the search read the old file"
    bar.input.setText("WORD3")
    bar.run_search()
    while bar._worker is not None and bar._worker.isRunning():
        qapp.processEvents()
    settle(qapp, 50)
    assert len(bar._hits) == 1
    bar.close_bar()


def test_save_as_over_a_file_open_in_another_tab(qapp, window, tmp_path,
                                                 monkeypatch):
    first = make(tmp_path, "first.pdf", 5)
    other = make(tmp_path, "other.pdf", 2)
    open_in(qapp, window, first)
    window._add_new_tab()
    open_in(qapp, window, other)
    window.tab_widget.setCurrentIndex(0)
    settle(qapp, 30)
    window.pdf_doc.delete_pages([0])
    before = open(other, "rb").read()
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (other, "")))
    window.save_file_as()
    kind, text = window.said[-1]
    assert kind == "warning" and "open in another tab" in text
    assert "Permission denied" not in text
    assert open(other, "rb").read() == before
    assert window.current_file == first and window.pdf_doc.is_modified


def test_save_as_over_its_own_file_is_just_save(qapp, window, tmp_path,
                                                monkeypatch):
    path = make(tmp_path, "a.pdf", 5)
    open_in(qapp, window, path)
    window.pdf_doc.delete_pages([0])
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (path, "")))
    window.save_file_as()
    with fitz.open(path) as f:
        assert f.page_count == 4


# ============================================================ the menu
def test_backups_folder_from_the_file_menu(qapp, window, tmp_path, monkeypatch):
    from core import backups
    from PyQt6.QtGui import QDesktopServices
    monkeypatch.setattr(backups, "folder", lambda: str(tmp_path / "Backups"))
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl",
                        staticmethod(lambda url: opened.append(url.toLocalFile()) or True))
    names = [a.text() for a in window.menuBar().actions()[0].menu().actions()]
    assert "Open Backups Folder" in names
    window.backups_action.trigger()
    assert not opened and "Nothing has been kept yet" in window.said[-1][1]
    backups.keep_copy(make(tmp_path, "a.pdf", 1))
    window.backups_action.trigger()
    assert [os.path.normcase(p) for p in opened] == [os.path.normcase(backups.folder())]
