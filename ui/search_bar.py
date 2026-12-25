# -*- coding: utf-8 -*-
"""
Find bar for the document viewer (Ctrl+F).

Sits above the page view, searches on a worker thread, and lets the user step
through matches with Enter / Shift+Enter or F3 / Shift+F3.

Design & development: Jaafer Sabah
"""

from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QLineEdit, QPushButton, QLabel, QCheckBox,
)
from PyQt6.QtCore import Qt, pyqtSignal, QSize, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut

from ui import styles
from ui.icons import make_icon


class SearchBar(QWidget):
    """Find-in-document strip."""

    # page, rect, highlight-all rects for that page
    hit_selected = pyqtSignal(int, object)
    highlights_changed = pyqtSignal(dict)   # {page: [rect, ...]}
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SearchBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(46)

        self._worker = None
        self._hits = []
        self._by_page = {}
        self._index = -1
        self._doc_path = None
        self._password = None

        self._build()
        self.apply_theme()
        self.setVisible(False)

        # Re-run shortly after typing stops rather than on every keystroke.
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(300)
        self._debounce.timeout.connect(self.run_search)

    # ------------------------------------------------------------------
    def _build(self):
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 7, 12, 7)
        lay.setSpacing(8)

        self.icon = QLabel()
        self.icon.setFixedSize(18, 18)
        lay.addWidget(self.icon)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Find in document...")
        self.input.setMinimumWidth(240)
        self.input.setMaximumWidth(360)
        self.input.textChanged.connect(self._on_text_changed)
        self.input.returnPressed.connect(self.next_hit)
        lay.addWidget(self.input)

        self.btn_prev = QPushButton()
        self.btn_prev.setProperty("cssClass", "ghost")
        self.btn_prev.setFixedSize(28, 28)
        self.btn_prev.setIconSize(QSize(15, 15))
        self.btn_prev.setToolTip("Previous match  (Shift+Enter)")
        self.btn_prev.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_prev.clicked.connect(self.prev_hit)
        lay.addWidget(self.btn_prev)

        self.btn_next = QPushButton()
        self.btn_next.setProperty("cssClass", "ghost")
        self.btn_next.setFixedSize(28, 28)
        self.btn_next.setIconSize(QSize(15, 15))
        self.btn_next.setToolTip("Next match  (Enter)")
        self.btn_next.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_next.clicked.connect(self.next_hit)
        lay.addWidget(self.btn_next)

        self.lbl_count = QLabel("")
        self.lbl_count.setObjectName("SearchCount")
        self.lbl_count.setMinimumWidth(96)
        lay.addWidget(self.lbl_count)

        self.chk_case = QCheckBox("Match case")
        self.chk_case.toggled.connect(self.run_search)
        lay.addWidget(self.chk_case)

        lay.addStretch()

        self.btn_close = QPushButton()
        self.btn_close.setProperty("cssClass", "ghost")
        self.btn_close.setFixedSize(28, 28)
        self.btn_close.setIconSize(QSize(15, 15))
        self.btn_close.setToolTip("Close  (Esc)")
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.clicked.connect(self.close_bar)
        lay.addWidget(self.btn_close)

        QShortcut(QKeySequence("Esc"), self, activated=self.close_bar)
        # F3 and Shift+F3 belong to the window's Find Next / Find Previous,
        # which already step through these results. Bound here as well, the
        # two claimed the same key while the bar was open -- Qt reported
        # "Ambiguous shortcut overload: F3" and ran neither, so F3 did nothing
        # at exactly the moment it was wanted.
        QShortcut(QKeySequence("Shift+Return"), self.input, activated=self.prev_hit)

    # ------------------------------------------------------------------
    def set_document(self, filepath, password=None, snapshot=None):
        self._doc_path = filepath
        self._password = password
        # Returns the document's current bytes when it has unsaved changes,
        # None when the file on disk is already what is on screen.
        self._snapshot = snapshot
        self.clear_results()

    def follow_file(self, filepath):
        """The document has been saved under another name."""
        self._doc_path = filepath

    def open_bar(self):
        self.setVisible(True)
        self.input.setFocus()
        self.input.selectAll()
        if self.input.text().strip():
            self.run_search()

    def close_bar(self):
        self._stop_worker()
        self.setVisible(False)
        self.clear_results()
        self.closed.emit()

    def clear_results(self):
        self._hits = []
        self._by_page = {}
        self._index = -1
        self.lbl_count.setText("")
        self.highlights_changed.emit({})
        self._update_buttons()

    # ------------------------------------------------------------------
    def _on_text_changed(self, _text):
        self._debounce.start()

    def _stop_worker(self):
        if self._worker is not None:
            self._worker.cancel()
            if self._worker.isRunning():
                self._worker.wait(2000)
            self._worker = None

    def run_search(self):
        term = self.input.text().strip()
        self._stop_worker()
        self.clear_results()

        if not term or not self._doc_path:
            return

        from core.search import SearchWorker
        self.lbl_count.setText("Searching...")
        data = None
        snapshot = getattr(self, "_snapshot", None)
        if snapshot is not None:
            try:
                data = snapshot()
            except Exception as e:
                from core import crash_guard
                crash_guard.note("taking a copy of the document to search", e)
        self._worker = SearchWorker(
            self._doc_path, term,
            match_case=self.chk_case.isChecked(),
            password=self._password, parent=self, data=data,
        )
        self._worker.hit_found.connect(self._on_hit)
        self._worker.finished_search.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_hit(self, hit):
        self._hits.append(hit)
        self._by_page.setdefault(hit.page, []).append(hit.rect)
        # Jump to the first hit as soon as it arrives.
        if self._index == -1:
            self._index = 0
            self._emit_current()
        self.lbl_count.setText(f"{self._index + 1} of {len(self._hits)}")
        self._update_buttons()

    def _on_failed(self, message):
        self.lbl_count.setText("Search failed")
        self.setToolTip(message)

    def _on_finished(self, total):
        if total == 0:
            self.lbl_count.setText("No results")
        else:
            self.lbl_count.setText(f"{self._index + 1} of {total}")
        self.highlights_changed.emit(dict(self._by_page))
        self._update_buttons()

    # ------------------------------------------------------------------
    def next_hit(self):
        if not self._hits:
            return
        self._index = (self._index + 1) % len(self._hits)
        self._emit_current()

    def prev_hit(self):
        if not self._hits:
            return
        self._index = (self._index - 1) % len(self._hits)
        self._emit_current()

    def _emit_current(self):
        hit = self._hits[self._index]
        self.lbl_count.setText(f"{self._index + 1} of {len(self._hits)}")
        self.hit_selected.emit(hit.page, hit.rect)

    def _update_buttons(self):
        has = len(self._hits) > 1
        self.btn_prev.setEnabled(has)
        self.btn_next.setEnabled(has)

    # ------------------------------------------------------------------
    def apply_theme(self):
        t = styles.get_current_theme()
        self.setStyleSheet(styles.get_search_bar_stylesheet())
        self.icon.setPixmap(make_icon("search", t["TEXT_SECONDARY"], 18)
                            .pixmap(QSize(18, 18)))
        c = t["TEXT_SECONDARY"]
        self.btn_prev.setIcon(make_icon("chevron_left", c, 15))
        self.btn_next.setIcon(make_icon("chevron", c, 15))
        self.btn_close.setIcon(make_icon("close", c, 15))

    def closeEvent(self, event):
        self._stop_worker()
        super().closeEvent(event)
