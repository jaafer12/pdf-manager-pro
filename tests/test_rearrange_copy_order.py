# -*- coding: utf-8 -*-
"""
Copying pages in the Rearrange window keeps them in order.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import QMimeData, QPointF, Qt
from PyQt6.QtGui import QDropEvent


@pytest.fixture
def window(qapp, tmp_path):
    from core.pdf_operations import PDFDocument
    from ui.rearrange_dialog import RearrangeDialog
    path = str(tmp_path / "six.pdf")
    doc = fitz.open()
    for i in range(6):
        doc.new_page().insert_text((70, 100), str(i + 1))
    doc.save(path)
    doc.close()
    pdf = PDFDocument(path)
    dialog = RearrangeDialog(pdf)
    dialog.show()
    qapp.processEvents()
    yield dialog
    dialog._stop_drawing()
    dialog.close()
    pdf.close()


def order(window):
    return "".join(window.pdf_doc.doc[i].get_text().strip()
                   for i in window.get_new_order())


def choose(window, *rows):
    window.list_widget.clearSelection()
    for row in rows:
        window.list_widget.item(row).setSelected(True)


class Dropped(QDropEvent):
    def __init__(self, window, x_row, right_half=False):
        lw = window.list_widget
        box = lw.visualItemRect(lw.item(x_row))
        x = box.right() - 4 if right_half else box.left() + 4
        self.mime = QMimeData()
        super().__init__(QPointF(x, box.center().y()), Qt.DropAction.CopyAction,
                         self.mime, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.ControlModifier)
        self.from_list = lw

    def source(self):
        return self.from_list


def test_copies_go_in_together_in_order(window):
    choose(window, 0, 1, 2)
    window._duplicate_selected()
    assert order(window) == "123123456"


def test_the_order_of_clicking_does_not_matter(window):
    choose(window, 4, 1)
    window._duplicate_selected()
    assert order(window) == "12345256"


def test_copying_again_goes_on_in_order(window):
    choose(window, 0, 1)
    window._duplicate_selected()
    window._duplicate_selected()
    assert order(window) == "1212123456"


def test_the_copies_are_chosen_and_move_together(window):
    choose(window, 0, 1)
    window._duplicate_selected()
    lw = window.list_widget
    assert sorted(lw.row(i) for i in lw.selectedItems()) == [2, 3]
    window._move_right()
    assert order(window) == "12312456"


def test_a_copy_is_turned_like_its_page(window):
    choose(window, 1)
    window._rotate_selected(90)
    window._duplicate_selected()
    copy = window.get_new_order()[2]
    assert window.get_rotations() == {1: 90, copy: 90}


def test_reset_all_takes_the_copies_away(window):
    choose(window, 4, 1)
    window._duplicate_selected()
    window._reset_all()
    assert order(window) == "123456"
    assert window.pdf_doc.page_count == 6 and not window.pages_added
    # A number used again shows its own page, not the one it had before.
    choose(window, 5)
    window._duplicate_selected()
    assert order(window) == "1234566"
    assert window.list_widget.item(6).text().startswith("Page 6")


@pytest.mark.parametrize("right_half, wanted", [(False, "12312456"),
                                                (True, "12341256")])
def test_dragging_with_ctrl_makes_real_copies(window, right_half, wanted):
    choose(window, 1, 0)
    window._list_dropEvent(Dropped(window, 3, right_half))
    assert order(window) == wanted
    pages = window.get_new_order()
    assert len(set(pages)) == len(pages), "one page is in the order twice"
