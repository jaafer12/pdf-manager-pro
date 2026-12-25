"""
Main window for PDF Manager.
Main window for the PDF Manager application.
"""

import gc
import os
import sys
from typing import Optional, List

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QToolBar, QStatusBar, QMenuBar, QMenu, QFileDialog,
    QMessageBox, QProgressBar, QLabel, QApplication, QInputDialog, QLineEdit,
    QTabWidget, QTabBar, QPushButton, QSpinBox, QComboBox, QButtonGroup
)
from PyQt6.QtCore import QTimer
import time
import fitz
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize, QUrl, QMimeData
from PyQt6.QtGui import QAction, QIcon, QKeySequence, QDragEnterEvent, QDropEvent

from ui.thumbnail_view import ThumbnailView
from ui.page_preview import PagePreview
from ui.tab_container import DocumentTab
from ui.styles import (
    get_main_stylesheet, get_drop_zone_stylesheet,
    get_drop_zone_active_stylesheet
)
from core.pdf_operations import PDFDocument, merge_pdfs, compress_pdf
from core.text_extractor import extract_text_from_pages

from ui.window_pages import PagesMixin
from ui.window_thumbnails import ThumbnailsMixin
from ui.window_files import FilesMixin

# MainWindow is assembled from these. They hold methods lifted out of this
# file unchanged, grouped by what they are for.
from ui.window_session import SessionMixin
from ui.window_pricing import PricingMixin
from ui.window_actions import ActionsMixin
from ui.window_tools import ToolsMixin
from utils import (
    format_file_size, validate_pdf_file, get_pdf_filter,
    get_unique_filepath, parse_page_range
)


from version import APP_VERSION


def get_resource_path(relative_path):
    import sys, os
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

# The loader thread lives with the code that drives it. Re-exported here
# because this module was where it used to be.
from ui.window_thumbnails import ThumbnailLoader, _drop_connections


class MainWindow(SessionMixin, PricingMixin, ActionsMixin, ToolsMixin,
                 PagesMixin, ThumbnailsMixin, FilesMixin, QMainWindow):
    """Main window for PDF Manager."""

    def __init__(self):
        super().__init__()

        self._setup_ui()
        self._create_actions()
        self._create_menus()
        self._create_toolbar()
        self._create_statusbar()
        self._connect_signals()
        self._update_ui_state()

        self.setAcceptDrops(True)

    def _setup_ui(self):
        """Sidebar + stacked content area (home screen or open documents)."""
        from PyQt6.QtWidgets import QStackedWidget
        from ui.sidebar import Sidebar
        from ui.home_view import HomeView
        from ui.icons import make_icon

        self.setWindowTitle("PDF Manager Pro")
        self.setWindowIcon(QIcon(get_resource_path("icon.ico")))
        self.setMinimumSize(1150, 720)
        self.resize(1440, 900)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setStyleSheet(get_main_stylesheet())

        central = QWidget()
        self.setCentralWidget(central)
        shell = QHBoxLayout(central)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        # ---- Left navigation rail ----
        self.sidebar = Sidebar()
        self.sidebar.navigate.connect(self._on_sidebar_navigate)
        self.sidebar.tool_selected.connect(self._on_sidebar_tool)
        self.sidebar.update_wanted.connect(self.show_update_dialog)
        self.sidebar.new_pdf.connect(self._on_new_pdf)
        shell.addWidget(self.sidebar)

        # ---- Right side ----
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        shell.addWidget(right, 1)

        # Header strip: document title / page counter + theme toggle
        header = QWidget()
        header.setObjectName("HeaderBar")
        header.setFixedHeight(46)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(18, 6, 14, 6)
        hl.setSpacing(8)

        self.page_counter_label = QLabel("No file open")
        self.page_counter_label.setStyleSheet("font-size: 13px; font-weight: 700;")
        hl.addWidget(self.page_counter_label)

        hl.addSpacing(14)
        self.quick_bar = self._build_quick_bar()
        hl.addWidget(self.quick_bar)
        self.quick_bar.setVisible(False)

        hl.addStretch()

        # ---- Go to page ----
        self.page_nav = QWidget()
        self.page_nav.setObjectName("PageNav")
        pn = QHBoxLayout(self.page_nav)
        pn.setContentsMargins(0, 0, 0, 0)
        pn.setSpacing(4)

        self.btn_prev_page = QPushButton()
        self.btn_prev_page.setProperty("cssClass", "ghost")
        self.btn_prev_page.setFixedSize(28, 28)
        self.btn_prev_page.setIconSize(QSize(16, 16))
        self.btn_prev_page.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_prev_page.setToolTip("Previous page  (Page Up)")
        self.btn_prev_page.clicked.connect(lambda: self.step_page(-1))
        pn.addWidget(self.btn_prev_page)

        self.spin_page = QSpinBox()
        self.spin_page.setFixedWidth(62)
        self.spin_page.setMinimum(1)
        self.spin_page.setMaximum(1)
        self.spin_page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin_page.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spin_page.setToolTip("Type a page number and press Enter  (Ctrl+G)")
        self.spin_page.editingFinished.connect(self._on_page_number_entered)
        pn.addWidget(self.spin_page)

        self.lbl_page_total = QLabel("/ 1")
        self.lbl_page_total.setStyleSheet("font-size: 12px; font-weight: 600;")
        pn.addWidget(self.lbl_page_total)

        self.btn_next_page = QPushButton()
        self.btn_next_page.setProperty("cssClass", "ghost")
        self.btn_next_page.setFixedSize(28, 28)
        self.btn_next_page.setIconSize(QSize(16, 16))
        self.btn_next_page.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_next_page.setToolTip("Next page  (Page Down)")
        self.btn_next_page.clicked.connect(lambda: self.step_page(1))
        pn.addWidget(self.btn_next_page)

        hl.addWidget(self.page_nav)
        hl.addSpacing(8)
        self.page_nav.setVisible(False)

        # Counts every page in every open tab, quite separately from the
        # "Page x / y" label on the left, which only ever describes the
        # document currently on screen.
        # One button carries what two chips used to: how much is open, and
        # what it costs. Clicking either half opens the Job price window,
        # which is where the two rate switches now live.
        from ui.icons import make_icon
        import ui.styles as _styles
        _accent = _styles.get_current_theme()["PRIMARY_COLOR"]

        self.price_mode = self._load_price_mode()
        self.sides_mode = self._load_sides_mode()
        self.price_dialog = None

        from ui.price_dialog import HeaderPriceButton
        self.price_button = HeaderPriceButton()
        self.price_button.setFixedHeight(30)
        self.price_button.clicked.connect(self.show_price_dialog)

        inner = QHBoxLayout(self.price_button)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(0)

        left = QWidget()
        left.setObjectName("PriceButtonLeft")
        left_row = QHBoxLayout(left)
        left_row.setContentsMargins(11, 0, 11, 0)
        left_row.setSpacing(6)
        self.price_button_icon = QLabel()
        self.price_button_icon.setPixmap(
            make_icon("copies", _styles.get_current_theme()["TEXT_SECONDARY"],
                      13).pixmap(13, 13))
        left_row.addWidget(self.price_button_icon)
        self.price_button_pages = QLabel()
        self.price_button_pages.setObjectName("PriceButtonPages")
        left_row.addWidget(self.price_button_pages)
        inner.addWidget(left)

        right = QWidget()
        right.setObjectName("PriceButtonRight")
        right_row = QHBoxLayout(right)
        right_row.setContentsMargins(12, 0, 10, 0)
        right_row.setSpacing(6)
        self.price_button_amount = QLabel()
        self.price_button_amount.setObjectName("PriceButtonAmount")
        right_row.addWidget(self.price_button_amount)
        chevron = QLabel()
        chevron.setPixmap(make_icon(
            "chevron", _styles.get_current_theme()["SUCCESS"], 12).pixmap(12, 12))
        right_row.addWidget(chevron)
        inner.addWidget(right)

        hl.addWidget(self.price_button)
        hl.addSpacing(8)
        self.price_button.setVisible(False)

        self.btn_theme = QPushButton()
        self.btn_theme.setProperty("cssClass", "ghost")
        self.btn_theme.setFixedSize(34, 30)
        self.btn_theme.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme.setToolTip("Toggle light / dark theme  (Ctrl+T)")
        self.btn_theme.setIconSize(QSize(18, 18))
        self.btn_theme.clicked.connect(self.toggle_app_theme)
        hl.addWidget(self.btn_theme)
        right_layout.addWidget(header)

        # Stack: 0 = home screen, 1 = document tabs
        self.stack = QStackedWidget()
        right_layout.addWidget(self.stack, 1)

        self.home_view = HomeView()
        self.home_view.open_requested.connect(lambda: self.open_file())
        self.home_view.tool_requested.connect(self._on_sidebar_tool)
        self.home_view.recent_requested.connect(self._open_recent)
        self.home_view.clear_recent_requested.connect(self._clear_recent)
        self.home_view.recent_pin_toggled.connect(self.toggle_pin)
        self.home_view.recent_removed.connect(self.remove_recent)
        self.stack.addWidget(self.home_view)

        self.tab_widget = QTabWidget()
        self.tab_widget.setTabsClosable(True)
        self.tab_widget.setMovable(True)
        self.tab_widget.setDocumentMode(True)
        self.tab_widget.tabCloseRequested.connect(self._close_tab)
        self.tab_widget.currentChanged.connect(self._on_tab_changed)

        self.btn_new_tab = QPushButton()
        self.btn_new_tab.setFixedSize(30, 28)
        self.btn_new_tab.setProperty("cssClass", "ghost")
        self.btn_new_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new_tab.setToolTip("New Tab")
        self.btn_new_tab.setIconSize(QSize(16, 16))
        self.btn_new_tab.clicked.connect(self._add_new_tab)
        self.tab_widget.setCornerWidget(self.btn_new_tab)

        # Qt's stock close glyph does not match the icon set; supply our own.
        from PyQt6.QtWidgets import QTabBar
        self.tab_widget.tabBar().setElideMode(Qt.TextElideMode.ElideRight)
        self.tab_widget.tabBar().setExpanding(False)
        self.stack.addWidget(self.tab_widget)

        self._recent_files = self._load_recent()
        self.home_view.set_recent_files(self._ordered_recent(), self._pinned_recent())

        self._add_new_tab()
        self.show_home()

    def _build_quick_bar(self):
        """Compact strip of the commands people reach for constantly."""
        from PyQt6.QtWidgets import QFrame

        bar = QWidget()
        bar.setObjectName("QuickBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)

        def button(icon, tip, slot, name):
            btn = QPushButton()
            btn.setProperty("cssClass", "ghost")
            btn.setFixedSize(30, 30)
            btn.setIconSize(QSize(17, 17))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(tip)
            btn.setProperty("iconName", icon)
            btn.clicked.connect(slot)
            lay.addWidget(btn)
            setattr(self, name, btn)
            return btn

        def divider():
            line = QFrame()
            line.setObjectName("QuickSep")
            line.setFixedSize(1, 18)
            lay.addSpacing(4)
            lay.addWidget(line)
            lay.addSpacing(4)

        button("save", "Save  (Ctrl+S)", self.save_file, "btn_quick_save")
        divider()
        button("undo", "Undo  (Ctrl+Z)", self.undo, "btn_quick_undo")
        button("redo", "Redo  (Ctrl+Y)", self.redo, "btn_quick_redo")
        divider()
        button("zoom_out", "Zoom out  (Ctrl+-)", self.zoom_out, "btn_quick_zoom_out")

        self.zoom_box = QComboBox()
        self.zoom_box.setEditable(True)
        self.zoom_box.setFixedWidth(94)
        self.zoom_box.setToolTip("Zoom level")
        self.zoom_box.addItems(["Fit width", "Fit page", "50%", "75%", "100%",
                                "125%", "150%", "200%", "400%"])
        self.zoom_box.setCurrentText("100%")
        self.zoom_box.activated.connect(self._on_zoom_choice)
        self.zoom_box.lineEdit().returnPressed.connect(self._on_zoom_typed)
        lay.addWidget(self.zoom_box)

        button("zoom_in", "Zoom in  (Ctrl++)", self.zoom_in, "btn_quick_zoom_in")
        divider()
        button("print", "Print  (Ctrl+P)", self.show_print_dialog, "btn_quick_print")
        button("search", "Find  (Ctrl+F)", self.show_find_bar, "btn_quick_find")
        return bar

    # ========================
    # Zoom
    # ========================

    def zoom_in(self):
        if self.page_preview:
            self.page_preview.zoom_in()
            self._refresh_zoom_box()

    def zoom_out(self):
        if self.page_preview:
            self.page_preview.zoom_out()
            self._refresh_zoom_box()

    def fit_width(self):
        if self.page_preview:
            self.page_preview.fit_to_width()
            self._refresh_zoom_box("Fit width")

    def fit_page(self):
        if self.page_preview:
            self.page_preview.fit_to_page()
            self._refresh_zoom_box("Fit page")

    def _on_zoom_choice(self, index):
        text = self.zoom_box.itemText(index)
        if text == "Fit width":
            self.fit_width()
        elif text == "Fit page":
            self.fit_page()
        else:
            self._apply_zoom_text(text)

    def _on_zoom_typed(self):
        self._apply_zoom_text(self.zoom_box.currentText())

    def _apply_zoom_text(self, text):
        """Accept '150', '150%' or 'x1.5' without complaining."""
        cleaned = text.strip().lower().replace("%", "").replace("x", "")
        try:
            value = float(cleaned)
        except ValueError:
            self._refresh_zoom_box()
            return
        if value <= 8:            # entered as a factor rather than a percentage
            value *= 100
        if self.page_preview:
            self.page_preview.set_zoom(value / 100.0)
        self._refresh_zoom_box()

    def _refresh_zoom_box(self, label=None):
        if not hasattr(self, "zoom_box"):
            return
        preview = self.page_preview
        text = label if label else (
            f"{round(preview._zoom * 100)}%" if preview else "100%")
        self.zoom_box.blockSignals(True)
        self.zoom_box.setCurrentText(text)
        self.zoom_box.blockSignals(False)

    # ========================
    # Home screen / navigation
    # ========================

    def show_home(self, nav_key: str = "home"):
        """Bring the welcome screen forward without disturbing what is open."""
        self.stack.setCurrentIndex(0)
        self.sidebar.set_active(nav_key)
        self.home_view.set_recent_files(self._ordered_recent(), self._pinned_recent())
        self._sync_document_entry()
        # The document stays open, so the title must keep naming it. Clearing it
        # here is what made visiting Home look like the file had been closed.
        if not self._has_any_document():
            self.setWindowTitle("PDF Manager Pro")

    def show_documents(self):
        """Bring the open documents forward."""
        self.stack.setCurrentIndex(1)
        self._sync_document_entry()
        if self._has_any_document():
            self.sidebar.set_active("document")

    def _sync_document_entry(self):
        """Keep the sidebar's "Document" row in step with what is open."""
        tab = self._current_tab
        has_doc = bool(tab and tab.pdf_doc)
        label = os.path.basename(tab.current_file) if (has_doc and tab.current_file) else "Document"
        self.sidebar.set_document_entry(has_doc, label)

    def _has_any_document(self):
        for i in range(self.tab_widget.count()):
            tab = self.tab_widget.widget(i)
            if isinstance(tab, DocumentTab) and tab.pdf_doc:
                return True
        return False

    def _on_sidebar_navigate(self, key):
        if key == "home":
            self.show_home()
        elif key == "document":
            self.show_documents()
        elif key == "open":
            self.open_file()
        elif key == "recent":
            # Recent files live on the home screen; select Recent, not Home.
            self.show_home(nav_key="recent")

    def _on_new_pdf(self):
        """The primary sidebar action: start a fresh document from images."""
        self._add_new_tab()
        self.show_documents()
        self.open_file()

    def _on_sidebar_tool(self, key):
        handlers = {
            "merge": self.show_merge_dialog,
            "split": self.show_split_dialog,
            "convert": self.show_convert_dialog,
            "compress": self.compress_file,
            "protect": self.show_password_dialog,
            "watermark": self.show_watermark_dialog,
            "numbers": self.show_page_numbers_dialog,
            "rearrange": self.show_rearrange_dialog,
            "print": self.show_print_dialog,
            "find": self.show_find_bar,
        }
        needs_doc = {"split", "compress", "protect", "watermark", "numbers",
                     "rearrange", "print", "find"}
        if key in needs_doc and not self.pdf_doc:
            self.statusbar.showMessage("Open a PDF first to use this tool", 4000)
            return
        handler = handlers.get(key)
        if handler:
            handler()

    # ========================
    # Recent files
    # ========================


    # ========================
    # Properties for backward compatibility
    # ========================

    @property
    def _current_tab(self) -> DocumentTab:
        return self.tab_widget.currentWidget()

    @property
    def pdf_doc(self):
        tab = self._current_tab
        return tab.pdf_doc if tab else None

    @pdf_doc.setter
    def pdf_doc(self, value):
        tab = self._current_tab
        if tab:
            tab.pdf_doc = value

    @property
    def current_file(self):
        tab = self._current_tab
        return tab.current_file if tab else None

    @current_file.setter 
    def current_file(self, value):
        tab = self._current_tab
        if tab:
            tab.current_file = value

    @property
    def thumbnail_view(self):
        tab = self._current_tab
        return tab.thumbnail_view if tab else None

    @property
    def page_preview(self):
        tab = self._current_tab
        return tab.page_preview if tab else None

    @property
    def drop_zone(self):
        tab = self._current_tab
        return tab.drop_zone if tab else None

    @property
    def splitter(self):
        tab = self._current_tab
        return tab.splitter if tab else None

    @property
    def thumbnail_loader(self):
        tab = self._current_tab
        return tab.thumbnail_loader if tab else None

    @thumbnail_loader.setter
    def thumbnail_loader(self, value):
        tab = self._current_tab
        if tab:
            tab.thumbnail_loader = value

    @property
    def _target_page_after_load(self):
        tab = self._current_tab
        return tab._target_page_after_load if tab else 0

    @_target_page_after_load.setter
    def _target_page_after_load(self, value):
        tab = self._current_tab
        if tab:
            tab._target_page_after_load = value

    # ========================
    # Tab management
    # ========================

    def _add_new_tab(self):
        """Add a new empty tab."""
        tab = DocumentTab()
        tab.page_preview.page_visible_changed.connect(self._on_preview_page_visible_changed)
        # Connect thumbnail signals
        tab.thumbnail_view.page_selected.connect(self._on_page_selected)
        tab.thumbnail_view.pages_delete_requested.connect(self._on_delete_requested)
        tab.thumbnail_view.pages_rotate_requested.connect(self._on_rotate_requested)
        tab.thumbnail_view.pages_extract_requested.connect(self._on_extract_requested)
        tab.thumbnail_view.text_extract_requested.connect(self._on_text_extract_requested)
        tab.thumbnail_view.pages_reordered.connect(self._on_pages_reordered)
        tab.thumbnail_view.itemSelectionChanged.connect(self._update_ui_state)
        
        idx = self.tab_widget.addTab(tab, "New Tab")
        self.tab_widget.setCurrentIndex(idx)
        self._style_tab_close_buttons()
        return tab

    def _style_tab_close_buttons(self):
        """Give every tab a close button drawn from the app's icon set."""
        from PyQt6.QtWidgets import QTabBar, QPushButton
        import ui.styles as styles
        from ui.icons import make_icon
        colour = styles.get_current_theme()["TEXT_MUTED"]
        bar = self.tab_widget.tabBar()
        for i in range(bar.count()):
            existing = bar.tabButton(i, QTabBar.ButtonPosition.RightSide)
            if isinstance(existing, QPushButton):
                existing.setIcon(make_icon("close", colour, 13))
                continue
            btn = QPushButton()
            btn.setProperty("cssClass", "ghost")
            btn.setFixedSize(18, 18)
            btn.setIconSize(QSize(13, 13))
            btn.setIcon(make_icon("close", colour, 13))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, w=self.tab_widget.widget(i):
                                self._close_tab(self.tab_widget.indexOf(w)))
            bar.setTabButton(i, QTabBar.ButtonPosition.RightSide, btn)

    def _close_tab(self, index):
        """Close a tab."""
        tab = self.tab_widget.widget(index)
        if not isinstance(tab, DocumentTab):
            return
        
        if tab.pdf_doc and tab.pdf_doc.is_modified:
            self.tab_widget.setCurrentIndex(index)
            reply = QMessageBox.question(
                self, "Save changes",
                "Do you want to save changes before closing this tab?",
                QMessageBox.StandardButton.Save |
                QMessageBox.StandardButton.Discard |
                QMessageBox.StandardButton.Cancel
            )
            if reply == QMessageBox.StandardButton.Save:
                self.save_file()
                # The save can fail -- the file held open by another program.
                # The tab used to close regardless, taking the unsaved pages
                # and the rescue copy with it. The failure has already been
                # explained; the tab stays so nothing is lost.
                if tab.pdf_doc.is_modified:
                    return
            elif reply == QMessageBox.StandardButton.Cancel:
                return
        
        if tab.thumbnail_loader and tab.thumbnail_loader.isRunning():
            tab.thumbnail_loader.cancel()
            tab.thumbnail_loader.wait()
        
        bar = getattr(tab, "search_bar", None)
        if bar is not None:
            bar._stop_worker()

        if tab.pdf_doc:
            tab.pdf_doc.close()
        
        self.tab_widget.removeTab(index)
        self._release_tab(tab)
        self._update_total_counter()

        # Always keep at least one tab
        if self.tab_widget.count() == 0:
            self._add_new_tab()

        # Nothing left open -> back to the welcome screen
        if not self._has_any_document():
            self.show_home()

    def _release_tab(self, tab):
        """Give back everything a closed tab was holding.

        removeTab only detaches the page from the bar; the widget itself, its
        thumbnails, its rendered page images and its preview cache all stay
        alive. Fifteen files opened and closed three times over cost 380 MB
        that was never returned, because of this one missing step.
        """
        if tab is None:
            return
        try:
            loader = getattr(tab, "thumbnail_loader", None)
            if loader is not None:
                if loader.isRunning():
                    loader.cancel()
                    loader.wait(3000)
                tab.thumbnail_loader = None
                _drop_connections(loader)
                loader.deleteLater()
            preview = getattr(tab, "page_preview", None)
            if preview is not None:
                preview.set_document(None)      # drops the pixmap cache
            view = getattr(tab, "thumbnail_view", None)
            if view is not None:
                view.clear()
        except Exception as e:
            from core import crash_guard
            crash_guard.note("releasing a closed tab", e)
        tab.setParent(None)
        tab.deleteLater()

    def _on_tab_changed(self, index):
        """When the user switches tabs."""
        tab = self.tab_widget.widget(index)
        if not isinstance(tab, DocumentTab):
            return
        self._update_ui_state()
        self._update_page_counter()
        self._sync_document_entry()
        if tab.current_file:
            self.setWindowTitle(f"PDF Manager Pro — {os.path.basename(tab.current_file)}")
        else:
            self.setWindowTitle("PDF Manager Pro")

    # ========================
    # Find in document
    # ========================

    def show_find_bar(self):
        tab = self._current_tab
        if not tab or not tab.pdf_doc:
            self.statusbar.showMessage("Open a PDF first to search in it", 4000)
            return
        tab.search_bar.set_document(
            tab.current_file, getattr(tab.pdf_doc, "password", None),
            snapshot=lambda t=tab: (t.pdf_doc.snapshot()
                                    if t.pdf_doc is not None
                                    and t.pdf_doc.is_modified else None))
        tab.search_bar.open_bar()

    def find_next(self):
        tab = self._current_tab
        if tab and tab.search_bar.isVisible():
            tab.search_bar.next_hit()

    def find_previous(self):
        tab = self._current_tab
        if tab and tab.search_bar.isVisible():
            tab.search_bar.prev_hit()

    def go_to_page(self, page_num: int):
        """Scroll the viewer to a page, clamped to the document."""
        tab = self._current_tab
        if not tab or not tab.pdf_doc:
            return
        total = tab.pdf_doc.page_count
        page_num = max(0, min(page_num, total - 1))
        tab.page_preview.show_page(page_num)
        if tab.thumbnail_view.count() > page_num:
            tab.thumbnail_view.blockSignals(True)
            tab.thumbnail_view.setCurrentRow(page_num)
            tab.thumbnail_view.blockSignals(False)
        self._update_page_counter()

    def step_page(self, delta: int):
        tab = self._current_tab
        if not tab or not tab.pdf_doc:
            return
        current = max(0, tab.thumbnail_view.currentRow())
        self.go_to_page(current + delta)

    def _on_page_number_entered(self):
        """The spin box is 1-based; the document is 0-based."""
        self.go_to_page(self.spin_page.value() - 1)

    def focus_page_box(self):
        """Ctrl+G puts the cursor in the page number box."""
        if self.page_nav.isVisible():
            self.spin_page.setFocus()
            self.spin_page.selectAll()

    def _refresh_tab_titles(self):
        """Mark tabs whose document has unsaved edits."""
        for i in range(self.tab_widget.count()):
            tab = self.tab_widget.widget(i)
            if not isinstance(tab, DocumentTab):
                continue
            if tab.current_file:
                name = os.path.basename(tab.current_file)
            elif tab.pdf_doc:
                name = "Untitled"
            else:
                name = "New Tab"
            dirty = bool(tab.pdf_doc and tab.pdf_doc.is_modified)
            title = ("\u25CF  " + name) if dirty else name
            if self.tab_widget.tabText(i) != title:
                self.tab_widget.setTabText(i, title)
            self.tab_widget.setTabToolTip(
                i, (tab.current_file or name) +
                ("  —  unsaved changes" if dirty else ""))

    def _open_documents(self):
        """Every tab that currently holds a document, in tab order."""
        found = []
        for i in range(self.tab_widget.count()):
            tab = self.tab_widget.widget(i)
            if isinstance(tab, DocumentTab) and tab.pdf_doc:
                found.append(tab)
        return found

    def total_page_count(self) -> int:
        """Pages across every open tab, whichever one is on screen."""
        total = 0
        for tab in self._open_documents():
            try:
                total += tab.pdf_doc.page_count
            except Exception:
                pass            # a document closed underneath us
        return total

    # ------------------------------------------------------------------
    # Job price
    # ------------------------------------------------------------------


    def _update_total_counter(self):
        """The single name every page change already calls.

        What it drives is now the one header button, owned by the pricing
        mixin; the separate page-count chip it used to fill has gone.
        """
        self._update_price()

    def _update_page_counter(self):
        """Update the page counter label."""
        self._update_total_counter()
        tab = self._current_tab
        if tab and tab.pdf_doc:
            current_page = 1
            if tab.thumbnail_view.currentRow() >= 0:
                current_page = tab.thumbnail_view.currentRow() + 1
            total = tab.pdf_doc.page_count
            self.page_counter_label.setText(f"Page {current_page} / {total}")
            # The page box on the right says the same; showing both put
            # "Page 1 / 6" twice in one strip.
            self.page_counter_label.setVisible(False)

            self.page_nav.setVisible(True)
            self.spin_page.blockSignals(True)
            self.spin_page.setMaximum(max(1, total))
            self.spin_page.setValue(current_page)
            self.spin_page.blockSignals(False)
            self.lbl_page_total.setText(f"/ {total}")
            self.btn_prev_page.setEnabled(current_page > 1)
            self.btn_next_page.setEnabled(current_page < total)
        else:
            self.page_counter_label.setText("No file open")
            self.page_counter_label.setVisible(True)
            if hasattr(self, "page_nav"):
                self.page_nav.setVisible(False)

    def _toggle_sidebar(self, checked):
        tab = self._current_tab
        if tab:
            tab.thumbnail_view.setVisible(checked)
            if tab.pdf_doc:
                QTimer.singleShot(50, tab.page_preview.fit_to_width)


    def _create_statusbar(self):
        """Status bar with file info, privacy note and version pill."""
        import ui.styles as styles
        from ui.icons import make_icon

        self.statusbar = QStatusBar()
        self.statusbar.setSizeGripEnabled(False)
        self.setStatusBar(self.statusbar)

        shield = QLabel()
        shield.setPixmap(make_icon("shield", styles.get_current_theme()["SUCCESS"], 15)
                         .pixmap(QSize(15, 15)))
        self.statusbar.addWidget(shield)

        self.privacy_label = QLabel("Secure & Private  ·  Your files never leave your device")
        self.statusbar.addWidget(self.privacy_label)

        # Empty until there is one; the header already says so when not.
        self.file_info_label = QLabel("")
        self.statusbar.addWidget(self.file_info_label, 1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(200)
        self.progress_bar.setMaximumHeight(8)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)
        self.statusbar.addPermanentWidget(self.progress_bar)

        self.version_pill = QLabel(f"Version {APP_VERSION}")
        self.statusbar.addPermanentWidget(self.version_pill)

        self._refresh_status_pills()

    def _connect_signals(self):
        """Linking thumbnail signals to actions - now handled per-tab in _add_new_tab."""
        pass


    def toggle_app_theme(self):
        """Flip light/dark and restyle every piece of chrome."""
        import ui.styles as styles
        from ui.icons import clear_cache
        styles.toggle_theme()
        clear_cache()

        # Qt goes through a list of every widget here and calls some of them
        # back. If Python tidied up at that moment, the widgets of a window
        # already closed were deleted while still on the list, and the program
        # ended on the spot. The tidying waits until Qt is done.
        tidying = gc.isenabled()
        gc.disable()
        try:
            app = QApplication.instance()
            app.setStyleSheet(styles.get_main_stylesheet())
            self.setStyleSheet(styles.get_main_stylesheet())
        finally:
            if tidying:
                gc.enable()

        self.sidebar.apply_theme()
        self.home_view.apply_theme()
        if hasattr(self, "btn_theme"):
            self.btn_theme.setToolTip(
                "Switch to light theme  (Ctrl+T)" if styles.is_dark()
                else "Switch to dark theme  (Ctrl+T)")
        self._refresh_action_icons()
        self._refresh_status_pills()
        self._style_tab_close_buttons()

        for i in range(self.tab_widget.count()):
            tab = self.tab_widget.widget(i)
            if isinstance(tab, DocumentTab):
                tab.thumbnail_view.setStyleSheet(styles.get_thumbnail_stylesheet())
                tab.page_preview.refresh_theme()
                tab.search_bar.apply_theme()
                if not tab.pdf_doc:
                    tab.drop_zone.setStyleSheet(styles.get_drop_zone_stylesheet())

    def _refresh_action_icons(self):
        """Recolour toolbar/menu glyphs for the active theme."""
        import ui.styles as styles
        from ui.icons import make_icon
        t = styles.get_current_theme()
        c = t["TEXT_SECONDARY"]
        mapping = {
            "open_action": "open", "save_action": "save", "merge_action": "merge",
            "split_action": "split", "convert_action": "convert",
            "rearrange_action": "rearrange", "print_action": "print",
            "compress_action": "compress", "protect_action": "protect",
            "watermark_action": "watermark", "numbers_action": "numbers",
            "undo_action": "undo",
            "toggle_sidebar_action": "sidebar",
        }
        for attr, icon in mapping.items():
            action = getattr(self, attr, None)
            if action is not None:
                action.setIcon(make_icon(icon, c, 22))

        for name, icon in (("btn_quick_save", "save"), ("btn_quick_undo", "undo"),
                           ("btn_quick_redo", "redo"),
                           ("btn_quick_zoom_in", "zoom_in"),
                           ("btn_quick_zoom_out", "zoom_out"),
                           ("btn_quick_print", "print"),
                           ("btn_quick_find", "search")):
            btn = getattr(self, name, None)
            if btn is not None:
                btn.setIcon(make_icon(icon, c, 17))

        if hasattr(self, "btn_prev_page"):
            self.btn_prev_page.setIcon(make_icon("chevron_left", c, 16))
            self.btn_next_page.setIcon(make_icon("chevron", c, 16))
        if hasattr(self, "btn_theme"):
            self.btn_theme.setIcon(
                make_icon("sun" if styles.is_dark() else "moon", c, 18))
        if hasattr(self, "btn_new_tab"):
            self.btn_new_tab.setIcon(make_icon("plus", c, 16))

    def _refresh_status_pills(self):
        import ui.styles as styles
        if hasattr(self, "privacy_label"):
            t = styles.get_current_theme()
            quiet = f"color: {t['TEXT_SECONDARY']}; font-size: 12px;"
            self.privacy_label.setStyleSheet(quiet)
            self.file_info_label.setStyleSheet(quiet + " padding-left: 14px;")
        if hasattr(self, "version_pill"):
            self.version_pill.setStyleSheet(styles.get_statusbar_pill_stylesheet("success"))

    def _update_ui_state(self):
        if not hasattr(self, 'save_action'): return
        if self.thumbnail_view is None:
            return
        """Updates the status of widgets based on the presence of an open file."""
        has_doc = self.pdf_doc is not None
        has_selection = has_doc and len(self.thumbnail_view.get_selected_pages()) > 0

        self.save_action.setEnabled(has_doc)
        self.save_as_action.setEnabled(has_doc)
        self.close_action.setEnabled(has_doc)
        self.print_action.setEnabled(has_doc)
        self.rearrange_action.setEnabled(has_doc)
        self.split_action.setEnabled(has_doc)
        self.compress_action.setEnabled(has_doc)
        self.protect_action.setEnabled(has_doc)
        self.watermark_action.setEnabled(has_doc)
        self.numbers_action.setEnabled(has_doc)
        self.undo_action.setEnabled(has_doc and self.pdf_doc.can_undo)
        self.redo_action.setEnabled(has_doc and self.pdf_doc.can_redo)
        self.delete_pages_action.setEnabled(has_selection)
        self.rotate_cw_action.setEnabled(has_selection)
        self.rotate_ccw_action.setEnabled(has_selection)
        self.rotate_180_action.setEnabled(has_selection)
        self.extract_pages_action.setEnabled(has_selection)

        if hasattr(self, "quick_bar"):
            self.quick_bar.setVisible(has_doc)
            self.btn_quick_save.setEnabled(has_doc)
            self.btn_quick_undo.setEnabled(has_doc and self.pdf_doc.can_undo)
            self.btn_quick_redo.setEnabled(has_doc and self.pdf_doc.can_redo)
            self._refresh_zoom_box()
            self._refresh_tab_titles()

        if hasattr(self, "sidebar"):
            self._sync_document_entry()
            self.sidebar.set_tools_enabled(
                has_doc, {"split", "compress", "protect", "watermark", "numbers",
                          "rearrange", "print"})

        if self.drop_zone is not None:
            self.drop_zone.setVisible(not has_doc)
        if self.splitter is not None:
            self.splitter.setVisible(has_doc)

    # ========================
    # Open / Save / Close
    # ========================


    # ========================
    # Loading Thumbnails
    # ========================


    # ========================
    # ========================

    # ========================
    # Help
    # ========================


    # ========================
    # Text
    # ========================


    # ========================
    # ========================

    # ========================
    # Images dropped on the window -> PDF
    # ========================


    # ========================
    # Close Text
    # ========================

    

    def closeEvent(self, event):
        """When the window is closed."""
        for i in range(self.tab_widget.count()):
            tab = self.tab_widget.widget(i)
            if isinstance(tab, DocumentTab) and tab.pdf_doc:
                if tab.pdf_doc.is_modified:
                    self.tab_widget.setCurrentIndex(i)
                    reply = QMessageBox.question(
                        self, "Save changes",
                        f"Save changes to {os.path.basename(tab.current_file or 'Untitled')}?",
                        QMessageBox.StandardButton.Save |
                        QMessageBox.StandardButton.Discard |
                        QMessageBox.StandardButton.Cancel
                    )
                    if reply == QMessageBox.StandardButton.Save:
                        self.save_file()
                        if tab.pdf_doc.is_modified:
                            # Not saved after all: the program stays open,
                            # with the work in it, rather than closing on it.
                            event.ignore()
                            return
                    elif reply == QMessageBox.StandardButton.Cancel:
                        event.ignore()
                        return
                
        # A running find would otherwise be a QThread destroyed while active.
        self._stop_all_search_workers()
        # Everything open is closed here, and nothing is remembered: the next
        # start is an empty window.
        self.close_all_documents()
        self.forget_session()
        event.accept()

    def _stop_all_search_workers(self):
        for i in range(self.tab_widget.count()):
            tab = self.tab_widget.widget(i)
            bar = getattr(tab, "search_bar", None)
            if bar is not None:
                bar._stop_worker()
