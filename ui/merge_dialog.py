# -*- coding: utf-8 -*-
"""
Merge several PDFs into one.

Drop files anywhere, drag the cards to set the order, and optionally take only
part of a document. The destination is filled in for you.

Design & development: Jaafer Sabah
"""

import os

import fitz
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize, QTimer
from PyQt6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QLabel, QLineEdit, QListWidgetItem,
    QMessageBox, QProgressBar, QPushButton,
)

from core import locked
from core.pdf_operations import MergeCancelled, merge_pdfs
from ui import styles
from ui.card_tray import CardTray
from ui.thumbnail_view import page_icon
from ui.tool_parts import (area, form_row, enter_presses, main_buttons, shell,
                           tool_button)
from ui.icons import make_icon, screen_scale
from utils import (
    format_file_size, get_pdf_filter, get_unique_filepath,
)

THUMB = QSize(120, 152)

# Padding between the grid cell and the text inside it. The usable width is
# derived from the live cell size so it holds at any DPI or font size.
CARD_TEXT_PADDING = 24

ROLE_PATH = Qt.ItemDataRole.UserRole
ROLE_TOKEN = Qt.ItemDataRole.UserRole + 1
ROLE_PAGES = Qt.ItemDataRole.UserRole + 2      # list[int] or None
ROLE_TOTAL = Qt.ItemDataRole.UserRole + 3      # page count of the file
ROLE_PROBLEM = Qt.ItemDataRole.UserRole + 4    # why it cannot be used, or None

PASSWORD_PROTECTED = "Password protected"
CANNOT_BE_READ = "Cannot be read"


class ThumbLoader(QThread):
    """First-page previews, built off the UI thread."""

    ready = pyqtSignal(int, QImage, int)   # token, image, page count
    # A file that cannot be merged. It used to be skipped without a word: the
    # card never showed a page count, Choose Pages said "Still reading that
    # file" for ever, and Merge failed only at the end.
    unusable = pyqtSignal(int, str)        # token, why

    def __init__(self, jobs, parent=None):
        super().__init__(parent)
        self.jobs = jobs
        self.sharpness = screen_scale()
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        for token, path in self.jobs:
            if self._cancelled:
                return
            try:
                with locked.open_pdf(path) as doc:
                    count = doc.page_count
                    page = doc[0]
                    zoom = (THUMB.width() * self.sharpness
                            / max(1.0, page.rect.width))
                    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                    image = QImage(bytes(pix.samples), pix.width, pix.height,
                                   pix.stride, QImage.Format.Format_RGB888).copy()
                image.setDevicePixelRatio(self.sharpness)
                self.ready.emit(token, image, count)
            except locked.PasswordNeeded:
                self.unusable.emit(token, PASSWORD_PROTECTED)
            except Exception:
                self.unusable.emit(token, CANNOT_BE_READ)


class MergeWorker(QThread):
    progress = pyqtSignal(int, int)
    finished_ok = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, paths, output, interleave, selections,
                 file_bookmarks=False):
        super().__init__()
        self.paths = paths
        self.output = output
        self.interleave = interleave
        self.selections = selections
        self.file_bookmarks = file_bookmarks
        self.cancelled = False

    def cancel(self):
        self.cancelled = True

    def run(self):
        try:
            merge_pdfs(self.paths, self.output,
                       progress_callback=self.progress.emit,
                       interleave=self.interleave,
                       page_selections=self.selections,
                       should_cancel=lambda: self.cancelled,
                       file_bookmarks=self.file_bookmarks)
            if not self.cancelled:
                self.finished_ok.emit(self.output)
        except MergeCancelled:
            pass    # Cancel was pressed; nothing was written, nothing to say
        except Exception as e:
            self.failed.emit(str(e))


class FileTray(CardTray):
    """The Merge window's cards: PDFs only (see ui/card_tray.py)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("MergeTray")
        self.setIconSize(THUMB)
        self.setGridSize(QSize(THUMB.width() + 90, THUMB.height() + 100))
        self.setSpacing(8)
        # _relabel() sizes the text itself; letting the view elide again
        # produced a doubly-truncated name with two ellipses.
        self.setTextElideMode(Qt.TextElideMode.ElideNone)


class MergeDialog(QDialog):
    def __init__(self, parent=None, initial_files=None):
        super().__init__(parent)
        self.setWindowTitle("Merge PDF Files")
        self.setMinimumSize(900, 660)
        self.resize(1000, 740)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setAcceptDrops(True)

        self._token = 0
        self._loaders = []
        self._worker = None
        # Where to save follows the first card until a place is chosen by
        # hand; after that it is left alone.
        self._output_chosen = False

        self._build()
        self.apply_theme()
        if initial_files:
            self.add_files(initial_files)

    # ------------------------------------------------------------------ UI
    def _build(self):
        root = shell(self)

        head, tools = area("ToolHead", (12, 8, 12, 8), 2)

        def tool(text, icon, slot):
            btn = tool_button(text, icon, slot)
            tools.addWidget(btn)
            return btn

        self.btn_add = tool("Add Files", "plus", self.browse_files)
        self.btn_remove = tool("Remove", "close", self.remove_selected)
        # The cards run left to right and wrap like text, so moving one
        # earlier moves it left. The buttons were called Move Up and Move Down
        # while pointing left and right; the arrows were right, the words not.
        self.btn_up = tool("Move Left", "chevron_left", lambda: self.move_selected(-1))
        self.btn_down = tool("Move Right", "chevron", lambda: self.move_selected(1))
        self.btn_pages = tool("Choose Pages", "text", self._edit_pages)
        self.btn_sort = tool("Sort by Name", "sort", self.sort_by_name)
        tools.addStretch()
        root.addWidget(head)

        caption = QLabel("Files are merged in reading order, left to right. "
                         "Drag a card to move it.")
        caption.setObjectName("TrayHint")
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(caption)

        self.tray = FileTray()
        self.tray.files_dropped.connect(self.add_files)
        self.tray.order_changed.connect(self._refresh_summary)
        self.tray.order_changed.connect(self._suggest_output)
        self.tray.itemDoubleClicked.connect(self._edit_pages)
        self.tray.model().rowsRemoved.connect(self._refresh_summary)
        root.addWidget(self.tray, 1)
        # The Delete key did nothing; it is the same on every keyboard layout.
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.tray,
                  activated=self.remove_selected,
                  context=Qt.ShortcutContext.WidgetShortcut)

        # Said in the middle of the empty tray, where the files go.
        self.hint = QLabel("Drop PDF files here  ·  or use Add Files", self)
        self.hint.setObjectName("MergeHint")
        self.hint.setVisible(False)
        self.tray.set_empty_text(
            "Drop PDF files here" + chr(10) + "or use Add Files")

        panel, form = area("ToolForm", (20, 14, 20, 12), 10, across=False)
        self.out_path = QLineEdit()
        self.out_path.setPlaceholderText("Chosen automatically — click to change")
        self.out_path.textEdited.connect(self._output_typed)
        self.btn_browse = QPushButton("Browse...")
        self.btn_browse.setProperty("cssClass", "secondary")
        self.btn_browse.clicked.connect(self.browse_output)
        form_row(form, "Save to", (self.out_path, 1), self.btn_browse,
                 stretch=False)

        self.chk_bookmarks = QCheckBox("Add a bookmark for each file")
        self.chk_bookmarks.setToolTip(
            "Each file's name as a bookmark at its first page, with the "
            "file's own bookmarks under it. Its own bookmarks are kept "
            "either way.")
        self.chk_bookmarks.setChecked(True)
        self.chk_interleave = QCheckBox("Take one page from each file in turn")
        self.chk_interleave.setToolTip(
            "Useful for combining separately scanned odd and even pages.")
        self.chk_open_after = QCheckBox("Open it when finished")
        self.chk_open_after.setChecked(True)
        options = form_row(form, "Options", self.chk_bookmarks,
                           self.chk_interleave, self.chk_open_after)
        options.insertSpacing(3, 12)
        options.insertSpacing(2, 12)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        form.addWidget(self.progress)
        self.lbl_status = QLabel("")
        self.lbl_status.setObjectName("MergeStatus")
        self.lbl_status.setVisible(False)
        form.addWidget(self.lbl_status)
        # A line above the form, as there is above the bar under it.
        panel.setProperty("under", "tray")
        root.addWidget(panel)

        foot, actions = area("ToolFoot")
        self.lbl_summary = QLabel("")
        self.lbl_summary.setObjectName("FootSummary")
        actions.addWidget(self.lbl_summary)
        actions.addStretch()
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_merge = QPushButton("Merge")
        self.btn_merge.clicked.connect(self.merge_files)
        main_buttons(actions, self.btn_cancel, self.btn_merge)
        root.addWidget(foot)
        enter_presses(self.btn_merge, self.tray)

        self._refresh_summary()

    # ------------------------------------------------------------------
    def paths(self):
        return [self.tray.item(i).data(ROLE_PATH) for i in range(self.tray.count())]

    def selections(self):
        return [self.tray.item(i).data(ROLE_PAGES) for i in range(self.tray.count())]

    def add_files(self, files):
        existing = self.paths()
        jobs = []
        added = 0
        for path in files:
            if not os.path.isfile(path) or not path.lower().endswith(".pdf"):
                continue
            if path in existing:
                continue
            self._token += 1
            item = QListWidgetItem()
            item.setData(ROLE_PATH, path)
            item.setData(ROLE_TOKEN, self._token)
            item.setData(ROLE_PAGES, None)
            item.setData(ROLE_TOTAL, 0)
            item.setData(ROLE_PROBLEM, None)
            # The card fills its place in the row, whatever its name is.
            item.setSizeHint(self.tray.gridSize() - QSize(12, 12))
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item.setToolTip(path)
            item.setIcon(make_icon("file", styles.get_current_theme()["TEXT_MUTED"], 52))
            self.tray.addItem(item)
            self._relabel(item)
            jobs.append((self._token, path))
            existing.append(path)
            added += 1

        if jobs:
            loader = ThumbLoader(jobs, self)
            loader.ready.connect(self._on_thumb)
            loader.unusable.connect(self._on_unusable)
            self._loaders.append(loader)
            loader.start()

        self._refresh_summary()
        self._suggest_output()
        return added

    def _on_thumb(self, token, image, page_count):
        for i in range(self.tray.count()):
            item = self.tray.item(i)
            if item.data(ROLE_TOKEN) == token:
                item.setIcon(page_icon(QPixmap.fromImage(image)))
                item.setData(ROLE_TOTAL, page_count)
                self._relabel(item)
                self._refresh_summary()
                return

    def _on_unusable(self, token, problem):
        for i in range(self.tray.count()):
            item = self.tray.item(i)
            if item.data(ROLE_TOKEN) == token:
                item.setData(ROLE_PROBLEM, problem)
                icon = "shield" if problem == PASSWORD_PROTECTED else "close"
                item.setIcon(make_icon(icon, styles.get_current_theme()["DANGER"], 52))
                self._relabel(item)
                self._refresh_summary()
                return

    def _why_unusable(self, item):
        """A sentence on why this file cannot be merged, or None."""
        problem = item.data(ROLE_PROBLEM)
        name = os.path.basename(item.data(ROLE_PATH))
        if problem == PASSWORD_PROTECTED:
            return ("%s is protected with a password. Open it in PDF Manager "
                    "first, with its password, and it can be merged." % name)
        if problem:
            return "%s cannot be read: it is damaged or not a PDF." % name
        return None

    def _relabel(self, item):
        """Two lines: an elided file name, then the pages it contributes."""
        path = item.data(ROLE_PATH)
        name = os.path.basename(path)
        total = item.data(ROLE_TOTAL) or 0
        chosen = item.data(ROLE_PAGES)
        if item.data(ROLE_PROBLEM):
            detail = item.data(ROLE_PROBLEM)
        elif chosen is None:
            detail = f"{total} pages" if total else ""
        else:
            detail = f"{len(chosen)} / {total} pages"

        budget = max(60, self.tray.gridSize().width() - CARD_TEXT_PADDING)
        metrics = self.tray.fontMetrics()
        short = metrics.elidedText(name, Qt.TextElideMode.ElideMiddle, budget)
        item.setText(f"{short}\n{detail}" if detail else short)
        item.setToolTip(f"{path}\n{detail}" if detail else path)

    def browse_files(self):
        # Start where the files already chosen are.
        paths = self.paths()
        start = os.path.dirname(os.path.abspath(paths[0])) if paths else ""
        files, _ = QFileDialog.getOpenFileNames(
            self, "Select PDF Files", start, get_pdf_filter())
        if files:
            self.add_files(files)

    def remove_selected(self):
        for item in self.tray.selectedItems():
            self.tray.takeItem(self.tray.row(item))
        self._refresh_summary()
        self._suggest_output()

    def move_selected(self, delta):
        rows = sorted(self.tray.row(i) for i in self.tray.selectedItems())
        if not rows:
            return
        if delta < 0 and rows[0] == 0:
            return
        if delta > 0 and rows[-1] == self.tray.count() - 1:
            return
        for row in (rows if delta < 0 else reversed(rows)):
            item = self.tray.takeItem(row)
            self.tray.insertItem(row + delta, item)
            item.setSelected(True)
        self.tray.setCurrentRow(rows[0] + delta)
        self._refresh_summary()
        self._suggest_output()

    def sort_by_name(self):
        items = []
        while self.tray.count():
            items.append(self.tray.takeItem(0))
        # By the names as they read: a plain sort put 10, 11 and 12 between
        # 1 and 2.
        from utils import name_order
        items.sort(key=lambda i: name_order(os.path.basename(i.data(ROLE_PATH))))
        for item in items:
            self.tray.addItem(item)
        self._suggest_output()

    def _edit_pages(self, *_):
        """Let the user take only part of a document."""
        items = self.tray.selectedItems()
        if not items:
            QMessageBox.information(self, "Choose Pages",
                                    "Select a file in the tray first.")
            return
        item = items[0]
        if self._why_unusable(item):
            QMessageBox.information(self, "Choose Pages", self._why_unusable(item))
            return
        total = item.data(ROLE_TOTAL) or 0
        if not total:
            QMessageBox.information(self, "Choose Pages",
                                    "Still reading that file — try again in a moment.")
            return

        # The pages themselves, to click in or out. It used to be a box to
        # type "1,3,5-9" into, with nothing to show which page was which.
        from ui.page_picker import PagePicker
        picker = PagePicker(item.data(ROLE_PATH), total, item.data(ROLE_PAGES), self)
        if not picker.exec():
            return
        item.setData(ROLE_PAGES, picker.chosen())
        self._relabel(item)
        self._refresh_summary()

    # ------------------------------------------------------------------
    def _refresh_summary(self, *_):
        paths = self.paths()
        self.tray.viewport().update()
        enabled = bool(paths)
        for btn in (self.btn_remove, self.btn_up, self.btn_down,
                    self.btn_pages, self.btn_sort):
            btn.setEnabled(enabled)

        if not paths:
            self.lbl_summary.setText("")
            return

        pages = 0
        size = 0
        for i in range(self.tray.count()):
            item = self.tray.item(i)
            chosen = item.data(ROLE_PAGES)
            total = item.data(ROLE_TOTAL) or 0
            pages += total if chosen is None else len(chosen)
            try:
                size += os.path.getsize(item.data(ROLE_PATH))
            except OSError:
                pass
        noun = "file" if len(paths) == 1 else "files"
        self.lbl_summary.setText(
            f"{len(paths)} {noun}  ·  {pages} pages  ·  {format_file_size(size)}")

    def _output_typed(self, text):
        self._output_chosen = bool(text.strip())

    def _suggest_output(self, *_):
        """Name the result after the first card. It stayed named after the
        first file added, even once another had been moved in front of it."""
        if self._output_chosen and self.out_path.text().strip():
            return
        paths = self.paths()
        if not paths:
            self.out_path.clear()
            return
        folder = os.path.dirname(os.path.abspath(paths[0]))
        stem = os.path.splitext(os.path.basename(paths[0]))[0]
        self.out_path.setText(get_unique_filepath(
            os.path.join(folder, f"{stem} (merged).pdf")))

    def browse_output(self):
        current = self.out_path.text().strip()
        path, _ = QFileDialog.getSaveFileName(self, "Save merged PDF as",
                                              current, get_pdf_filter())
        if path:
            self.out_path.setText(path)
            self._output_chosen = True

    # ------------------------------------------------------------------
    def merge_files(self):
        paths = self.paths()
        if len(paths) < 2:
            QMessageBox.warning(self, "Warning",
                                "Add at least two files to merge.")
            return
        problems = [self._why_unusable(self.tray.item(i))
                    for i in range(self.tray.count())]
        problems = [p for p in problems if p]
        if problems:
            QMessageBox.warning(
                self, "Merge",
                "\n\n".join(problems) +
                "\n\nRemove it from the list, or open it first, then merge.")
            return

        out = self.out_path.text().strip()
        if not out:
            self._suggest_output()
            out = self.out_path.text().strip()
        from utils import beside
        out = beside(out, paths[0])
        if not out.lower().endswith(".pdf"):
            out += ".pdf"
        self.out_path.setText(out)

        if any(os.path.abspath(p) == os.path.abspath(out) for p in paths):
            QMessageBox.warning(
                self, "Warning",
                "The output file is one of the files being merged. "
                "Choose a different name.")
            return

        self.btn_merge.setEnabled(False)
        self.btn_add.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.lbl_status.setVisible(False)

        self._worker = MergeWorker(paths, out, self.chk_interleave.isChecked(),
                                   self.selections(),
                                   self.chk_bookmarks.isChecked())
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_progress(self, current, total):
        if total > 0:
            self.progress.setMaximum(total)
            self.progress.setValue(current)

    def _on_done(self, output):
        self.btn_merge.setEnabled(True)
        self.btn_add.setEnabled(True)
        self.progress.setVisible(False)
        try:
            with fitz.open(output) as doc:
                pages = doc.page_count
            size = format_file_size(os.path.getsize(output))
            self.lbl_status.setText(
                f"Done — {pages} pages, {size} → {os.path.basename(output)}")
        except Exception:
            self.lbl_status.setText(f"Done — {os.path.basename(output)}")
        self.lbl_status.setVisible(True)

        # Opened here, in a tab of its own, once this window has closed. It
        # was handed to whatever program Windows opens PDFs with.
        opener = getattr(self.parent(), "open_file", None)
        want = self.chk_open_after.isChecked()

        def finish():
            self.accept()
            if not want:
                return
            if callable(opener):
                opener(output)
                return
            try:
                os.startfile(output)
            except OSError:
                pass    # no handler for PDFs; the file is still written
        QTimer.singleShot(1200, finish)

    def _on_failed(self, message):
        self.btn_merge.setEnabled(True)
        self.btn_add.setEnabled(True)
        self.progress.setVisible(False)
        QMessageBox.critical(self, "Merge failed", message)

    # ------------------------------------------------------------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls()
                 if u.toLocalFile().lower().endswith(".pdf")]
        if paths:
            from utils import in_name_order
            self.add_files(in_name_order(paths))     # dropped from Explorer
            event.acceptProposedAction()

    def apply_theme(self):
        t = styles.get_current_theme()
        self.setStyleSheet(styles.get_main_stylesheet()
                           + styles.get_merge_dialog_stylesheet())
        colour = t["TEXT_SECONDARY"]
        for btn in (self.btn_add, self.btn_remove, self.btn_up, self.btn_down,
                    self.btn_pages, self.btn_sort):
            btn.setIcon(make_icon(btn.property("iconName"), colour, 16))
        # The elide budget depends on the font, so redo the labels too.
        for i in range(self.tray.count()):
            self._relabel(self.tray.item(i))

    def _stop_threads(self):
        for loader in self._loaders:
            loader.cancel()
            if loader.isRunning():
                loader.wait(2000)
        if self._worker is not None and self._worker.isRunning():
            # Stop the merge rather than wait for it to write the file. The
            # wait has no limit: letting go of a thread that is still running
            # takes the whole program down.
            self._worker.cancel()
            self._worker.wait()

    def reject(self):
        self._stop_threads()
        super().reject()

    def closeEvent(self, event):
        self._stop_threads()
        super().closeEvent(event)

    # main.py adds items to this directly for the shell "Combine" verb.
    @property
    def list_widget(self):
        return self.tray
