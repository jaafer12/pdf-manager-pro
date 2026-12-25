# -*- coding: utf-8 -*-
"""
Add a text or picture watermark to a PDF, with a live preview of the page.

It used to be bare Windows controls -- spin boxes, a blue system slider, a
grey "Color" button that never showed the colour chosen -- and the result
could only be seen by saving it and opening the file. The preview here is
drawn by the same code that writes the file, so it shows what the page gets.

Design & development: Jaafer Sabah
"""

import os

from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QGridLayout, QLabel,
                             QPushButton, QLineEdit, QFileDialog,
                             QProgressBar, QMessageBox, QWidget, QSpinBox,
                             QSlider, QColorDialog, QComboBox, QButtonGroup,
                             QStackedWidget)
from PyQt6.QtCore import Qt, QThread, QTimer, QRectF, pyqtSignal
from PyQt6.QtGui import QImage, QPainter, QPixmap

from core.watermark import (add_text_watermark, add_image_watermark,
                            text_watermark_image, image_watermark_rect)
from utils import get_pdf_filter, get_supported_image_filter, parse_page_range
from ui.styles import get_tool_dialog_stylesheet
from ui.theme import get_current_theme
from ui.icons import screen_scale
from ui.segments import Segment, SegmentRow
from ui.tool_parts import (area, field_label, form_row, enter_presses, main_buttons,
                           render_page, shell)

# The colours offered as dots; any other is one click away under the last.
SWATCHES = [
    ("Grey", (128, 128, 128)),
    ("Red", (220, 38, 38)),
    ("Blue", (37, 99, 235)),
    ("Green", (22, 163, 74)),
    ("Black", (17, 24, 39)),
]
ANGLES = (0, 30, 45, 90)
PREVIEW_WIDTH = 290
PREVIEW_HEIGHT = 430


class Worker(QThread):
    finished = pyqtSignal(bool, str)
    progress = pyqtSignal(int, int)

    def __init__(self, func, *args, **kwargs):
        super().__init__()
        self.func = func
        self.args = args
        self.kwargs = kwargs

    def run(self):
        try:
            import inspect
            sig = inspect.signature(self.func)
            if 'progress_callback' in sig.parameters and 'progress_callback' not in self.kwargs:
                self.kwargs['progress_callback'] = self.progress.emit
            self.func(*self.args, **self.kwargs)
            self.finished.emit(True, 'Operation completed successfully')
        except Exception as e:
            self.finished.emit(False, str(e))


def draw_preview(page_image, page_width, page_height, watermark, opacity=1.0):
    """The page picture with the watermark laid over it at the page's scale.

    page_image is the page rendered small; watermark is either a picture the
    size of the page in points (the text kind) or a (picture, rect) pair in
    points (the image kind).
    """
    result = QPixmap.fromImage(page_image)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    scale = page_image.width() / max(1.0, page_width)
    if isinstance(watermark, QImage):
        painter.drawImage(QRectF(0, 0, page_width * scale, page_height * scale),
                          watermark)
    elif watermark is not None:
        picture, (x0, y0, w, h) = watermark
        painter.setOpacity(opacity)
        painter.drawImage(QRectF(x0 * scale, y0 * scale, w * scale, h * scale),
                          picture)
    painter.end()
    return result


class WatermarkDialog(QDialog):
    def __init__(self, pdf_path: str, total_pages: int, parent=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.total_pages = total_pages
        self.current_color = SWATCHES[0][1]
        self._page_cache = {}
        self._image_cache = (None, None)

        self.setWindowTitle('Add Watermark')
        self.setMinimumSize(820, 620)
        self.resize(900, 650)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setStyleSheet(get_tool_dialog_stylesheet())

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(120)
        self._preview_timer.timeout.connect(self.update_preview)

        self.init_ui()
        self.update_preview()

    # ------------------------------------------------------------------
    def init_ui(self):
        root = shell(self)
        body = QHBoxLayout()
        body.setSpacing(0)
        panel, layout = area("ToolForm", (24, 20, 24, 18), 12, across=False)

        # Text | Image
        self.btn_kind_text = Segment("Text")
        self.btn_kind_image = Segment("Image")
        kinds = SegmentRow(self.btn_kind_text, self.btn_kind_image)
        self.kind_group = kinds.group
        self.kind_group.setId(self.btn_kind_text, 0)
        self.kind_group.setId(self.btn_kind_image, 1)
        self.btn_kind_text.setChecked(True)
        layout.addWidget(kinds)
        layout.addSpacing(4)

        self.tabs = QStackedWidget()
        self.tabs.addWidget(self._build_text_page())
        self.tabs.addWidget(self._build_image_page())
        layout.addWidget(self.tabs, 1)

        self._build_pages_row(layout)
        self._build_output_row(layout)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        body.addWidget(panel, 1)

        canvas, side = area("ToolCanvas", (22, 18, 22, 14), 8, across=False)
        self._build_preview(side)
        body.addWidget(canvas)
        root.addLayout(body, 1)

        foot, bottom_layout = area("ToolFoot")
        self.btn_cancel = QPushButton('Cancel')
        self.btn_apply = QPushButton('Add Watermark')
        bottom_layout.addStretch()
        main_buttons(bottom_layout, self.btn_cancel, self.btn_apply)
        root.addWidget(foot)
        enter_presses(self.btn_apply, self.t1_text)

        # Connections
        self.kind_group.idToggled.connect(self._on_kind_toggled)
        self.btn_browse_img.clicked.connect(self.browse_image)
        self.btn_browse_out.clicked.connect(self.browse_output)
        self.radio_range.toggled.connect(self.range_input.setEnabled)
        self.btn_apply.clicked.connect(self.apply_watermark)
        self.btn_cancel.clicked.connect(self.reject)
        for signal in (self.t1_text.textChanged, self.t1_size.valueChanged,
                       self.t1_opacity.valueChanged, self.t1_angle.valueChanged,
                       self.t2_img_path.textChanged, self.t2_pos.currentIndexChanged,
                       self.t2_scale.valueChanged, self.t2_opacity.valueChanged,
                       self.radio_range.toggled, self.range_input.textChanged):
            signal.connect(lambda *_: self._preview_timer.start())

    def _slider(self, low, high, value, unit, grid, row, title):
        """A labelled slider with its value shown beside the label."""
        head = QHBoxLayout()
        head.addWidget(field_label(title))
        head.addStretch()
        readout = QLabel()
        readout.setObjectName("FieldValue")
        head.addWidget(readout)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(low, high)
        slider.setValue(value)
        slider.valueChanged.connect(lambda v: readout.setText("%d %s" % (v, unit)))
        readout.setText("%d %s" % (value, unit))
        grid.addLayout(head, row, 0)
        grid.addWidget(slider, row + 1, 0)
        return slider

    def _build_text_page(self):
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(7)

        grid.addWidget(field_label("Text"), 0, 0)
        self.t1_text = QLineEdit()
        self.t1_text.setPlaceholderText("e.g. CONFIDENTIAL")
        grid.addWidget(self.t1_text, 1, 0)
        grid.setRowMinimumHeight(2, 6)

        self.t1_size = self._slider(12, 200, 48, "pt", grid, 3, "Size")
        self.t1_opacity = self._slider(5, 100, 30, "%", grid, 5, "Opacity")
        grid.setRowMinimumHeight(7, 6)

        grid.addWidget(field_label("Angle"), 8, 0)
        angles = QHBoxLayout()
        angles.setSpacing(8)
        presets = SegmentRow(*(Segment("%d°" % angle) for angle in ANGLES))
        self.angle_group = presets.group
        for angle, btn in zip(ANGLES, self.angle_group.buttons()):
            self.angle_group.setId(btn, angle)
            btn.setChecked(angle == 45)
        angles.addWidget(presets, 1)
        # Any other angle can still be typed; the presets follow it.
        self.t1_angle = QSpinBox()
        self.t1_angle.setRange(-180, 180)
        self.t1_angle.setValue(45)
        self.t1_angle.setSuffix("°")
        # The presets beside it do what its arrows did.
        self.t1_angle.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.t1_angle.setFixedWidth(70)
        self.t1_angle.setToolTip("Any angle from -180° to 180°")
        angles.addWidget(self.t1_angle)
        grid.addLayout(angles, 9, 0)
        self.angle_group.idClicked.connect(self.t1_angle.setValue)
        self.t1_angle.valueChanged.connect(self._follow_angle)
        grid.setRowMinimumHeight(10, 6)

        grid.addWidget(field_label("Color"), 11, 0)
        swatches = QHBoxLayout()
        swatches.setSpacing(8)
        self.swatch_group = QButtonGroup(self)
        self.swatches = []
        for name, rgb in SWATCHES:
            dot = QPushButton()
            dot.setCheckable(True)
            dot.setFixedSize(26, 26)
            dot.setToolTip(name)
            dot.setCursor(Qt.CursorShape.PointingHandCursor)
            dot.setProperty("rgb", rgb)
            dot.clicked.connect(lambda _=False, c=rgb: self._set_colour(c))
            self.swatch_group.addButton(dot)
            self.swatches.append(dot)
            swatches.addWidget(dot)
        self.btn_color = QPushButton("+")
        self.btn_color.setCheckable(True)
        self.btn_color.setFixedSize(26, 26)
        self.btn_color.setToolTip("Another color...")
        self.btn_color.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_color.clicked.connect(self.choose_color)
        self.swatch_group.addButton(self.btn_color)
        swatches.addWidget(self.btn_color)
        swatches.addStretch()
        grid.addLayout(swatches, 12, 0)
        grid.setRowStretch(13, 1)
        self.update_color_button()
        return page

    def _build_image_page(self):
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(7)

        grid.addWidget(field_label("Picture"), 0, 0)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.t2_img_path = QLineEdit()
        self.t2_img_path.setPlaceholderText('Choose a picture...')
        self.btn_browse_img = QPushButton('Browse')
        self.btn_browse_img.setProperty("cssClass", "secondary")
        row.addWidget(self.t2_img_path, 1)
        row.addWidget(self.btn_browse_img)
        grid.addLayout(row, 1, 0)
        grid.setRowMinimumHeight(2, 6)

        grid.addWidget(field_label("Position"), 3, 0)
        self.t2_pos = QComboBox()
        self.t2_pos.addItems(['Center', 'Top Left', 'Top Right', 'Bottom Left', 'Bottom Right'])
        grid.addWidget(self.t2_pos, 4, 0)
        grid.setRowMinimumHeight(5, 6)

        self.t2_scale = self._slider(10, 200, 50, "% of the page width", grid, 6, "Size")
        self.t2_opacity = self._slider(5, 100, 30, "%", grid, 8, "Opacity")
        grid.setRowStretch(10, 1)
        return page

    def _build_preview(self, col):
        """The page with the watermark on it, on the grey side."""
        col.addStretch()
        self.preview = QLabel()
        self.preview.setObjectName("PreviewPage")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setFixedSize(PREVIEW_WIDTH + 30, PREVIEW_HEIGHT)
        col.addWidget(self.preview)
        self.preview_caption = QLabel()
        self.preview_caption.setObjectName("PreviewCaption")
        self.preview_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(self.preview_caption)
        col.addStretch()

    def _build_pages_row(self, layout):
        self.radio_all = Segment('All pages')
        self.radio_range = Segment('Only some')
        pages = SegmentRow(self.radio_all, self.radio_range)
        self.pages_group = pages.group
        self.radio_all.setChecked(True)
        pages.setFixedWidth(200)
        self.range_input = QLineEdit()
        self.range_input.setEnabled(False)
        self.range_input.setPlaceholderText('e.g. 1-5, 7')
        form_row(layout, "Pages", pages, (self.range_input, 1), stretch=False)

    def _build_output_row(self, layout):
        self.out_path = QLineEdit()
        self.out_path.setPlaceholderText('Save path...')
        folder = os.path.dirname(os.path.abspath(self.pdf_path))
        stem = os.path.splitext(os.path.basename(self.pdf_path))[0]
        self.out_path.setText(os.path.join(folder, stem + " (watermarked).pdf"))
        self.btn_browse_out = QPushButton('Browse')
        self.btn_browse_out.setProperty("cssClass", "secondary")
        form_row(layout, "Save to", (self.out_path, 1), self.btn_browse_out,
                 stretch=False)

    # ------------------------------------------------------------------
    def _on_kind_toggled(self, kind, checked):
        if checked:
            self.tabs.setCurrentIndex(kind)
            self._preview_timer.start()

    def _follow_angle(self, angle):
        """Light the preset that matches the angle typed, or none."""
        button = self.angle_group.button(angle)
        self.angle_group.setExclusive(False)
        for other in self.angle_group.buttons():
            other.setChecked(other is button)
        self.angle_group.setExclusive(True)

    def _set_colour(self, rgb):
        self.current_color = tuple(rgb)
        self.update_color_button()
        self._preview_timer.start()

    def update_color_button(self):
        """Each dot shows its colour; the chosen one wears a ring."""
        t = get_current_theme()
        accent, muted = t["PRIMARY_COLOR"], t["TEXT_MUTED"]
        chosen = None
        for dot in self.swatches:
            r, g, b = dot.property("rgb")
            on = tuple(dot.property("rgb")) == tuple(self.current_color)
            chosen = dot if on else chosen
            # A faint outline when not chosen, or black vanishes on the dark theme.
            ring = ("3px solid %s" % accent) if on else ("1px solid %s" % t["BORDER_STRONG"])
            dot.setStyleSheet(
                "QPushButton { background-color: rgb(%d,%d,%d); border-radius: 13px;"
                " border: %s; padding: 0; }" % (r, g, b, ring))
            dot.setChecked(on)
        r, g, b = self.current_color
        if chosen is None:
            # A colour from the picker: the + dot takes it on and the ring.
            self.btn_color.setText("")
            self.btn_color.setChecked(True)
            self.btn_color.setStyleSheet(
                "QPushButton { background-color: rgb(%d,%d,%d); border-radius: 13px;"
                " border: 3px solid %s; padding: 0; }" % (r, g, b, accent))
        else:
            self.btn_color.setText("+")
            self.btn_color.setStyleSheet(
                "QPushButton { border-radius: 13px; border: 1px dashed %s;"
                " padding: 0; font-weight: 700; }" % muted)

    def choose_color(self):
        from PyQt6.QtGui import QColor
        color = QColorDialog.getColor(QColor(*self.current_color), self)
        if color.isValid():
            self._set_colour((color.red(), color.green(), color.blue()))
        else:
            self.update_color_button()

    # ------------------------------------------------------------------
    def _preview_page_index(self):
        """The first page the watermark will go on."""
        if self.radio_range.isChecked():
            try:
                pages = parse_page_range(self.range_input.text(), self.total_pages)
            except (ValueError, TypeError):
                pages = []
            if pages:
                return min(pages)
        return 0

    def _page_picture(self, index):
        if index not in self._page_cache:
            image = render_page(self.pdf_path, index,
                                round(PREVIEW_WIDTH * screen_scale()))
            size = None
            try:
                from core import locked
                with locked.open_pdf(self.pdf_path) as doc:
                    rect = doc[index].rect
                    size = (rect.width, rect.height)
            except Exception as e:
                from core import crash_guard
                crash_guard.note("measuring page %d for the preview" % (index + 1), e)
            self._page_cache[index] = (image, size)
        return self._page_cache[index]

    def _picture(self, path):
        cached_path, image = self._image_cache
        if path != cached_path:
            image = QImage(path) if path and os.path.isfile(path) else None
            if image is not None and image.isNull():
                image = None
            self._image_cache = (path, image)
        return image

    def update_preview(self):
        index = self._preview_page_index()
        image, size = self._page_picture(index)
        self.preview_caption.setText("Page %d of %d" % (index + 1, self.total_pages))
        if image is None or size is None:
            self.preview.setPixmap(QPixmap())
            self.preview.setText("No preview for this file")
            return
        width, height = size
        if self.tabs.currentIndex() == 0:
            text = self.t1_text.text()
            mark = None
            if text:
                mark = text_watermark_image(
                    text, self.t1_size.value(), self.current_color,
                    self.t1_opacity.value() / 100.0, self.t1_angle.value(),
                    width, height)
            picture = draw_preview(image, width, height, mark)
        else:
            source = self._picture(self.t2_img_path.text().strip())
            mark = None
            if source is not None:
                rect = image_watermark_rect(width, height, source.width(),
                                            source.height(),
                                            self.t2_pos.currentText(),
                                            self.t2_scale.value() / 100.0)
                mark = (source, rect)
            picture = draw_preview(image, width, height, mark,
                                   self.t2_opacity.value() / 100.0)
        self.preview.setText("")
        sharp = screen_scale()
        picture = picture.scaled(
            round((self.preview.width() - 20) * sharp),
            round((self.preview.height() - 20) * sharp),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        picture.setDevicePixelRatio(sharp)
        self.preview.setPixmap(picture)

    # ------------------------------------------------------------------
    def browse_image(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Select Image', '', get_supported_image_filter())
        if path:
            self.t2_img_path.setText(path)

    def browse_output(self):
        path, _ = QFileDialog.getSaveFileName(
            self, 'Save PDF As', self.out_path.text().strip(), get_pdf_filter())
        if path:
            self.out_path.setText(path)

    def apply_watermark(self):
        from utils import beside
        out_path = beside(self.out_path.text(), self.pdf_path)
        if not out_path:
            QMessageBox.warning(self, 'Warning', 'Please specify an output save path.')
            return
        if not out_path.lower().endswith('.pdf'):
            out_path += '.pdf'

        pages = None
        if self.radio_range.isChecked():
            try:
                pages = parse_page_range(self.range_input.text(), self.total_pages)
            except (ValueError, TypeError):
                QMessageBox.warning(self, 'Warning', 'Invalid page range.')
                return
            if not pages:
                QMessageBox.warning(self, 'Warning', 'Please enter range.')
                return

        if self.tabs.currentIndex() == 0:
            text = self.t1_text.text()
            if not text:
                QMessageBox.warning(self, 'Warning', 'Please enter watermark text.')
                return
            self.worker = Worker(
                add_text_watermark,
                self.pdf_path, out_path, text,
                font_size=self.t1_size.value(),
                angle=self.t1_angle.value(),
                opacity=self.t1_opacity.value() / 100.0,
                color=self.current_color,
                pages=pages
            )
        else:
            img_path = self.t2_img_path.text()
            if not img_path:
                QMessageBox.warning(self, 'Warning', 'Please select a watermark image.')
                return
            self.worker = Worker(
                add_image_watermark,
                self.pdf_path, out_path, img_path,
                position=self.t2_pos.currentText(),
                scale=self.t2_scale.value() / 100.0,
                opacity=self.t2_opacity.value() / 100.0,
                pages=pages
            )

        self.btn_apply.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.on_finished)
        self.worker.start()

    def update_progress(self, current, total):
        if total > 0:
            self.progress_bar.setMaximum(total)
            self.progress_bar.setValue(current)

    def on_finished(self, success, msg):
        self.btn_apply.setEnabled(True)
        self.progress_bar.setVisible(False)

        if success:
            QMessageBox.information(self, 'Success', msg)
            self.accept()
        else:
            QMessageBox.critical(self, 'Error', f'An error occurred:\n{msg}')

    # A window closed while its worker is still writing would take the
    # running thread down with it, which ends the whole program.
    def reject(self):
        self._wait_for_threads()
        super().reject()

    def closeEvent(self, event):
        self._wait_for_threads()
        super().closeEvent(event)

    def _wait_for_threads(self):
        worker = getattr(self, 'worker', None)
        if worker is not None and worker.isRunning():
            worker.wait()
