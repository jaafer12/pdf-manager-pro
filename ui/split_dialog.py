# -*- coding: utf-8 -*-
"""
Split one PDF into several.

It used to be a bold "File: name (6 pages)" line over a large empty space, two
small radio buttons and a blank folder box, and said how many files it would
make only after making them. It now shows the file, offers the two ways as
cards, says before anything is written how many files will come out, and
starts with a folder already chosen beside the original.

Design & development: Jaafer Sabah
"""

import os

from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                             QLineEdit, QFileDialog, QProgressBar,
                             QMessageBox, QButtonGroup)
from PyQt6.QtCore import Qt, QThread, pyqtSignal

from core.pdf_operations import split_pdf
from utils import parse_page_range
from ui.styles import get_tool_dialog_stylesheet
from ui.tool_parts import (area, choice_card, field_label, file_card,
                           enter_presses, main_buttons, set_summary, shell)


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
            if 'progress_callback' not in self.kwargs:
                self.kwargs['progress_callback'] = self.progress.emit
            result = self.func(*self.args, **self.kwargs)
            count = len(result) if isinstance(result, list) else 1
            self.finished.emit(True, f'Split into {count} files.')
        except Exception as e:
            self.finished.emit(False, str(e))


def planned_files(pdf_path, total_pages, ranges=None):
    """The names split_pdf will write, in order; raises ValueError on a bad range.

    Worked out here so the window can say how many files there will be and
    warn before any of them replaces one already in the folder.
    """
    stem = os.path.splitext(os.path.basename(pdf_path))[0]
    if ranges is None:
        return ["%s_page_%d.pdf" % (stem, i + 1) for i in range(total_pages)]
    parts = [part.strip() for part in ranges.split(",") if part.strip()]
    if not parts:
        raise ValueError("Type the page ranges, such as 1-3, 4-6")
    for part in parts:
        parse_page_range(part, total_pages)
    return ["%s_part_%d.pdf" % (stem, i + 1) for i in range(len(parts))]


class SplitDialog(QDialog):
    def __init__(self, pdf_path: str, total_pages: int, parent=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.total_pages = total_pages

        self.setWindowTitle('Split PDF')
        self.setMinimumWidth(520)
        self.resize(580, 0)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setStyleSheet(get_tool_dialog_stylesheet())

        self.init_ui()
        self._update_summary()

    def init_ui(self):
        root = shell(self)
        panel, layout = area("ToolForm", (24, 22, 24, 20), 10, across=False)
        root.addWidget(panel, 1)

        layout.addWidget(file_card(self.pdf_path, self.total_pages))
        layout.addSpacing(6)

        layout.addWidget(field_label("How to split"))
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.radio_each = choice_card("Every page", "One file for each page")
        self.radio_range = choice_card("By page ranges", "e.g. 1-3, 4-6, 7-10")
        self.radio_each.setChecked(True)
        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)
        self.btn_group.addButton(self.radio_each)
        self.btn_group.addButton(self.radio_range)
        cards.addWidget(self.radio_each, 1)
        cards.addWidget(self.radio_range, 1)
        layout.addLayout(cards)

        self.range_input = QLineEdit()
        self.range_input.setPlaceholderText(
            'Each range becomes one file, e.g. 1-3, 4-6, 7-10')
        self.range_input.setVisible(False)
        layout.addWidget(self.range_input)

        self.summary = QLabel()
        self.summary.setObjectName("ToolSummary")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        layout.addSpacing(6)
        layout.addWidget(field_label("Save to"))
        out_layout = QHBoxLayout()
        out_layout.setSpacing(8)
        self.out_path = QLineEdit()
        self.out_path.setPlaceholderText('Save folder...')
        folder = os.path.dirname(os.path.abspath(self.pdf_path))
        stem = os.path.splitext(os.path.basename(self.pdf_path))[0]
        self.out_path.setText(os.path.join(folder, stem + " (split)"))
        self.btn_browse = QPushButton('Browse')
        self.btn_browse.setProperty("cssClass", "secondary")
        out_layout.addWidget(self.out_path, 1)
        out_layout.addWidget(self.btn_browse)
        layout.addLayout(out_layout)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        foot, bottom_layout = area("ToolFoot")
        self.btn_cancel = QPushButton('Cancel')
        self.btn_split = QPushButton('Split')
        bottom_layout.addStretch()
        main_buttons(bottom_layout, self.btn_cancel, self.btn_split)
        root.addWidget(foot)
        enter_presses(self.btn_split)

        # Connections
        self.radio_range.toggled.connect(self._on_mode_changed)
        self.range_input.textChanged.connect(lambda _t: self._update_summary())
        self.btn_browse.clicked.connect(self.browse_output)
        self.btn_split.clicked.connect(self.split_file)
        self.btn_cancel.clicked.connect(self.reject)

    # ------------------------------------------------------------------
    def _on_mode_changed(self, by_ranges):
        self.range_input.setVisible(by_ranges)
        if by_ranges:
            self.range_input.setFocus()
        self._update_summary()
        self.adjustSize()

    def _plan(self):
        """(file names, None) or (None, why not)."""
        ranges = self.range_input.text() if self.radio_range.isChecked() else None
        try:
            return planned_files(self.pdf_path, self.total_pages, ranges), None
        except ValueError as e:
            return None, str(e)

    def _update_summary(self):
        names, problem = self._plan()
        if names is None:
            set_summary(self.summary, problem, ok=False)
            self.btn_split.setText("Split")
            self.btn_split.setEnabled(False)
            return
        count = len(names)
        word = "file" if count == 1 else "files"
        if count > 2:
            shown = "%s … %s" % (names[0], names[-1])
        else:
            shown = ", ".join(names)
        set_summary(self.summary, "%d %s will be created:  %s"
                    % (count, word, shown), ok=True)
        self.btn_split.setText("Split into %d %s" % (count, word))
        self.btn_split.setEnabled(True)

    def browse_output(self):
        start = self.out_path.text().strip() or os.path.dirname(self.pdf_path)
        dir_path = QFileDialog.getExistingDirectory(
            self, 'Select Save Folder', start)
        if dir_path:
            self.out_path.setText(dir_path)

    def split_file(self):
        from utils import beside
        out_dir = beside(self.out_path.text(), self.pdf_path)
        if not out_dir:
            QMessageBox.warning(self, 'Warning', 'Please specify a save folder.')
            return
        names, problem = self._plan()
        if names is None:
            QMessageBox.warning(self, 'Error', f'Invalid range: {problem}')
            return

        existing = [n for n in names if os.path.exists(os.path.join(out_dir, n))]
        if existing:
            reply = QMessageBox.question(
                self, 'Replace files?',
                "%d of the files already exist in this folder and would be "
                "replaced, starting with %s.\n\nReplace them?"
                % (len(existing), existing[0]),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                return

        ranges = None
        mode = 'each'
        if self.radio_range.isChecked():
            mode = 'range'
            # Without the empty pieces a stray comma leaves behind, which
            # split_pdf would otherwise stop on.
            ranges = ", ".join(p.strip() for p in self.range_input.text().split(",")
                               if p.strip())

        self.btn_split.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        self._out_dir = out_dir
        self.worker = Worker(split_pdf, self.pdf_path, out_dir, mode=mode, ranges=ranges)
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.on_split_finished)
        self.worker.start()

    def update_progress(self, current, total):
        if total > 0:
            self.progress_bar.setMaximum(total)
            self.progress_bar.setValue(current)

    def on_split_finished(self, success, msg):
        self.btn_split.setEnabled(True)
        self.progress_bar.setVisible(False)

        if success:
            box = QMessageBox(QMessageBox.Icon.Information, 'Success', msg,
                              QMessageBox.StandardButton.Ok, self)
            show = box.addButton('Open Folder', QMessageBox.ButtonRole.ActionRole)
            box.exec()
            if box.clickedButton() is show:
                try:
                    os.startfile(self._out_dir)
                except OSError as e:
                    from core import crash_guard
                    crash_guard.note("opening the split folder", e)
            self.accept()
        else:
            QMessageBox.critical(self, 'Error', f'An error occurred while splitting the file:\n{msg}')

    def reject(self):
        self._wait_for_threads()
        super().reject()

    def closeEvent(self, event):
        self._wait_for_threads()
        super().closeEvent(event)

    def _wait_for_threads(self):
        if hasattr(self, 'worker') and self.worker and self.worker.isRunning():
            if hasattr(self.worker, 'cancel'):
                self.worker.cancel()
            self.worker.wait()
