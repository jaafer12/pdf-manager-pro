# -*- coding: utf-8 -*-
"""
The last session, the recent files list, and the pinned ones.

Lifted out of main_window.py unchanged. These are all about what the window
remembers between runs, which is a different concern from what it shows.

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


class SessionMixin:
    """Part of MainWindow. Never instantiated on its own."""

    def save_session(self):
        """Deliberately keeps nothing.

        The program used to reopen whatever was on screen last time. Closing it
        is meant to be a clean break: everything is closed, and the next start
        is an empty window. The method stays so the close path reads the same,
        and so that a session stored by an older version is cleared away rather
        than left to be restored by something later.
        """
        self.forget_session()

    def forget_session(self):
        """Remove any list of open documents left by an earlier version."""
        from core import app_settings
        try:
            app_settings.settings().remove("session")
        except Exception as e:
            from core import crash_guard
            crash_guard.note("clearing the session", e)

    def restore_session(self):
        """Nothing is reopened. Returns 0, which is how many were restored."""
        self.forget_session()
        return 0

    def close_all_documents(self):
        """Close every open document and leave one empty tab behind.

        Called when the window is closing, so no file is left held open and
        nothing is waiting to reappear next time.
        """
        closed = 0
        for i in range(self.tab_widget.count()):
            tab = self.tab_widget.widget(i)
            if not isinstance(tab, DocumentTab) or not tab.pdf_doc:
                continue
            loader = getattr(tab, "thumbnail_loader", None)
            if loader is not None and loader.isRunning():
                loader.cancel()
                loader.wait()
            try:
                tab.pdf_doc.close()
            except Exception as e:
                from core import crash_guard
                crash_guard.note("closing a document at exit", e)
            tab.pdf_doc = None
            tab.current_file = None
            closed += 1
        return closed

    def _load_recent(self):
        from core import app_settings
        try:
            values = app_settings.settings().value("recent_files", [])
            if isinstance(values, str):
                values = [values]
            # Not checked against the disk. Asking whether a file on a
            # switched-off computer's share exists took 48 seconds, all of
            # them before the window appeared; and a file on a USB stick left
            # out that day was dropped from the list for good, since the
            # shortened list was saved with the next file opened. Missing
            # files now show as "Not found" on their card instead.
            return [p for p in (values or []) if p]
        except Exception:
            return []

    def _save_recent(self):
        from core import app_settings
        try:
            app_settings.settings().setValue(
                "recent_files", self._recent_files[:12])
        except Exception as e:
            from core import crash_guard
            crash_guard.note("saving the recent files list", e)

    def _push_recent(self, path):
        # Same-file matching as the tabs use: without it the list showed one
        # document twice, once per spelling the shell happened to send.
        from utils import same_file
        path = os.path.abspath(path)
        self._recent_files = [p for p in self._recent_files
                              if not same_file(p, path)]
        self._recent_files.insert(0, path)
        self._recent_files = self._recent_files[:12]
        self._save_recent()
        self.home_view.set_recent_files(self._ordered_recent(), self._pinned_recent())

    def _open_recent(self, path):
        # A file on another computer can take a while to answer; say so.
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            there = os.path.exists(path)
        finally:
            QApplication.restoreOverrideCursor()
        if not there:
            self._recent_files = [p for p in self._recent_files if p != path]
            self._save_recent()
            self.home_view.set_recent_files(self._ordered_recent(), self._pinned_recent())
            QMessageBox.warning(self, "Error", f"This file is no longer there:\n{path}")
            return
        self.open_file(path)

    def _pinned_recent(self):
        from core import app_settings
        try:
            values = app_settings.settings().value("pinned_files", [])
            if isinstance(values, str):
                values = [values]
            return [p for p in (values or []) if p]
        except Exception:
            return []

    def _save_pinned(self, pinned):
        from core import app_settings
        try:
            app_settings.settings().setValue("pinned_files", pinned[:12])
        except Exception as e:
            from core import crash_guard
            crash_guard.note("saving the pinned files list", e)

    def toggle_pin(self, path):
        """Pinned files stay at the top of the list and are never pushed out."""
        pinned = self._pinned_recent()
        if path in pinned:
            pinned.remove(path)
        else:
            pinned.insert(0, path)
        self._save_pinned(pinned)
        self.home_view.set_recent_files(self._ordered_recent(), pinned)

    def remove_recent(self, path):
        self._recent_files = [p for p in self._recent_files if p != path]
        self._save_recent()
        pinned = [p for p in self._pinned_recent() if p != path]
        self._save_pinned(pinned)
        self.home_view.set_recent_files(self._ordered_recent(), pinned)

    def _ordered_recent(self):
        """Pinned entries first, then the rest in most-recent order."""
        pinned = self._pinned_recent()
        rest = [p for p in self._recent_files if p not in pinned]
        # Pinned files are shown whether or not they can be reached now,
        # for the same reasons as in _load_recent.
        return list(pinned) + rest

    def _clear_recent(self):
        self._recent_files = []
        self._save_recent()
        self.home_view.set_recent_files(self._ordered_recent(), self._pinned_recent())
