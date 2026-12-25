# -*- coding: utf-8 -*-
"""
The job price in the header: black and white or colour, one side or both.

Lifted out of main_window.py unchanged. The arithmetic itself lives in
core.pricing; this is only the part that drives the two toggles and the chip.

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


class PricingMixin:
    """Part of MainWindow. Never instantiated on its own."""

    def _load_price_mode(self) -> str:
        from core import app_settings
        from core import pricing
        saved = app_settings.settings().value(
            "price_mode", pricing.MODE_BW)
        return saved if saved in pricing.MODES else pricing.MODE_BW

    def _load_sides_mode(self) -> str:
        from core import app_settings
        from core import pricing
        saved = app_settings.settings().value(
            "price_sides", pricing.SIDES_DOUBLE)
        return saved if saved in pricing.SIDES else pricing.SIDES_DOUBLE

    def set_sides_mode(self, sides: str) -> None:
        """Switch between printing one side of the sheet and both."""
        from core import app_settings
        from core import pricing
        if sides not in pricing.SIDES:
            return
        self.sides_mode = sides
        app_settings.settings().setValue("price_sides", sides)
        self._update_price()

    def set_price_mode(self, mode: str) -> None:
        """Switch between the black and white and colour price lists."""
        from core import app_settings
        from core import pricing
        if mode not in pricing.MODES:
            return
        self.price_mode = mode
        app_settings.settings().setValue("price_mode", mode)
        self._update_price()

    def job_price(self) -> int:
        """What the pages open across every tab would cost to print."""
        from core import pricing
        return pricing.price_for(self.total_page_count(), self.price_mode,
                                 self.sides_mode)

    def open_documents_summary(self):
        """(name, page count) for every open document, in tab order."""
        summary = []
        for tab in self._open_documents():
            name = (os.path.basename(tab.current_file)
                    if tab.current_file else "Untitled")
            try:
                summary.append((name, tab.pdf_doc.page_count))
            except Exception:
                summary.append((name, 0))
        return summary

    def show_price_dialog(self):
        """Open the Job price window, or bring it forward if already up."""
        from ui.price_dialog import PriceDialog
        if self.price_dialog is None:
            self.price_dialog = PriceDialog(self, self)
        self.price_dialog.refresh()
        self.price_dialog.show()
        self.price_dialog.raise_()
        self.price_dialog.activateWindow()
        return self.price_dialog

    def _update_price(self) -> None:
        """Refresh the header button, and the window if it is open."""
        if not hasattr(self, "price_button"):
            return
        from core import pricing

        pages = self.total_page_count()
        files = len(self._open_documents())
        if not pages:
            self.price_button.setVisible(False)
            self.price_button.setToolTip("")
            if self.price_dialog is not None:
                self.price_dialog.refresh()
            return

        amount = pricing.price_for(pages, self.price_mode, self.sides_mode)
        self.price_button_pages.setText("{:,} {} · {:,} {}".format(
            files, "file" if files == 1 else "files",
            pages, "page" if pages == 1 else "pages"))
        self.price_button_amount.setText(pricing.format_money(amount))

        lines = ["Open now:"]
        for name, count in self.open_documents_summary():
            lines.append("    {}  —  {} {}".format(
                name, count, "page" if count == 1 else "pages"))
        lines.append("")
        lines.append("{}  ·  {}".format(
            pricing.MODE_LABELS[self.price_mode],
            pricing.SIDES_LABELS[self.sides_mode]))
        lines.append(pricing.formula_for(pages, self.price_mode,
                                         self.sides_mode).splitlines()[0])
        lines.append("")
        lines.append("Click for the price window")
        self.price_button.setToolTip(chr(10).join(lines))
        self.price_button.setVisible(True)

        if self.price_dialog is not None:
            self.price_dialog.refresh()

    def _copy_price(self) -> None:
        text = self.price_button_amount.text()
        if not text:
            return
        QApplication.clipboard().setText(text)
        self.statusbar.showMessage("Copied {}".format(text), 2000)
