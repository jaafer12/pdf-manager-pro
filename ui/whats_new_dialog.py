# -*- coding: utf-8 -*-
"""
The What's New window: the versions on the left, what each brought on the
right.

It was one column of 118 cards, newest first, with nothing to say which
version any of them came in. The entries are in whats_new_history.py.

Design & development: Jaafer Sabah
"""

from PyQt6.QtCore import QDate, QLocale, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QScrollArea, QStyle, QStyledItemDelegate, QVBoxLayout,
    QWidget,
)

from ui import styles
from ui.whats_new_history import BETTER, FIXED, NEW, RELEASES
from version import APP_VERSION

# In the order they are shown. Their colours are in styles_dialogs.py.
KINDS = [(NEW, "New"), (BETTER, "Better"), (FIXED, "Fixed")]

ROLE_RELEASE = Qt.ItemDataRole.UserRole


def spoken_date(iso):
    """2026-12-24 as 24 December 2026, whatever language Windows is in."""
    english = QLocale(QLocale.Language.English)
    return english.toString(QDate.fromString(iso, "yyyy-MM-dd"), "d MMMM yyyy")


class VersionRow(QStyledItemDelegate):
    """One version in the list: its number, its date, and Current if it is."""

    def sizeHint(self, _option, _index):
        return QSize(180, 54)

    def paint(self, painter, option, index):
        t = styles.get_current_theme()
        version, date = index.data(ROLE_RELEASE)[:2]
        chosen = bool(option.state & QStyle.StateFlag.State_Selected)
        under = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(option.rect).adjusted(8, 2, -8, -2)
        if chosen or under:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(t["PRIMARY_LIGHT" if chosen
                                      else "HOVER_COLOR"]))
            painter.drawRoundedRect(box, 8, 8)
        words = box.adjusted(12, 6, -10, -6)

        font = QFont(option.font)
        font.setPixelSize(14)
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor(t["PRIMARY_COLOR" if chosen
                                else "TEXT_PRIMARY"]))
        painter.drawText(words, Qt.AlignmentFlag.AlignLeft |
                         Qt.AlignmentFlag.AlignTop, "Version " + version)

        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(t["TEXT_SECONDARY"]))
        painter.drawText(words, Qt.AlignmentFlag.AlignLeft |
                         Qt.AlignmentFlag.AlignBottom, spoken_date(date))

        if version == APP_VERSION:
            font.setPixelSize(10)
            font.setWeight(QFont.Weight.Bold)
            painter.setFont(font)
            pill = QRectF(words.right() - 50, words.top() + 1, 50, 17)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(t["PRIMARY_FILL"]))
            painter.drawRoundedRect(pill, 8.5, 8.5)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, "Current")
        painter.restore()


class WhatsNewDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("What's New")
        self.setMinimumSize(720, 480)
        self.resize(900, 640)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setStyleSheet(styles.get_whats_new_stylesheet())

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QHBoxLayout()
        body.setSpacing(0)
        body.addWidget(self._build_versions())
        body.addWidget(self._build_page(), 1)
        outer.addLayout(body, 1)

        foot = QFrame()
        foot.setObjectName("ToolFoot")
        row = QHBoxLayout(foot)
        row.setContentsMargins(20, 12, 20, 12)
        row.addStretch()
        self.ok_btn = QPushButton("Close")
        self.ok_btn.setObjectName("GotIt")
        self.ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ok_btn.setMinimumSize(120, 40)
        self.ok_btn.setDefault(True)
        self.ok_btn.clicked.connect(self.accept)
        row.addWidget(self.ok_btn)
        outer.addWidget(foot)

        self.versions.setCurrentRow(0)
        self.versions.setFocus()

    # ------------------------------------------------------------------
    def _build_versions(self):
        self.versions = QListWidget()
        self.versions.setObjectName("VersionList")
        self.versions.setFixedWidth(212)
        self.versions.setItemDelegate(VersionRow(self.versions))
        self.versions.setMouseTracking(True)
        self.versions.setVerticalScrollMode(
            QListWidget.ScrollMode.ScrollPerPixel)
        self.versions.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for release in RELEASES:
            item = QListWidgetItem("Version " + release[0])
            item.setData(ROLE_RELEASE, release)
            item.setToolTip(release[2])
            self.versions.addItem(item)
        self.versions.currentItemChanged.connect(
            lambda item, _before: self._show(item.data(ROLE_RELEASE)))
        return self.versions

    def _build_page(self):
        self.scroll = QScrollArea()
        self.scroll.setObjectName("ReleasePage")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        return self.scroll

    def _show(self, release):
        """One version: its number, what it was about, and its changes."""
        version, date, about, changes = release
        page = QWidget()
        page.setObjectName("ReleaseCanvas")
        col = QVBoxLayout(page)
        col.setContentsMargins(32, 26, 32, 26)
        col.setSpacing(0)

        def words(text, name, gap=0):
            label = QLabel(text)
            label.setObjectName(name)
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            col.addWidget(label)
            if gap:
                col.addSpacing(gap)
            return label

        words("Version %s  ·  %s" % (version, spoken_date(date)),
              "ReleaseDate", 4)
        words(about, "ReleaseTitle", 22)

        for kind, name in KINDS:
            mine = [c for c in changes if c[0] == kind]
            if not mine:
                continue
            badge = QLabel(name)
            badge.setObjectName("Badge")
            badge.setProperty("kind", kind)
            col.addWidget(badge, 0, Qt.AlignmentFlag.AlignLeft)
            col.addSpacing(10)
            for _kind, title, text in mine:
                words(title, "ChangeTitle", 2)
                words(text, "ChangeText", 16)
            col.addSpacing(8)

        col.addStretch()
        self.scroll.setWidget(page)         # the page before it is let go
        self.scroll.verticalScrollBar().setValue(0)
