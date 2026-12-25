# -*- coding: utf-8 -*-
"""
The sheet drawn on the right of the print window.

Lifted out of print_dialog.py unchanged: which sheet is shown, how
large it is drawn, and the layout of several pages onto one.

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


# The most dots the drawn sheet, or one page on it, may hold: about 96 MB. A
# sheet shown larger than this is drawn a little less finely instead.
MAX_SHEET_DOTS = 24_000_000


class PrintPreviewMixin:
    """Part of PrintDialog. Never instantiated on its own."""

    def _update_job_summary(self):
        """One sentence describing the job, in the words a person would use."""
        label = getattr(self, "lbl_job_summary", None)
        if label is None:
            return
        # A place left blank to keep the sheets in step is not a page.
        pages = len([p for p in self.pages_to_print if p is not None])
        if not pages:
            label.setText(getattr(self, "_no_pages_reason", "")
                          or "No pages to print.")
            label.setProperty("warn", "yes")
            label.style().unpolish(label)
            label.style().polish(label)
            return

        per_sheet = 1
        if self.btn_multi_tab.isChecked():
            per_sheet = int(self.combo_pps.currentText())
        # total_sheets counts printed faces, which is what the preview turns
        # through; two of them share a sheet of paper when both sides print.
        both = self.wants_both_sides()
        sheets = math.ceil(self.total_sheets / 2) if both else self.total_sheets
        copies = self.spin_copies.value()

        parts = ["%d %s on %d %s" % (
            pages, "page" if pages == 1 else "pages",
            sheets, "sheet" if sheets == 1 else "sheets")]
        if per_sheet > 1:
            parts.append("%d to a sheet" % per_sheet)
        if both:
            parts.append("both sides")
        if copies > 1:
            parts.append("%d copies" % copies)
        if self.chk_grayscale.isChecked():
            parts.append("grayscale")
        if self.chk_reverse.isChecked():
            parts.append("reversed")

        label.setText("  ·  ".join(parts))
        # Several pages to a sheet is the one that changes the result rather
        # than adjusting it, so it is the one that gets a colour.
        label.setProperty("warn", "yes" if per_sheet > 1 else "no")
        label.style().unpolish(label)
        label.style().polish(label)

    def _show_sheet_number(self):
        """Which one is on screen. Printed on both sides, it is one side."""
        self.lbl_page_count.setText("%s %d / %d" % (
            "Side" if self.wants_both_sides() else "Sheet",
            self.current_preview_sheet + 1, self.total_sheets))

    def _get_grid(self, n, direction='Horizontal'):
        if direction == 'Horizontal':
            if n == 2: return 2, 1, 'landscape'
            if n == 4: return 2, 2, 'portrait'
            if n == 6: return 3, 2, 'landscape'
            if n == 9: return 3, 3, 'portrait'
            if n == 16: return 4, 4, 'portrait'
        else:
            if n == 2: return 1, 2, 'portrait'
            if n == 4: return 2, 2, 'portrait'
            if n == 6: return 2, 3, 'portrait'
            if n == 9: return 3, 3, 'portrait'
            if n == 16: return 4, 4, 'portrait'
        return 1, 1, 'portrait'

    def update_preview(self):
        if not self._ui_ready:
            # Drawn before the window finished being built. Say where the call
            # came from, once, because the message the user saw named a
            # missing attribute and said nothing about how it got here.
            self._note_early_preview()
            return
        if not self.pages_to_print:
            self.lbl_preview.clear()
            return
        # A notice from the printer list can arrive after the document has
        # been closed behind a window already shut; there is nothing to draw.
        if getattr(getattr(self.pdf_doc, "doc", None), "is_closed", True):
            return

        self._show_sheet_number()
        at_first = self.current_preview_sheet <= 0
        at_last = self.current_preview_sheet >= self.total_sheets - 1
        for button, done in ((self.btn_first, at_first), (self.btn_prev, at_first),
                             (self.btn_next, at_last), (self.btn_last, at_last)):
            button.setEnabled(not done)
        
        pps = 1
        direction = 'Horizontal'
        if self.btn_multi_tab.isChecked():
            pps = int(self.combo_pps.currentText())
            direction = self.combo_direction.currentText()
            
        start_idx = self.current_preview_sheet * pps
        chunk = self.pages_to_print[start_idx:start_idx + pps]
        
        try:
            # The sheet the printer will actually use, not an assumed Letter.
            inches_w, inches_h = self._current_paper_inches()
            preview_dpi = 96
            paper_w = max(120, int(round(inches_w * preview_dpi)))
            paper_h = max(120, int(round(inches_h * preview_dpi)))
            
            cols, rows, auto_orient = self._get_grid(pps, direction)
            
            # Orientation
            if pps > 1:
                if auto_orient == 'landscape':
                    paper_w, paper_h = paper_h, paper_w
            else:
                if self.radio_landscape.isChecked():
                    paper_w, paper_h = paper_h, paper_w
                elif self.radio_auto_orient.isChecked():
                    # The sheet is turned for the job's first page, as the
                    # printer does it -- not for the page shown here.
                    first = next((p for p in self.pages_to_print if p is not None), None)
                    first_p = self.pdf_doc.doc.load_page(first)
                    if first_p.rect.width > first_p.rect.height:
                        paper_w, paper_h = paper_h, paper_w
                        
            # How large the sheet will be on screen is settled first, and it is
            # drawn once at exactly that many screen dots. It used to be drawn
            # at 96 to the inch and then shrunk, on top of a page drawn at 72,
            # and Windows stretched the result again on a 125% screen: three
            # rounds of blurring before anyone read a word of it.
            ratio = self._preview_ratio(paper_w, paper_h)
            sharp = max(1.0, self.devicePixelRatioF())
            dots = paper_w * paper_h * (ratio * sharp) ** 2
            if dots > MAX_SHEET_DOTS:
                sharp *= (MAX_SHEET_DOTS / dots) ** 0.5
            scale = ratio * sharp

            # Create paper canvas
            canvas = QPixmap(max(1, int(round(paper_w * scale))),
                             max(1, int(round(paper_h * scale))))
            canvas.fill(Qt.GlobalColor.white)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            # Everything below still measures in 96ths of an inch.
            painter.scale(canvas.width() / paper_w, canvas.height() / paper_h)
            
            # The preview must agree with the paper, mark included.
            strip = 0.0
            from core.printer import mark_sheet_for
            chunks = [self.pages_to_print[i:i + pps]
                      for i in range(0, len(self.pages_to_print), pps)]
            if self.chk_first_mark.isChecked() and \
                    mark_sheet_for(chunks) == self.current_preview_sheet:
                strip = PDFPrinter.mark_strip_height(preview_dpi)
                PDFPrinter.draw_first_sheet_mark(painter, 0.0, 0.0,
                                                 paper_w, preview_dpi)

            # The same places the printer uses, in the same order: down then
            # across was drawn across then down, swapping pages 2 and 3.
            cells = PDFPrinter.cell_rects(paper_w, paper_h, cols, rows,
                                          direction.lower(), strip)

            for i, page_idx in enumerate(chunk):
                if page_idx is None:
                    continue        # a place left blank on purpose
                page = self.pdf_doc.doc.load_page(page_idx)

                # Not turned for Landscape: the printer turns the sheet and
                # draws the page upright on it, and the preview showed it
                # turned and filling the sheet instead.
                cell = cells[i]
                margin = 20 if pps > 1 else 0
                avail_w = cell.width() - margin * 2
                avail_h = cell.height() - margin * 2
                zoom = self._page_zoom(page.rect, avail_w, avail_h,
                                       preview_dpi / 72.0, pps, scale)
                mat = fitz.Matrix(zoom, zoom)
                pix = page.get_pixmap(matrix=mat)
                
                if pix.n == 1:
                    fmt = QImage.Format.Format_Grayscale8
                elif pix.n == 2:
                    fmt = QImage.Format.Format_Alpha8
                elif pix.n == 3:
                    fmt = QImage.Format.Format_RGB888
                else:
                    fmt = QImage.Format.Format_RGBA8888
                    
                qimg = QImage(bytes(pix.samples), pix.width, pix.height, pix.stride, fmt)
                
                if self.chk_grayscale.isChecked():
                    qimg = qimg.convertToFormat(QImage.Format.Format_Grayscale8)
                
                # Turned to fit when the choice is left to the printer, as it
                # does it.
                if self.radio_auto_orient.isChecked():
                    qimg = PDFPrinter._orient_to_fit(qimg, avail_w, avail_h)

                # In the page's own points, however finely it was drawn.
                img_w, img_h = qimg.width() / zoom, qimg.height() / zoom

                # The page was drawn at 72 dpi onto a sheet drawn at 96, so
                # "one to one" is 96/72, not 1: Actual size showed the page at
                # three quarters of its size, and 50% at 36%.
                natural = preview_dpi / 72.0
                if pps > 1 or self.radio_fit.isChecked():
                    ratio = min(avail_w / img_w, avail_h / img_h)
                elif self.radio_shrink.isChecked():
                    ratio = min(natural, min(avail_w / img_w, avail_h / img_h))
                elif self.radio_custom.isChecked():
                    ratio = natural * self.spin_scale.value() / 100.0
                else: # Actual
                    ratio = natural

                new_w = img_w * ratio
                new_h = img_h * ratio

                x_off = cell.left() + margin + (avail_w - new_w) / 2
                y_off = cell.top() + margin + (avail_h - new_h) / 2
                
                target_rect = QRectF(x_off, y_off, new_w, new_h)
                painter.drawImage(target_rect, qimg)
                
                if pps > 1 and self.chk_page_border.isChecked():
                    painter.setPen(QPen(QColor("#94A3B8"), 1))
                    painter.drawRect(target_rect)
                    
            painter.end()
            
            canvas.setDevicePixelRatio(sharp)
            self.lbl_preview.setPixmap(canvas)
            self.lbl_zoom.setText("%d%%" % self._preview_zoom)
            
            self.lbl_doc_size.setText(
                self._sheet_caption(inches_w, inches_h, paper_w > paper_h))
            
        except Exception as e:
            # A painter left running on the sheet ends the program when the
            # sheet is let go of: "QPaintDevice: Cannot destroy paint device
            # that is being painted", then an abort. Any error while drawing
            # did that, instead of showing this message.
            painter = locals().get("painter")
            if painter is not None and painter.isActive():
                painter.end()
            from core import crash_guard
            crash_guard.note("drawing the print preview", e)
            self.lbl_preview.setText(f"Preview Error:\n{str(e)}")

    def _preview_ratio(self, paper_w, paper_h):
        """How large the sheet is shown, against its size at 96 to the inch."""
        if not self._preview_fit:
            return self._preview_zoom / 100.0
        room = self.preview_scroll.viewport().size()
        if room.width() < 100 or room.height() < 100:
            room = QSize(600, 800)      # before the window is shown
        fitted = room * 0.94
        ratio = min(fitted.width() / max(1, paper_w),
                    fitted.height() / max(1, paper_h))
        # Fit mode reports the percentage it settled on, so the number on
        # screen always describes what is actually drawn.
        self._preview_zoom = max(1, int(round(ratio * 100)))
        return ratio

    def _page_zoom(self, rect, avail_w, avail_h, natural, pps, scale):
        """How finely to draw a page so it lands on the sheet dot for dot."""
        w, h = max(1.0, rect.width), max(1.0, rect.height)
        upright = min(avail_w / w, avail_h / h)
        turned = min(avail_w / h, avail_h / w)
        fit = max(upright, turned)
        if pps > 1 or self.radio_fit.isChecked():
            size = fit
        elif self.radio_custom.isChecked():
            size = natural * self.spin_scale.value() / 100.0
        elif self.radio_shrink.isChecked():
            size = min(natural, fit)
        else:
            size = natural
        zoom = max(0.05, size * scale)
        # A poster at its own size hangs far over the edge of the sheet; the
        # part that shows does not need all of it drawn finely.
        dots = w * h * zoom * zoom
        if dots > MAX_SHEET_DOTS:
            zoom *= (MAX_SHEET_DOTS / dots) ** 0.5
        return zoom

    def _sheet_caption(self, inches_w, inches_h, lying_down):
        """The sheet as a person names it: A5 · 148 × 210 mm · Portrait.

        A4, A5 and A3 have exactly the same shape, and the preview scales the
        sheet to fill its space, so all three look identical on screen. The
        caption is the only thing that tells them apart, and it used to repeat
        the driver's long name followed by the size again in inches -- "A5
        (5.8 x 8.2 in; 148 x 210 mm) - 5.83 x 8.27 in" -- with the part that
        mattered pushed out of sight.
        """
        from PyQt6.QtGui import QPageSize
        name = ""
        try:
            size = self.printer.pageLayout().pageSize()
            if size.id() != QPageSize.PageSizeId.Custom:
                name = QPageSize(size.id()).name()
            else:
                name = size.name()
        except Exception:
            name = self._current_paper_name()
        name = name.split(" (")[0].split(" / ")[0].strip() or "Paper"

        width = round(inches_w * 25.4)
        height = round(inches_h * 25.4)
        if lying_down:
            width, height = max(width, height), min(width, height)
            turned = "Landscape"
        else:
            width, height = min(width, height), max(width, height)
            turned = "Portrait"
        return "%s  ·  %d × %d mm  ·  %s" % (name, width, height, turned)

    def _first_sheet(self):
        if self.current_preview_sheet != 0:
            self.current_preview_sheet = 0
            self.update_preview()

    def _last_sheet(self):
        last = max(0, self.total_sheets - 1)
        if self.current_preview_sheet != last:
            self.current_preview_sheet = last
            self.update_preview()

    def _prev_page(self):
        if self.current_preview_sheet > 0:
            self.current_preview_sheet -= 1
            self.update_preview()

    def _next_page(self):
        if self.current_preview_sheet < self.total_sheets - 1:
            self.current_preview_sheet += 1
            self.update_preview()

    def _step_preview_zoom(self, delta):
        """Grow or shrink the drawn sheet. The printed page is unaffected."""
        self._preview_zoom = max(25, min(400, self._preview_zoom + delta))
        self._preview_fit = False
        self.update_preview()

    def _fit_preview(self):
        """Go back to sizing the sheet to whatever room the window has."""
        self._preview_fit = True
        self.update_preview()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._ui_ready:
            # The window sets its size on the first line it runs, well before
            # there is a preview to redraw.
            return
        # Debounce: a single drag of the window edge fires dozens of resize
        # events, and each one re-rendered every page on the sheet.
        if not hasattr(self, '_resize_timer'):
            from PyQt6.QtCore import QTimer
            self._resize_timer = QTimer(self)
            self._resize_timer.setSingleShot(True)
            self._resize_timer.setInterval(120)
            self._resize_timer.timeout.connect(self.update_preview)
        self._resize_timer.start()


    _early_preview_noted = False

    def _note_early_preview(self):
        """Write down the call chain that drew an unbuilt window, once."""
        if PrintPreviewMixin._early_preview_noted:
            return
        PrintPreviewMixin._early_preview_noted = True
        try:
            import traceback
            from core import crash_guard
            crash_guard.write_entry(chr(10).join(
                ["", "-" * 72,
                 "the preview was drawn before the window was built",
                 "-" * 72]
                + [line.rstrip() for line in traceback.format_stack()[:-1]]
                + [""]))
        except Exception:
            pass
