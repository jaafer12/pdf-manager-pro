# -*- coding: utf-8 -*-
"""
Rearrange the pages of the open document: move, copy, delete, turn, add.

Measured on documents of 100 pages before this version:

  * The window drew every page before it appeared -- 1.6 s frozen for a
    scanned document, 2.2 s for one of drawings, and longer with every page.
    It now opens at once with every page in place as a blank sheet of the
    right shape, and the pictures are drawn behind it from the top down.
  * Rotate and Reset All drew the pages again: 1.0 s to turn 50 pages of
    drawings, 1.9 s to reset. Both reuse the pictures already drawn.
  * A copy of page 6 was labelled "Page 9", and the pages of an added file
    "Page 10", "Page 11" -- the slot at the end of the document they had
    been put in. They now read "Page 6 · copy" and "report · p.1".
  * The Delete key did nothing.
  * The caption was a fixed grey, 2.4 : 1 against the dark theme.

Pages added or copied here are put on the end of the document straight away
so that they can be drawn; the window that opened this one journals them when
Apply is pressed, and takes them off again on Cancel.

Design & development: Jaafer Sabah
"""
import os

import fitz
from PyQt6.QtCore import (
    pyqtSignal, QItemSelectionModel, QSize, Qt, QThread, QTimer,
)
from PyQt6.QtGui import (QColor, QImage, QKeySequence, QPainter, QPixmap,
                         QShortcut, QTransform)
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QLabel, QListWidget, QListWidgetItem, QMenu,
    QPushButton, QSpinBox, QStyledItemDelegate,
)

import ui.styles as styles
from ui.styles import get_thumbnail_stylesheet
from ui.icons import screen_scale
from ui.thumbnail_view import page_icon
from ui.tool_parts import area, enter_presses, main_buttons, shell, tool_button

ICON = QSize(180, 240)
EDGE = 110                          # how near an edge a held page scrolls
DRAW_SIZE = 240                     # the longer side of a page picture
FILE_TYPES = ('.pdf', '.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif',
              '.gif', '.webp')


def draw_page(page, size=DRAW_SIZE):
    """One page as a picture. Called with the document held."""
    rect = page.rect
    if rect.width <= 0 or rect.height <= 0:
        zoom = 1.0
    else:
        zoom = min(size / rect.width, size / rect.height)
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    return QImage(bytes(pix.samples), pix.width, pix.height, pix.stride,
                  QImage.Format.Format_RGB888).copy()


class PageDrawer(QThread):
    """Draws pages behind the window, holding the document one page at a time
    so that a copy or an added file on the main thread never waits long."""

    drawn = pyqtSignal(int, object)          # page index, QImage

    def __init__(self, pdf_doc, indices, parent=None):
        super().__init__(parent)
        self.pdf_doc = pdf_doc
        self.indices = list(indices)
        self.size = round(DRAW_SIZE * screen_scale())
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        from ui.breathing import Breather
        breathe = Breather()
        reported = False
        for index in self.indices:
            if self._cancelled:
                return
            try:
                with self.pdf_doc.lock:
                    if self._cancelled or index >= self.pdf_doc.doc.page_count:
                        return
                    image = draw_page(self.pdf_doc.doc[index], self.size)
            except Exception as e:
                if not reported:     # one entry, not one per page
                    from core import crash_guard
                    crash_guard.note("drawing page %d for Rearrange" % (index + 1), e)
                    reported = True
                continue
            self.drawn.emit(index, image)
            breathe()           # or the window waits for the last page


class PageCard(QStyledItemDelegate):
    """The page above its number. The list is not in icon mode, which cannot
    be reordered freely, so by itself it puts the words beside the picture."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.decorationPosition = option.Position.Top
        option.decorationAlignment = Qt.AlignmentFlag.AlignCenter
        option.displayAlignment = Qt.AlignmentFlag.AlignCenter


class PositionBox(QSpinBox):
    """A page's new place. Enter moves the page; left to the window, it would
    have pressed Apply Changes."""

    entered = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.setKeyboardTracking(False)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.interpretText()
            self.entered.emit()
            self.selectAll()
            return
        super().keyPressEvent(event)


class RearrangeDialog(QDialog):
    def __init__(self, pdf_doc, parent=None):
        super().__init__(parent)
        self.pdf_doc = pdf_doc
        self.new_order = []
        self.original_order = list(range(self.pdf_doc.page_count))
        self.setWindowTitle("Rearrange Pages")
        self.setMinimumSize(1000, 700)

        # page index -> quarter turns asked for here, in degrees
        self.rotations = {i: 0 for i in range(self.pdf_doc.page_count)}
        self.pages_added = False
        self.added_pages = []

        self._pictures = {}          # page index -> QPixmap, upright as drawn
        self._outlines = {}          # page index -> blank sheet of its shape
        self._same_as = {}           # a copy -> the page it was copied from
        self._labels = {i: "Page %d" % (i + 1)
                        for i in range(self.pdf_doc.page_count)}
        self._items = {}             # page index -> its card
        self._drawers = []
        with self.pdf_doc.lock:
            doc = self.pdf_doc.doc
            self._sizes = {i: (doc[i].rect.width, doc[i].rect.height)
                           for i in range(doc.page_count)}

        self._setup_ui()
        self._load_thumbnails()

        # Maximised, but not shown yet. It used to show itself here, and a
        # window already on screen when exec() makes it modal never becomes
        # modal: the main window stayed usable behind it, pages could be
        # deleted or the file closed there, and its shortcuts reached through
        # (Ctrl+Z undid an edit underneath, Ctrl+S saved unapplied pages).
        self.setWindowState(Qt.WindowState.WindowMaximized)

    # ================================================================== UI
    def _setup_ui(self):
        layout = shell(self)
        head, tools = area("ToolHead", (12, 8, 12, 8), 2)

        def button(glyph, text, slot, tip=None, danger=False):
            btn = tool_button(text, glyph, slot, tip, danger)
            tools.addWidget(btn)
            return btn

        self.btn_rot_ccw = button("rotate_left", "Rotate Left",
                                  lambda checked=False: self._rotate_selected(270))
        self.btn_rot_cw = button("rotate_right", "Rotate Right",
                                 lambda checked=False: self._rotate_selected(90))
        self.btn_duplicate = button("copy", "Copy Page", self._duplicate_selected)
        self.btn_blank = button("blank", "Blank Page", self._add_blank,
                                "Add an empty page after the selected one, "
                                "or at the end  (Insert)")
        self.btn_add_image = button("plus", "Add Files", self._add_files,
                                    "Add the pages of a PDF, or pictures")
        self.btn_delete = button("trash", "Delete", self._delete_selected,
                                 "Delete the selected pages (Delete key)", True)
        tools.addStretch()
        self.btn_reset = button("undo", "Reset All", self._reset_all)
        layout.addWidget(head)
        layout.addWidget(self._build_move_strip())

        # On a line of its own: beside the buttons it was cut off after three
        # words, and pushed the last of them off a narrower window.
        info_label = QLabel("Drag pages to reorder them. Hold one near the "
                            "top or bottom edge to scroll.")
        info_label.setObjectName("TrayHint")
        info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(info_label)

        self.list_widget = QListWidget()
        self.list_widget.setViewMode(QListWidget.ViewMode.ListMode)
        self.list_widget.setFlow(QListWidget.Flow.LeftToRight)
        self.list_widget.setWrapping(True)
        self.list_widget.setMovement(QListWidget.Movement.Static)
        self.list_widget.setIconSize(ICON)
        self.list_widget.setSpacing(15)
        # By the pixel, so a page held at the edge glides instead of jumping
        # a whole row. _edge_scroll does it; the list's own only began in the
        # last 16 pixels.
        self.list_widget.setVerticalScrollMode(
            QListWidget.ScrollMode.ScrollPerPixel)
        self.list_widget.verticalScrollBar().setSingleStep(40)
        self.list_widget.setAutoScrollMargin(0)
        self._drag_y = None
        self._edge_timer = QTimer(self)
        self._edge_timer.setInterval(16)
        self._edge_timer.timeout.connect(self._edge_scroll)
        self.list_widget.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._show_menu)
        self.list_widget.setResizeMode(QListWidget.ResizeMode.Adjust)
        # Pages from outside can be dropped in as well as moved about.
        self.list_widget.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.list_widget.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list_widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list_widget.setStyleSheet(
            get_thumbnail_stylesheet()
            + "QListWidget { border: none; border-radius: 0; background-color: %s; }"
            % styles.get_current_theme()["CANVAS_BG"])
        self.list_widget.setItemDelegate(PageCard(self.list_widget))
        self.list_widget.dragEnterEvent = self._list_dragEnterEvent
        self.list_widget.dragMoveEvent = self._list_dragMoveEvent
        self.list_widget.dragLeaveEvent = self._list_dragLeaveEvent
        self.list_widget.dropEvent = self._list_dropEvent
        self.list_widget.itemSelectionChanged.connect(self._update_status)
        layout.addWidget(self.list_widget)

        # The Delete key is the same on every keyboard layout.
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.list_widget,
                  activated=self._delete_selected,
                  context=Qt.ShortcutContext.WidgetShortcut)

        QShortcut(QKeySequence(Qt.Key.Key_Insert), self,
                  activated=self._add_blank)

        # Arrow and Home/End keys are the same on every keyboard layout.
        for keys, _text, slot in self._moves():
            QShortcut(QKeySequence(keys), self, activated=slot)

        foot, btn_layout = area("ToolFoot")
        self.lbl_status = QLabel("")
        self.lbl_status.setObjectName("FootSummary")
        btn_layout.addWidget(self.lbl_status)
        btn_layout.addStretch()
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        self.apply_btn = QPushButton("Apply Changes")
        self.apply_btn.clicked.connect(self.accept)
        main_buttons(btn_layout, self.cancel_btn, self.apply_btn)
        layout.addWidget(foot)
        enter_presses(self.apply_btn, self.list_widget)

    def _moves(self):
        """Every way to move the chosen pages: its keys, its name, its slot."""
        return (("Alt+Home", "To Start", self._move_to_start),
                ("Alt+Up", "Row Up", self._move_row_up),
                ("Alt+Left", "Left", self._move_left),
                ("Alt+Right", "Right", self._move_right),
                ("Alt+Down", "Row Down", self._move_row_down),
                ("Alt+End", "To End", self._move_to_end))

    def _build_move_strip(self):
        """Moving pages, however far.

        There was only Move Left and Move Right, one place at a time: taking
        the last page of 300 to the front was 299 presses.
        """
        strip, row = area("ToolHead", (20, 6, 12, 6), 2)
        name = QLabel("Move")
        name.setObjectName("RowName")
        row.addWidget(name)
        row.addSpacing(8)
        glyphs = ("first", "chevron_up", "chevron_left", "chevron",
                  "chevron_down", "last")
        self._move_buttons = []
        for glyph, (keys, text, slot) in zip(glyphs, self._moves()):
            btn = tool_button(text, glyph, lambda _=False, go=slot: go(),
                              "Move the selected pages  (%s)" % keys)
            self._move_buttons.append(btn)
            row.addWidget(btn)
        self.btn_move_left, self.btn_move_right = self._move_buttons[2:4]
        row.addStretch()
        name = QLabel("To position")
        name.setObjectName("RowName")
        row.addWidget(name)
        row.addSpacing(6)
        self.spin_position = PositionBox()
        self.spin_position.setFixedWidth(86)
        self.spin_position.setToolTip(
            "Type where the selected pages should go, then press Enter")
        self.spin_position.entered.connect(self._move_to_position)
        row.addWidget(self.spin_position)
        self.btn_position = QPushButton("Move")
        self.btn_position.setProperty("cssClass", "secondary")
        self.btn_position.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_position.clicked.connect(self._move_to_position)
        row.addSpacing(6)
        row.addWidget(self.btn_position)
        return strip

    def _update_status(self):
        count = self.list_widget.count()
        rows = self._chosen_rows()
        text = "%d %s" % (count, "page" if count == 1 else "pages")
        if len(rows) == 1:
            text += "  ·  position %d selected" % (rows[0] + 1)
        elif rows:
            text += "  ·  %d selected" % len(rows)
        self.lbl_status.setText(text)
        for widget in (*self._move_buttons, self.btn_position):
            widget.setEnabled(bool(rows))
        self.spin_position.setRange(1, max(1, count))

    def _chosen_rows(self):
        return sorted(self.list_widget.row(item)
                      for item in self.list_widget.selectedItems())

    # ============================================================ pictures
    def _outline(self, index):
        """A blank sheet the shape of the page, until its picture is drawn."""
        if index not in self._outlines:
            width, height = self._sizes.get(index, (595.0, 842.0))
            scale = DRAW_SIZE / max(1.0, width, height)
            sheet = QPixmap(max(1, round(width * scale)), max(1, round(height * scale)))
            sheet.fill(QColor(255, 255, 255))
            painter = QPainter(sheet)
            painter.setPen(QColor(208, 213, 221))
            painter.drawRect(0, 0, sheet.width() - 1, sheet.height() - 1)
            painter.end()
            self._outlines[index] = sheet
        return self._outlines[index]

    def _icon_for(self, index):
        """The page's card picture, turned as asked -- from what is drawn
        already, never by drawing the page again."""
        picture = self._pictures.get(index) or self._outline(index)
        angle = self.rotations.get(index, 0)
        if angle:
            picture = picture.transformed(QTransform().rotate(angle),
                                          Qt.TransformationMode.SmoothTransformation)
        sharp = screen_scale()
        picture = picture.scaled(ICON * sharp,
                                 Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        picture.setDevicePixelRatio(sharp)
        return page_icon(picture)

    def _draw_later(self, indices):
        """Have these pages drawn behind the window, in this order."""
        wanted = [i for i in indices if i not in self._pictures
                  and self._same_as.get(i, i) not in self._pictures]
        if not wanted:
            return
        drawer = PageDrawer(self.pdf_doc, wanted, self)
        drawer.drawn.connect(self._on_drawn)
        self._drawers.append(drawer)
        drawer.start()

    def _on_drawn(self, index, image):
        picture = QPixmap.fromImage(image)
        self._pictures[index] = picture
        # Copies made before the page was drawn show the same picture.
        for copy, source in self._same_as.items():
            if source == index:
                self._pictures[copy] = picture
                self._refresh_card(copy)
        self._refresh_card(index)

    def _refresh_card(self, index):
        item = self._items.get(index)
        if item is not None and item.listWidget() is self.list_widget:
            item.setIcon(self._icon_for(index))

    def _stop_drawing(self):
        for drawer in self._drawers:
            drawer.cancel()
        for drawer in self._drawers:
            drawer.wait()
        self._drawers = []

    # =============================================================== cards
    def _load_thumbnails(self):
        """Every page of the document as a card, at once; pictures follow."""
        self.list_widget.clear()
        self._items = {}
        total = self.pdf_doc.page_count
        for i in range(total):
            self._add_page_item(i, self.rotations.get(i, 0), draw=False)
        self._draw_later(range(total))
        self._update_status()

    def _add_page_item(self, page_index: int, rotation: int, insert_row: int = -1,
                       draw: bool = True):
        self.rotations[page_index] = rotation
        item = QListWidgetItem(self._icon_for(page_index),
                               self._labels.get(page_index, "Page %d" % (page_index + 1)))
        item.setData(Qt.ItemDataRole.UserRole, page_index)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        if insert_row == -1:
            self.list_widget.addItem(item)
        else:
            self.list_widget.insertItem(insert_row, item)
        self._items[page_index] = item
        if draw:
            self._draw_later([page_index])
        return item

    def _place(self, items, rows):
        """Put these cards, in order, at these rows (also in order)."""
        lw = self.list_widget
        lw.setUpdatesEnabled(False)
        try:
            for item in items:
                lw.takeItem(lw.row(item))
            for item, row in zip(items, rows):
                lw.insertItem(row, item)
            lw.setCurrentItem(items[0], QItemSelectionModel.SelectionFlag.NoUpdate)
            for item in items:
                item.setSelected(True)
        finally:
            lw.setUpdatesEnabled(True)
        lw.scrollToItem(items[-1])
        lw.scrollToItem(items[0])
        self._update_status()

    def _move_by(self, step):
        """Move the chosen pages this many places, keeping the gaps between
        them, and as far as there is room."""
        rows = self._chosen_rows()
        if not rows:
            return
        step = max(-rows[0], min(step, self.list_widget.count() - 1 - rows[-1]))
        if step:
            self._place([self.list_widget.item(row) for row in rows],
                        [row + step for row in rows])

    def _move_together(self, row):
        """Bring the chosen pages together, the first of them at this row."""
        rows = self._chosen_rows()
        if not rows:
            return
        row = max(0, min(row, self.list_widget.count() - len(rows)))
        self._place([self.list_widget.item(r) for r in rows],
                    range(row, row + len(rows)))

    def _cards_in_a_line(self):
        lw = self.list_widget
        top = lw.visualItemRect(lw.item(0)).top()
        cards = 1
        while (cards < lw.count()
               and lw.visualItemRect(lw.item(cards)).top() == top):
            cards += 1
        return cards

    def _move_left(self):
        self._move_by(-1)

    def _move_right(self):
        self._move_by(1)

    def _move_row_up(self):
        self._move_by(-self._cards_in_a_line())

    def _move_row_down(self):
        self._move_by(self._cards_in_a_line())

    def _move_to_start(self):
        self._move_together(0)

    def _move_to_end(self):
        self._move_together(self.list_widget.count())

    def _move_to_position(self):
        self._move_together(self.spin_position.value() - 1)

    def _build_menu(self):
        """What a right-click on a page offers."""
        menu = QMenu(self)
        for keys, text, slot in self._moves():
            if text not in ("Left", "Right"):
                menu.addAction("Move " + text + "\t" + keys, slot)
        menu.addAction("Move to Position...", self._ask_position)
        menu.addSeparator()
        menu.addAction("Blank Page Before", self._add_blank_before)
        menu.addAction("Blank Page After\tInsert", self._add_blank)
        menu.addAction("Copy Page", self._duplicate_selected)
        menu.addAction("Rotate Left", lambda: self._rotate_selected(270))
        menu.addAction("Rotate Right", lambda: self._rotate_selected(90))
        menu.addSeparator()
        menu.addAction("Delete", self._delete_selected)
        return menu

    def _show_menu(self, point):
        item = self.list_widget.itemAt(point)
        if item is None:
            return
        if not item.isSelected():
            self.list_widget.clearSelection()
            item.setSelected(True)
        menu = self._build_menu()
        menu.exec(self.list_widget.viewport().mapToGlobal(point))
        menu.deleteLater()

    def _ask_position(self):
        self.spin_position.setFocus()
        self.spin_position.selectAll()

    def _delete_selected(self):
        from PyQt6.QtWidgets import QMessageBox
        selected_items = self.list_widget.selectedItems()
        if not selected_items:
            return
        if len(selected_items) >= self.list_widget.count():
            QMessageBox.warning(self, "Warning", "Cannot delete all pages.")
            return
        for item in selected_items:
            self.list_widget.takeItem(self.list_widget.row(item))
        self._update_status()

    def _duplicate_selected(self):
        selected_items = sorted(self.list_widget.selectedItems(), key=lambda x: self.list_widget.row(x))
        if not selected_items:
            return

        # The copies go in together after the last page chosen, in the same
        # order: 1 2 3 1 2 3. Each used to go in beside its own page, so
        # copying three pages gave 1 1 2 2 3 3.
        after = self.list_widget.row(selected_items[-1]) + 1
        self._copy_pages([item.data(Qt.ItemDataRole.UserRole)
                          for item in selected_items], after)

    def _copy_pages(self, pages, at_row):
        """Copies of these pages, in this order, starting at this row."""
        from PyQt6.QtWidgets import QMessageBox
        try:
            copies = [self._copy_page(page, at_row + place)
                      for place, page in enumerate(pages)]
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to copy page(s): {e}")
            self._update_status()
            return
        # The copies are what is chosen now, so they can be moved together.
        self.list_widget.clearSelection()
        for item in copies:
            item.setSelected(True)
        self.list_widget.scrollToItem(copies[-1])
        self._update_status()

    def _copy_page(self, page_index, row):
        # PyMuPDF refuses insert_pdf() when source and target are the same
        # object, so copy the page through a throw-away intermediate document.
        new_index = self.pdf_doc.page_count
        tmp = fitz.open()
        try:
            with self.pdf_doc.editing():
                tmp.insert_pdf(self.pdf_doc.doc, from_page=page_index,
                               to_page=page_index)
                self.pdf_doc.doc.insert_pdf(tmp)
        finally:
            tmp.close()

        self.added_pages.append(new_index)
        self.original_order.append(new_index)
        self.pages_added = True

        # The copy looks like its page: same picture, same shape, and a
        # name that says what it is rather than where it was put.
        source = self._same_as.get(page_index, page_index)
        self._same_as[new_index] = source
        self._sizes[new_index] = self._sizes.get(page_index, (595.0, 842.0))
        if source in self._pictures:
            self._pictures[new_index] = self._pictures[source]
        label = self._labels.get(page_index, "Page %d" % (page_index + 1))
        if not label.endswith(" · copy"):
            label += " · copy"
        self._labels[new_index] = label
        return self._add_page_item(new_index, self.rotations.get(page_index, 0),
                                   insert_row=row)

    def _add_blank(self):
        """An empty page after the last one chosen, or at the end."""
        rows = self._chosen_rows()
        self._insert_blank(rows[-1] + 1 if rows else self.list_widget.count(),
                           rows[-1] if rows else self.list_widget.count() - 1)

    def _add_blank_before(self):
        rows = self._chosen_rows()
        if rows:
            self._insert_blank(rows[0], rows[0])

    def _insert_blank(self, row, like_row):
        """An empty page at this row, the shape of the page at like_row as it
        is seen, turned here or not."""
        from PyQt6.QtWidgets import QMessageBox
        like = self.list_widget.item(like_row).data(Qt.ItemDataRole.UserRole)
        width, height = self._sizes.get(like, (595.0, 842.0))
        if self.rotations.get(like, 0) % 180:
            width, height = height, width
        new_index = self.pdf_doc.page_count
        try:
            with self.pdf_doc.editing():
                self.pdf_doc.doc.new_page(width=width, height=height)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to add a blank page: {e}")
            return
        self.added_pages.append(new_index)
        self.original_order.append(new_index)
        self.pages_added = True
        self._sizes[new_index] = (width, height)
        self._labels[new_index] = "Blank page"
        # Its outline is its picture; there is nothing to draw.
        item = self._add_page_item(new_index, 0, insert_row=row, draw=False)
        self.list_widget.clearSelection()
        self.list_widget.setCurrentItem(item)
        item.setSelected(True)
        self.list_widget.scrollToItem(item)
        self._update_status()

    def _rotate_selected(self, angle: int):
        for item in self.list_widget.selectedItems():
            page_index = item.data(Qt.ItemDataRole.UserRole)
            self.rotations[page_index] = (self.rotations.get(page_index, 0) + angle) % 360
            item.setIcon(self._icon_for(page_index))

    def _reset_all(self):
        """Back to the document as it was when the window opened.

        Pages copied or added here go too. They used to be left at the end,
        the copies in backwards order.
        """
        added = set(self.added_pages)
        self.discard_added_pages()
        for index in added:         # their numbers will be used again
            for known in (self._pictures, self._outlines, self._sizes,
                          self._same_as, self._labels):
                known.pop(index, None)
        self.original_order = [i for i in self.original_order if i not in added]
        self.rotations = {i: 0 for i in range(self.pdf_doc.page_count)}
        self._load_thumbnails()

    def discard_added_pages(self):
        """Drop pages this dialog appended when the user cancels."""
        self._stop_drawing()
        if not self.added_pages:
            return
        for index in sorted(set(self.added_pages), reverse=True):
            if 0 <= index < self.pdf_doc.page_count:
                try:
                    with self.pdf_doc.editing():
                        self.pdf_doc.doc.delete_page(index)
                except Exception as e:
                    # Swallowing this leaves the document holding a page the
                    # user believes was removed.
                    from core import crash_guard
                    crash_guard.note("removing added page %d" % (index + 1), e)
        self.added_pages = []
        self.pages_added = False

    def get_new_order(self):
        order = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            order.append(item.data(Qt.ItemDataRole.UserRole))
        return order

    def get_rotations(self):
        return {k: v for k, v in self.rotations.items() if v != 0}

    # ======================================================= files dropped
    @staticmethod
    def _wanted_paths(event):
        if not event.mimeData().hasUrls():
            return []
        return [url.toLocalFile() for url in event.mimeData().urls()
                if url.toLocalFile().lower().endswith(FILE_TYPES)]

    def _list_dragEnterEvent(self, event):
        if self._wanted_paths(event):
            event.acceptProposedAction()
            return
        QListWidget.dragEnterEvent(self.list_widget, event)

    def _list_dragMoveEvent(self, event):
        self._drag_y = event.position().y()
        if not self._edge_timer.isActive():
            self._edge_timer.start()
        if self._wanted_paths(event):
            event.acceptProposedAction()
            return
        QListWidget.dragMoveEvent(self.list_widget, event)

    def _list_dragLeaveEvent(self, event):
        self._edge_timer.stop()
        QListWidget.dragLeaveEvent(self.list_widget, event)

    def _edge_scroll(self):
        """Scroll while a page is held near an edge: the nearer, the faster."""
        height = self.list_widget.viewport().height()
        zone = min(EDGE, height / 3)
        if self._drag_y < zone:
            depth, way = 1 - max(0, self._drag_y) / zone, -1
        elif self._drag_y > height - zone:
            depth, way = 1 - max(0, height - self._drag_y) / zone, 1
        else:
            return
        bar = self.list_widget.verticalScrollBar()
        bar.setValue(bar.value() + way * round(3 + 45 * depth * depth))

    def _list_dropEvent(self, event):
        self._edge_timer.stop()
        paths = self._wanted_paths(event)
        if paths:
            event.acceptProposedAction()
            drop_row = self._drop_row(event)
            # Explorer hands a dragged selection over starting with the file
            # that was grabbed; they go in in the order of their names.
            from utils import in_name_order
            self._insert_files(in_name_order(paths), drop_row)
            return
        if (event.source() is self.list_widget
                and event.dropAction() == Qt.DropAction.CopyAction):
            # Dragged with Ctrl held. The list copied only the card, so one
            # page was in the order twice and Apply refused it.
            pages = [item.data(Qt.ItemDataRole.UserRole) for item in
                     sorted(self.list_widget.selectedItems(),
                            key=self.list_widget.row)]
            if pages:
                self._copy_pages(pages, self._drop_row(event))
            event.accept()
            return
        if event.source() is self.list_widget:
            # Pages moved within the window. The list made new cards for them,
            # which missed their pictures if those were still being drawn, and
            # sent pages dropped in the gap between two cards to the end.
            rows = self._chosen_rows()
            at = self._drop_row(event)
            self._move_together(at - sum(row < at for row in rows))
            # Not a move as far as the list knows, or it removes the cards.
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        QListWidget.dropEvent(self.list_widget, event)

    def _drop_row(self, event):
        """The row a drop goes in at: before the first card, in reading
        order, whose middle is past the mouse. Between two cards counts."""
        point = event.position().toPoint()
        gap = self.list_widget.spacing()
        for row in range(self.list_widget.count()):
            card = self.list_widget.visualItemRect(self.list_widget.item(row))
            if point.y() < card.top() - gap:
                return row          # past the end of the line above
            if point.y() <= card.bottom() + gap and point.x() <= card.center().x():
                return row
        return self.list_widget.count()

    def _insert_files(self, paths, drop_row=-1):
        from PyQt6.QtWidgets import QMessageBox
        from core import locked
        try:
            for path in paths:
                if path.lower().endswith('.pdf'):
                    # With the password, when the file is open here.
                    src_pdf = locked.open_pdf(path)
                else:
                    src_pdf = self._picture_page(path)
                try:
                    start_index = self.pdf_doc.page_count
                    with self.pdf_doc.editing():
                        self.pdf_doc.doc.insert_pdf(src_pdf)
                        end_index = self.pdf_doc.page_count
                        for new_index in range(start_index, end_index):
                            rect = self.pdf_doc.doc[new_index].rect
                            self._sizes[new_index] = (rect.width, rect.height)
                finally:
                    src_pdf.close()

                stem = os.path.splitext(os.path.basename(path))[0]
                new_pages = list(range(start_index, end_index))
                for number, new_index in enumerate(new_pages, 1):
                    self.added_pages.append(new_index)
                    self.original_order.append(new_index)
                    self.pages_added = True
                    self._labels[new_index] = ("%s · p.%d" % (stem, number)
                                               if len(new_pages) > 1 else stem)
                    self._add_page_item(new_index, 0, drop_row, draw=False)
                    if drop_row != -1:
                        drop_row += 1
                self._draw_later(new_pages)
            self._update_status()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to add files:\n{e}")

    def _picture_page(self, path):
        """A picture as a page the size of the document's own pages.

        It was given a page the size of the picture itself, counted in
        points: a 4000 x 3000 photo came in at 106 x 79 cm among A4 pages,
        and printed as a corner of itself. It is now fitted, whole and
        centred, onto a page like the first one in the document, turned on
        its side when the picture is wider than it is tall.

        The picture goes through convert_to_pdf first, as it always did,
        because that holds a phone photo the way the camera says it was
        held. Placing the file straight on the page (8.4) laid such photos
        on their side.
        """
        with fitz.open(path) as picture:
            as_pdf = fitz.open("pdf", picture.convert_to_pdf())
        try:
            size = as_pdf[0].rect
            first = (self.pdf_doc.doc[0].rect if self.pdf_doc.page_count
                     else fitz.paper_rect("a4"))
            width, height = sorted((first.width, first.height))
            if size.width > size.height:
                width, height = height, width
            page_doc = fitz.open()
            page = page_doc.new_page(width=width, height=height)
            page.show_pdf_page(page.rect, as_pdf, 0)     # whole, centred
            return page_doc
        finally:
            as_pdf.close()

    def _add_files(self):
        from PyQt6.QtWidgets import QFileDialog
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select Files", "", "Supported Files (*.pdf *.png *.jpg *.jpeg *.bmp *.tiff)"
        )
        if not paths:
            return
        self._insert_files(paths)

    # ============================================================ closing
    def done(self, result):
        # Apply and Cancel both come through here. The pictures still being
        # drawn must stop first: the document is about to be changed.
        self._stop_drawing()
        super().done(result)

    def closeEvent(self, event):
        self._stop_drawing()
        super().closeEvent(event)
