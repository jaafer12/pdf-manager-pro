from typing import Optional
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QSplitter, QLabel
from PyQt6.QtCore import Qt
from ui.thumbnail_view import ThumbnailView
from ui.page_preview import PagePreview
from ui.search_bar import SearchBar
from ui.styles import get_drop_zone_stylesheet
from core.pdf_operations import PDFDocument


class DocumentTab(QWidget):
    """A single tab containing a PDF viewer with thumbnails and preview."""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pdf_doc: Optional[PDFDocument] = None
        self.current_file: Optional[str] = None
        self.thumbnail_loader = None
        self._target_page_after_load = 0
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Drop zone (shown when no file is open)
        self.drop_zone = QLabel("\U0001F4C4 Drag PDF files or pictures here\nor press Open to choose a file")
        self.drop_zone.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_zone.setMinimumHeight(200)
        self.drop_zone.setStyleSheet(get_drop_zone_stylesheet())
        
        # Splitter with thumbnail + preview
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.thumbnail_view = ThumbnailView()
        self.page_preview = PagePreview()
        
        self.splitter.addWidget(self.thumbnail_view)
        self.splitter.addWidget(self.page_preview)
        self.splitter.setSizes([350, 750])
        self.splitter.setVisible(False)
        
        # Find bar sits above the viewer and is hidden until Ctrl+F.
        self.search_bar = SearchBar()
        self.search_bar.hit_selected.connect(self.page_preview.scroll_to_hit)
        self.search_bar.highlights_changed.connect(
            self.page_preview.set_search_highlights)

        layout.addWidget(self.drop_zone)
        layout.addWidget(self.search_bar)
        layout.addWidget(self.splitter)
    
    def has_document(self):
        return self.pdf_doc is not None
