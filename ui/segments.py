# -*- coding: utf-8 -*-
"""
One choice out of a few, shown side by side with the chosen one lit.

The print window asked most of its questions with round buttons and lists,
each set laid out its own way. These are still radio buttons -- the arrow
keys, the exclusive groups and every caller that reads isChecked() work as
they did -- drawn as the parts of a single bar.

Design & development: Jaafer Sabah
"""

from PyQt6.QtCore import Qt, QRectF, QSize
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import (QButtonGroup, QHBoxLayout, QRadioButton,
                             QSizePolicy, QWidget)

from ui.theme import get_current_theme


class Segment(QRadioButton):
    """One part of the bar. The whole of it can be pressed, not just a dot."""

    PADDING = 9

    def __init__(self, text, parent=None, fill=None):
        """`fill` names a theme colour the part is filled with when chosen,
        for the one answer that must not be missed."""
        super().__init__(text, parent)
        self._fill = fill
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._partner = None
        self._by_keyboard = False

    def set_partner(self, other):
        """For a yes/no pair: turning this one off turns the other one on.

        A button in an exclusive group cannot be switched off by itself, so
        setChecked(False) on the chosen one would quietly do nothing.
        """
        self._partner = other

    def setChecked(self, on):
        if not on and self._partner is not None and self.isChecked():
            self._partner.setChecked(True)
            return
        super().setChecked(on)

    # ------------------------------------------------------------------
    def _font(self):
        font = QFont(self.font())
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        return font

    def _words(self):
        """The text as read: '&&' is how a button writes a plain '&'."""
        return self.text().replace("&&", "&")

    def sizeHint(self):
        width = QFontMetrics(self._font()).horizontalAdvance(self._words())
        return QSize(width + 2 * self.PADDING, 30)

    def minimumSizeHint(self):
        return self.sizeHint()

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def focusInEvent(self, event):
        self._by_keyboard = event.reason() in (
            Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(event)

    def keyPressEvent(self, event):
        self._by_keyboard = True
        super().keyPressEvent(event)

    def paintEvent(self, _event):
        t = get_current_theme()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        if self.isChecked():
            line, inside, colour = (
                (t[self._fill], t[self._fill], "#FFFFFF") if self._fill
                else (t["PRIMARY_COLOR"], t["PRIMARY_LIGHT"], t["PRIMARY_COLOR"]))
            painter.setPen(QPen(QColor(line), 1.5))
            painter.setBrush(QColor(inside))
            painter.drawRoundedRect(box, 6, 6)
            if not self.isEnabled():
                colour = t["TEXT_MUTED"]
        else:
            if self.underMouse() and self.isEnabled():
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(t["BORDER_COLOR"]))
                painter.drawRoundedRect(box, 6, 6)
            colour = t["TEXT_SECONDARY"] if self.isEnabled() else t["TEXT_MUTED"]
        if self.hasFocus() and self._by_keyboard:
            painter.setPen(QPen(QColor(t["PRIMARY_COLOR"]), 1,
                                Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box.adjusted(3, 3, -3, -3), 4, 4)
        painter.setFont(self._font())
        painter.setPen(QColor(colour))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                         self._words())
        painter.end()


class SegmentRow(QWidget):
    """The bar the parts sit in, and the group that keeps them exclusive."""

    HEIGHT = 36

    def __init__(self, *segments, parent=None):
        super().__init__(parent)
        self.setFixedHeight(self.HEIGHT)
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for segment in segments:
            self.group.addButton(segment)
            # Equal shares, so the bars line up down the window. A word too
            # long for its share still gets the room it needs.
            row.addWidget(segment, 1)

    def paintEvent(self, _event):
        t = get_current_theme()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(t["BORDER_COLOR"]), 1))
        painter.setBrush(QColor(t["BG_DARK"]))
        painter.drawRoundedRect(
            QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        painter.end()
