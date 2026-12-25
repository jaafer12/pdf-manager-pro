# -*- coding: utf-8 -*-
"""
Add page numbers to a PDF, with a live preview of the page.

Design & development: Jaafer Sabah
"""

import os

import fitz
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout,
                             QLabel, QLineEdit, QMessageBox, QProgressBar,
                             QPushButton, QSlider, QSpinBox)

from core import crash_guard, locked
from core.page_numbers import (add_page_numbers, number_text, numbers_for,
                               put_number, side_for)
from ui.icons import screen_scale
from ui.segments import Segment, SegmentRow
from ui.styles import get_tool_dialog_stylesheet
from ui.tool_parts import (area, enter_presses, form_row, main_buttons,
                           render_page, shell, tool_button)
from ui.watermark_dialog import (PREVIEW_HEIGHT, PREVIEW_WIDTH, Worker,
                                 draw_preview)
from utils import beside, get_pdf_filter


def number_picture(width, height, pixels, text, **how):
    """The number alone, on a clear sheet the size of the page."""
    doc = fitz.open()
    try:
        page = doc.new_page(width=width, height=height)
        put_number(page, text, **how)
        zoom = pixels / max(1.0, width)
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=True)
        return QImage(pix.samples, pix.width, pix.height, pix.stride,
                      QImage.Format.Format_RGBA8888_Premultiplied).copy()
    finally:
        doc.close()


def free_name(pdf_path):
    """'Book (numbered).pdf' beside the file, or the next name not taken."""
    stem = os.path.splitext(os.path.abspath(pdf_path))[0]
    path, count = stem + " (numbered).pdf", 2
    while os.path.exists(path):
        path = "%s (numbered %d).pdf" % (stem, count)
        count += 1
    return path


class PageNumbersDialog(QDialog):
    def __init__(self, pdf_path: str, total_pages: int, parent=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.total_pages = total_pages
        self.saved_to = None            # the file written, once there is one
        self._page_cache = {}
        self._shown = 0

        self.setWindowTitle("Page Numbers")
        self.setMinimumSize(860, 600)
        self.resize(920, 640)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setStyleSheet(get_tool_dialog_stylesheet())

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(60)
        self._preview_timer.timeout.connect(self.update_preview)

        self._build()
        self.update_preview()

    # ------------------------------------------------------------------
    def _build(self):
        root = shell(self)
        body = QHBoxLayout()
        body.setSpacing(0)
        panel, form = area("ToolForm", (24, 22, 24, 18), 14, across=False)

        self.seg_bottom = Segment("Bottom")
        self.seg_top = Segment("Top")
        self.seg_bottom.setChecked(True)
        form_row(form, "Place", (SegmentRow(self.seg_bottom, self.seg_top), 1),
                 stretch=False)

        self.sides = {"left": Segment("Left"), "center": Segment("Center"),
                      "right": Segment("Right"), "outside": Segment("Outside")}
        self.sides["center"].setChecked(True)
        self.sides["outside"].setToolTip(
            "Right on odd pages and left on even ones, away from the binding")
        form_row(form, "Side", (SegmentRow(*self.sides.values()), 1),
                 stretch=False)

        self.looks = {"plain": Segment("1"), "dashes": Segment("- 1 -"),
                      "word": Segment("Page 1"), "of": Segment("1 / 20")}
        self.looks["plain"].setChecked(True)
        form_row(form, "Style", (SegmentRow(*self.looks.values()), 1),
                 stretch=False)

        self.size = self._slider(form, "Size", 6, 48, 11, "pt")
        self.edge = self._slider(form, "From edge", 3, 40, 10, "mm")

        self.spin_from = self._number(1, max(1, self.total_pages))
        self.spin_from.setToolTip("Pages before this one get no number")
        self.spin_first = self._number(1, 99999)
        self.spin_first.setToolTip("The number written on that page")
        words = QLabel("with number")
        words.setObjectName("RowName")
        form_row(form, "From page", self.spin_from, words, self.spin_first)

        form.addStretch()
        self.out_path = QLineEdit(free_name(self.pdf_path))
        self.btn_browse = QPushButton("Browse")
        self.btn_browse.setProperty("cssClass", "secondary")
        self.btn_browse.clicked.connect(self._browse)
        form_row(form, "Save to", (self.out_path, 1), self.btn_browse,
                 stretch=False)
        self.chk_open_after = QCheckBox("Open it when finished")
        self.chk_open_after.setChecked(True)
        form_row(form, "", self.chk_open_after)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        form.addWidget(self.progress_bar)
        body.addWidget(panel, 1)

        canvas, side = area("ToolCanvas", (22, 18, 22, 14), 8, across=False)
        self._build_preview(side)
        body.addWidget(canvas)
        root.addLayout(body, 1)

        foot, bottom = area("ToolFoot")
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_apply = QPushButton("Add Numbers")
        self.btn_apply.clicked.connect(self.apply)
        bottom.addStretch()
        main_buttons(bottom, self.btn_cancel, self.btn_apply)
        root.addWidget(foot)
        enter_presses(self.btn_apply)

        for segment in (self.seg_top, *self.sides.values(), *self.looks.values()):
            segment.toggled.connect(lambda *_: self._preview_timer.start())
        for box in (self.size, self.edge, self.spin_first):
            box.valueChanged.connect(lambda *_: self._preview_timer.start())
        self.spin_from.valueChanged.connect(lambda page: self._show_page(page - 1))

    def _slider(self, form, title, low, high, value, unit):
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(low, high)
        slider.setValue(value)
        readout = QLabel("%d %s" % (value, unit))
        readout.setObjectName("FieldValue")
        readout.setFixedWidth(44)
        readout.setAlignment(Qt.AlignmentFlag.AlignRight
                             | Qt.AlignmentFlag.AlignVCenter)
        slider.valueChanged.connect(
            lambda v: readout.setText("%d %s" % (v, unit)))
        form_row(form, title, (slider, 1), readout, stretch=False)
        return slider

    @staticmethod
    def _number(value, highest):
        box = QSpinBox()
        box.setRange(1, highest)
        box.setValue(value)
        box.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        box.setFixedWidth(76)
        return box

    def _build_preview(self, col):
        col.addStretch()
        self.preview = QLabel()
        self.preview.setObjectName("PreviewPage")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setFixedSize(PREVIEW_WIDTH + 30, PREVIEW_HEIGHT)
        col.addWidget(self.preview)
        row = QHBoxLayout()
        self.btn_before = tool_button(
            "", "chevron_left", lambda: self._show_page(self._shown - 1),
            "Previous page")
        self.btn_after = tool_button(
            "", "chevron", lambda: self._show_page(self._shown + 1),
            "Next page")
        self.preview_caption = QLabel()
        self.preview_caption.setObjectName("PreviewCaption")
        self.preview_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addStretch()
        row.addWidget(self.btn_before)
        row.addWidget(self.preview_caption)
        row.addWidget(self.btn_after)
        row.addStretch()
        col.addLayout(row)
        col.addStretch()

    # ------------------------------------------------------------------
    def _chosen(self, segments):
        return next(key for key, part in segments.items() if part.isChecked())

    def settings(self):
        return {"look": self._chosen(self.looks), "size": self.size.value(),
                "top": self.seg_top.isChecked(),
                "side": self._chosen(self.sides), "edge_mm": self.edge.value(),
                "from_page": self.spin_from.value(),
                "first": self.spin_first.value()}

    def _show_page(self, index):
        self._shown = max(0, min(index, self.total_pages - 1))
        self._preview_timer.start()

    def _page_picture(self, index):
        if index not in self._page_cache:
            size = None
            try:
                with locked.open_pdf(self.pdf_path) as doc:
                    size = (doc[index].rect.width, doc[index].rect.height)
            except Exception as e:
                crash_guard.note("measuring page %d for the preview" % (index + 1), e)
            image = render_page(self.pdf_path, index,
                                round(PREVIEW_WIDTH * screen_scale()))
            if len(self._page_cache) > 20:
                self._page_cache.clear()
            self._page_cache[index] = (image, size)
        return self._page_cache[index]

    def update_preview(self):
        index = self._shown
        self.btn_before.setEnabled(index > 0)
        self.btn_after.setEnabled(index < self.total_pages - 1)
        self.preview_caption.setText(
            "Page %d of %d" % (index + 1, self.total_pages))
        image, size = self._page_picture(index)
        if image is None or size is None:
            self.preview.setPixmap(QPixmap())
            self.preview.setText("No preview for this file")
            return
        how = self.settings()
        numbers = numbers_for(self.total_pages, how["from_page"], how["first"])
        mark = None
        if index in numbers:
            mark = number_picture(
                *size, image.width(),
                number_text(how["look"], numbers[index], max(numbers.values())),
                size=how["size"], top=how["top"],
                side=side_for(how["side"], index), edge_mm=how["edge_mm"])
        picture = draw_preview(image, *size, mark)
        sharp = screen_scale()
        picture = picture.scaled(
            round((self.preview.width() - 20) * sharp),
            round((self.preview.height() - 20) * sharp),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        picture.setDevicePixelRatio(sharp)
        self.preview.setPixmap(picture)

    # ------------------------------------------------------------------
    def _browse(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save PDF As", self.out_path.text().strip(), get_pdf_filter(),
            options=QFileDialog.Option.DontConfirmOverwrite)    # apply() asks
        if path:
            self.out_path.setText(path)

    def apply(self):
        out = beside(self.out_path.text(), self.pdf_path)
        if not out:
            QMessageBox.warning(self, "Page Numbers",
                                "Choose where to save the file.")
            return
        if not out.lower().endswith(".pdf"):
            out += ".pdf"
        if os.path.normcase(os.path.abspath(out)) == os.path.normcase(
                os.path.abspath(self.pdf_path)):
            QMessageBox.warning(self, "Page Numbers",
                                "Choose another name. The numbers go in a new "
                                "file, and yours stays as it is.")
            return
        if os.path.exists(out) and QMessageBox.question(
                self, "Page Numbers",
                "%s is already there. Replace it?" % os.path.basename(out)
                ) != QMessageBox.StandardButton.Yes:
            return
        self._out = out
        self.worker = Worker(add_page_numbers, self.pdf_path, out,
                             **self.settings())
        self.btn_apply.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished.connect(self._on_finished)
        self.worker.start()

    def _on_progress(self, done, total):
        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(done)

    def _on_finished(self, success, message):
        self.btn_apply.setEnabled(True)
        self.progress_bar.setVisible(False)
        if not success:
            QMessageBox.critical(self, "Page Numbers",
                                 "The numbers could not be added:\n%s" % message)
            return
        self.saved_to = self._out
        self.accept()

    # Closed while still writing, the window would take the running thread
    # down with it, which ends the whole program.
    def done(self, result):
        worker = getattr(self, "worker", None)
        if worker is not None and worker.isRunning():
            worker.wait()
        super().done(result)
