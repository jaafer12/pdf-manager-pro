# -*- coding: utf-8 -*-
"""
Pieces the tool windows are built from: the strip of tools at the top, the
form, the bar at the bottom with the main button, the card naming the file
being worked on, choice cards and field labels.

Every tool window is the same three flat areas as the print window: what you
can do, what you are doing it to, and the button that does it.

Design & development: Jaafer Sabah
"""

import os

from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QVBoxLayout, QLabel,
                             QPushButton)
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QImage, QPixmap

from utils import format_file_size


def render_page(pdf_path, index=0, width=200):
    """One page of a file as a picture this many pixels wide; None if not."""
    try:
        import fitz
        from core import locked
        doc = locked.open_pdf(pdf_path)     # with the password it was opened with
        try:
            if not 0 <= index < len(doc):
                return None
            page = doc[index]
            zoom = width / max(1.0, page.rect.width)
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            return QImage(pix.samples, pix.width, pix.height, pix.stride,
                          QImage.Format.Format_RGB888).copy()
        finally:
            doc.close()
    except Exception as e:
        from core import crash_guard
        crash_guard.note("drawing page %d of %r" % (index + 1, pdf_path), e)
        return None


LABEL_WIDTH = 82


def area(name, margins=(20, 12, 20, 12), spacing=8, across=True):
    """A flat strip of the window and its layout. The names are ToolHead,
    ToolForm and ToolFoot; the style sheet draws the line between them."""
    frame = QFrame()
    frame.setObjectName(name)
    row = (QHBoxLayout if across else QVBoxLayout)(frame)
    row.setContentsMargins(*margins)
    row.setSpacing(spacing)
    return frame, row


def shell(dialog):
    """The window's own layout: the strips meet edge to edge."""
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    return layout


def tool_button(text, glyph, slot, tip=None, danger=False):
    """A quiet button of the top strip: an icon and a word."""
    from ui.icons import make_icon
    from ui.theme import get_current_theme
    button = QPushButton(" " + text)
    button.setProperty("cssClass", "toolDanger" if danger else "tool")
    button.setProperty("iconName", glyph)
    button.setIcon(make_icon(glyph, get_current_theme()[
        "DANGER" if danger else "TEXT_SECONDARY"], 16))
    button.setIconSize(QSize(16, 16))
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(slot)
    if tip:
        button.setToolTip(tip)
    return button


def enter_presses(button, first=None):
    """Make Enter press this button, and start with the focus on first.

    Called once the button is in its window: Qt quietly ignores a default
    chosen before that, and takes the first button it finds instead, so Enter
    pressed Add Files or Move Left.
    """
    button.setDefault(False)
    button.setDefault(True)
    (first or button).setFocus()


def main_buttons(row, cancel, go):
    """Cancel, then the main button in the corner, as in every window."""
    cancel.setMinimumSize(96, 40)
    cancel.setCursor(Qt.CursorShape.PointingHandCursor)
    go.setProperty("cssClass", "primary")
    go.setMinimumSize(140, 40)
    go.setCursor(Qt.CursorShape.PointingHandCursor)
    row.addWidget(cancel)
    row.addWidget(go)


def form_row(layout, text, *widgets, stretch=True):
    """A name on the left and what answers it on the right."""
    row = QHBoxLayout()
    row.setSpacing(8)
    name = QLabel(text)
    name.setObjectName("RowName")
    name.setFixedWidth(LABEL_WIDTH)
    row.addWidget(name)
    for widget in widgets:
        if isinstance(widget, tuple):
            row.addWidget(widget[0], widget[1])
        else:
            row.addWidget(widget)
    if stretch:
        row.addStretch()
    layout.addLayout(row)
    return row


def field_label(text):
    label = QLabel(text)
    label.setObjectName("FieldLabel")
    return label


def file_card(pdf_path, total_pages):
    """The file this window works on: its first page, name, pages and size."""
    card = QFrame()
    card.setObjectName("FileCard")
    row = QHBoxLayout(card)
    row.setContentsMargins(12, 10, 14, 10)
    row.setSpacing(12)

    thumb = QLabel()
    thumb.setObjectName("FileThumb")
    thumb.setFixedSize(42, 56)
    thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
    from ui.icons import screen_scale
    sharp = screen_scale()
    image = render_page(pdf_path, 0, round(40 * sharp))
    if image is not None:
        picture = QPixmap.fromImage(image).scaled(
            round(40 * sharp), round(54 * sharp),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        picture.setDevicePixelRatio(sharp)
        thumb.setPixmap(picture)
    row.addWidget(thumb)

    text = QVBoxLayout()
    text.setSpacing(1)
    name = QLabel(os.path.basename(pdf_path))
    name.setObjectName("FileName")
    text.addWidget(name)
    parts = []
    if total_pages:                 # not known for a file still locked
        parts.append("%d %s" % (total_pages,
                                "page" if total_pages == 1 else "pages"))
    try:
        parts.append(format_file_size(os.path.getsize(pdf_path)))
    except OSError:
        pass        # the size is a courtesy; the card is fine without it
    meta = QLabel("  ·  ".join(parts))
    meta.setObjectName("FileMeta")
    text.addWidget(meta)
    row.addLayout(text, 1)
    return card


def choice_card(title, hint):
    """A checkable card with a title and a line under it."""
    card = QPushButton()
    card.setProperty("cssClass", "choiceCard")
    card.setCheckable(True)
    card.setCursor(Qt.CursorShape.PointingHandCursor)
    lay = QVBoxLayout(card)
    lay.setContentsMargins(14, 10, 14, 10)
    lay.setSpacing(1)
    head = QLabel(title)
    head.setObjectName("ChoiceTitle")
    lay.addWidget(head)
    sub = QLabel(hint)
    sub.setObjectName("ChoiceHint")
    lay.addWidget(sub)
    # A button sizes itself by its own text and would ignore these labels.
    card.setMinimumHeight(lay.sizeHint().height())
    return card


def set_summary(label, text, ok):
    """The green or red line saying what will happen."""
    label.setText(text)
    label.setProperty("state", "ok" if ok else "bad")
    label.style().unpolish(label)
    label.style().polish(label)
