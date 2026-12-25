# -*- coding: utf-8 -*-
"""
The window that appears between the two halves of a hand-turned job.

One side of every sheet has printed. This says so, draws what to do with the
stack, and waits. Nothing is sent to the printer until the button is pressed.

The one control on it is the order of the second pass, because that is the one
thing about hand-turning that a program cannot work out for itself. It is
answered once for a printer and then remembered.

Design & development: Jaafer Sabah
"""

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout)

import ui.styles as styles
from core import duplex


def stack_picture(theme, width=300, height=150):
    """A stack of paper, an arrow, and the stack turned over.

    Drawn rather than shipped as an image so it follows the theme, and so
    there is no file to lose.
    """
    from ui.icons import screen_scale
    sharp = screen_scale()
    pixmap = QPixmap(round(width * sharp), round(height * sharp))
    pixmap.setDevicePixelRatio(sharp)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    paper = QColor(theme["SURFACE_COLOR"])
    edge = QColor(theme["BORDER_STRONG"])
    accent = QColor(theme["PRIMARY_COLOR"])

    for i in range(4):                          # printed side up, on the left
        painter.setPen(QPen(edge, 1.4))
        painter.setBrush(paper)
        painter.drawRoundedRect(QRectF(18 + i * 3, 34 - i * 3, 78, 96), 4, 4)
    painter.setPen(QPen(accent, 1.6))
    for line in range(4):
        y = 52 + line * 13
        painter.drawLine(38, y, 82, y)

    painter.setPen(QPen(accent, 2.4))           # turning it over
    painter.drawArc(QRectF(112, 44, 76, 62), 30 * 16, 210 * 16)
    painter.setBrush(accent)
    painter.drawPolygon(QPointF(186, 96), QPointF(176, 78), QPointF(196, 80))

    for i in range(4):                          # blank side up, on the right
        painter.setPen(QPen(edge, 1.4))
        painter.setBrush(paper)
        painter.drawRoundedRect(QRectF(204 + i * 3, 34 - i * 3, 78, 96), 4, 4)

    painter.end()
    return pixmap


class TurnPaperDialog(QDialog):
    """Wait while the paper is turned over, then send the other side."""

    def __init__(self, sheets, copies=1, reverse=True, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Two-sided printing")
        self.setModal(True)
        self.setFixedWidth(400)

        theme = styles.get_current_theme()
        self.setStyleSheet(styles.get_print_dialog_stylesheet())

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 20)
        outer.setSpacing(0)

        title = QLabel("Now turn the paper over")
        title.setObjectName("SectionTitle")
        title.setStyleSheet("font-size: 17px; font-weight: 700;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(title)
        outer.addSpacing(14)

        picture = QLabel()
        picture.setPixmap(stack_picture(theme))
        picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(picture)
        outer.addSpacing(12)

        self.lbl_said = QLabel(
            "%s\n\nTake the stack out, turn it over without changing the "
            "order, and put it back in the tray."
            % duplex.describe_pass(sheets, copies))
        self.lbl_said.setWordWrap(True)
        self.lbl_said.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_said.setStyleSheet(
            "font-size: 13px; color: %s;" % theme["TEXT_SECONDARY"])
        outer.addWidget(self.lbl_said)
        outer.addSpacing(14)

        # The one thing no program can know for a given printer.
        self.chk_reverse = QCheckBox("Send the other side in reverse order")
        self.chk_reverse.setChecked(reverse)
        self.chk_reverse.setToolTip(
            "Most printers need this. If the backs come out on the wrong "
            "sheets, turn it off and print again; the choice is remembered "
            "for this printer.")
        outer.addWidget(self.chk_reverse, 0, Qt.AlignmentFlag.AlignCenter)
        outer.addSpacing(16)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.btn_stop = QPushButton("Stop here")
        self.btn_stop.setMinimumHeight(38)
        self.btn_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_stop.clicked.connect(self.reject)
        footer.addWidget(self.btn_stop)

        self.btn_go = QPushButton("Print the other side")
        self.btn_go.setObjectName("PrintButton")
        self.btn_go.setMinimumHeight(38)
        self.btn_go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_go.setStyleSheet(
            "QPushButton { background-color: %s; color: #FFFFFF; border: none;"
            " border-radius: 10px; font-weight: 600; padding: 0 16px; }"
            "QPushButton:hover { background-color: %s; }"
            % (theme["PRIMARY_FILL"], theme["PRIMARY_FILL_HOVER"]))
        self.btn_go.setDefault(True)
        self.btn_go.clicked.connect(self.accept)
        footer.addWidget(self.btn_go, 1)
        outer.addLayout(footer)

    @property
    def reverse(self) -> bool:
        """Whether the second pass should be sent back to front."""
        return self.chk_reverse.isChecked()
