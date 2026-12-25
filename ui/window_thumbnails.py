# -*- coding: utf-8 -*-
"""
The page thumbnails down the side, and the thread that draws them.

Lifted out of main_window.py unchanged.

Design & development: Jaafer Sabah
"""

import os
import sys
from typing import Optional, List
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QToolBar, QStatusBar, QMenuBar, QMenu, QFileDialog,
    QMessageBox, QProgressBar, QLabel, QApplication, QInputDialog, QLineEdit,
    QTabWidget, QTabBar, QPushButton, QSpinBox, QComboBox, QButtonGroup
)
from PyQt6.QtCore import QTimer
import time
import fitz
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize, QUrl, QMimeData
from PyQt6.QtGui import QAction, QIcon, QKeySequence, QDragEnterEvent, QDropEvent
from ui.thumbnail_view import ThumbnailView, page_icon
from ui.page_preview import PagePreview
from ui.tab_container import DocumentTab
from ui.styles import (
    get_main_stylesheet, get_drop_zone_stylesheet,
    get_drop_zone_active_stylesheet
)
from core.pdf_operations import PDFDocument, merge_pdfs, compress_pdf
from core.text_extractor import extract_text_from_pages
from ui.window_session import SessionMixin
from ui.window_pricing import PricingMixin
from ui.window_actions import ActionsMixin
from ui.window_tools import ToolsMixin
from utils import (
    format_file_size, validate_pdf_file, get_pdf_filter,
    get_unique_filepath, parse_page_range
)
from version import APP_VERSION


# Where each thumbnail keeps the (object number, rotation) of the page it shows.
_KEY_ROLE = Qt.ItemDataRole.UserRole + 1


def _drop_connections(sender):
    """Break every signal connection on an object.

    The thumbnail handlers carry the tab in their default arguments, so the
    connection itself is a reference to the tab, its thumbnails and its
    document. Deleting the thread is not enough while those remain.
    """
    for signal_name in ("thumbnail_ready", "thumbnail_reused", "progress",
                        "finished"):
        signal = getattr(sender, signal_name, None)
        if signal is None:
            continue
        try:
            signal.disconnect()
        except (TypeError, RuntimeError):
            pass        # nothing was connected, which is fine


class ThumbnailLoader(QThread):
    """Thread for Loading Thumbnails in the background."""
    progress = pyqtSignal(int, int)
    finished = pyqtSignal()
    thumbnail_ready = pyqtSignal(int, object)  # page_num, QImage
    # A page the window already has a picture of: nothing was drawn.
    thumbnail_reused = pyqtSignal(int)

    def __init__(self, pdf_doc, parent=None, known=()):
        super().__init__(parent)
        self.pdf_doc = pdf_doc
        self.total = pdf_doc.page_count
        self._cancelled = False
        # Asked for here, on the window's own thread; used while drawing.
        from ui.icons import screen_scale
        self.sharpness = screen_scale()
        # Every edit used to redraw every thumbnail. Turning one page of a
        # 150-page scanned document took three seconds, all of it spent
        # drawing 149 pictures identical to the ones just thrown away. A page
        # is known by its object number and its rotation; if the window
        # already holds a picture for that pair, it is used again.
        self.known = frozenset(known)
        self.keys = {}
        # Only the first render failure of a run is logged, so a wholly
        # unreadable document cannot fill the log with one entry per page.
        self._reported_failure = False

    def cancel(self):
        self._cancelled = True

    @staticmethod
    def _draw(page, sharpness=1.0):
        """One page as a small picture. Called with the document held."""
        from PyQt6.QtGui import QImage
        import fitz
        rect = page.rect
        max_size = 200
        if rect.width <= 0 or rect.height <= 0:
            zoom = 1.0
        else:
            zoom = min(max_size / rect.width, max_size / rect.height)
        zoom *= sharpness
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
        if pix.n == 1:
            fmt = QImage.Format.Format_Grayscale8
        elif pix.n == 3:
            fmt = QImage.Format.Format_RGB888
        else:
            fmt = QImage.Format.Format_RGBA8888
        image = QImage(bytes(pix.samples), pix.width, pix.height,
                       pix.stride, fmt).copy()
        image.setDevicePixelRatio(sharpness)
        return image

    def run(self):
        """Loading Thumbnails for all pages of the document."""
        if not self.pdf_doc or not self.pdf_doc.doc:
            self.finished.emit()
            return
            
        doc = self.pdf_doc.doc
        from ui.breathing import Breather
        breathe = Breather()
        for i in range(self.total):
            if self._cancelled:
                break
            try:
                # Held for this one page only, so an edit waiting on the main
                # thread waits milliseconds, not the whole document. Without
                # it, deleting a page here while this thread was part way
                # through rasterising one killed the program outright: no
                # Python error, no entry in the log, the window simply gone.
                with self.pdf_doc.lock:
                    if self._cancelled or i >= doc.page_count:
                        break            # pages went while we were working
                    page = doc[i]
                    key = (page.xref, page.rotation)
                    self.keys[i] = key
                    qimg = None
                    if key not in self.known:
                        qimg = self._draw(page, self.sharpness)
                if qimg is None:
                    self.thumbnail_reused.emit(i)
                else:
                    self.thumbnail_ready.emit(i, qimg)
            except Exception as e:
                # One broken page must not stop the other 299, but a document
                # whose thumbnails are all blank should not be a mystery
                # either, so the first failure of each run is recorded.
                if not self._reported_failure:
                    self._reported_failure = True
                    from core import crash_guard
                    crash_guard.note("thumbnail for page %d" % (i + 1), e)
            self.progress.emit(i + 1, self.total)
            # Let the window in by the clock, not every 25 pages: 25 pages of
            # drawings held it for 350-400 ms at a time (see ui/breathing.py).
            breathe()
        self.finished.emit()


class ThumbnailsMixin:
    """Part of MainWindow. Never instantiated on its own."""

    def _load_thumbnails(self):
        """Loading Thumbnails in a back thread."""
        tab = self._current_tab
        if not tab or not tab.pdf_doc:
            return

        # Cancel any existing loader before mutating or starting a new one
        if tab.thumbnail_loader and tab.thumbnail_loader.isRunning():
            tab.thumbnail_loader.cancel()
            tab.thumbnail_loader.wait()

        # The pictures already on screen, by page, before they are cleared --
        # but only when they were drawn from this very document object.
        # Saving reopens the file and renumbers its objects, and opening
        # another file in the tab starts the numbering again, so a number from
        # before either of those could belong to a different page entirely.
        reusable = {}
        if getattr(tab, "_thumbs_source", None) is tab.pdf_doc.doc:
            for row in range(tab.thumbnail_view.count()):
                item = tab.thumbnail_view.item(row)
                key = item.data(_KEY_ROLE)
                if key is not None:
                    reusable[key] = item.icon()
        tab._reusable_icons = reusable
        tab._thumbs_source = tab.pdf_doc.doc

        tab.thumbnail_view.clear()
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.progress_bar.setMaximum(tab.pdf_doc.page_count)

        # Parented to the tab, not the window: a loader that outlives its
        # tab keeps the tab, its thumbnails and its document alive through the
        # handlers bound to it, which is a leak per file opened.
        loader = ThumbnailLoader(tab.pdf_doc, tab, known=reusable.keys())
        # Bind the owning tab into every handler. Without this the thumbnails of a
        # still-loading document land in whichever tab happens to be active.
        # The loader is bound in as well as the tab. Its notices are queued,
        # so they can arrive after it has been cancelled and replaced, and a
        # handler that reads tab.thumbnail_loader would then be looking at its
        # successor rather than at the sender.
        loader.thumbnail_ready.connect(
            lambda page_num, qimg, t=tab, l=loader:
                self._on_thumbnail_ready(t, page_num, qimg, l)
        )
        loader.thumbnail_reused.connect(
            lambda page_num, t=tab, l=loader:
                self._on_thumbnail_reused(t, page_num, l)
        )
        loader.progress.connect(
            lambda current, total, t=tab, l=loader:
                self._on_load_progress(t, current, total, l)
        )
        loader.finished.connect(
            lambda t=tab, l=loader: self._on_thumbnails_loaded(t, l))
        tab.thumbnail_loader = loader
        loader.start()

    def _on_thumbnail_ready(self, tab, page_num: int, qimg, loader=None):
        """A ready-made mini-add to your presentation."""
        from PyQt6.QtWidgets import QListWidgetItem
        from PyQt6.QtGui import QIcon, QPixmap
        if self.tab_widget.indexOf(tab) == -1:
            return  # the tab was closed while its thumbnails were still loading
        if loader is not None and loader is not getattr(tab, "thumbnail_loader",
                                                        None):
            return  # left over from a run that has been replaced
        pixmap = QPixmap.fromImage(qimg)
        key = loader.keys.get(page_num) if loader is not None else None
        self._add_thumbnail(tab, page_num, page_icon(pixmap), key)

    def _on_thumbnail_reused(self, tab, page_num: int, loader):
        """A page that has not changed: put back the picture it already had."""
        if self.tab_widget.indexOf(tab) == -1:
            return
        if loader is not getattr(tab, "thumbnail_loader", None):
            return
        key = loader.keys.get(page_num)
        icon = getattr(tab, "_reusable_icons", {}).get(key)
        if icon is None:
            return      # cannot happen: the thread only reuses what it was given
        self._add_thumbnail(tab, page_num, icon, key)

    def _add_thumbnail(self, tab, page_num, icon, key):
        from PyQt6.QtWidgets import QListWidgetItem
        item = QListWidgetItem()
        item.setIcon(icon)
        item.setText(f"Page {page_num + 1}")
        item.setData(Qt.ItemDataRole.UserRole, page_num)
        item.setData(_KEY_ROLE, key)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        tab.thumbnail_view.addItem(item)

    def _on_load_progress(self, tab, current: int, total: int, loader=None):
        """Update progress bar (only for the tab the user is looking at)."""
        if tab is not self._current_tab:
            return
        if loader is not None and loader is not getattr(tab, "thumbnail_loader",
                                                        None):
            return
        self.progress_bar.setValue(current)
        self.statusbar.showMessage(f"Loading Thumbnails: {current}/{total}")

    def _on_thumbnails_loaded(self, tab, loader=None):
        """When Loading Thumbnails is complete.

        This used to end by deleting whatever tab.thumbnail_loader happened to
        hold, on the assumption that it was the thread that had just finished.
        It often was not. Cancelling a run and starting another -- which is
        what every edit does -- leaves the cancelled run's finish notice
        sitting in the queue; by the time it was delivered, tab.thumbnail_loader
        was the new thread, running. Deleting a running QThread ends the
        program there and then: no Python error, nothing written to the log,
        the window simply gone. That is what a big document plus one deleted
        page did every time.

        The thread that finished is now passed in, and a notice from a thread
        that is no longer the tab's own is cleared away without touching
        anything else.
        """
        if self.tab_widget.indexOf(tab) == -1:
            return

        current = getattr(tab, "thumbnail_loader", None)
        if loader is not None and loader is not current:
            self._retire_loader(loader)
            return

        if tab is self._current_tab:
            self.progress_bar.setVisible(False)
            # A tool that just changed the document says so, and then reloads
            # the thumbnails; this arrives afterwards and used to wipe that
            # message off the bar, so the one confirmation the user gets for
            # rearranging or adding pages never stayed on screen.
            said = getattr(self, "_message_after_reload", None)
            if said:
                self._message_after_reload = None
                self.statusbar.showMessage(said, 3000)
            else:
                self.statusbar.showMessage("Loaded", 2000)

        if tab.thumbnail_view.count() > 0:
            # Safely clamp target page
            target = max(0, min(tab._target_page_after_load, tab.thumbnail_view.count() - 1))
            tab.thumbnail_view.setCurrentRow(target)
            tab._target_page_after_load = 0
            if tab is self._current_tab:
                self._on_page_selected(target)
        self._update_page_counter()
        if tab is self._current_tab:
            self._refresh_zoom_box()

        # The pictures kept for this run have been placed; let them go.
        tab._reusable_icons = {}

        # The thread has finished; nothing needs it any more.
        if current is not None:
            tab.thumbnail_loader = None
            self._retire_loader(current)

    @staticmethod
    def _retire_loader(loader):
        """Let go of a thread, once it really has stopped.

        deleteLater() on a QThread that is still running aborts the process,
        so a thread that has not stopped is left to Qt's parent ownership
        instead of being deleted here.
        """
        _drop_connections(loader)
        try:
            if loader.isRunning():
                loader.cancel()
                loader.wait(3000)
            if not loader.isRunning():
                loader.deleteLater()
        except RuntimeError:
            pass                # already gone

    def _reload_thumbnails(self, target_page=None):
        """Re-Loading Thumbnails after modification."""
        if target_page is not None:
            self._target_page_after_load = target_page
        else:
            selected = self.thumbnail_view.get_selected_pages()
            self._target_page_after_load = selected[0] if selected else 0
            
        if self.pdf_doc:
            self._load_thumbnails()
        self._refresh_tab_titles()
        # The page count in the status bar follows every edit.
        self._update_file_info()

        # Every edit comes through here. Results from before it point at
        # pages that have since moved, so an open search is run again.
        bar = getattr(self._current_tab, "search_bar", None)
        if bar is not None and bar.isVisible() and bar.input.text().strip():
            bar.run_search()
        if self.page_preview:
            self.page_preview.set_document(self.pdf_doc)
        self._update_page_counter()

    def _on_scroll_change_page(self, delta):
        if not self.thumbnail_view: return
        if self.thumbnail_view.count() > 0:
            row = self.thumbnail_view.currentRow()
            new_row = row + delta
            if 0 <= new_row < self.thumbnail_view.count():
                self.thumbnail_view.setCurrentRow(new_row)

    def _on_preview_page_visible_changed(self, page_num: int):
        if self.thumbnail_view.count() > page_num >= 0:
            if self.thumbnail_view.currentRow() != page_num:
                self.thumbnail_view.blockSignals(True)
                self.thumbnail_view.setCurrentRow(page_num)
                self.thumbnail_view.blockSignals(False)
        self._update_page_counter()

    def _on_page_selected(self, page_num: int):
        """When selecting Page from the thumbnails."""
        self.page_preview.show_page(page_num)
        self._update_ui_state()
        self._update_page_counter()
