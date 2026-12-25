# -*- coding: utf-8 -*-
"""
The job price, in a window of its own.

The two rate switches used to sit in the header beside the page counter, which
crowded a strip meant for the document. They live here instead, behind a single
button.

The price fills the top of the window and is meant to be read from across the
room; everything that explains it sits quietly underneath. The file names are
in the tooltip of the Files row rather than a list of their own, so the window
stays the same height however many documents are open.

It is not modal. It stays open while work goes on and refreshes itself whenever
the documents change, so the price on screen is never stale.

Design & development: Jaafer Sabah
"""

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel,
    QPushButton, QVBoxLayout, QWidget,
)

import ui.styles as styles
from core import pricing
from ui.icons import make_icon
from ui.segments import Segment, SegmentRow

MAX_LISTED_FILES = 12


class HeaderPriceButton(QFrame):
    """The header control: pages on the left, price on the right.

    A QPushButton was the obvious choice, but it takes its size from its own
    text and ignores a child layout, so the two halves collapsed to nothing.
    A frame lays them out correctly and only needs the click adding back.
    """

    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PriceButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton
                and self.rect().contains(event.pos())):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class PriceDialog(QDialog):
    """Small, non-modal window showing what the open documents would cost."""

    def __init__(self, window, parent=None):
        super().__init__(parent or window)
        self.window = window

        self.setWindowTitle("Job price")
        self.setModal(False)
        self.setFixedWidth(340)
        self.setStyleSheet(styles.get_price_dialog_stylesheet())

        accent = styles.get_current_theme()["PRIMARY_COLOR"]

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---------------------------------------------------- the answer, big
        banner = QWidget()
        banner.setObjectName("PriceBanner")
        band = QVBoxLayout(banner)
        band.setContentsMargins(20, 20, 20, 18)
        band.setSpacing(0)

        caption = QLabel("TOTAL")
        caption.setObjectName("PriceBannerCaption")
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        band.addWidget(caption)

        self.lbl_amount = QLabel("0")
        self.lbl_amount.setObjectName("PriceAmount")
        self.lbl_amount.setAlignment(Qt.AlignmentFlag.AlignCenter)
        band.addWidget(self.lbl_amount)

        self.lbl_currency = QLabel(pricing.CURRENCY)
        self.lbl_currency.setObjectName("PriceCurrency")
        self.lbl_currency.setAlignment(Qt.AlignmentFlag.AlignCenter)
        band.addWidget(self.lbl_currency)

        outer.addWidget(banner)

        # ------------------------------------------------ the quiet half
        body = QVBoxLayout()
        body.setContentsMargins(20, 16, 20, 8)
        body.setSpacing(0)
        outer.addLayout(body)

        self.lbl_files = QLabel("0")
        self.lbl_pages = QLabel("0")
        self.lbl_formula = QLabel("")
        self.lbl_formula.setObjectName("PriceFormula")

        self.row_files = self._row("Files", self.lbl_files, body, rule=True)
        self.row_pages = self._row("Pages", self.lbl_pages, body, rule=True)
        self.row_sum = self._row("Sum", self.lbl_formula, body, rule=False)

        self.lbl_rate = QLabel("")
        self.lbl_rate.setObjectName("PriceRate")
        self.lbl_rate.setAlignment(Qt.AlignmentFlag.AlignRight |
                                   Qt.AlignmentFlag.AlignVCenter)
        self.lbl_rate.setWordWrap(True)
        body.addWidget(self.lbl_rate)
        body.addSpacing(14)

        # ---------------------------------------------------- the two switches
        self.mode_buttons, mode_row = self._segmented(
            pricing.MODES, pricing.MODE_LABELS, self.window.set_price_mode)
        body.addWidget(mode_row)
        body.addSpacing(8)

        self.sides_buttons, sides_row = self._segmented(
            pricing.SIDES, pricing.SIDES_LABELS, self.window.set_sides_mode)
        body.addWidget(sides_row)

        # ---------------------------------------------------------- the footer
        footer = QHBoxLayout()
        footer.setContentsMargins(20, 14, 20, 18)
        footer.setSpacing(8)
        self.btn_copy = QPushButton("  Copy")
        self.btn_copy.setIcon(make_icon("copy", accent, 14))
        self.btn_copy.setMinimumHeight(38)
        self.btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy.clicked.connect(self._copy)
        footer.addWidget(self.btn_copy)
        self.btn_close = QPushButton("Close")
        self.btn_close.setObjectName("PriceClose")
        self.btn_close.setMinimumHeight(38)
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.clicked.connect(self.close)
        footer.addWidget(self.btn_close)
        outer.addLayout(footer)

        self.refresh()

    # ------------------------------------------------------------------
    @staticmethod
    def _row(name, value_label, parent_layout, rule=True):
        """One quiet line: what it is on the left, what it says on the right."""
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 6, 0, 6)
        layout.setSpacing(10)
        title = QLabel(name)
        title.setObjectName("PriceRowName")
        layout.addWidget(title)
        layout.addStretch()
        value_label.setObjectName(value_label.objectName() or "PriceRowValue")
        layout.addWidget(value_label)
        parent_layout.addWidget(row)
        if rule:
            line = QFrame()
            line.setObjectName("PriceRule")
            line.setFrameShape(QFrame.Shape.HLine)
            line.setFixedHeight(1)
            parent_layout.addWidget(line)
        return row

    def _segmented(self, keys, labels, on_click):
        """One bar in two parts, one of which is always the chosen one."""
        buttons = {}
        for key in keys:
            button = Segment(labels[key])
            button.clicked.connect(lambda _=False, k=key: on_click(k))
            buttons[key] = button
        return buttons, SegmentRow(*buttons.values())

    # ------------------------------------------------------------------
    def amount_text(self) -> str:
        """The figure as it would be written down, currency and all."""
        return "%s %s" % (self.lbl_amount.text(), self.lbl_currency.text())

    def refresh(self):
        """Redraw everything from the window's current documents."""
        window = self.window
        pages = window.total_page_count()
        mode = window.price_mode
        sides = window.sides_mode
        files = window.open_documents_summary()

        for key, button in self.mode_buttons.items():
            button.setChecked(key == mode)
        for key, button in self.sides_buttons.items():
            button.setChecked(key == sides)

        amount = pricing.price_for(pages, mode, sides)
        self.lbl_amount.setText("{:,}".format(amount))
        self.lbl_currency.setText(pricing.CURRENCY)

        self.lbl_files.setText("{:,}".format(len(files)))
        self.lbl_pages.setText("{:,}".format(pages))
        self.row_files.setToolTip(self._file_tooltip(files))

        if not pages:
            self.lbl_formula.setText("—")
            self.lbl_rate.setText("No document is open")
            return

        divisor = pricing.divisor_for(pages, mode)
        rate = pricing.rate_for(mode)
        sum_text = "%d ÷ %d × %d" % (pages, divisor, rate)
        if pricing.multiplier_for(sides) == 2:
            sum_text += " × 2"
        self.lbl_formula.setText(sum_text)

        notes = []
        if pricing.is_bulk(pages, mode):
            notes.append("Bulk rate, %d pages or more"
                         % pricing.COLOR_BULK_THRESHOLD)
        elif mode == pricing.MODE_COLOR:
            short = pricing.COLOR_BULK_THRESHOLD - pages
            notes.append("%d more %s reaches the bulk rate"
                         % (short, "page" if short == 1 else "pages"))
        if pricing.multiplier_for(sides) == 2:
            notes.append("one side only, so twice the paper")
        self.lbl_rate.setText("  ·  ".join(notes))

    @staticmethod
    def _file_tooltip(files):
        """The names belong here rather than on screen: the window stays short.

        A long list would push the price off the top of a small window, which
        is the one thing this design is built around.
        """
        if not files:
            return "Nothing is open"
        lines = []
        for name, count in files[:MAX_LISTED_FILES]:
            lines.append("%s  —  %d %s"
                         % (name, count, "page" if count == 1 else "pages"))
        hidden = len(files) - MAX_LISTED_FILES
        if hidden > 0:
            lines.append("and %d more" % hidden)
        return chr(10).join(lines)

    # ------------------------------------------------------------------
    def _copy(self):
        QApplication.clipboard().setText(self.amount_text())
        self.btn_copy.setText("  Copied")
        QTimer.singleShot(1200, lambda: self.btn_copy.setText("  Copy"))

    def closeEvent(self, event):
        # The window keeps no state of its own, so the only thing to undo is
        # the reference the main window holds while it is open.
        if getattr(self.window, "price_dialog", None) is self:
            self.window.price_dialog = None
        super().closeEvent(event)
