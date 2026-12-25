"""
What "Apply Changes" in the Rearrange window actually does to the document.

Adding pages there did nothing at all. The window inserts an added page into
the document straight away, so that it can show a thumbnail of it, and then
hands back the order of its list. When nothing else was moved or deleted, that
order is simply 0, 1, 2 ... and the code that applies it compared exactly that
against the page count it already had:

    if new_order != list(range(self.pdf_doc.page_count)):

Nothing looked changed, so nothing was reloaded and nothing was marked. Four
pages added to a three-page file left the thumbnails showing three, the counter
saying "Page 1 / 3", and the document unmarked -- so closing it threw the added
pages away without asking.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import Qt, QElapsedTimer
from PyQt6.QtWidgets import QDialog


@pytest.fixture
def main_pdf(tmp_path):
    doc = fitz.open()
    for i in range(3):
        doc.new_page(width=595, height=842).insert_text(
            (80, 120), "MAIN %d" % (i + 1), fontsize=40)
    path = str(tmp_path / "main.pdf")
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def extra_pdf(tmp_path):
    doc = fitz.open()
    doc.new_page(width=595, height=842).insert_text(
        (80, 120), "EXTRA", fontsize=40)
    path = str(tmp_path / "extra.pdf")
    doc.save(path)
    doc.close()
    return path


def settle(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


def rearrange_with(qapp, window, edit, monkeypatch):
    """Open the Rearrange window, do something in it, press Apply Changes."""
    from ui.rearrange_dialog import RearrangeDialog

    def stand_in(self):
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.show()
        settle(qapp, 900)
        edit(self)
        settle(qapp, 500)
        return QDialog.DialogCode.Accepted.value

    monkeypatch.setattr(RearrangeDialog, "exec", stand_in)
    window.show_rearrange_dialog()
    settle(qapp, 1400)


def open_in_window(qapp, window, path):
    window.open_file(path)
    for _ in range(400):
        qapp.processEvents()
        tab = window._current_tab
        if tab and tab.pdf_doc and \
                tab.thumbnail_view.count() >= tab.pdf_doc.page_count:
            break
    settle(qapp, 400)
    return window._current_tab


# ================================================================ adding
def test_an_added_page_reaches_the_document(qapp, fresh_window, main_pdf,
                                            extra_pdf, monkeypatch):
    window = fresh_window
    open_in_window(qapp, window, main_pdf)
    rearrange_with(qapp, window, lambda d: d._insert_files([extra_pdf]),
                   monkeypatch)
    assert window.pdf_doc.page_count == 4


def test_an_added_page_is_shown(qapp, fresh_window, main_pdf, extra_pdf,
                                monkeypatch):
    """The reported fault: the page was added and nothing on screen said so."""
    window = fresh_window
    tab = open_in_window(qapp, window, main_pdf)
    rearrange_with(qapp, window, lambda d: d._insert_files([extra_pdf]),
                   monkeypatch)
    assert tab.thumbnail_view.count() == 4, \
        "the document has %d pages but %d thumbnails are shown" % (
            window.pdf_doc.page_count, tab.thumbnail_view.count())
    assert "/ 4" in window.page_counter_label.text()


def test_an_added_page_makes_the_file_unsaved(qapp, fresh_window, main_pdf,
                                              extra_pdf, monkeypatch):
    """Otherwise closing the file discards it without asking."""
    window = fresh_window
    open_in_window(qapp, window, main_pdf)
    assert window.pdf_doc.is_modified is False
    rearrange_with(qapp, window, lambda d: d._insert_files([extra_pdf]),
                   monkeypatch)
    assert window.pdf_doc.is_modified is True


def test_an_added_page_survives_being_saved(qapp, fresh_window, main_pdf,
                                            extra_pdf, monkeypatch):
    window = fresh_window
    open_in_window(qapp, window, main_pdf)
    rearrange_with(qapp, window, lambda d: d._insert_files([extra_pdf]),
                   monkeypatch)
    window.save_file()
    settle(qapp, 600)

    on_disk = fitz.open(main_pdf)
    try:
        assert on_disk.page_count == 4
        assert "EXTRA" in on_disk[3].get_text()
    finally:
        on_disk.close()


# ============================================================== deleting
def test_a_deleted_page_is_gone(qapp, fresh_window, main_pdf, monkeypatch):
    window = fresh_window
    tab = open_in_window(qapp, window, main_pdf)

    def delete_second(dialog):
        dialog.list_widget.setCurrentRow(1)
        dialog._delete_selected()

    rearrange_with(qapp, window, delete_second, monkeypatch)
    assert window.pdf_doc.page_count == 2
    assert tab.thumbnail_view.count() == 2
    assert window.pdf_doc.is_modified is True


def test_the_right_page_is_the_one_that_goes(qapp, fresh_window, main_pdf,
                                             monkeypatch):
    window = fresh_window
    open_in_window(qapp, window, main_pdf)

    def delete_second(dialog):
        dialog.list_widget.setCurrentRow(1)
        dialog._delete_selected()

    rearrange_with(qapp, window, delete_second, monkeypatch)
    left = [window.pdf_doc.doc[i].get_text().strip()
            for i in range(window.pdf_doc.page_count)]
    assert "MAIN 1" in left[0]
    assert "MAIN 3" in left[1]


# ========================================== moving, turning, duplicating
def labels_on_disk(path):
    """What each page says and which way up it is, read back from the file."""
    doc = fitz.open(path)
    try:
        return [(doc[i].get_text().strip(), doc[i].rotation)
                for i in range(doc.page_count)]
    finally:
        doc.close()


def test_a_moved_page_stays_moved(qapp, fresh_window, main_pdf, monkeypatch):
    """Carry the one page along; moving whatever sits at row 0 each time only
    swaps the top two back and forth and ends where it started."""
    window = fresh_window
    open_in_window(qapp, window, main_pdf)

    def first_to_last(dialog):
        row = 0
        while row < dialog.list_widget.count() - 1:
            dialog.list_widget.setCurrentRow(row)
            dialog._move_right()
            settle(qapp, 120)
            row += 1

    rearrange_with(qapp, window, first_to_last, monkeypatch)
    assert window.pdf_doc.is_modified is True
    left = [window.pdf_doc.doc[i].get_text().strip()
            for i in range(window.pdf_doc.page_count)]
    assert "MAIN 2" in left[0]
    assert "MAIN 1" in left[2], "the page that was moved is not at the end"


def test_a_moved_page_reaches_the_file(qapp, fresh_window, main_pdf,
                                       monkeypatch):
    window = fresh_window
    open_in_window(qapp, window, main_pdf)

    def first_to_last(dialog):
        row = 0
        while row < dialog.list_widget.count() - 1:
            dialog.list_widget.setCurrentRow(row)
            dialog._move_right()
            settle(qapp, 120)
            row += 1

    rearrange_with(qapp, window, first_to_last, monkeypatch)
    window.save_file()
    settle(qapp, 800)
    texts = [text for text, _ in labels_on_disk(main_pdf)]
    assert "MAIN 1" in texts[2]


def test_a_turned_page_stays_turned(qapp, fresh_window, main_pdf, monkeypatch):
    """Turning changes no page count, so nothing about the order says it
    happened -- which is the shape of the fault this file was written for."""
    window = fresh_window
    open_in_window(qapp, window, main_pdf)

    def turn_first(dialog):
        dialog.list_widget.setCurrentRow(0)
        dialog._rotate_selected(90)

    rearrange_with(qapp, window, turn_first, monkeypatch)
    assert window.pdf_doc.page_count == 3
    assert window.pdf_doc.is_modified is True
    assert window.pdf_doc.doc[0].rotation == 90


def test_a_turned_page_reaches_the_file(qapp, fresh_window, main_pdf,
                                        monkeypatch):
    window = fresh_window
    open_in_window(qapp, window, main_pdf)

    def turn_first(dialog):
        dialog.list_widget.setCurrentRow(0)
        dialog._rotate_selected(90)

    rearrange_with(qapp, window, turn_first, monkeypatch)
    window.save_file()
    settle(qapp, 800)
    on_disk = labels_on_disk(main_pdf)
    assert on_disk[0][1] == 90, "the page came back upright"
    assert on_disk[1][1] == 0, "a page nobody turned was turned"


def test_a_duplicated_page_is_kept(qapp, fresh_window, main_pdf, monkeypatch):
    window = fresh_window
    tab = open_in_window(qapp, window, main_pdf)

    def copy_first(dialog):
        dialog.list_widget.setCurrentRow(0)
        dialog._duplicate_selected()

    rearrange_with(qapp, window, copy_first, monkeypatch)
    assert window.pdf_doc.page_count == 4
    assert tab.thumbnail_view.count() == 4
    assert window.pdf_doc.is_modified is True
    texts = [window.pdf_doc.doc[i].get_text().strip() for i in range(4)]
    assert texts[0] == texts[1], "the copy is not beside the page it came from"


# ================================================= adding and deleting at once
def test_adding_and_deleting_in_one_visit(qapp, fresh_window, main_pdf,
                                          extra_pdf, monkeypatch):
    window = fresh_window
    tab = open_in_window(qapp, window, main_pdf)

    def add_then_delete(dialog):
        dialog._insert_files([extra_pdf])
        settle(qapp, 400)
        dialog.list_widget.setCurrentRow(0)
        dialog._delete_selected()

    rearrange_with(qapp, window, add_then_delete, monkeypatch)
    assert window.pdf_doc.page_count == 3
    assert tab.thumbnail_view.count() == 3
    assert window.pdf_doc.is_modified is True


# ==================================================== nothing done, nothing said
def test_leaving_it_alone_changes_nothing(qapp, fresh_window, main_pdf,
                                          monkeypatch):
    """The guard that caused this is still needed: no edit, no change."""
    window = fresh_window
    open_in_window(qapp, window, main_pdf)
    rearrange_with(qapp, window, lambda d: None, monkeypatch)
    assert window.pdf_doc.page_count == 3
    assert window.pdf_doc.is_modified is False, \
        "a file nobody edited is now marked unsaved"


def test_cancelling_after_adding_puts_the_page_back(qapp, fresh_window,
                                                    main_pdf, extra_pdf,
                                                    monkeypatch):
    """The added page is in the document already, so Cancel has to undo it."""
    from ui.rearrange_dialog import RearrangeDialog
    window = fresh_window
    open_in_window(qapp, window, main_pdf)

    def stand_in(self):
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.show()
        settle(qapp, 900)
        self._insert_files([extra_pdf])
        settle(qapp, 400)
        return QDialog.DialogCode.Rejected.value

    monkeypatch.setattr(RearrangeDialog, "exec", stand_in)
    window.show_rearrange_dialog()
    settle(qapp, 1200)

    assert window.pdf_doc.page_count == 3
    assert window.pdf_doc.is_modified is False
