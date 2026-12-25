# -*- coding: utf-8 -*-
"""
How small the compressed copy should be: three cards that say what each
level does. It was a one-line list in a bare Windows box.

Design & development: Jaafer Sabah
"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QButtonGroup, QDialog, QPushButton

from core.pdf_operations import COMPRESS_LEVELS, DEFAULT_COMPRESS_LEVEL
from ui.styles import get_tool_dialog_stylesheet
from ui.tool_parts import (area, choice_card, field_label, file_card,
                           enter_presses, main_buttons, shell)


class CompressDialog(QDialog):
    def __init__(self, pdf_path, total_pages, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Compress PDF")
        self.setMinimumWidth(500)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setStyleSheet(get_tool_dialog_stylesheet())

        root = shell(self)
        panel, form = area("ToolForm", (24, 22, 24, 20), 10, across=False)
        form.addWidget(file_card(pdf_path, total_pages))
        form.addSpacing(6)
        form.addWidget(field_label("How small should the copy be?"))
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.cards = {}
        for key, level in COMPRESS_LEVELS.items():
            name, what = level["label"].split(" — ", 1)
            card = choice_card(name, what[0].upper() + what[1:])
            card.setChecked(key == DEFAULT_COMPRESS_LEVEL)
            self.group.addButton(card)
            self.cards[key] = card
            form.addWidget(card)
        root.addWidget(panel, 1)

        foot, row = area("ToolFoot")
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_go = QPushButton("Choose Where to Save")
        self.btn_go.clicked.connect(self.accept)
        row.addStretch()
        main_buttons(row, self.btn_cancel, self.btn_go)
        root.addWidget(foot)
        enter_presses(self.btn_go)

    def level(self):
        return next(k for k, card in self.cards.items() if card.isChecked())


def ask_level(parent, pdf_path, total_pages):
    """The level chosen, or None if the window was closed."""
    dialog = CompressDialog(pdf_path, total_pages, parent)
    try:
        return dialog.level() if dialog.exec() else None
    finally:
        dialog.deleteLater()
