# -*- coding: utf-8 -*-
"""
Welcome / home screen: a slim drop strip, the recent files as cards with the
top of each first page, and a rotating tip.

The tools used to appear here twice more -- a Quick Actions row and a Popular
Tools grid -- on top of the sidebar that lists every one of them, while the
recent files, the thing reached for most, were squeezed into a narrow side
column. The tools now live in the sidebar alone and the recent files have the
room.

Design & development: Jaafer Sabah
"""

import os
import threading
from datetime import date

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal, QEvent, QObject, QSize, QTimer
from PyQt6.QtGui import QImage, QPixmap

from ui import styles
from ui.icons import make_icon, screen_scale

TIPS = [
    "Drop images straight onto the window and they become a PDF instantly.",
    "Shortcuts work whatever keyboard layout you type in.",
    "Ctrl+B hides the thumbnail rail to give the page more room.",
    "Double-click a page in the viewer to zoom to it, then again to fit.",
    "Right-click a recent file to pin it to the front of the list.",
]

# How many recent files get a card, and how big the cards are.
# The cards share the width between them, so CARD_WIDTH is the least one may
# be, and a first page is drawn once at COVER, large enough for the widest.
RECENT_LIMIT = 10
RECENT_ROWS = 2
COVER = QSize(300, 250)
CARD_WIDTH = 196
CARD_PADDING = 12
COVER_HEIGHT = 140
CARD_SPACING = 14

# The top of each file's first page, keyed by path, modification time and
# width so an edited file is drawn again and an unchanged one is not.
_COVER_CACHE = {}


def first_page_cover(path, width=COVER.width(), height=COVER.height(),
                     sharpness=1.0):
    """(picture of the top of page 1, page count) for a file's card.

    Either can be None: a file that is gone, will not open or needs a
    password has neither, and its card keeps the plain page glyph.
    """
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return None, None
    key = (path, stamp, width, height, sharpness)
    if key in _COVER_CACHE:
        return _COVER_CACHE[key]

    result = (None, None)
    try:
        import fitz
        doc = fitz.open(path)
        try:
            if doc.needs_pass:
                result = (None, None)
            elif len(doc) == 0:
                result = (None, 0)
            else:
                page = doc[0]
                # Enough dots for the screen, so 125% does not stretch it.
                across, down = round(width * sharpness), round(height * sharpness)
                zoom = across / max(1.0, page.rect.width)
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                                      alpha=False)
                image = QImage(pix.samples, pix.width, pix.height, pix.stride,
                               QImage.Format.Format_RGB888)
                # Only the top of the page: that is where a document says
                # what it is, and a whole page this small is unreadable.
                image = image.copy(0, 0, min(across, pix.width),
                                   min(down, pix.height))
                image.setDevicePixelRatio(sharpness)
                result = (image, len(doc))
        finally:
            doc.close()
    except Exception as e:
        from core import crash_guard
        crash_guard.note("drawing the recent-file card for %r" % path, e)
    _COVER_CACHE[key] = result
    return result


def when_changed(path, today=None):
    """Today, Yesterday, 3 days ago, or the date itself."""
    try:
        changed = date.fromtimestamp(os.path.getmtime(path))
    except (OSError, ValueError, OverflowError):
        return ""
    days = ((today or date.today()) - changed).days
    if days <= 0:
        return "Today"
    if days == 1:
        return "Yesterday"
    if days < 7:
        return "%d days ago" % days
    return changed.strftime("%d %b %Y")


def read_card(path, sharpness=1.0):
    """Everything a card shows that needs the file itself.

    (found, when changed, picture of page 1, page count). Run off the main
    thread: on a network share whose computer is switched off, merely asking
    whether a file exists took 48 seconds here, and the window stood frozen
    for all of it.
    """
    if not os.path.exists(path):
        return False, "", None, None
    image, pages = first_page_cover(path, sharpness=sharpness)
    return True, when_changed(path), image, pages


class _CardReader(QObject):
    """Hands what a background read found back to the main thread."""

    ready = pyqtSignal(int, str, bool, str, object, object)

    def read(self, generation, path, sharpness=1.0):
        try:
            found, when, image, pages = read_card(path, sharpness)
        except Exception as e:
            from core import crash_guard
            crash_guard.note("reading the recent file %r" % path, e)
            found, when, image, pages = False, "", None, None
        try:
            self.ready.emit(generation, path, found, when, image, pages)
        except RuntimeError:
            pass    # the home screen went while the file was being read


class HomeView(QWidget):
    """The landing screen shown when no document is in focus."""

    open_requested = pyqtSignal()
    tool_requested = pyqtSignal(str)
    recent_requested = pyqtSignal(str)
    recent_pin_toggled = pyqtSignal(str)
    recent_removed = pyqtSignal(str)
    clear_recent_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("HomeView")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAcceptDrops(False)  # the main window owns drag & drop
        self._recent_cards = []
        self._last_recent = ([], [])
        self._generation = 0
        self._reader = _CardReader(self)
        self._reader.ready.connect(self._on_card_read)
        self._recent_stale = False
        self._columns = 0
        self._tip_index = 0
        self._build()
        self.apply_theme()

        self._tip_timer = QTimer(self)
        self._tip_timer.setInterval(7000)
        self._tip_timer.timeout.connect(self._next_tip)
        self._tip_timer.start()

    # ------------------------------------------------------------------
    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setObjectName("HomeScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        canvas = QWidget()
        canvas.setObjectName("HomeCanvas")
        scroll.setWidget(canvas)
        outer.addWidget(scroll)

        col = QVBoxLayout(canvas)
        col.setContentsMargins(32, 26, 32, 24)
        col.setSpacing(12)

        self.title = QLabel("Welcome to PDF Manager")
        self.title.setObjectName("WelcomeTitle")
        col.addWidget(self.title)

        self.subtitle = QLabel("Open a PDF or pick up where you left off")
        self.subtitle.setObjectName("WelcomeSubtitle")
        col.addWidget(self.subtitle)

        col.addSpacing(6)
        col.addWidget(self._build_drop_strip())
        col.addSpacing(14)
        col.addLayout(self._build_recent_header())
        col.addWidget(self._build_recent_area())
        col.addStretch(1)
        col.addWidget(self._build_tip_strip())

    def _build_drop_strip(self):
        """One band for dropping or opening; it needed no more than that."""
        card = QFrame()
        card.setObjectName("DropCard")
        self.drop_card = card

        lay = QHBoxLayout(card)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(16)

        badge = QLabel()
        badge.setObjectName("DropBadge")
        badge.setFixedSize(52, 52)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setProperty("iconName", "file")
        badge.setProperty("colourKey", "PRIMARY_COLOR")
        self._register_badge(badge, size=26)
        lay.addWidget(badge)

        text = QVBoxLayout()
        text.setSpacing(2)
        t1 = QLabel("Drag & drop a PDF or images here")
        t1.setObjectName("DropTitle")
        text.addWidget(t1)
        t2 = QLabel("PDF, JPG, PNG, BMP, TIFF and WEBP  ·  images become a PDF")
        t2.setObjectName("DropSupports")
        text.addWidget(t2)
        lay.addLayout(text, 1)

        self.btn_open = QPushButton("  Open File")
        self.btn_open.setProperty("cssClass", "primary")
        self.btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open.setFixedSize(150, 42)
        self.btn_open.setIconSize(QSize(18, 18))
        self.btn_open.clicked.connect(self.open_requested.emit)
        lay.addWidget(self.btn_open)
        return card

    def _build_recent_header(self):
        head = QHBoxLayout()
        title = QLabel("Recent Files")
        title.setObjectName("SectionTitle")
        head.addWidget(title)
        head.addStretch()
        self.btn_clear_recent = QPushButton("Clear")
        self.btn_clear_recent.setProperty("cssClass", "link")
        self.btn_clear_recent.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear_recent.clicked.connect(self.clear_recent_requested.emit)
        head.addWidget(self.btn_clear_recent)
        return head

    def _build_recent_area(self):
        host = QWidget()
        host.setObjectName("RecentHost")
        host.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Minimum)
        self.recent_host = host
        # The cards take their width from this host, so it must not take its
        # own from them: the window could be widened but, made narrower again,
        # kept the wide row and cut it off at the edge.
        host.setMinimumWidth(1)
        host.installEventFilter(self)
        box = QVBoxLayout(host)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)

        self.recent_grid = QGridLayout()
        self.recent_grid.setContentsMargins(0, 0, 0, 0)
        self.recent_grid.setHorizontalSpacing(CARD_SPACING)
        self.recent_grid.setVerticalSpacing(CARD_SPACING)
        self.recent_grid.setAlignment(Qt.AlignmentFlag.AlignLeft |
                                      Qt.AlignmentFlag.AlignTop)
        box.addLayout(self.recent_grid)

        # empty state
        self.recent_empty = QFrame()
        self.recent_empty.setObjectName("Panel")
        ev = QVBoxLayout(self.recent_empty)
        ev.setContentsMargins(0, 28, 0, 28)
        ev.setSpacing(6)
        self.recent_empty_icon = QLabel()
        self.recent_empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.recent_empty_icon.setProperty("iconName", "clock")
        self.recent_empty_icon.setProperty("colourKey", "BORDER_STRONG")
        self._register_badge(self.recent_empty_icon, size=40)
        ev.addWidget(self.recent_empty_icon)
        e1 = QLabel("No recent files")
        e1.setObjectName("EmptyStateText")
        e1.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ev.addWidget(e1)
        e2 = QLabel("Files you open will appear here")
        e2.setObjectName("EmptyStateHint")
        e2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ev.addWidget(e2)
        box.addWidget(self.recent_empty)
        return host

    def _build_tip_strip(self):
        strip = QFrame()
        strip.setObjectName("TipStrip")
        lay = QHBoxLayout(strip)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(10)
        self.tip_icon = QLabel()
        self.tip_icon.setProperty("iconName", "bulb")
        self.tip_icon.setProperty("colourKey", "WARNING")
        self.tip_icon.setFixedSize(20, 20)
        self._register_badge(self.tip_icon, size=18)
        lay.addWidget(self.tip_icon)
        self.tip_label = QLabel(TIPS[0])
        self.tip_label.setObjectName("TipText")
        self.tip_label.setWordWrap(True)
        lay.addWidget(self.tip_label, 1)
        return strip

    # ------------------------------------------------------------------
    def _register_badge(self, label, size=22):
        self._badges = getattr(self, "_badges", [])
        self._badges.append((label, size))

    def _next_tip(self):
        self._tip_index = (self._tip_index + 1) % len(TIPS)
        self.tip_label.setText(TIPS[self._tip_index])

    # ------------------------------------------------------------------
    def set_recent_files(self, paths, pinned=None):
        """Rebuild the recent file cards. Pinned entries carry a star.

        While the home screen is out of sight -- a document in front of it --
        the list is only noted, and the cards are built when it is next shown.
        Every file opened lands in this list, and drawing eight first pages
        behind the document each time held up the thumbnails being loaded
        for the very file just opened.
        """
        self._last_recent = (list(paths or []), list(pinned or []))
        if not self.isVisible():
            self._recent_stale = True
            return
        self._rebuild_recent()

    def _rebuild_recent(self):
        self._recent_stale = False
        paths, pinned = self._last_recent
        pinned = set(pinned)
        for card in self._recent_cards:
            card.setParent(None)
            card.deleteLater()
        self._recent_cards = []

        paths = [p for p in (paths or []) if p]
        self.recent_empty.setVisible(not paths)
        self.btn_clear_recent.setVisible(bool(paths))

        for path in paths[:RECENT_LIMIT]:
            card = self._make_recent_card(path, path in pinned)
            self._recent_cards.append(card)

        self._columns = 0          # force the cards into the grid again
        self._lay_out_cards()
        # Each file is read on a thread of its own, so a slow disk or a
        # switched-off computer delays only its own card, never the window.
        # Answers from an earlier build of the cards are recognised by their
        # generation and ignored.
        self._generation += 1
        for card in self._recent_cards:
            threading.Thread(
                target=self._reader.read,
                args=(self._generation, card.property("recentPath"),
                      screen_scale()),
                daemon=True).start()

    def _make_recent_card(self, path, is_pinned):
        t = styles.get_current_theme()
        card = QPushButton()
        card.setProperty("cssClass", "recentCard")
        card.setCursor(Qt.CursorShape.PointingHandCursor)
        card.clicked.connect(lambda _=False, p=path: self.recent_requested.emit(p))

        lay = QVBoxLayout(card)
        lay.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, 10)
        lay.setSpacing(6)

        cover = QLabel()
        cover.setObjectName("RecentCover")
        cover.setFixedSize(CARD_WIDTH - 2 * CARD_PADDING, COVER_HEIGHT)
        cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cover.setPixmap(make_icon("file", t["BORDER_STRONG"], 34)
                        .pixmap(QSize(34, 34)))
        lay.addWidget(cover)

        name = QLabel()
        name.setObjectName("RecentName")
        name.setText(os.path.basename(path))
        name.setMinimumWidth(1)
        lay.addWidget(name)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(4)
        meta = QLabel("")
        meta.setObjectName("RecentMeta")
        meta_row.addWidget(meta, 1)
        if is_pinned:
            star = QLabel()
            star.setPixmap(make_icon("star", t["WARNING"], 13)
                           .pixmap(QSize(13, 13)))
            star.setToolTip("Pinned")
            meta_row.addWidget(star)
        lay.addLayout(meta_row)
        # A button sizes itself by its own text and ignores a layout inside
        # it, which left every card a thin empty strip.
        card.setFixedHeight(lay.sizeHint().height())

        card.setToolTip(path + "\n\nRight-click for more")
        card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        card.customContextMenuRequested.connect(
            lambda _pos, p=path, b=card: self._recent_menu(p, b))
        card.setProperty("recentPath", path)
        card._cover, card._meta, card._name = cover, meta, name
        card._picture = None
        return card

    def _on_card_read(self, generation, path, found, when, image, pages):
        """A file has been read in the background: fill in its card."""
        if generation != self._generation:
            return
        card = next((c for c in self._recent_cards
                     if c.property("recentPath") == path), None)
        if card is None:
            return
        if not found:
            # Kept, not dropped: a USB stick out of its socket or a shared
            # folder that is off today is back tomorrow.
            card._meta.setText("Not found")
            return
        if image is not None:
            card._picture = QPixmap.fromImage(image)
            self._size_card(card, card.width())
            card._cover.setProperty("filled", "true")
            card._cover.style().unpolish(card._cover)
            card._cover.style().polish(card._cover)
        if pages:
            word = "page" if pages == 1 else "pages"
            card._meta.setText("%d %s  ·  %s" % (pages, word, when))
        else:
            card._meta.setText(when)

    def _lay_out_cards(self):
        """As many cards to a row as the width allows."""
        width = self.recent_host.width() or self.width()
        columns = max(1, (width + CARD_SPACING) // (CARD_WIDTH + CARD_SPACING))
        # All the way across: fixed cards left a ragged gap down the right.
        each = max(CARD_WIDTH,
                   (width - (columns - 1) * CARD_SPACING) // columns)
        for card in self._recent_cards:
            if card.width() != each:
                self._size_card(card, each)
        if columns == self._columns:
            return
        self._columns = columns
        for card in self._recent_cards:
            self.recent_grid.removeWidget(card)
        for i, card in enumerate(self._recent_cards):
            self.recent_grid.addWidget(card, i // columns, i % columns)
            # Two full rows and no more, whatever the width.
            card.setVisible(i < columns * RECENT_ROWS)

    @staticmethod
    def _size_card(card, width):
        """Make a card this wide: its picture, and as much name as fits."""
        inside = width - 2 * CARD_PADDING
        card.setFixedWidth(width)
        card._cover.setFixedWidth(inside)
        card._name.setText(card._name.fontMetrics().elidedText(
            os.path.basename(card.property("recentPath")),
            Qt.TextElideMode.ElideMiddle, inside))
        picture = card._picture
        if picture is None:
            return
        sharp = picture.devicePixelRatio()
        fitted = picture.scaledToWidth(
            max(1, round(inside * sharp)),
            Qt.TransformationMode.SmoothTransformation)
        fitted = fitted.copy(0, 0, fitted.width(),
                             min(fitted.height(), round(COVER_HEIGHT * sharp)))
        fitted.setDevicePixelRatio(sharp)
        card._cover.setPixmap(fitted)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._lay_out_cards()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize and \
                watched is getattr(self, "recent_host", None):
            self._lay_out_cards()
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        if self._recent_stale:
            self._rebuild_recent()
        self._lay_out_cards()

    def _recent_menu(self, path, button):
        """Pin, reveal or forget a single entry."""
        import subprocess
        from PyQt6.QtWidgets import QMenu

        menu = QMenu(self)
        menu.addAction("Open", lambda: self.recent_requested.emit(path))
        menu.addSeparator()
        menu.addAction("Pin / unpin", lambda: self.recent_pin_toggled.emit(path))
        menu.addAction(
            "Show in folder",
            lambda: subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            if os.path.exists(path) else None)
        menu.addSeparator()
        menu.addAction("Remove from list", lambda: self.recent_removed.emit(path))
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    # ------------------------------------------------------------------
    def apply_theme(self):
        t = styles.get_current_theme()
        self.setStyleSheet(styles.get_home_stylesheet())
        self.btn_open.setIcon(make_icon("open", "#FFFFFF", 18))

        for label, size in getattr(self, "_badges", []):
            name = label.property("iconName")
            colour_key = label.property("colourKey") or "TEXT_SECONDARY"
            colour = t.get(colour_key, t["TEXT_SECONDARY"])
            label.setPixmap(make_icon(name, colour, size).pixmap(QSize(size, size)))

        # The cards carry theme colours of their own (the blank-page glyph,
        # the pin star); rebuilding them is cheap, the pictures are kept.
        if self._recent_cards:
            self._recent_stale = True
            if self.isVisible():
                self._rebuild_recent()

    def set_drag_active(self, active: bool):
        self.drop_card.setProperty("dragActive", "true" if active else "false")
        self.drop_card.style().unpolish(self.drop_card)
        self.drop_card.style().polish(self.drop_card)
