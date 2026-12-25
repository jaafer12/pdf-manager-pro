# -*- coding: utf-8 -*-
"""
Opening, saving and closing documents, and files dropped on the window.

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
from ui.thumbnail_view import ThumbnailView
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


class FilesMixin:
    """Part of MainWindow. Never instantiated on its own."""

    def open_file(self, filepath: str = None):
        """Open File PDF."""
        if not filepath:
            filepath, _ = QFileDialog.getOpenFileName(
                self, "Open PDF", "",
                get_pdf_filter()
            )
        if not filepath:
            return

        # Already open? Show that tab rather than a second copy of it.
        # The shell can hand the same file over spelled differently, so the
        # comparison has to be on the canonical name, not the raw string.
        from utils import same_file
        filepath = os.path.abspath(filepath)
        for i in range(self.tab_widget.count()):
            tab = self.tab_widget.widget(i)
            if isinstance(tab, DocumentTab) and tab.current_file:
                if same_file(tab.current_file, filepath):
                    self.tab_widget.setCurrentIndex(i)
                    self.show_documents()
                    self.statusbar.showMessage(f"File already open: {os.path.basename(filepath)}", 3000)
                    return

        valid, error = validate_pdf_file(filepath)
        if not valid:
            QMessageBox.warning(self, "Error", error)
            return

        password = None
        try:
            import fitz
            test_doc = fitz.open(filepath)
            if test_doc.needs_pass:
                test_doc.close()
                password, ok = QInputDialog.getText(
                    self, "Password",
                    "This file is password protected.\nEnter password:",
                    QLineEdit.EchoMode.Password
                )
                if not ok:
                    return
            else:
                test_doc.close()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to open the file:\n{e}")
            return

        if self.pdf_doc:
            # Open in a new tab if current tab already has a file
            tab = self._add_new_tab()

        try:
            self.pdf_doc = PDFDocument(filepath, password=password)
            self.current_file = filepath
            # New document in this tab: it has not been backed up yet.
            tab = self._current_tab
            if tab is not None:
                tab._backed_up = False
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to open the file:\n{e}")
            return

        self.page_preview.set_document(self.pdf_doc)
        self._load_thumbnails()
        self._update_file_info()
        self._update_ui_state()

        self.tab_widget.setTabText(self.tab_widget.currentIndex(), os.path.basename(filepath))
        self.setWindowTitle(f"PDF Manager Pro — {os.path.basename(filepath)}")
        self.statusbar.showMessage(f"Opened: {os.path.basename(filepath)}", 3000)
        self._push_recent(filepath)
        self.show_documents()

    def _backup_once(self):
        """Keep one copy of the file as it was before this session edited it.

        Saving replaces the original in place, so a destructive edit followed by
        Ctrl+S was previously unrecoverable once undo history was gone. The
        copy goes to the program's Backups folder (see core/backups.py), not
        beside the file as "name.pdf.bak". Returns True when one was made now.
        """
        tab = self._current_tab
        if not tab or not tab.current_file:
            return False
        if getattr(tab, "_backed_up", False):
            return False
        tab._backed_up = True
        try:
            from core import backups
            if os.path.exists(tab.current_file):
                backups.keep_copy(tab.current_file)
                return True
        except Exception as e:
            # A backup is a convenience; never block the save because of it.
            from core import crash_guard
            crash_guard.note("keeping a copy before saving", e)
        return False

    def _after_saving(self, message):
        """What the window shows once the file on disk is the document."""
        self._refresh_tab_titles()
        # The size and page count were those of the file as it was opened:
        # after deleting 50 of 150 pages and saving, it still said 150 pages
        # and 55.0 MB where the file now held 100 and 38.5 MB.
        self._update_file_info()
        self._update_ui_state()
        self.statusbar.showMessage(message, 5000)

    def save_file(self):
        """Save the current file."""
        if not self.pdf_doc:
            return
        if not self.pdf_doc.is_modified:
            # It used to write the whole file again anyway, which changes a
            # file that has not changed -- and a full rewrite is also what
            # breaks the digital signature of a signed document.
            self.statusbar.showMessage("No changes to save", 3000)
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            kept = self._backup_once()
            self.pdf_doc.save()
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Error in Save", f"The file could not be saved.\n\n{e}")
            return
        QApplication.restoreOverrideCursor()
        self._after_saving(
            "Saved. The file as it was before is kept in File > Open Backups Folder."
            if kept else "Saved")

    def save_file_as(self):
        """Save the file with a new name."""
        if not self.pdf_doc:
            return
        # Start beside the file, under its own name. It started wherever the
        # last dialog of any kind had been, with no name at all.
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Save as...", self.current_file or "", get_pdf_filter()
        )
        if not filepath:
            return
        if not filepath.lower().endswith(".pdf"):
            filepath += ".pdf"

        # A file open in another tab cannot be written over: Windows holds it.
        # That used to end in "cannot remove file ... Permission denied".
        from utils import same_file
        current = self._current_tab
        for i in range(self.tab_widget.count()):
            other = self.tab_widget.widget(i)
            if (other is not current and getattr(other, "pdf_doc", None)
                    and same_file(getattr(other, "current_file", None), filepath)):
                QMessageBox.warning(
                    self, "Save As",
                    "%s is open in another tab, so it cannot be replaced.\n\n"
                    "Close it there first, or choose another name."
                    % os.path.basename(filepath))
                return

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.pdf_doc.save(filepath)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Error in Save", f"The file could not be saved.\n\n{e}")
            return
        QApplication.restoreOverrideCursor()

        self.current_file = filepath
        if current is not None:
            # The new file is this program's own work; there is no earlier
            # version of it to keep.
            current._backed_up = True
            # The search read the file it was opened on: after a Save As it
            # went on searching the old one, and found the text of pages
            # deleted before saving.
            current.search_bar.follow_file(filepath)
        self.setWindowTitle(f"PDF Manager Pro — {os.path.basename(filepath)}")
        self._push_recent(filepath)
        self._after_saving(f"Saved as {os.path.basename(filepath)}")

    def show_backups(self):
        """Open the folder of copies kept before saving over a file."""
        from core import backups
        from PyQt6.QtGui import QDesktopServices
        from PyQt6.QtCore import QUrl
        if not backups.all_copies():
            QMessageBox.information(
                self, "Backups",
                "Nothing has been kept yet. The first time a file is saved "
                "over, a copy of it as it was is kept here:\n\n%s"
                % backups.folder())
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(backups.folder())):
            QMessageBox.information(
                self, "Backups",
                "The folder could not be opened automatically. It is here:\n\n%s"
                % backups.folder())

    def close_file(self, confirm: bool = True):
        """Close the current file."""
        idx = self.tab_widget.currentIndex()
        if idx >= 0:
            if not confirm:
                # Force close without confirmation
                tab = self.tab_widget.widget(idx)
                if tab.thumbnail_loader and tab.thumbnail_loader.isRunning():
                    tab.thumbnail_loader.cancel()
                    tab.thumbnail_loader.wait()
                if tab.pdf_doc:
                    tab.pdf_doc.close()
                    tab.pdf_doc = None
                    tab.current_file = None
                    tab._backed_up = False
                tab.search_bar.close_bar()
                tab.thumbnail_view.clear()
                tab.page_preview.set_document(None)
                tab.drop_zone.setVisible(True)
                tab.splitter.setVisible(False)
                self.tab_widget.setTabText(idx, "New Tab")
                self.setWindowTitle("PDF Manager Pro")
                self.file_info_label.setText("")
                self._update_ui_state()
                self._update_page_counter()
            else:
                self._close_tab(idx)

    def _update_file_info(self):
        """Update file information in the status bar."""
        if self.pdf_doc and self.current_file:
            size = os.path.getsize(self.current_file)
            self.file_info_label.setText(
                f"{os.path.basename(self.current_file)} — "
                f"{self.pdf_doc.page_count} Page — "
                f"{format_file_size(size)}"
            )
        else:
            self.file_info_label.setText("")
        self._update_page_counter()

    def convert_dropped_images(self, image_files: list):
        """Convert dropped images into a PDF and open it, Acrobat style.

        The PDF is written next to the first image with a non-clashing name so
        nothing is ever silently overwritten. If that folder is read-only the
        file falls back to the temp directory.
        """
        from core.converter import images_to_single_pdf

        if not image_files:
            return
        # In the order of their names, however they were handed over: a
        # selection dragged from Explorer arrives with the picture that was
        # grabbed first.
        from utils import in_name_order
        image_files = in_name_order(image_files)

        first = image_files[0]
        base = os.path.splitext(os.path.basename(first))[0]
        if len(image_files) > 1:
            base = f"{base} +{len(image_files) - 1}"

        target_dir = os.path.dirname(os.path.abspath(first))
        out_path = get_unique_filepath(os.path.join(target_dir, base + ".pdf"))
        if not os.access(target_dir, os.W_OK):
            import tempfile
            out_path = get_unique_filepath(os.path.join(tempfile.gettempdir(), base + ".pdf"))

        self.statusbar.showMessage(
            f"Converting {len(image_files)} image(s) to PDF...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(0)  # busy indicator
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            images_to_single_pdf(image_files, out_path)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to convert the image(s): {e}")
            return
        finally:
            QApplication.restoreOverrideCursor()
            self.progress_bar.setMaximum(100)
            self.progress_bar.setVisible(False)

        self.open_file(out_path)
        self.statusbar.showMessage(
            f"Converted to {os.path.basename(out_path)}", 5000)

    def dragEnterEvent(self, event: QDragEnterEvent):
        """When you drag File over the window."""
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            for url in urls:
                path = url.toLocalFile().lower()
                if path.endswith('.pdf') or any(
                    path.endswith(ext) for ext in
                    ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.gif', '.webp']
                ):
                    event.acceptProposedAction()
                    self._set_drag_highlight(True)
                    return
        event.ignore()

    def _set_drag_highlight(self, active: bool):
        """Highlight the home drop card or the tab drop zone, whichever is up."""
        if hasattr(self, "home_view") and self.stack.currentIndex() == 0:
            self.home_view.set_drag_active(active)
        elif self.drop_zone:
            self.drop_zone.setStyleSheet(
                get_drop_zone_active_stylesheet() if active else get_drop_zone_stylesheet())

    def dragLeaveEvent(self, event):
        """When you leave the withdrawn file."""
        self._set_drag_highlight(False)

    def dropEvent(self, event: QDropEvent):
        """Files dropped anywhere on the window."""
        self._set_drag_highlight(False)
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            pdf_files = []
            image_files = []
            for url in urls:
                path = url.toLocalFile()
                if path.lower().endswith('.pdf'):
                    pdf_files.append(path)
                elif any(path.lower().endswith(ext) for ext in
                         ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.gif', '.webp']):
                    image_files.append(path)

            # Dropped images become a PDF straight away, the way Acrobat does it,
            # instead of bouncing the user through the Convert dialog.
            if image_files:
                self.convert_dropped_images(image_files)

            # Every dropped PDF opens; previously only the first one did.
            for path in pdf_files:
                self.open_file(path)

            event.acceptProposedAction()
