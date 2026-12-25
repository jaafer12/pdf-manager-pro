# -*- coding: utf-8 -*-
"""
Moving pages a long way in the Rearrange window.

Design & development: Jaafer Sabah
"""
import fitz
import pytest
from PyQt6.QtCore import QElapsedTimer, QMimeData, QPoint, QPointF, Qt
from PyQt6.QtGui import QDragLeaveEvent, QDragMoveEvent, QDropEvent
from PyQt6.QtTest import QTest

PAGES = 60


@pytest.fixture
def window(qapp, tmp_path):
    from core.pdf_operations import PDFDocument
    from ui.rearrange_dialog import RearrangeDialog
    from ui.styles import get_main_stylesheet
    before = qapp.styleSheet()
    qapp.setStyleSheet(get_main_stylesheet())
    path = str(tmp_path / "long.pdf")
    doc = fitz.open()
    for _ in range(PAGES):
        doc.new_page()
    doc.save(path)
    doc.close()
    pdf = PDFDocument(path)
    dialog = RearrangeDialog(pdf)
    dialog.setWindowState(Qt.WindowState.WindowNoState)
    dialog.resize(1200, 800)
    dialog.show()
    qapp.processEvents()
    yield dialog
    dialog._stop_drawing()
    dialog.close()
    pdf.close()
    qapp.setStyleSheet(before)


def choose(window, *rows):
    window.list_widget.clearSelection()
    for row in rows:
        window.list_widget.item(row).setSelected(True)


def in_sight(window, row):
    lw = window.list_widget
    return lw.viewport().rect().intersects(lw.visualItemRect(lw.item(row)))


class Drop(QDropEvent):
    def __init__(self, window, point):
        self.mime = QMimeData()
        super().__init__(QPointF(point), Qt.DropAction.MoveAction, self.mime,
                         Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier)
        self.from_list = window.list_widget

    def source(self):
        return self.from_list


def test_the_last_page_goes_to_the_start_in_one_press(window):
    choose(window, PAGES - 1)
    window._move_to_start()
    assert window.get_new_order() == [PAGES - 1, *range(PAGES - 1)]
    assert window._chosen_rows() == [0] and in_sight(window, 0)


def test_several_pages_go_to_the_end_together_in_order(window):
    choose(window, 9, 3, 5)
    window._move_to_end()
    assert window.get_new_order()[-3:] == [3, 5, 9]
    assert in_sight(window, PAGES - 1)


@pytest.mark.parametrize("position, row", [(1, 0), (25, 24), (60, 58)])
def test_pages_go_to_the_position_typed(window, position, row):
    choose(window, 40, 41)
    window.spin_position.setValue(position)
    window._move_to_position()
    assert window._chosen_rows() == [row, row + 1]
    assert window.get_new_order()[row:row + 2] == [40, 41]
    assert sorted(window.get_new_order()) == list(range(PAGES))


def test_enter_in_the_position_box_moves_and_does_not_apply(window):
    choose(window, 50)
    box = window.spin_position
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, "7")
    QTest.keyClick(box, Qt.Key.Key_Return)
    assert window.isVisible(), "Enter closed the window"
    assert window.get_new_order()[6] == 50


def test_a_row_up_and_down_lands_in_the_same_column(window):
    lw = window.list_widget
    line = window._cards_in_a_line()
    assert line > 1
    choose(window, 3 * line + 1)
    column = lw.visualItemRect(lw.item(3 * line + 1)).left()
    window._move_row_up()
    assert window._chosen_rows() == [2 * line + 1]
    assert lw.visualItemRect(lw.selectedItems()[0]).left() == column
    window._move_row_down()
    assert window.get_new_order() == list(range(PAGES))


def test_moving_stops_at_the_ends_and_loses_nothing(window):
    choose(window, 0, 2)
    for move in (window._move_left, window._move_row_up):
        move()
        assert window.get_new_order() == list(range(PAGES))
    choose(window, PAGES - 1)
    window._move_right()
    window._move_row_down()
    assert window.get_new_order() == list(range(PAGES))


@pytest.mark.parametrize("key, row", [
    (Qt.Key.Key_Home, 0), (Qt.Key.Key_End, PAGES - 1),
    (Qt.Key.Key_Left, 29), (Qt.Key.Key_Right, 31)])
def test_alt_and_a_key_moves(qapp, window, key, row):
    window.activateWindow()
    QTest.qWaitForWindowActive(window)
    choose(window, 30)
    QTest.keyClick(window.list_widget, key, Qt.KeyboardModifier.AltModifier)
    assert window._chosen_rows() == [row]


def test_the_buttons_rest_until_a_page_is_chosen(window):
    window.list_widget.clearSelection()
    assert not any(b.isEnabled() for b in window._move_buttons)
    choose(window, 4)
    assert all(b.isEnabled() for b in window._move_buttons)
    assert "position 5" in window.lbl_status.text()


def test_right_click_offers_the_moves(window):
    choose(window, 20)
    menu = window._build_menu()
    actions = {a.text().split("\t")[0]: a for a in menu.actions()}
    actions["Move To Start"].trigger()
    assert window.get_new_order()[0] == 20


def test_dropping_between_two_pages_puts_it_there(window):
    lw = window.list_widget
    choose(window, 5)
    left, right = (lw.visualItemRect(lw.item(i)) for i in (1, 2))
    gap = QPoint((left.right() + right.left()) // 2, left.center().y())
    assert not lw.indexAt(gap).isValid()
    window._list_dropEvent(Drop(window, gap))
    assert window.get_new_order()[:4] == [0, 1, 5, 2]


def test_a_dragged_page_still_gets_its_picture(window):
    lw = window.list_widget
    choose(window, 0)
    card = lw.item(0)
    window._list_dropEvent(Drop(window, lw.visualItemRect(lw.item(2)).center()
                                + QPoint(30, 0)))
    assert window.get_new_order()[:3] == [1, 2, 0]
    assert lw.item(2) is card and window._items[0] is card


def scrolled(qapp, window, distance, ms=500):
    lw = window.list_widget
    lw.verticalScrollBar().setValue(0)
    y = lw.viewport().height() - distance
    mime = QMimeData()
    window._list_dragMoveEvent(QDragMoveEvent(
        QPoint(200, y), Qt.DropAction.MoveAction, mime,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()
    window._list_dragLeaveEvent(QDragLeaveEvent())
    return lw.verticalScrollBar().value()


def test_holding_a_page_at_the_edge_scrolls_faster_the_nearer_it_is(qapp, window):
    middle, near, edge = (scrolled(qapp, window, d) for d in (300, 80, 5))
    assert middle == 0
    assert 0 < near < edge
    stopped = window.list_widget.verticalScrollBar().value()
    QTest.qWait(80)
    assert window.list_widget.verticalScrollBar().value() == stopped
