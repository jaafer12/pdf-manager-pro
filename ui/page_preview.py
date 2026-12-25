from typing import Any, Dict, List, Optional, Tuple
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QScrollArea, QGraphicsDropShadowEffect, QFrame, QSizePolicy, QScrollBar
)
from PyQt6.QtCore import Qt, pyqtSignal, QPoint, QRect, QTimer, QEvent
from PyQt6.QtGui import QPixmap, QImage, QColor, QWheelEvent, QMouseEvent, QCursor

from ui import styles

# The most pixels a page is drawn at, and the most the drawn pages may hold
# between them. See PagePreview._drawing_zoom.
MAX_PAGE_PIXELS = 16_000_000
MAX_CACHE_BYTES = 400 * 1024 * 1024
SHADOW_MAX_PIXELS = 12_000_000


class HighlightOverlay(QWidget):
    """Transparent layer that draws search hits above the page image."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setStyleSheet("background: transparent;")
        self._rects = []
        self._active = None
        self._zoom = 1.0

    def set_data(self, rects, active_rect, zoom):
        self._rects = rects or []
        self._active = active_rect
        self._zoom = zoom
        self.setVisible(bool(self._rects))
        self.update()

    def paintEvent(self, event):
        if not self._rects:
            return
        from PyQt6.QtGui import QPainter, QPen
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for r in self._rects:
            x0, y0, x1, y1 = (v * self._zoom for v in r)
            is_active = self._active is not None and tuple(r) == tuple(self._active)
            colour = QColor(255, 145, 0, 130) if is_active else QColor(255, 224, 0, 105)
            painter.fillRect(int(x0), int(y0), int(x1 - x0), int(y1 - y0), colour)
            if is_active:
                painter.setPen(QPen(QColor(226, 110, 0), 2))
                painter.drawRect(int(x0), int(y0), int(x1 - x0), int(y1 - y0))
        painter.end()


class PageImage(QWidget):
    """The page's picture, stretched to the widget as it is painted.

    A QLabel stretching its picture keeps a stretched copy at the size shown,
    which for a large page at a high zoom is half a gigabyte; this paints
    only what is on screen and keeps nothing.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap = QPixmap()

    def setPixmap(self, pixmap: QPixmap):
        self._pixmap = pixmap
        self.update()

    def pixmap(self) -> QPixmap:
        return self._pixmap

    def paintEvent(self, event):
        if self._pixmap.isNull():
            return
        from PyQt6.QtGui import QPainter
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(self.rect(), self._pixmap)
        painter.end()


class PageCard(QFrame):
    """
    A single page container with realistic paper elevation,
    subtle border, and modern drop shadow.
    """
    double_clicked = pyqtSignal(int)

    def __init__(self, page_num: int, parent=None):
        super().__init__(parent)
        self.page_num = page_num
        self.setFrameShape(QFrame.Shape.NoFrame)

        # The sheet itself always stays white (it is paper); only the border and
        # the shadow follow the theme.
        self.refresh_theme()

        # Soft realistic ambient drop shadow (Tailwind/Modern UI style)
        self.shadow = QGraphicsDropShadowEffect(self)
        self.shadow.setBlurRadius(24)
        self.shadow.setOffset(0, 6)
        self.shadow.setColor(QColor(15, 23, 42, 50))
        self.setGraphicsEffect(self.shadow)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.image_label = PageImage()
        layout.addWidget(self.image_label)

        # Sits above image_label, which would otherwise paint over the hits.
        self.overlay = HighlightOverlay(self)
        self.overlay.setVisible(False)

        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def set_highlights(self, rects, active_rect=None, zoom=1.0):
        """Rectangles are in PDF points; the overlay scales them to the pixmap."""
        self.overlay.setGeometry(0, 0, self.width(), self.height())
        self.overlay.set_data(rects, active_rect, zoom)
        if rects:
            self.overlay.raise_()

    def refresh_theme(self):
        t = styles.get_current_theme()
        self.setStyleSheet(f"""
            PageCard {{
                background-color: #FFFFFF;
                border: 1px solid {t['BORDER_STRONG']};
                border-radius: 4px;
            }}
        """)

    def set_pixmap(self, pixmap: QPixmap, width: int = 0, height: int = 0):
        """Show the page at width x height, stretching a picture drawn smaller.

        A large page is drawn at fewer pixels than it is shown at (see
        MAX_PAGE_PIXELS), so the size comes from the page, not the picture.
        """
        width = width or pixmap.width()
        height = height or pixmap.height()
        self.image_label.setPixmap(pixmap)
        self.setFixedSize(width, height)
        # The shadow is drawn by painting the whole card into a picture of
        # its own: 500 MB for one A0 page at 400%. Past a size where nobody
        # can see the card's edges anyway, it goes.
        self.shadow.setEnabled(width * height <= SHADOW_MAX_PIXELS)
        self.overlay.setGeometry(0, 0, width, height)
        self.overlay.raise_()

    def set_placeholder_size(self, w: int, h: int):
        self.setFixedSize(w, h)

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit(self.page_num)
        super().mouseDoubleClickEvent(event)


class PagePreview(QWidget):
    """
    Continuous virtualized scroll view for viewing PDF pages.
    Only creates UI widgets for pages that are actively visible on the screen,
    allowing instantaneous loading of 10,000+ page documents.
    """
    page_visible_changed = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pdf_doc: Optional[Any] = None
        self._zoom = 1.0
        
        # Virtualization data
        self._page_sizes: List[Tuple[float, float]] = []
        self._page_geometry: List[Tuple[int, int, int]] = [] # y_offset, w, h
        self._active_widgets: Dict[int, Tuple[QWidget, PageCard, QLabel]] = {}
        
        self._pixmap_cache: Dict[Tuple[int, int], QPixmap] = {}
        # Pages already reported as unrenderable, so scrolling past one
        # repeatedly does not write the same entry over and over.
        self._render_failures: set = set()
        self._pixmap_cache_limit = 60
        self._highlights: Dict[int, list] = {}
        self._active_hit = None          # (page, rect)
        self._last_visible_page = 0
        self._is_panning = False
        self._pan_start_pos = QPoint()
        self._block_scroll_events = False

        self._setup_ui()
        
        # Rendering timer to batch virtualized updates during fast scrolling
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(15)  # 60fps debounce
        self._render_timer.timeout.connect(self._render_visible_pages)

    def _setup_ui(self):
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Main Scroll Area
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        self._apply_scroll_style()

        # Virtual Canvas Widget
        self.canvas_widget = QWidget()
        self.canvas_widget.setStyleSheet("background-color: transparent;")
        # No Layout - we position elements absolutely for blazing fast virtualization
        
        self.scroll_area.setWidget(self.canvas_widget)
        self.scroll_area.verticalScrollBar().valueChanged.connect(self._on_viewport_scrolled)
        self.scroll_area.viewport().installEventFilter(self)

        layout.addWidget(self.scroll_area)

        # Empty state label
        self.empty_label = QLabel("No PDF loaded.", self)
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._apply_empty_style()

    def _apply_scroll_style(self):
        t = styles.get_current_theme()
        self.scroll_area.setStyleSheet(f"""
            QScrollArea {{
                background-color: {t['CANVAS_BG']};
                border: none;
            }}
            QScrollBar:vertical {{
                border: none;
                background: {t['SURFACE_ALT']};
                width: 14px;
                border-radius: 7px;
            }}
            QScrollBar::handle:vertical {{
                background: {t['BORDER_STRONG']};
                min-height: 30px;
                border-radius: 7px;
                margin: 2px;
            }}
            QScrollBar::handle:vertical:hover {{ background: {t['TEXT_MUTED']}; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                border: none; background: none; height: 0px;
            }}
        """)

    def _apply_empty_style(self):
        t = styles.get_current_theme()
        self.empty_label.setStyleSheet(
            f"color: {t['TEXT_MUTED']}; font-size: 16px; background: transparent;")

    def refresh_theme(self):
        """Repaint the viewer chrome after a light/dark switch."""
        self._apply_scroll_style()
        self._apply_empty_style()
        t = styles.get_current_theme()
        for _container, card, lbl in self._active_widgets.values():
            card.refresh_theme()
            lbl.setStyleSheet(
                f"color: {t['TEXT_SECONDARY']}; font-size: 13px; "
                "font-weight: 500; background: transparent;")

    def set_document(self, pdf_doc: Any):
        """Loads a PDF document instantly via virtualization."""
        self._pdf_doc = pdf_doc
        self._pixmap_cache.clear()
        self._render_failures.clear()
        self._clear_active_widgets()
        
        if not self._pdf_doc or self._pdf_doc.page_count == 0:
            self.empty_label.show()
            self._page_sizes = []
            self._page_geometry = []
            self.canvas_widget.setFixedSize(0, 0)
            return

        self.empty_label.hide()
        self._page_sizes = []

        # Instant read of page sizes
        for i in range(self._pdf_doc.page_count):
            try:
                w, h = self._pdf_doc.get_page_size(i)
            except Exception:
                w, h = 595.0, 842.0  # Default A4
            self._page_sizes.append((w, h))

        # A document opens at its true size: 100% means one PDF point maps to
        # one screen pixel, so an A4 page looks like an A4 page. This used to
        # fit the page to the window instead, which meant the zoom box read a
        # different number every time depending on the window width.
        self._zoom = 1.0
        self._update_geometry()
        self._render_visible_pages()

    def _clear_active_widgets(self):
        """Destroys all actively rendered widgets."""
        for container, card, label in self._active_widgets.values():
            container.deleteLater()
        self._active_widgets.clear()

    def _update_geometry(self):
        """Recalculates absolute Y positions and heights for all pages without creating UI elements."""
        if not self._page_sizes:
            return
            
        self._page_geometry = []
        current_y = 30
        max_w = 0
        
        for w, h in self._page_sizes:
            zw = int(w * self._zoom)
            zh = int(h * self._zoom)
            self._page_geometry.append((current_y, zw, zh))
            
            # Each page gets 40px spacing + 25px for the label text below it
            current_y += zh + 65
            if zw > max_w:
                max_w = zw
                
        # Expand canvas width to fit the widest page + some margins
        canvas_width = max(max_w + 100, self.scroll_area.viewport().width())
        self.canvas_widget.setFixedSize(canvas_width, current_y)

    def _on_viewport_scrolled(self):
        """Triggers the virtualized rendering on scroll."""
        if not self._block_scroll_events:
            self._render_timer.start()

    def _render_visible_pages(self):
        """
        VIRTUALIZATION ENGINE:
        Only creates and renders QWidgets for pages that intersect the visible viewport.
        Destroys widgets that scroll out of view.
        Allows instant navigation in 10,000+ page PDFs.
        """
        if not self._page_geometry or not self._pdf_doc:
            return
            
        vp_y = self.scroll_area.verticalScrollBar().value()
        vp_h = self.scroll_area.viewport().height()
        canvas_w = self.canvas_widget.width()
        
        # Pre-render buffer: 800px above and below current view
        visible_start = vp_y - 800
        visible_end = vp_y + vp_h + 800
        
        visible_indices = set()
        
        # Find intersecting pages
        for i, (y, w, h) in enumerate(self._page_geometry):
            if y + h + 65 >= visible_start and y <= visible_end:
                visible_indices.add(i)
            elif y > visible_end:
                break # Sequential layout allows early exit!
                
        # 1. Destroy out-of-view widgets
        for i in list(self._active_widgets.keys()):
            if i not in visible_indices:
                container, _, _ = self._active_widgets.pop(i)
                container.deleteLater()
                
        # 2. Create newly visible widgets and update geometry
        zoom_key = int(round(self._zoom * 100))
        
        for i in visible_indices:
            y, w, h = self._page_geometry[i]
            x = (canvas_w - w) // 2 # Center horizontally
            
            if i not in self._active_widgets:
                # Create on the fly!
                container = QWidget(self.canvas_widget)
                
                card = PageCard(i, container)
                card.double_clicked.connect(self._on_card_double_clicked)
                
                lbl_num = QLabel(f"Page {i + 1} of {self._pdf_doc.page_count}", container)
                lbl_num.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl_num.setStyleSheet(
                    f"color: {styles.get_current_theme()['TEXT_SECONDARY']}; "
                    "font-size: 13px; font-weight: 500; background: transparent;")
                
                container.show()
                self._active_widgets[i] = (container, card, lbl_num)
                
            # Grab references
            container, card, lbl_num = self._active_widgets[i]
            
            # Reposition in case canvas was resized or zoom changed
            container.setGeometry(x, y, w, h + 30)
            card.setGeometry(0, 0, w, h)
            lbl_num.setGeometry(0, h + 8, w, 20)
            
            # Search highlights for this page
            page_rects = self._highlights.get(i)
            active = None
            if self._active_hit and self._active_hit[0] == i:
                active = self._active_hit[1]
            card.set_highlights(page_rects, active, self._zoom)

            # Set Pixmap
            cache_key = (i, zoom_key)
            if cache_key in self._pixmap_cache:
                card.set_pixmap(self._pixmap_cache[cache_key], w, h)
            else:
                try:
                    pixmap = self._pdf_doc.get_page_pixmap(
                        i, zoom=self._drawing_zoom(i))
                    if pixmap:
                        self._cache_pixmap(cache_key, pixmap)
                        card.set_pixmap(pixmap, w, h)
                except Exception as e:
                    # The card stays blank either way, but a blank card with
                    # no explanation anywhere is what makes such a fault
                    # impossible to chase afterwards.
                    if i not in self._render_failures:
                        self._render_failures.add(i)
                        from core import crash_guard
                        crash_guard.note("rendering page %d" % (i + 1), e)

        self._detect_active_page()

    def _drawing_zoom(self, index: int) -> float:
        """The zoom a page is drawn at: the one on screen, up to a ceiling.

        Eight A0 drawings at 400% held 4.6 GB, 6.2 GB at the peak -- each page
        a picture of 9536 x 13480 -- which is more than many machines have.
        Past MAX_PAGE_PIXELS the page is drawn smaller and stretched to its
        size on screen. An A4 page stays under it: 400% of A4 is about 8
        million pixels, 12.5 million on a screen set to 125%.
        """
        # In dots of the screen, not Qt's: at 125% a page drawn at the zoom
        # alone was stretched by a quarter and every letter in it was soft.
        wanted = self._zoom * max(1.0, self.devicePixelRatioF())
        try:
            w, h = self._page_sizes[index]
        except (IndexError, TypeError):
            return wanted
        pixels = w * h * wanted * wanted
        if pixels <= MAX_PAGE_PIXELS:
            return wanted
        return wanted * (MAX_PAGE_PIXELS / pixels) ** 0.5

    def _cache_pixmap(self, key, pixmap):
        """Stores a rendered page, evicting the oldest entries past the limit.

        The limit is on memory as well as on the number of pages: sixty
        pages at 400% of A0 would be gigabytes.
        """
        self._pixmap_cache[key] = pixmap

        def held():
            return sum(p.width() * p.height() * 4
                       for p in self._pixmap_cache.values())

        while len(self._pixmap_cache) > 1 and (
                len(self._pixmap_cache) > self._pixmap_cache_limit
                or held() > MAX_CACHE_BYTES):
            self._pixmap_cache.pop(next(iter(self._pixmap_cache)))

    def _detect_active_page(self):
        """Identifies the page centered in the viewport based on virtualization data."""
        if not self._page_geometry or self._block_scroll_events:
            return
            
        vp_center_y = self.scroll_area.verticalScrollBar().value() + (self.scroll_area.viewport().height() // 2)
        
        closest_page = 0
        min_dist = float('inf')
        
        for i, (y, w, h) in enumerate(self._page_geometry):
            card_center_y = y + (h // 2)
            dist = abs(card_center_y - vp_center_y)
            if dist < min_dist:
                min_dist = dist
                closest_page = i
                
        if closest_page != self._last_visible_page:
            self._last_visible_page = closest_page
            self.page_visible_changed.emit(closest_page)

    def set_search_highlights(self, by_page: dict):
        """by_page maps a page index to a list of PDF-point rectangles."""
        self._highlights = by_page or {}
        if not self._highlights:
            self._active_hit = None
        self._render_visible_pages()

    def scroll_to_hit(self, page_num: int, rect):
        """Bring a specific match into view and mark it as the active one."""
        if not self._page_geometry or not (0 <= page_num < len(self._page_geometry)):
            return
        self._active_hit = (page_num, rect)

        y, _w, _h = self._page_geometry[page_num]
        # Put the match a third of the way down the viewport rather than at the
        # very top, so the surrounding text is visible too.
        offset = int(rect[1] * self._zoom)
        viewport_h = self.scroll_area.viewport().height()
        target = max(0, y + offset - viewport_h // 3)

        self._block_scroll_events = True
        self.scroll_area.verticalScrollBar().setValue(target)
        self._last_visible_page = page_num
        self.page_visible_changed.emit(page_num)
        QTimer.singleShot(100, lambda: setattr(self, "_block_scroll_events", False))
        self._render_visible_pages()

    def show_page(self, page_num: int):
        """Smoothly scrolls the continuous view to the specified page using absolute geometry."""
        if not self._page_geometry or page_num < 0 or page_num >= len(self._page_geometry):
            return
            
        self._block_scroll_events = True
        target_y, _, _ = self._page_geometry[page_num]
        
        self.scroll_area.verticalScrollBar().setValue(max(0, target_y - 20))
        self._last_visible_page = page_num
        self.page_visible_changed.emit(page_num)
        
        QTimer.singleShot(100, lambda: setattr(self, '_block_scroll_events', False))
        self._render_visible_pages()

    # ==========================================
    # Hand / Pan Tool (Click & Drag to Scroll)
    # ==========================================
    
    def eventFilter(self, source, event) -> bool:
        if source == self.scroll_area.viewport():
            if event.type() == QEvent.Type.MouseButtonPress:
                if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
                    self._is_panning = True
                    self._pan_start_pos = event.pos()
                    self.scroll_area.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                    return True
                    
            elif event.type() == QEvent.Type.MouseMove:
                if self._is_panning:
                    delta = event.pos() - self._pan_start_pos
                    self._pan_start_pos = event.pos()
                    
                    h_bar = self.scroll_area.horizontalScrollBar()
                    v_bar = self.scroll_area.verticalScrollBar()
                    
                    h_bar.setValue(h_bar.value() - delta.x())
                    v_bar.setValue(v_bar.value() - delta.y())
                    return True
                    
            elif event.type() == QEvent.Type.MouseButtonRelease:
                if self._is_panning and event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
                    self._is_panning = False
                    self.scroll_area.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
                    return True
                    
        return super().eventFilter(source, event)

    # ==========================================
    # Smart Double Click Zoom
    # ==========================================
    
    def _on_card_double_clicked(self, page_num: int):
        # Double click zooms in, double click again returns to the 100% the
        # document opened at.
        if abs(self._zoom - 1.0) < 0.1:
            self.set_zoom(1.8)
        else:
            self.set_zoom(1.0)

    # ==========================================
    # Zoom Controls
    # ==========================================
    
    def set_zoom(self, zoom: float):
        """Sets the zoom factor and updates page geometry."""
        self._zoom = max(0.25, min(zoom, 4.0))
        self._update_geometry()
        self._render_visible_pages()

    def zoom_in(self):
        """Increases zoom level by 20%."""
        self.set_zoom(self._zoom + 0.20)

    def zoom_out(self):
        """Decreases zoom level by 20%."""
        self.set_zoom(self._zoom - 0.20)

    def fit_to_width(self):
        """Fits page width to the available viewport width."""
        if not self._page_sizes:
            return
        max_w = max(w for w, h in self._page_sizes)
        vp_w = self.scroll_area.viewport().width() - 80
        if vp_w < 300: vp_w = 800  # Fallback for uninitialized layout
        
        if max_w > 0 and vp_w > 0:
            target_zoom = vp_w / max_w
            self.set_zoom(min(target_zoom, 2.5))

    def fit_to_page(self):
        """Fits an entire page inside the viewport."""
        if not self._page_sizes:
            return
        first_w, first_h = self._page_sizes[0]
        vp_w = self.scroll_area.viewport().width() - 80
        vp_h = self.scroll_area.viewport().height() - 80
        if first_w > 0 and first_h > 0 and vp_w > 0 and vp_h > 0:
            zoom_w = vp_w / first_w
            zoom_h = vp_h / first_h
            self.set_zoom(min(zoom_w, zoom_h))

    # ==========================================
    # Mouse Wheel & Keyboard Navigation
    # ==========================================
    
    def wheelEvent(self, event: QWheelEvent):
        """Handles Ctrl + Wheel for zooming, normal Wheel for smooth scrolling."""
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self.zoom_in()
            else:
                self.zoom_out()
            event.accept()
        else:
            super().wheelEvent(event)

    def resizeEvent(self, event):
        """Updates geometry and re-renders visible pages when resized."""
        super().resizeEvent(event)
        self.empty_label.setGeometry(0, 0, self.width(), self.height())
        self._update_geometry()
        self._render_timer.start()

