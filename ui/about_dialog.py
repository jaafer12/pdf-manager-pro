# -*- coding: utf-8 -*-
"""
About dialog — credits the author of the program.

Designed & developed by Jaafer Sabah
"""

from PyQt6.QtWidgets import QDialog, QLabel, QPushButton
from PyQt6.QtCore import Qt

from ui import styles
from ui.splash import _render, H, W
from ui.tool_parts import area, enter_presses, shell
from version import APP_VERSION


class AboutDialog(QDialog):
    """Small branded window showing version and authorship."""

    def __init__(self, version=APP_VERSION, parent=None):
        super().__init__(parent)
        self.setWindowTitle("About PDF Manager Pro")
        self.setStyleSheet(styles.get_main_stylesheet())
        t = styles.get_current_theme()

        lay = shell(self)
        # The picture names the program, the version and who made it. The
        # name used to be written again under it, half hidden by its edge.
        banner = QLabel()
        banner.setPixmap(_render(version=version, corner=0))
        banner.setFixedSize(W, H)
        lay.addWidget(banner)

        note = QLabel("Free. Your files never leave this device.")
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note.setStyleSheet("color: %s; background-color: %s; font-size: 13px;"
                           "padding: 18px;" % (t["TEXT_SECONDARY"],
                                               t["SURFACE_COLOR"]))
        lay.addWidget(note)

        foot, row = area("ToolFoot")
        news = QPushButton("What's New")
        news.setMinimumHeight(40)
        news.setCursor(Qt.CursorShape.PointingHandCursor)
        news.clicked.connect(self._show_news)
        row.addWidget(news)
        row.addStretch()
        ok = QPushButton("Close")
        ok.setProperty("cssClass", "primary")
        ok.setMinimumSize(120, 40)
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        lay.addWidget(foot)
        enter_presses(ok)
        lay.setSizeConstraint(lay.SizeConstraint.SetFixedSize)

    def _show_news(self):
        from ui.whats_new_dialog import WhatsNewDialog
        WhatsNewDialog(self).exec()
