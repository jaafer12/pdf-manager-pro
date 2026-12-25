# -*- coding: utf-8 -*-
"""
The tray of file cards in the Merge and Convert windows.

Both let a card be dragged to a new place, and in both it did nothing,
wherever the card was let go -- measured with a real mouse drag through
Windows' own drag loop. The cards sit on the view's viewport, and that is
what the mouse is over when a card is dropped; it did not take drops, so the
drag went straight past the tray to the window behind it, which only takes
files from outside. In Convert the order is the page order of the PDF made
from the pictures, so there was no way to put them in order but to remove
and add them again.

The two trays were copies of each other and had the fault twice; they now
share this one.

Design & development: Jaafer Sabah
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QAbstractItemView, QListView, QListWidget


class CardTray(QListWidget):
    """Cards laid out left to right that take files dropped from outside and
    can be dragged into a new order."""

    files_dropped = pyqtSignal(list)
    order_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListView.ViewMode.IconMode)
        # Static keeps the view laying items out sequentially. With Snap a
        # dropped card keeps whatever grid cell it landed in, so a single
        # file could end up stranded on the far side with a gap before it.
        self.setMovement(QListWidget.Movement.Static)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setWrapping(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setAcceptDrops(True)
        # The one line whose absence broke the drag (see above).
        self.viewport().setAcceptDrops(True)
        self.setWordWrap(True)
        self.empty_text = ""

    def set_empty_text(self, text: str) -> None:
        """What the empty tray says, in the middle of it.

        It was a small grey line under a large empty box, easy to miss and
        far from where the files go.
        """
        self.empty_text = text
        self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.count() or not self.empty_text:
            return
        from PyQt6.QtGui import QPainter
        from ui import styles
        from ui.icons import make_icon
        t = styles.get_current_theme()
        painter = QPainter(self.viewport())
        area = self.viewport().rect()
        # The dashed frame says "drop here", so it goes once something is in.
        from PyQt6.QtCore import QRectF
        from PyQt6.QtGui import QPen
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(t["BORDER_STRONG"]), 1.5,
                            Qt.PenStyle.DashLine))
        painter.setBrush(QColor(t["SURFACE_COLOR"]))
        painter.drawRoundedRect(QRectF(area).adjusted(12, 12, -12, -12), 14, 14)
        icon_size = 40
        icon = make_icon("open", t["PRIMARY_COLOR"], icon_size).pixmap(
            icon_size, icon_size)
        top = area.center().y() - icon_size
        painter.drawPixmap(area.center().x() - icon_size // 2, top, icon)
        font = painter.font()
        font.setPointSizeF(max(font.pointSizeF(), 10.5))
        painter.setFont(font)
        painter.setPen(QColor(t["TEXT_SECONDARY"]))
        painter.drawText(area.adjusted(16, top + icon_size + 12 - area.top(),
                                       -16, 0),
                         int(Qt.AlignmentFlag.AlignHCenter |
                             Qt.AlignmentFlag.AlignTop |
                             Qt.TextFlag.TextWordWrap),
                         self.empty_text)
        painter.end()

    # ------------------------------------------------------------ files
    def wants(self, path: str) -> bool:
        """Whether a file dropped from outside belongs in this tray."""
        return path.lower().endswith(".pdf")

    def _paths_from(self, event):
        if not event.mimeData().hasUrls():
            return []
        return [u.toLocalFile() for u in event.mimeData().urls()
                if self.wants(u.toLocalFile())]

    # ------------------------------------------------------------ dragging
    # A card dragged within the tray is moved here, by the order the cards
    # are read in, wherever it is let go: on a card, at its edge, between two
    # or after the last. The view lays the cards out as icons it must not
    # move freely (see above), and Qt's own handling does not reorder them.
    def _own_drag(self, event):
        return event.source() == self

    def dragEnterEvent(self, event):
        if self._paths_from(event):
            event.acceptProposedAction()
            return
        if self._own_drag(event):
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._paths_from(event):
            event.acceptProposedAction()
            return
        if self._own_drag(event):
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        paths = self._paths_from(event)
        if paths:
            event.acceptProposedAction()
            # Explorer hands a dragged selection over starting with the file
            # that was grabbed, not in the order it lists them.
            from utils import in_name_order
            self.files_dropped.emit(in_name_order(paths))
            return
        if self._own_drag(event):
            rows = [self.row(item) for item in self.selectedItems()]
            self.move_rows_to(rows, self.row_at(event.position().toPoint()))
            # Copy, not Move: the cards are in place already, and on a Move
            # the view would go on to delete the ones that were dragged.
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.order_changed.emit()
            return
        super().dropEvent(event)
        self.order_changed.emit()

    def row_at(self, point):
        """Where a card let go of here goes: before the first card that
        comes after the point in reading order, or at the end."""
        for row in range(self.count()):
            rect = self.visualItemRect(self.item(row))
            if point.y() < rect.top():
                return row
            if point.y() <= rect.bottom() and point.x() < rect.center().x():
                return row
        return self.count()

    def move_rows_to(self, rows, target):
        """Move these cards, keeping their order, to sit before `target`."""
        rows = sorted(set(rows))
        if not rows:
            return
        items = [self.takeItem(row) for row in reversed(rows)][::-1]
        target -= sum(1 for row in rows if row < target)
        for offset, item in enumerate(items):
            self.insertItem(target + offset, item)
        self.clearSelection()
        for item in items:
            item.setSelected(True)
        self.setCurrentItem(items[0])
