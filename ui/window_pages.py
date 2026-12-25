# -*- coding: utf-8 -*-
"""
Everything that changes the pages of a document.

Delete, rotate, extract, reorder, and the undo and redo that put them
back. Lifted out of main_window.py unchanged.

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


class PagesMixin:
    """Part of MainWindow. Never instantiated on its own."""

    def _on_delete_requested(self, pages: list):
        """When requesting to delete pages."""
        self.delete_pages(pages)

    def _on_rotate_requested(self, pages: list, angle: int):
        """When requesting to rotate pages."""
        self.rotate_pages(pages, angle)

    def _on_extract_requested(self, pages: list):
        """When requesting to extract pages."""
        self.extract_pages(pages)

    def _on_text_extract_requested(self, pages: list):
        """When requesting to extract text from pages."""
        if not self.pdf_doc:
            return
        try:
            text = ""
            for p in pages:
                text += f"--- Page {p + 1} ---\n"
                text += self.pdf_doc.get_page_text(p) + "\n\n"
            if text.strip():
                QApplication.clipboard().setText(text)
                QMessageBox.information(self, "Extract Text",
                    f"Copied the text of {len(pages)} {'page' if len(pages) == 1 else 'pages'} to the clipboard.")
            else:
                QMessageBox.information(self, "Extract Text",
                    "The selected pages have no text to copy.")
        except Exception as e:
            QMessageBox.warning(self, "Error", f"The text could not be read.\n\n{e}")

    def _on_pages_reordered(self, new_order: list):
        """When rearranging pages by dragging and dropping."""
        if not self.pdf_doc:
            return
        try:
            self.pdf_doc.reorder_pages(new_order)
            self.statusbar.showMessage("Pages Reordered", 2000)
            self._reload_thumbnails()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"The pages could not be moved.\n\n{e}")
            self._reload_thumbnails()

    def delete_selected_pages(self):
        """Delete Selected Pages."""
        pages = self.thumbnail_view.get_selected_pages()
        if pages:
            self.delete_pages(pages)

    def delete_pages(self, pages: list):
        """Delete specific pages with confirmation."""
        if not self.pdf_doc or not pages:
            return

        # Said before asking, not after: it used to ask "Do you want to
        # delete Page/Pages: 1, 2, 3?" and then, once answered, refuse with
        # "No All pages of the document can be deleted."
        if len(set(pages)) >= self.pdf_doc.page_count:
            QMessageBox.information(
                self, "Delete pages",
                "A document needs at least one page, so every page cannot be "
                "deleted. Leave one page unselected, or close the document "
                "instead.")
            return

        page_names = ", ".join(str(p + 1) for p in sorted(pages))
        reply = QMessageBox.question(
            self, "Confirm Deletion",
            f"Delete {'page' if len(pages) == 1 else 'pages'} {page_names}?\n\n"
            "You can undo this with Ctrl+Z.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            self.pdf_doc.delete_pages(pages)
            self._reload_thumbnails(pages[0])
            self._update_file_info()
            self.statusbar.showMessage(f"Deleted {len(pages)} {'page' if len(pages) == 1 else 'pages'}", 2000)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"The pages could not be deleted.\n\n{e}")

    def rotate_selected_pages(self, angle: int):
        """“Rotate selected pages."""
        pages = self.thumbnail_view.get_selected_pages()
        if pages:
            self.rotate_pages(pages, angle)

    def rotate_pages(self, pages: list, angle: int):
        """“Rotate specific pages."""
        if not self.pdf_doc or not pages:
            return
        try:
            self.pdf_doc.rotate_pages(pages, angle)
            self._reload_thumbnails()
            self.statusbar.showMessage(
                f"Turned {len(pages)} {'page' if len(pages) == 1 else 'pages'} by {angle}°", 2000
            )
        except Exception as e:
            QMessageBox.warning(self, "Error", f"The pages could not be turned.\n\n{e}")

    def extract_selected_pages(self):
        """Extract the selected pages as a new PDF File."""
        pages = self.thumbnail_view.get_selected_pages()
        if pages:
            self.extract_pages(pages)

    def extract_pages(self, pages: list):
        """“Extract selected pages to a new file."""
        if not self.pdf_doc or not pages:
            return
        # Beside the document, named after it and the pages taken. It started
        # in whatever folder the last dialog had used, with no name at all.
        from utils import get_unique_filepath
        suggestion = ""
        if self.current_file:
            chosen = sorted(set(pages))
            span = ("page %d" % (chosen[0] + 1) if len(chosen) == 1 else
                    "pages %d-%d" % (chosen[0] + 1, chosen[-1] + 1))
            suggestion = get_unique_filepath("%s (%s).pdf" % (
                os.path.splitext(self.current_file)[0], span))
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Save extracted pages", suggestion, get_pdf_filter()
        )
        if not filepath:
            return
        if not filepath.lower().endswith(".pdf"):
            filepath += ".pdf"
        try:
            self.pdf_doc.extract_pages(pages, filepath)
            QMessageBox.information(
                self, "Pages Extracted",
                f"Saved {len(pages)} {'page' if len(pages) == 1 else 'pages'} as\n{os.path.basename(filepath)}"
            )
        except Exception as e:
            QMessageBox.warning(self, "Error", f"The pages could not be saved.\n\n{e}")

    def undo(self):
        """Undo the last operation."""
        if not self.pdf_doc:
            return
        label = self.pdf_doc.history.next_undo_label()
        if self.pdf_doc.undo():
            self._reload_thumbnails()
            self._update_file_info()
            self._update_ui_state()
            self.statusbar.showMessage(f"Undone: {label}", 2500)
        else:
            self.statusbar.showMessage("No operations to undo", 2000)

    def redo(self):
        """Re-apply the operation that was just undone."""
        if not self.pdf_doc:
            return
        label = self.pdf_doc.history.next_redo_label()
        if self.pdf_doc.redo():
            self._reload_thumbnails()
            self._update_file_info()
            self._update_ui_state()
            self.statusbar.showMessage(f"Redone: {label}", 2500)
        else:
            self.statusbar.showMessage("No operations to redo", 2000)

    def _refresh_history_actions(self):
        doc = self.pdf_doc
        self.undo_action.setEnabled(bool(doc) and doc.can_undo)
        self.redo_action.setEnabled(bool(doc) and doc.can_redo)
