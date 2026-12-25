# -*- coding: utf-8 -*-
"""
Every QAction the window owns, and the menus they hang from.

Lifted out of main_window.py unchanged: two hundred lines of declaration that
made the window class hard to read through.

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


class ActionsMixin:
    """Part of MainWindow. Never instantiated on its own."""

    def _create_actions(self):
        self.zoom_in_action = QAction("Zoom In", self)
        self.zoom_in_action.setShortcuts([QKeySequence("Ctrl++"), QKeySequence("Ctrl+=")])
        self.zoom_in_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.zoom_in_action.triggered.connect(self.zoom_in)
        self.addAction(self.zoom_in_action)
        
        self.zoom_out_action = QAction("Zoom Out", self)
        self.zoom_out_action.setShortcuts([QKeySequence("Ctrl+-")])
        self.zoom_out_action.triggered.connect(self.zoom_out)
        self.addAction(self.zoom_out_action)
        
        self.toggle_theme_action = QAction("Toggle Dark/Light Theme", self)
        self.toggle_theme_action.setShortcuts([QKeySequence("Ctrl+T")])
        self.toggle_theme_action.triggered.connect(self.toggle_app_theme)
        
        self.fit_width_action = QAction("Fit to Width", self)
        self.fit_width_action.setShortcut(QKeySequence("Ctrl+0"))
        self.fit_width_action.triggered.connect(self.fit_width)
        
        self.fit_page_action = QAction("Fit to Page", self)
        self.fit_page_action.setShortcut(QKeySequence("Ctrl+9"))
        self.fit_page_action.triggered.connect(self.fit_page)

        self.toggle_sidebar_action = QAction("Toggle Sidebar", self)
        self.toggle_sidebar_action.setCheckable(True)
        # The thumbnail pane is visible when a document loads, so the action must
        # start checked or the first click is a no-op.
        self.toggle_sidebar_action.setChecked(True)
        self.toggle_sidebar_action.setToolTip("Show/Hide Sidebar")
        self.toggle_sidebar_action.setShortcuts([QKeySequence("Ctrl+B")])
        self.toggle_sidebar_action.triggered.connect(self._toggle_sidebar)

        # File
        self.open_action = QAction("Open", self)
        self.open_action.setShortcuts([QKeySequence.StandardKey.Open])
        self.open_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.open_action.setToolTip("Open a PDF")
        self.open_action.triggered.connect(self.open_file)

        self.save_action = QAction("Save", self)
        self.save_action.setShortcuts([QKeySequence.StandardKey.Save])
        self.save_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.save_action.setToolTip("Save")
        self.save_action.triggered.connect(self.save_file)

        self.save_as_action = QAction("Save As...", self)
        self.save_as_action.setShortcuts([QKeySequence.StandardKey.SaveAs, QKeySequence("Ctrl+Shift+S")])
        self.save_as_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.save_as_action.triggered.connect(self.save_file_as)

        self.close_action = QAction("Close File", self)
        self.close_action.setShortcuts([QKeySequence.StandardKey.Close, QKeySequence("Ctrl+W")])
        self.close_action.triggered.connect(lambda: self.close_file(confirm=True))

        # Tools
        self.merge_action = QAction("Merge", self)
        self.merge_action.setToolTip("Merge multiple PDF files")
        self.merge_action.triggered.connect(self.show_merge_dialog)
        self.merge_action.setShortcut(QKeySequence("Ctrl+M"))
        self.merge_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)

        self.split_action = QAction("Split", self)
        self.split_action.setToolTip("Split a PDF into several files")
        self.split_action.triggered.connect(self.show_split_dialog)
        self.split_action.setShortcut(QKeySequence("Ctrl+E"))
        self.split_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)

        self.convert_action = QAction("Convert", self)
        self.convert_action.setToolTip("Convert between Images and PDF")
        self.convert_action.triggered.connect(self.show_convert_dialog)
        self.convert_action.setShortcut(QKeySequence("Ctrl+K"))
        self.convert_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)

        self.rearrange_action = QAction("Rearrange", self)
        self.rearrange_action.setToolTip("Rearrange Pages")
        self.rearrange_action.triggered.connect(self.show_rearrange_dialog)
        self.rearrange_action.setShortcut(QKeySequence("Ctrl+R"))
        self.rearrange_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)

        self.print_action = QAction("Print", self)
        self.print_action.setShortcuts([QKeySequence.StandardKey.Print])
        self.print_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.print_action.setToolTip("Print")
        self.print_action.triggered.connect(self.show_print_dialog)

        self.compress_action = QAction("Compress", self)
        self.compress_action.setToolTip("Compress PDF file size")
        self.compress_action.triggered.connect(self.compress_file)
        self.compress_action.setShortcut(QKeySequence("Ctrl+J"))
        self.compress_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)

        self.protect_action = QAction("Protect", self)
        self.protect_action.setToolTip("Add or remove Password")
        self.protect_action.triggered.connect(self.show_password_dialog)
        self.protect_action.setShortcut(QKeySequence("Ctrl+L"))
        self.protect_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)

        self.watermark_action = QAction("💧Watermark", self)
        self.watermark_action.setToolTip("Add watermark")
        self.watermark_action.triggered.connect(self.show_watermark_dialog)
        self.watermark_action.setShortcut(QKeySequence("Ctrl+U"))
        self.watermark_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)

        self.numbers_action = QAction("Page Numbers", self)
        self.numbers_action.setToolTip("Add page numbers")
        self.numbers_action.triggered.connect(self.show_page_numbers_dialog)
        self.numbers_action.setShortcut(QKeySequence("Ctrl+H"))
        self.numbers_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)

        self.undo_action = QAction("Undo", self)
        self.undo_action.setShortcuts([QKeySequence.StandardKey.Undo])
        self.undo_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.undo_action.setToolTip("Undo the last operation")
        self.undo_action.triggered.connect(self.undo)

        self.redo_action = QAction("Redo", self)
        self.redo_action.setShortcuts([QKeySequence.StandardKey.Redo,
                                       QKeySequence("Ctrl+Y")])
        self.redo_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.redo_action.setToolTip("Redo the operation that was undone")
        self.redo_action.triggered.connect(self.redo)

        # Text
        self.delete_pages_action = QAction("🗑 Delete Selected", self)
        self.delete_pages_action.setShortcuts([QKeySequence.StandardKey.Delete])
        self.delete_pages_action.triggered.connect(self.delete_selected_pages)

        self.rotate_cw_action = QAction("↻ Rotate 90° CW", self)
        self.rotate_cw_action.triggered.connect(lambda: self.rotate_selected_pages(90))

        self.rotate_ccw_action = QAction("↺ Rotate 90° CCW", self)
        self.rotate_ccw_action.triggered.connect(lambda: self.rotate_selected_pages(270))

        self.rotate_180_action = QAction("🔃 Rotate 180°", self)
        self.rotate_180_action.triggered.connect(lambda: self.rotate_selected_pages(180))

        self.extract_pages_action = QAction("📤 Extract Selected", self)
        self.extract_pages_action.triggered.connect(self.extract_selected_pages)

        self.find_action = QAction("Find...", self)
        self.find_action.setShortcuts([QKeySequence.StandardKey.Find])
        self.find_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.find_action.setToolTip("Find text in this document")
        self.find_action.triggered.connect(self.show_find_bar)

        self.find_next_action = QAction("Find Next", self)
        self.find_next_action.setShortcuts([QKeySequence.StandardKey.FindNext])
        self.find_next_action.triggered.connect(self.find_next)

        self.find_prev_action = QAction("Find Previous", self)
        self.find_prev_action.setShortcuts([QKeySequence.StandardKey.FindPrevious])
        self.find_prev_action.triggered.connect(self.find_previous)

        # Navigation
        self.goto_page_action = QAction("Go to Page...", self)
        self.goto_page_action.setShortcuts([QKeySequence("Ctrl+G")])
        self.goto_page_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.goto_page_action.triggered.connect(self.focus_page_box)

        self.next_page_action = QAction("Next Page", self)
        self.next_page_action.setShortcuts([QKeySequence("PgDown")])
        self.next_page_action.triggered.connect(lambda: self.step_page(1))

        self.prev_page_action = QAction("Previous Page", self)
        self.prev_page_action.setShortcuts([QKeySequence("PgUp")])
        self.prev_page_action.triggered.connect(lambda: self.step_page(-1))

        # Help
        self.shortcuts_action = QAction("Keyboard Shortcuts", self)
        self.shortcuts_action.setShortcut(QKeySequence("F1"))
        self.shortcuts_action.triggered.connect(self.show_shortcuts)

        self.whats_new_action = QAction("What's New", self)
        self.whats_new_action.triggered.connect(self.show_whats_new)

        self.update_action = QAction("Check for Updates...", self)
        self.update_action.triggered.connect(self.show_update_dialog)

        self.about_action = QAction("About PDF Manager Pro", self)
        self.about_action.triggered.connect(self.show_about)

        self.backups_action = QAction("Open Backups Folder", self)
        self.backups_action.setToolTip(
            "Copies of files as they were before they were first saved over")
        self.backups_action.triggered.connect(self.show_backups)

        self.error_log_action = QAction("Open Error Log", self)
        self.error_log_action.setToolTip(
            "The file where the program writes down anything that went wrong")
        self.error_log_action.triggered.connect(self.show_error_log)

    def _create_menus(self):
        """Create a menu bar."""
        menubar = self.menuBar()

        # Text File
        file_menu = menubar.addMenu("File")
        file_menu.addAction(self.open_action)
        file_menu.addAction(self.save_action)
        file_menu.addAction(self.save_as_action)
        file_menu.addAction(self.backups_action)
        file_menu.addSeparator()
        file_menu.addAction(self.print_action)
        file_menu.addSeparator()
        file_menu.addAction(self.close_action)

        # Text Edit
        
        view_menu = menubar.addMenu("View")
        view_menu.addAction(self.zoom_in_action)
        view_menu.addAction(self.zoom_out_action)
        view_menu.addSeparator()
        view_menu.addAction(self.fit_width_action)
        view_menu.addAction(self.fit_page_action)
        view_menu.addSeparator()
        view_menu.addAction(self.prev_page_action)
        view_menu.addAction(self.next_page_action)
        view_menu.addAction(self.goto_page_action)
        view_menu.addSeparator()
        view_menu.addAction(self.toggle_sidebar_action)
        view_menu.addSeparator()
        view_menu.addAction(self.toggle_theme_action)

        edit_menu = menubar.addMenu("Edit")
        edit_menu.addAction(self.undo_action)
        edit_menu.addAction(self.redo_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.find_action)
        edit_menu.addAction(self.find_next_action)
        edit_menu.addAction(self.find_prev_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.delete_pages_action)
        edit_menu.addAction(self.rotate_cw_action)
        edit_menu.addAction(self.rotate_ccw_action)
        edit_menu.addAction(self.rotate_180_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.extract_pages_action)

        # Text Tools
        tools_menu = menubar.addMenu("Tools")
        tools_menu.addAction(self.merge_action)
        tools_menu.addAction(self.split_action)
        tools_menu.addAction(self.convert_action)
        tools_menu.addSeparator()
        tools_menu.addAction(self.rearrange_action)
        tools_menu.addAction(self.compress_action)
        tools_menu.addAction(self.protect_action)
        tools_menu.addAction(self.watermark_action)
        tools_menu.addAction(self.numbers_action)

        help_menu = menubar.addMenu("Help")
        help_menu.addAction(self.shortcuts_action)
        help_menu.addSeparator()
        help_menu.addAction(self.whats_new_action)
        help_menu.addAction(self.update_action)
        help_menu.addAction(self.error_log_action)
        help_menu.addAction(self.about_action)

    
        self._refresh_action_icons()

    def _create_toolbar(self):
        """The sidebar replaces the old vertical toolbar."""
        return
