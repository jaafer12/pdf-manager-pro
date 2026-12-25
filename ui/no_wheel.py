# -*- coding: utf-8 -*-
"""
Stop the mouse wheel from changing settings it happens to be hovering over.

A QComboBox or QSpinBox inside a scrolling panel accepts wheel events even
without focus, so scrolling down the print settings would silently change the
paper size, the page subset or the copy count on the way past. The value that
comes out of the printer then has nothing to do with what the user chose.

The wheel is handed to the scrolling panel instead, which is what the user was
asking for by turning it, and the control is only ever changed by clicking it.

Design & development: Jaafer Sabah
"""

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtWidgets import (
    QAbstractSpinBox, QApplication, QComboBox, QScrollArea, QSlider,
)

# Widgets that answer the wheel by changing their value.
VALUE_WIDGETS = (QComboBox, QAbstractSpinBox, QSlider)


class NoWheelFilter(QObject):
    """Redirects wheel events from value widgets to a scroll area."""

    def __init__(self, scroll_area: QScrollArea = None, parent=None):
        super().__init__(parent)
        self._scroll_area = scroll_area

    def eventFilter(self, obj, event):
        if event.type() != QEvent.Type.Wheel:
            return False
        if not isinstance(obj, VALUE_WIDGETS):
            return False

        # Pass the turn on to the panel so the list still scrolls under the
        # cursor; without this the wheel would do nothing at all here.
        if self._scroll_area is not None:
            viewport = self._scroll_area.viewport()
            if viewport is not None:
                QApplication.sendEvent(viewport, event)
        return True          # never let the control see it


def protect(root, scroll_area: QScrollArea = None) -> NoWheelFilter:
    """Guard every value widget under `root`, and keep the filter alive.

    The filter is parented to `root` so it lives exactly as long as the
    widgets it watches.
    """
    guard = NoWheelFilter(scroll_area, root)
    for widget in root.findChildren(QObject):
        if isinstance(widget, VALUE_WIDGETS):
            widget.installEventFilter(guard)
            # Wheel aside, these should not take focus from a passing click
            # either; they are reached deliberately or not at all.
            widget.setFocusPolicy(widget.focusPolicy())
    return guard
