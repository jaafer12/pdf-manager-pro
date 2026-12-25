# -*- coding: utf-8 -*-
"""
Choose which pages of a file go into a merge, by looking at them.

Choose Pages in the Merge window used to be a box to type "1,3,5-9" into,
with nothing to show what page 5 was. It now shows the pages. A click puts a
page in or leaves it out, All / None / Odd / Even set many at once, and the
typed range is still there for those who know the numbers: the two follow
each other.

Design & development: Jaafer Sabah
"""
import os

from PyQt6.QtCore import QPointF, QRect, QRectF, QSize, QThread, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QLabel, QLineEdit, QListView, QListWidget,
    QListWidgetItem, QPushButton, QStyle, QStyledItemDelegate,
)

from ui.styles import get_thumbnail_stylesheet
from ui.theme import get_current_theme
from ui.thumbnail_view import page_icon
from ui.tool_parts import area, enter_presses, main_buttons, shell
from utils import parse_page_range

THUMB = QSize(110, 150)


def compact(pages):
    """[0, 1, 2, 5] -> '1-3, 6'."""
    if not pages:
        return ""
    ordered = sorted(set(pages))
    runs = []
    start = prev = ordered[0]
    for value in ordered[1:]:
        if value == prev + 1:
            prev = value
            continue
        runs.append((start, prev))
        start = prev = value
    runs.append((start, prev))
    return ", ".join("%d" % (a + 1) if a == b else "%d-%d" % (a + 1, b + 1)
                     for a, b in runs)


class PickerDrawer(QThread):
    """Draws the file's pages with a document handle of its own."""

    drawn = pyqtSignal(int, object)

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = path
        from ui.icons import screen_scale
        self.sharpness = screen_scale()
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        import fitz
        from core import locked
        from ui.breathing import Breather
        breathe = Breather()
        try:
            doc = locked.open_pdf(self.path)
        except Exception as e:
            from core import crash_guard
            crash_guard.note("opening %s to choose pages" % os.path.basename(self.path), e)
            return
        try:
            for index in range(doc.page_count):
                if self._cancelled:
                    return
                page = doc[index]
                rect = page.rect
                zoom = min(THUMB.width() / max(1.0, rect.width),
                           THUMB.height() / max(1.0, rect.height))
                zoom *= self.sharpness
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                image = QImage(bytes(pix.samples), pix.width, pix.height,
                               pix.stride, QImage.Format.Format_RGB888).copy()
                image.setDevicePixelRatio(self.sharpness)
                self.drawn.emit(index, image)
                breathe()
        finally:
            doc.close()


class PageTick(QStyledItemDelegate):
    """A page with a tick in its corner, faded when it is left out.

    The list's own boxes sat in a column beside the page, pushed it off
    centre, and were drawn half hidden behind it.
    """

    def sizeHint(self, _option, _index):
        return QSize(THUMB.width() + 28, THUMB.height() + 48)

    def paint(self, painter, option, index):
        t = get_current_theme()
        kept = (Qt.CheckState(index.data(Qt.ItemDataRole.CheckStateRole))
                == Qt.CheckState.Checked)
        lit = option.state & (QStyle.StateFlag.State_MouseOver
                              | QStyle.StateFlag.State_Selected)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QRectF(option.rect).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(t["PRIMARY_COLOR"] if kept else
                                   t["BORDER_STRONG" if lit
                                     else "BORDER_COLOR"]), 1.5))
        painter.setBrush(QColor(t["SURFACE_COLOR"]))
        painter.drawRoundedRect(card, 10, 10)

        place = QRect(option.rect.x() + (option.rect.width() - THUMB.width()) // 2,
                      option.rect.y() + 12, THUMB.width(), THUMB.height())
        painter.setOpacity(1.0 if kept else 0.35)
        index.data(Qt.ItemDataRole.DecorationRole).paint(painter, place)
        painter.setOpacity(1.0)

        painter.setPen(QColor(t["TEXT_PRIMARY" if kept else "TEXT_SECONDARY"]))
        painter.setFont(option.font)
        painter.drawText(card.adjusted(0, THUMB.height() + 12, 0, -4),
                         Qt.AlignmentFlag.AlignCenter,
                         index.data(Qt.ItemDataRole.DisplayRole))

        tick = QRectF(card.right() - 30, card.top() + 8, 22, 22)
        painter.setPen(QPen(QColor(t["PRIMARY_FILL" if kept
                                     else "BORDER_STRONG"]), 1.5))
        painter.setBrush(QColor(t["PRIMARY_FILL" if kept else "SURFACE_COLOR"]))
        painter.drawEllipse(tick)
        if kept:
            pen = QPen(QColor("#FFFFFF"), 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            x, y = tick.x(), tick.y()
            painter.drawPolyline([QPointF(x + 6.2, y + 11.6),
                                  QPointF(x + 9.7, y + 15),
                                  QPointF(x + 15.8, y + 7.8)])
        painter.restore()


class PagePicker(QDialog):
    """The pages of one file, each one in or out of the merge."""

    def __init__(self, path, total, chosen=None, parent=None):
        super().__init__(parent)
        self.path = path
        self.total = total
        self.setWindowTitle("Choose Pages — %s" % os.path.basename(path))
        self.setMinimumSize(760, 560)
        self.resize(900, 640)
        self._updating = False

        root = shell(self)
        bar, head = area("ToolHead", (20, 8, 12, 8), 2)
        hint = QLabel("Click a page to leave it out or put it back.")
        hint.setObjectName("RowName")
        head.addWidget(hint)
        head.addStretch()
        for text, pick in (("All", lambda i: True), ("None", lambda i: False),
                           ("Odd", lambda i: i % 2 == 0), ("Even", lambda i: i % 2 == 1)):
            btn = QPushButton(text)
            btn.setProperty("cssClass", "tool")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, p=pick: self._set_all(p))
            head.addWidget(btn)
        root.addWidget(bar)

        self.pages = QListWidget()
        self.pages.setViewMode(QListView.ViewMode.IconMode)
        self.pages.setMovement(QListView.Movement.Static)
        self.pages.setResizeMode(QListView.ResizeMode.Adjust)
        self.pages.setIconSize(THUMB)
        self.pages.setGridSize(QSize(THUMB.width() + 38, THUMB.height() + 58))
        self.pages.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.pages.itemClicked.connect(self._toggle_clicked)
        self.pages.setItemDelegate(PageTick(self.pages))
        self.pages.setMouseTracking(True)
        self.pages.setStyleSheet(
            get_thumbnail_stylesheet()
            + "QListWidget { border: none; border-radius: 0;"
              " background-color: %s; padding: 12px; }"
            % get_current_theme()["CANVAS_BG"])
        root.addWidget(self.pages, 1)
        # Space turns the selected pages in or out, as a click does.
        QShortcut(QKeySequence(Qt.Key.Key_Space), self.pages,
                  activated=self._toggle_selected,
                  context=Qt.ShortcutContext.WidgetShortcut)

        wanted = set(range(total)) if chosen is None else set(chosen)
        blank = self._blank()
        for index in range(total):
            item = QListWidgetItem(page_icon(blank), "Page %d" % (index + 1))
            # Not user-checkable: the whole card is the switch, not the box.
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            item.setCheckState(Qt.CheckState.Checked if index in wanted
                               else Qt.CheckState.Unchecked)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.pages.addItem(item)

        under, foot = area("ToolFoot")
        name = QLabel("Pages")
        name.setObjectName("RowName")
        foot.addWidget(name)
        self.range_edit = QLineEdit()
        self.range_edit.setPlaceholderText("for example 1-3, 6, 9-12")
        self.range_edit.textEdited.connect(self._range_typed)
        foot.addWidget(self.range_edit, 1)
        self.lbl_count = QLabel("")
        self.lbl_count.setObjectName("FootSummary")
        foot.addWidget(self.lbl_count)
        foot.addSpacing(8)
        self.btn_ok = QPushButton("Use These Pages")
        self.btn_ok.clicked.connect(self.accept)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        main_buttons(foot, cancel, self.btn_ok)
        root.addWidget(under)
        enter_presses(self.btn_ok, self.pages)

        self._sync_text()

        self._drawer = PickerDrawer(path, self)
        self._drawer.drawn.connect(self._on_drawn)
        self._drawer.start()

    # ------------------------------------------------------------------
    def _blank(self):
        sheet = QPixmap(THUMB.width() - 20, THUMB.height() - 10)
        sheet.fill(QColor(255, 255, 255))
        painter = QPainter(sheet)
        painter.setPen(QColor(208, 213, 221))
        painter.drawRect(0, 0, sheet.width() - 1, sheet.height() - 1)
        painter.end()
        return sheet

    def _on_drawn(self, index, image):
        item = self.pages.item(index)
        if item is not None:
            item.setIcon(page_icon(QPixmap.fromImage(image)))

    def _toggle(self, item):
        item.setCheckState(Qt.CheckState.Unchecked
                           if item.checkState() == Qt.CheckState.Checked
                           else Qt.CheckState.Checked)

    def _toggle_clicked(self, item):
        self._toggle(item)
        self._sync_text()

    def _toggle_selected(self):
        for item in self.pages.selectedItems():
            self._toggle(item)
        self._sync_text()

    def _set_all(self, pick):
        for index in range(self.total):
            self.pages.item(index).setCheckState(
                Qt.CheckState.Checked if pick(index) else Qt.CheckState.Unchecked)
        self._sync_text()

    def picked(self):
        return [i for i in range(self.total)
                if self.pages.item(i).checkState() == Qt.CheckState.Checked]

    def _sync_text(self):
        picked = self.picked()
        if not self._updating:
            self.range_edit.setText("" if len(picked) == self.total else compact(picked))
        self.lbl_count.setText("%d of %d pages" % (len(picked), self.total))
        self.btn_ok.setEnabled(bool(picked))
        self.range_edit.setStyleSheet("")

    def _range_typed(self, text):
        if not text.strip():
            wanted = set(range(self.total))
        else:
            try:
                wanted = set(parse_page_range(text, self.total))
            except ValueError:
                # Half typed ("3-"): leave the pages as they are until it
                # makes sense, and say so quietly.
                self.range_edit.setStyleSheet("color: #D14343;")
                return
        self._updating = True
        try:
            self._set_all(lambda i: i in wanted)
        finally:
            self._updating = False

    def chosen(self):
        """The pages to take, or None for the whole file."""
        picked = self.picked()
        return None if len(picked) == self.total else picked

    # ------------------------------------------------------------------
    def done(self, result):
        self._drawer.cancel()
        self._drawer.wait()
        super().done(result)

    def closeEvent(self, event):
        self._drawer.cancel()
        self._drawer.wait()
        super().closeEvent(event)
