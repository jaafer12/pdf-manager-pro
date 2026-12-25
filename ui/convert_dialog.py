# -*- coding: utf-8 -*-
"""
Convert between PDF and images.

Replaces the old empty list box with a visual tray: drop files anywhere, see
thumbnails, reorder by dragging, and get a sensible output path filled in for
you. Quality is chosen by preset rather than by guessing at a DPI number.

Design & development: Jaafer Sabah
"""

import os

from PyQt6.QtCore import (
    Qt, QThread, pyqtSignal, QSize, QTimer,
)
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QLabel, QLineEdit,
    QListWidgetItem, QMessageBox, QProgressBar, QPushButton, QSizePolicy,
    QStackedWidget, QVBoxLayout, QWidget,
)

from core.converter import (
    QUALITY_PRESETS, DEFAULT_PRESET,
    images_to_single_pdf, images_to_separate_pdfs, pdf_to_images,
)
from ui import styles
from ui.card_tray import CardTray
from ui.segments import Segment, SegmentRow
from ui.thumbnail_view import page_icon
from ui.tool_parts import (area, form_row, enter_presses, main_buttons, shell,
                           tool_button)
from ui.icons import make_icon, screen_scale
from utils import (
    format_file_size, get_pdf_filter, get_supported_image_filter,
    get_unique_filepath, parse_page_range,
)

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".gif", ".webp")
THUMB = QSize(104, 132)


# ---------------------------------------------------------------------------
class ThumbLoader(QThread):
    """Builds tray thumbnails off the UI thread."""

    ready = pyqtSignal(int, QImage)   # token, image

    def __init__(self, jobs, parent=None):
        super().__init__(parent)
        self.jobs = jobs              # [(token, path, is_pdf)]
        self.sharpness = screen_scale()
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        for token, path, is_pdf in self.jobs:
            if self._cancelled:
                return
            try:
                if is_pdf:
                    import fitz
                    from core import locked
                    with locked.open_pdf(path) as doc:
                        page = doc[0]
                        zoom = (THUMB.width() * self.sharpness
                                / max(1.0, page.rect.width))
                        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                                              alpha=False)
                        image = QImage(bytes(pix.samples), pix.width, pix.height,
                                       pix.stride, QImage.Format.Format_RGB888).copy()
                else:
                    image = QImage(path)
                    if image.isNull():
                        continue
                    image = image.scaled(
                        THUMB * self.sharpness,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
                image.setDevicePixelRatio(self.sharpness)
                self.ready.emit(token, image)
            except Exception:
                continue


class ConvertWorker(QThread):
    """Runs one conversion and reports what it produced."""

    progress = pyqtSignal(int, int)
    finished_ok = pyqtSignal(list, str)     # produced paths, destination folder
    failed = pyqtSignal(str)

    def __init__(self, func, *args, **kwargs):
        super().__init__()
        self.func = func
        self.args = args
        self.kwargs = kwargs
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            self.kwargs["progress_callback"] = self.progress.emit
            if "should_cancel" in self.func.__code__.co_varnames:
                self.kwargs["should_cancel"] = lambda: self._cancelled
            result = self.func(*self.args, **self.kwargs)
            paths = result if isinstance(result, list) else [self.args[1]]
            folder = os.path.dirname(paths[0]) if paths else ""
            self.finished_ok.emit(paths, folder)
        except Exception as e:
            self.failed.emit(str(e))


# ---------------------------------------------------------------------------
class DropTray(CardTray):
    """The Convert window's cards: pictures, or a PDF (see ui/card_tray.py).

    The order of the pictures is the page order of the PDF made from them.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ConvertTray")
        self.setIconSize(THUMB)
        self.setGridSize(QSize(THUMB.width() + 56, THUMB.height() + 58))
        self.setSpacing(8)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)

    def wants(self, path):
        return path.lower().endswith(IMAGE_EXTS) or path.lower().endswith(".pdf")


# ---------------------------------------------------------------------------
class ConvertDialog(QDialog):
    """Two directions, one tray, no guesswork."""

    def __init__(self, parent=None, initial_files=None, mode=None):
        super().__init__(parent)
        self.setWindowTitle("Convert PDF and Images")
        self.setMinimumSize(880, 640)
        self.resize(980, 720)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setAcceptDrops(True)

        self._token = 0
        self._thumb_loader = None
        self._worker = None
        self._produced = []

        self._build()
        self.apply_theme()

        # Mode first: add_paths() filters by the active direction, so setting
        # it afterwards would silently reject the very files we were handed.
        if mode == "pdf2img":
            self._set_mode(1)
        elif mode == "img2pdf":
            self._set_mode(0)
        if initial_files:
            self.add_paths(initial_files)

    # ------------------------------------------------------------------ UI
    def _build(self):
        root = shell(self)

        # ---- which way, and the tools ----
        head, tools = area("ToolHead", (20, 8, 12, 8), 2)
        self.btn_img2pdf = Segment("Images  →  PDF")
        self.btn_pdf2img = Segment("PDF  →  Images")
        for i, btn in enumerate((self.btn_img2pdf, self.btn_pdf2img)):
            btn.clicked.connect(lambda _=False, idx=i: self._set_mode(idx))
        way = SegmentRow(self.btn_img2pdf, self.btn_pdf2img)
        way.setFixedWidth(330)
        self._mode_group = way.group
        self.btn_img2pdf.setChecked(True)
        tools.addWidget(way)
        tools.addStretch()
        self.btn_add = tool_button("Add Files", "plus", self.browse_input)
        self.btn_remove = tool_button("Remove", "close", self.remove_selected)
        self.btn_clear = tool_button("Clear All", "trash", self.clear_tray)
        for btn in (self.btn_add, self.btn_remove, self.btn_clear):
            tools.addWidget(btn)
        root.addWidget(head)

        self.lbl_order = QLabel("")
        self.lbl_order.setObjectName("TrayHint")
        self.lbl_order.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.lbl_order)

        # ---- tray ----
        self.tray = DropTray()
        self.tray.files_dropped.connect(self.add_paths)
        # The name of the result follows the first picture.
        self.tray.order_changed.connect(self._suggest_output)
        self.tray.model().rowsInserted.connect(self._refresh_summary)
        self.tray.model().rowsRemoved.connect(self._refresh_summary)
        root.addWidget(self.tray, 1)

        # Said in the middle of the empty tray, where the files go; kept as
        # a label too, hidden, for whatever still asks after it.
        self.hint = QLabel("Drag images or a PDF here  ·  or use Add Files", self)
        self.hint.setObjectName("ConvertHint")
        self.hint.setVisible(False)
        self.tray.set_empty_text(
            "Drag pictures or a PDF here" + chr(10) + "or use Add Files")

        # ---- per-mode options ----
        panel, form = area("ToolForm", (20, 14, 20, 12), 10, across=False)
        self.options = QStackedWidget()
        self.options.addWidget(self._build_img_options())
        self.options.addWidget(self._build_pdf_options())
        self.options.setSizePolicy(QSizePolicy.Policy.Preferred,
                                   QSizePolicy.Policy.Fixed)
        form.addWidget(self.options)

        # ---- destination ----
        self.out_path = QLineEdit()
        self.out_path.setPlaceholderText("Chosen automatically — click to change")
        self.btn_browse_out = QPushButton("Browse...")
        self.btn_browse_out.setProperty("cssClass", "secondary")
        self.btn_browse_out.clicked.connect(self.browse_output)
        form_row(form, "Save to", (self.out_path, 1), self.btn_browse_out,
                 stretch=False)
        self.chk_open_after = QCheckBox("Open the folder when finished")
        self.chk_open_after.setChecked(True)
        form_row(form, "", self.chk_open_after)

        # ---- progress ----
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setTextVisible(True)
        form.addWidget(self.progress)
        self.lbl_status = QLabel("")
        self.lbl_status.setObjectName("ConvertStatus")
        self.lbl_status.setVisible(False)
        form.addWidget(self.lbl_status)
        panel.setProperty("under", "tray")
        root.addWidget(panel)

        # ---- actions ----
        foot, actions = area("ToolFoot")
        self.lbl_summary = QLabel("")
        self.lbl_summary.setObjectName("FootSummary")
        actions.addWidget(self.lbl_summary)
        actions.addStretch()
        self.btn_cancel = QPushButton("Close")
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_convert = QPushButton("Convert")
        self.btn_convert.clicked.connect(self.convert)
        main_buttons(actions, self.btn_cancel, self.btn_convert)
        root.addWidget(foot)
        enter_presses(self.btn_convert, self.tray)

        self._say_order()
        self._refresh_summary()

    def _say_order(self):
        self.lbl_order.setText(
            "One PDF at a time. Each page becomes a picture."
            if self.mode_is_pdf_to_images else
            "Pictures become pages in this order, left to right. "
            "Drag one to move it.")

    def _build_img_options(self):
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        self.combo_img_mode = QComboBox()
        self.combo_img_mode.addItems(["One PDF with all images",
                                      "A separate PDF per image"])
        self.combo_img_mode.currentIndexChanged.connect(self._suggest_output)
        form_row(lay, "Make", (self.combo_img_mode, 1), stretch=False)
        return panel

    def _build_pdf_options(self):
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)

        def name(text):
            label = QLabel(text)
            label.setObjectName("RowName")
            return label

        self.combo_format = QComboBox()
        self.combo_format.addItems(["PNG", "JPG", "WEBP"])
        self.combo_format.setCurrentText("JPG")
        self.combo_quality = QComboBox()
        for key, preset in QUALITY_PRESETS.items():
            self.combo_quality.addItem(preset["label"], key)
        self.combo_quality.setCurrentIndex(
            list(QUALITY_PRESETS).index(DEFAULT_PRESET))
        self.line_pages = QLineEdit()
        self.line_pages.setPlaceholderText("all — or 1,3,5-9")
        self.line_pages.setMaximumWidth(160)
        form_row(lay, "Format", self.combo_format, name("  Quality"),
                 (self.combo_quality, 1), name("  Pages"), self.line_pages,
                 stretch=False)
        return panel

    # ------------------------------------------------------------------
    def _set_mode(self, index):
        self.options.setCurrentIndex(index)
        self.btn_img2pdf.setChecked(index == 0)
        self.btn_pdf2img.setChecked(index == 1)
        self._say_order()
        self._refresh_summary()
        self._suggest_output()

    @property
    def mode_is_pdf_to_images(self):
        return self.options.currentIndex() == 1

    # ------------------------------------------------------------------
    def paths(self):
        return [self.tray.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self.tray.count())]

    def add_paths(self, paths):
        """Add files, filtering to what the current direction can use.

        In the order given: the open dialog hands them over in the order the
        folder shows them, which may be by date. Files dropped from Explorer
        are put in name order before they get here.
        """
        wants_pdf = self.mode_is_pdf_to_images
        jobs = []
        added = 0
        for path in paths:
            if not os.path.isfile(path):
                continue
            is_pdf = path.lower().endswith(".pdf")
            if wants_pdf and not is_pdf:
                continue
            if not wants_pdf and is_pdf:
                continue
            if path in self.paths():
                continue

            self._token += 1
            item = QListWidgetItem(os.path.basename(path))
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setData(Qt.ItemDataRole.UserRole + 1, self._token)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item.setToolTip(path)
            item.setSizeHint(self.tray.gridSize() - QSize(12, 12))
            item.setIcon(make_icon("file", styles.get_current_theme()["TEXT_MUTED"], 48))
            self.tray.addItem(item)
            jobs.append((self._token, path, is_pdf))
            added += 1

            # PDF -> images works on one document at a time.
            if wants_pdf:
                break

        if jobs:
            self._start_thumbs(jobs)
        self._refresh_summary()
        self._suggest_output()
        return added

    def _start_thumbs(self, jobs):
        loader = ThumbLoader(jobs, self)
        loader.ready.connect(self._on_thumb)
        self._thumb_loaders = getattr(self, "_thumb_loaders", [])
        self._thumb_loaders.append(loader)
        loader.start()

    def _on_thumb(self, token, image):
        for i in range(self.tray.count()):
            item = self.tray.item(i)
            if item.data(Qt.ItemDataRole.UserRole + 1) == token:
                item.setIcon(page_icon(QPixmap.fromImage(image)))
                return

    def remove_selected(self):
        for item in self.tray.selectedItems():
            self.tray.takeItem(self.tray.row(item))
        self._refresh_summary()
        self._suggest_output()

    def clear_tray(self):
        self.tray.clear()
        self._refresh_summary()
        self._suggest_output()

    def _refresh_summary(self, *_):
        paths = self.paths()
        self.tray.viewport().update()
        if not paths:
            self.lbl_summary.setText("")
            return
        total = 0
        for p in paths:
            try:
                total += os.path.getsize(p)
            except OSError:
                pass
        noun = "file" if len(paths) == 1 else "files"
        self.lbl_summary.setText(f"{len(paths)} {noun}  ·  {format_file_size(total)}")

    # ------------------------------------------------------------------
    def _suggest_output(self):
        """Fill in a sensible destination so the user rarely has to browse."""
        paths = self.paths()
        if not paths:
            self.out_path.clear()
            return
        first = paths[0]
        folder = os.path.dirname(os.path.abspath(first))
        stem = os.path.splitext(os.path.basename(first))[0]

        if self.mode_is_pdf_to_images:
            suggestion = os.path.join(folder, f"{stem}_images")
        elif self.combo_img_mode.currentIndex() == 1:
            suggestion = os.path.join(folder, f"{stem}_pdfs")
        else:
            extra = f" +{len(paths) - 1}" if len(paths) > 1 else ""
            suggestion = get_unique_filepath(
                os.path.join(folder, f"{stem}{extra}.pdf"))
        self.out_path.setText(suggestion)

    def browse_input(self):
        if self.mode_is_pdf_to_images:
            path, _ = QFileDialog.getOpenFileName(
                self, "Choose a PDF", "", get_pdf_filter())
            files = [path] if path else []
        else:
            files, _ = QFileDialog.getOpenFileNames(
                self, "Choose Images", "", get_supported_image_filter())
        if files:
            self.add_paths(files)

    def browse_output(self):
        current = self.out_path.text().strip()
        start = os.path.dirname(current) if current else ""
        wants_folder = (self.mode_is_pdf_to_images or
                        self.combo_img_mode.currentIndex() == 1)
        if wants_folder:
            path = QFileDialog.getExistingDirectory(self, "Choose the save folder",
                                                    start)
        else:
            path, _ = QFileDialog.getSaveFileName(self, "Save PDF as", current,
                                                  get_pdf_filter())
        if path:
            self.out_path.setText(path)

    # ------------------------------------------------------------------
    def convert(self):
        paths = self.paths()
        if not paths:
            QMessageBox.warning(self, "Nothing to convert",
                                "Add at least one file first.")
            return

        out = self.out_path.text().strip()
        if not out:
            self._suggest_output()
            out = self.out_path.text().strip()
        if not out:
            QMessageBox.warning(self, "Warning", "Please choose where to save.")
            return
        from utils import beside
        out = beside(out, paths[0])

        if self.mode_is_pdf_to_images:
            preset = QUALITY_PRESETS[self.combo_quality.currentData()]
            page_numbers = None
            text = self.line_pages.text().strip()
            if text:
                try:
                    from core import locked
                    with locked.open_pdf(paths[0]) as doc:
                        total = doc.page_count
                    page_numbers = parse_page_range(text, total)
                except Exception as e:
                    QMessageBox.warning(self, "Warning", f"Invalid page range: {e}")
                    return
            self._start(pdf_to_images, paths[0], out,
                        fmt=self.combo_format.currentText().lower(),
                        dpi=preset["dpi"], quality=preset["quality"],
                        page_numbers=page_numbers)
        elif self.combo_img_mode.currentIndex() == 1:
            self._start(images_to_separate_pdfs, paths, out)
        else:
            if not out.lower().endswith(".pdf"):
                out += ".pdf"
                self.out_path.setText(out)
            self._start(images_to_single_pdf, paths, out)

    def _start(self, func, *args, **kwargs):
        self.btn_convert.setEnabled(False)
        self.btn_add.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.progress.setFormat("%p%  —  converting")
        self.lbl_status.setVisible(False)

        self._worker = ConvertWorker(func, *args, **kwargs)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_progress(self, current, total):
        if total > 0:
            self.progress.setMaximum(total)
            self.progress.setValue(current)

    def _on_done(self, produced, folder):
        self._produced = produced
        self.btn_convert.setEnabled(True)
        self.btn_add.setEnabled(True)
        self.progress.setVisible(False)

        count = len(produced)
        noun = "file" if count == 1 else "files"
        self.lbl_status.setText(f"Done — {count} {noun} written to {folder}")
        self.lbl_status.setVisible(True)

        if self.chk_open_after.isChecked() and folder and os.path.isdir(folder):
            self._reveal(folder)
        QTimer.singleShot(1200, self.accept)

    def _on_failed(self, message):
        self.btn_convert.setEnabled(True)
        self.btn_add.setEnabled(True)
        self.progress.setVisible(False)
        QMessageBox.critical(self, "Conversion failed", message)

    @staticmethod
    def _reveal(folder):
        try:
            os.startfile(folder)          # Windows
        except OSError:
            pass    # no file manager, or the folder went away

    # ------------------------------------------------------------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = []
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if p.lower().endswith(IMAGE_EXTS) or p.lower().endswith(".pdf"):
                paths.append(p)
        if paths:
            # Switch direction automatically to match what was dropped.
            if all(p.lower().endswith(".pdf") for p in paths):
                self._set_mode(1)
            elif all(not p.lower().endswith(".pdf") for p in paths):
                self._set_mode(0)
            from utils import in_name_order
            self.add_paths(in_name_order(paths))
            event.acceptProposedAction()

    def apply_theme(self):
        t = styles.get_current_theme()
        self.setStyleSheet(styles.get_main_stylesheet()
                           + styles.get_convert_dialog_stylesheet())
        self.btn_add.setIcon(make_icon("plus", t["TEXT_SECONDARY"], 16))
        self.btn_remove.setIcon(make_icon("close", t["TEXT_SECONDARY"], 16))

    # ------------------------------------------------------------------
    def _stop_threads(self):
        for loader in getattr(self, "_thumb_loaders", []):
            loader.cancel()
            if loader.isRunning():
                loader.wait(2000)
        if self._worker is not None:
            self._worker.cancel()
            if self._worker.isRunning():
                self._worker.wait(4000)

    def reject(self):
        self._stop_threads()
        super().reject()

    def closeEvent(self, event):
        self._stop_threads()
        super().closeEvent(event)

    # Backwards compatibility: main.py used to reach for `list_widget`.
    @property
    def list_widget(self):
        return self.tray
