# -*- coding: utf-8 -*-
"""
What the print window remembers between documents, and what it does not.

Lifted out of print_dialog.py unchanged. Two settings deliberately do
not carry over, and the reasons are written where they are applied:
the copy count, and Multiple pages to a sheet.

Design & development: Jaafer Sabah
"""

import fitz
import math
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QWidget, QLabel, QComboBox, 
    QPushButton, QSpinBox, QCheckBox, QGroupBox, QRadioButton, 
    QLineEdit, QScrollArea, QFrame, QSizePolicy, QButtonGroup,
    QMessageBox, QGraphicsDropShadowEffect, QGridLayout
)
from PyQt6.QtCore import Qt, QSize, pyqtSlot, QRect, QRectF, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap, QImage, QIcon, QColor, QFont, QPainter, QPen
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo, QPrintDialog
from PyQt6.QtGui import QPageLayout, QPageSize
from core.printer import PDFPrinter
from utils import parse_page_range, points_to_inches
from ui.print_state import (PAPER_SIZE_CACHE as _PAPER_SIZE_CACHE,
                            SESSION_PRINT_SETTINGS as _SESSION_PRINT_SETTINGS,
                            reset_print_session)


class PrintSessionMixin:
    """Part of PrintDialog. Never instantiated on its own."""

    def _capture_session_settings(self):
        """Snapshot every manual choice so reopening the dialog keeps them."""
        page_mode = "all"
        if self.radio_current.isChecked():
            page_mode = "current"
        elif self.radio_pages.isChecked():
            page_mode = "pages"

        scale_mode = "fit"
        if self.radio_actual.isChecked():
            scale_mode = "actual"
        elif self.radio_shrink.isChecked():
            scale_mode = "shrink"
        elif self.radio_custom.isChecked():
            scale_mode = "custom"

        orientation = "auto"
        if self.radio_portrait.isChecked():
            orientation = "portrait"
        elif self.radio_landscape.isChecked():
            orientation = "landscape"

        return {
            # "copies" is deliberately absent: see _restore_session_settings.
            "collate": self.chk_collate.isChecked(),
            "reverse": self.chk_reverse.isChecked(),
            "grayscale": self.chk_grayscale.isChecked(),
            "page_mode": page_mode,
            "page_range": self.line_pages.text(),
            "odd_even": self.combo_odd_even.currentIndex(),
            "multi_tab": self.btn_multi_tab.isChecked(),
            "scale_mode": scale_mode,
            "custom_scale": self.spin_scale.value(),
            "pages_per_sheet": self.combo_pps.currentText(),
            "direction": self.combo_direction.currentText(),
            "page_border": self.chk_page_border.isChecked(),
            "orientation": orientation,
            "duplex": self.combo_duplex.currentIndex(),
        }

    def _save_session_settings(self):
        _SESSION_PRINT_SETTINGS["printer"] = self.printer_combo.currentText()
        _SESSION_PRINT_SETTINGS["values"] = self._capture_session_settings()
        # The choices made in Printer Settings, and the printer's preferences
        # as they stood, so a later change made in Windows can be noticed.
        _SESSION_PRINT_SETTINGS.update(self._session_driver_state())
        # Paper size and margins live on the QPrinter, which is recreated with
        # every dialog, so they have to be carried over explicitly.
        try:
            _SESSION_PRINT_SETTINGS["layout"] = QPageLayout(self.printer.pageLayout())
        except Exception:
            _SESSION_PRINT_SETTINGS["layout"] = None

    def _restore_session_settings(self):
        """Re-apply the remembered choices to the controls."""
        values = _SESSION_PRINT_SETTINGS.get("values")
        if not values:
            return

        name = _SESSION_PRINT_SETTINGS.get("printer")
        layout = _SESSION_PRINT_SETTINGS.get("layout")
        if name:
            self.printer.setPrinterName(name)
        if layout is not None:
            # setPrinterName can reset the layout, so restore it afterwards.
            self.printer.setPageLayout(layout)
            # And say so in the picker. This put the last sheet back on the
            # printer and left the list where it was: opening the window again
            # after printing A5 showed "A4" in the list over an A5 sheet, and
            # the list and the job disagreed until the list was touched.
            self._select_current_paper_in_combo()

        widgets = [
            self.spin_copies, self.chk_collate, self.chk_first_mark,
            self.chk_reverse, self.chk_grayscale, self.radio_all,
            self.radio_current,
            self.radio_pages, self.line_pages, self.combo_odd_even,
            self.btn_size_tab, self.btn_multi_tab, self.radio_fit, self.radio_actual,
            self.radio_shrink, self.radio_custom, self.spin_scale, self.combo_pps,
            self.combo_direction, self.chk_page_border, self.radio_auto_orient,
            self.radio_portrait, self.radio_landscape, self.combo_duplex,
        ]
        self._restoring = True
        for w in widgets:
            w.blockSignals(True)
        try:
            # Every other setting here describes *how* to print and holds
            # good for any document. The number of copies describes one job:
            # left to carry over, printing thirty of one file then opening
            # another would quietly print thirty of that too. It starts at one
            # every time, like the first-sheet mark below.
            self.spin_copies.setValue(1)
            self.chk_collate.setChecked(bool(values.get("collate", True)))
            self.chk_reverse.setChecked(bool(values.get("reverse", False)))
            # Never carried over: this one always starts off.
            self.chk_first_mark.setChecked(False)
            self._sync_collate_enabled(self.spin_copies.value())
            self.chk_grayscale.setChecked(values.get("grayscale", False))

            # A page range from another document may not be valid here, so it is
            # verified before being restored and quietly falls back to "All".
            page_mode = values.get("page_mode", "all")
            page_range = values.get("page_range", "")
            if page_mode == "pages":
                try:
                    parse_page_range(page_range, self.total_pages)
                except Exception:
                    page_mode, page_range = "all", ""
            self.line_pages.setText(page_range)
            self.radio_all.setChecked(page_mode == "all")
            self.radio_current.setChecked(page_mode == "current")
            self.radio_pages.setChecked(page_mode == "pages")
            self.line_pages.setEnabled(page_mode == "pages")

            self.combo_odd_even.setCurrentIndex(values.get("odd_even", 0))

            # Every print window opens on Size, whatever the last job used.
            #
            # Leaving Multiple switched on is the most damaging thing this
            # panel can remember. It does not adjust the print, it replaces
            # it: nine pages to a sheet puts a whole document in one corner
            # of the paper, and there is nothing on the finished page to say
            # why. Paper size or duplex carried over are at worst a nuisance;
            # this one quietly ruins every job that follows.
            #
            # The number of pages per sheet and the layout below are still
            # remembered, so choosing Multiple again brings back the setup
            # that was last used with it.
            self.btn_multi_tab.setChecked(False)
            self.btn_size_tab.setChecked(True)

            scale_mode = values.get("scale_mode", "fit")
            self.radio_fit.setChecked(scale_mode == "fit")
            self.radio_actual.setChecked(scale_mode == "actual")
            self.radio_shrink.setChecked(scale_mode == "shrink")
            self.radio_custom.setChecked(scale_mode == "custom")
            self.spin_scale.setValue(values.get("custom_scale", 100))
            self.spin_scale.setEnabled(scale_mode == "custom")

            pps = values.get("pages_per_sheet")
            if pps and self.combo_pps.findText(pps) >= 0:
                self.combo_pps.setCurrentText(pps)
            direction = values.get("direction")
            if direction and self.combo_direction.findText(direction) >= 0:
                self.combo_direction.setCurrentText(direction)
            self.chk_page_border.setChecked(values.get("page_border", True))

            orientation = values.get("orientation", "auto")
            self.radio_auto_orient.setChecked(orientation == "auto")
            self.radio_portrait.setChecked(orientation == "portrait")
            self.radio_landscape.setChecked(orientation == "landscape")

            self.combo_duplex.setCurrentIndex(values.get("duplex", 0))
        finally:
            for w in widgets:
                w.blockSignals(False)
            self._restoring = False

        # Signals were suppressed above, so refresh the dependent state once.
        # The Sides buttons are drawn from the duplex value and would otherwise
        # be left showing the last document's answer while the value below
        # them says something else.
        self._toggle_tabs()
        self._sides_restored()

    def _reset_controls_to_defaults(self):
        widgets = [
            self.spin_copies, self.chk_collate, self.chk_first_mark,
            self.chk_reverse, self.chk_grayscale, self.radio_all,
            self.line_pages,
            self.combo_odd_even, self.btn_size_tab, self.btn_multi_tab,
            self.radio_fit, self.spin_scale, self.combo_pps, self.combo_direction,
            self.chk_page_border, self.radio_auto_orient, self.combo_duplex,
        ]
        self._restoring = True
        for w in widgets:
            w.blockSignals(True)
        try:
            self.spin_copies.setValue(1)
            self.chk_collate.setChecked(True)
            self.chk_reverse.setChecked(False)
            self.chk_first_mark.setChecked(False)
            self._sync_collate_enabled(1)
            self.chk_grayscale.setChecked(False)
            self.radio_all.setChecked(True)
            self.line_pages.setText("")
            self.line_pages.setEnabled(False)
            self.combo_odd_even.setCurrentIndex(0)
            self.btn_size_tab.setChecked(True)
            self.btn_multi_tab.setChecked(False)
            self.radio_fit.setChecked(True)
            self.spin_scale.setValue(100)
            self.spin_scale.setEnabled(False)
            self.combo_pps.setCurrentIndex(0)
            self.combo_direction.setCurrentText("Vertical")
            self.chk_page_border.setChecked(True)
            self.radio_auto_orient.setChecked(True)
            self.combo_duplex.setCurrentIndex(0)
        finally:
            for w in widgets:
                w.blockSignals(False)
            self._restoring = False
        self._toggle_tabs()
        self._sides_restored()
