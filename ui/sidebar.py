# -*- coding: utf-8 -*-
"""
Left navigation rail: primary action, main navigation, tool list and the
designer credit card.

Design & development: Jaafer Sabah
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame,
    QButtonGroup, QScrollArea, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal, QSize

from ui import styles
from ui.icons import make_icon

DESIGNER_NAME = "Jaafer Sabah"

NAV_ITEMS = [
    ("home", "home", "Home"),
    ("document", "file", "Document"),   # only shown while a file is open
    ("open", "open", "Open"),
    ("recent", "clock", "Recent Files"),
]

TOOL_ITEMS = [
    ("find", "search", "Find"),
    ("merge", "merge", "Merge"),
    ("split", "split", "Split"),
    ("convert", "convert", "Convert"),
    ("compress", "compress", "Compress"),
    ("protect", "protect", "Protect"),
    ("watermark", "watermark", "Watermark"),
    ("numbers", "numbers", "Page Numbers"),
    ("rearrange", "rearrange", "Rearrange"),
    ("print", "print", "Print"),
]


class Sidebar(QWidget):
    """Navigation rail down the left edge of the main window."""

    # Rail is 232px wide: minus margins, button padding and the 20px icon this
    # is what the label actually has to work with.
    LABEL_WIDTH = 144

    navigate = pyqtSignal(str)     # nav key: home / document / open / recent
    tool_selected = pyqtSignal(str)  # tool key
    new_pdf = pyqtSignal()
    update_wanted = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        # Without this a QWidget subclass ignores its stylesheet background,
        # leaving the rail a different tone from the rest of the chrome.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(232)
        self._nav_buttons = {}
        self._tool_buttons = {}
        self._build()
        self.apply_theme()

    # ------------------------------------------------------------------
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 8)
        root.setSpacing(8)

        # Primary action
        self.btn_new = QPushButton("  New PDF")
        self.btn_new.setObjectName("NewPdfBtn")
        self.btn_new.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new.setIconSize(QSize(20, 20))
        self.btn_new.setFixedHeight(44)
        self.btn_new.clicked.connect(self.new_pdf.emit)
        root.addWidget(self.btn_new)

        # Scrollable middle section so short screens still reach every tool
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # By name: given to the area without one, "transparent" reached every
        # button inside it too, and neither the chosen row nor the one under
        # the pointer was ever lit.
        scroll.setObjectName("RailScroll")
        inner = QWidget()
        inner.setObjectName("RailInner")
        col = QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 0, 0)
        # Tight enough that every tool is on screen with a document open at
        # the window's normal size; at 46 px a row, Print sat below the edge.
        col.setSpacing(1)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_group.buttonToggled.connect(
            lambda *_: self._refresh_nav_icons())

        for key, icon, label in NAV_ITEMS:
            btn = self._make_nav_button(icon, label)
            btn.clicked.connect(lambda _=False, k=key: self._on_nav(k))
            self._nav_group.addButton(btn)
            self._nav_buttons[key] = btn
            col.addWidget(btn)

        # The tools follow the places directly. A stretch here pushed them
        # half way down the rail and moved them whenever a file was opened.
        col.addSpacing(8)
        sep = QFrame()
        sep.setObjectName("SidebarSep")
        sep.setFixedHeight(1)
        col.addWidget(sep)

        section = QLabel("TOOLS")
        section.setObjectName("SectionLabel")
        col.addWidget(section)

        for key, icon, label in TOOL_ITEMS:
            btn = self._make_nav_button(icon, label, checkable=False)
            btn.clicked.connect(lambda _=False, k=key: self.tool_selected.emit(k))
            self._tool_buttons[key] = btn
            col.addWidget(btn)

        col.addStretch(1)
        scroll.setWidget(inner)
        root.addWidget(scroll, 1)

        self.btn_update = self._make_nav_button("update", "Check for Updates",
                                                checkable=False)
        self.btn_update.setObjectName("UpdateBtn")
        self.btn_update.clicked.connect(self.update_wanted.emit)
        root.addWidget(self.btn_update)

        # Designer credit — replaces the usual upsell card
        root.addWidget(self._make_credit_card())

        self._nav_buttons["home"].setChecked(True)
        # Nothing is open at startup, so there is no document to go back to yet.
        self._nav_buttons["document"].setVisible(False)

    def _make_nav_button(self, icon_name, label, checkable=True):
        btn = QPushButton("  " + label)
        btn.setProperty("cssClass", "navItem")
        btn.setCheckable(checkable)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setIconSize(QSize(20, 20))
        btn.setMinimumHeight(32)
        btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        btn.setProperty("iconName", icon_name)
        return btn

    def _make_credit_card(self):
        card = QFrame()
        card.setObjectName("CreditCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 8, 14, 0)
        lay.setSpacing(2)

        title = QLabel("PDF Manager Pro")
        title.setObjectName("CreditTitle")
        lay.addWidget(title)

        role = QLabel("Designed & developed by")
        role.setObjectName("CreditRole")
        lay.addWidget(role)

        name = QLabel(DESIGNER_NAME)
        name.setObjectName("CreditName")
        lay.addWidget(name)

        self._credit_card = card
        return card

    # ------------------------------------------------------------------
    def _on_nav(self, key):
        self.navigate.emit(key)

    def set_active(self, key):
        btn = self._nav_buttons.get(key)
        if btn:
            btn.setChecked(True)
            self._refresh_nav_icons()

    def _refresh_nav_icons(self):
        """Tint each glyph to match its button's selected state."""
        t = styles.get_current_theme()
        for btn in self._nav_buttons.values():
            colour = t["PRIMARY_COLOR"] if btn.isChecked() else t["TEXT_SECONDARY"]
            btn.setIcon(make_icon(btn.property("iconName"), colour, 20))

    def set_document_entry(self, visible: bool, label: str = ""):
        """Show or hide the row that returns to the open document."""
        button = self._nav_buttons.get("document")
        if button is None:
            return
        button.setVisible(visible)
        if visible:
            text = label or "Document"
            # Every document here is a PDF, so the extension only steals room
            # from the part of the name that actually identifies the file.
            stem = text[:-4] if text.lower().endswith(".pdf") else text
            metrics = button.fontMetrics()
            elided = metrics.elidedText(stem, Qt.TextElideMode.ElideMiddle,
                                        self.LABEL_WIDTH)
            button.setText("  " + elided)
            button.setToolTip(label)

    def offer_update(self, version):
        """There is a new version: the button says so, and is lit."""
        self.btn_update.setText("  Update to %s" % version)
        self.btn_update.setProperty("ready", True)
        self.apply_theme()

    def set_tools_enabled(self, enabled: bool, keys=None):
        """Grey out tools that need an open document."""
        for key, btn in self._tool_buttons.items():
            if keys is None or key in keys:
                btn.setEnabled(enabled)

    def apply_theme(self):
        """Restyle and recolour every glyph for the active theme."""
        t = styles.get_current_theme()
        self.setStyleSheet(styles.get_sidebar_stylesheet())

        self.btn_new.setIcon(make_icon("plus", "#FFFFFF", 20))

        self.btn_update.setIcon(make_icon(
            "update", "#FFFFFF" if self.btn_update.property("ready")
            else t["TEXT_SECONDARY"], 20))

        for key, btn in list(self._nav_buttons.items()) + list(self._tool_buttons.items()):
            name = btn.property("iconName")
            colour = t["PRIMARY_COLOR"] if btn.isCheckable() and btn.isChecked() else t["TEXT_SECONDARY"]
            btn.setIcon(make_icon(name, colour, 20))
