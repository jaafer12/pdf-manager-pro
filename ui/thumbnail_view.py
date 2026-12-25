from typing import Any, List

from PyQt6.QtWidgets import (
    QListWidget, QListWidgetItem, QMenu, QAbstractItemView, QApplication
)
from PyQt6.QtCore import Qt, pyqtSignal, QSize
from PyQt6.QtGui import QPixmap, QIcon, QAction

from ui.styles import get_thumbnail_stylesheet


def page_icon(pixmap: QPixmap) -> QIcon:
    """A page picture that stays as it is when its card is selected.

    Given only one picture, Qt makes the selected version itself by washing it
    in the highlight colour. On a page that meant a blue sheet you could no
    longer read, glaring in the dark theme. The card's purple frame already
    says which page is selected, so the page keeps its own picture.
    """
    icon = QIcon(pixmap)
    icon.addPixmap(pixmap, QIcon.Mode.Selected)
    return icon


class ThumbnailView(QListWidget):
    """
    """
    page_selected = pyqtSignal(int)
    pages_reordered = pyqtSignal(list)
    pages_delete_requested = pyqtSignal(list)
    pages_rotate_requested = pyqtSignal(list, int)
    pages_extract_requested = pyqtSignal(list)
    text_extract_requested = pyqtSignal(list)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListWidget.ViewMode.IconMode)
        # Static keeps the view laying items out sequentially. With Snap a
        # dropped card keeps whatever grid cell it landed in, so a single
        # file could end up stranded on the far side with a gap before it.
        self.setMovement(QListWidget.Movement.Static)
        self.setIconSize(QSize(150, 205))
        self.setGridSize(QSize(180, 260))
        self.setSpacing(10)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setWrapping(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setStyleSheet(get_thumbnail_stylesheet())
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.itemClicked.connect(self._on_item_clicked)
        
        # Disable horizontal scrollbar completely
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        
        # Increase width slightly to perfectly accommodate the vertical scrollbar
        self.setFixedWidth(240)
    
    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Center the items
        self.setGridSize(QSize(200, 260))

    def load_thumbnails(self, pdf_doc: Any, progress_callback: Any = None):
        """
        """
        self.clear()
        if not pdf_doc:
            return
            
        total_pages = pdf_doc.page_count
        for i in range(total_pages):
            pixmap = pdf_doc.get_page_thumbnail(i)
            item = QListWidgetItem(page_icon(pixmap), f"Page {i + 1}")
            item.setData(Qt.ItemDataRole.UserRole, i)
            # Center the text below the icon
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.addItem(item)
            
            if progress_callback:
                progress_callback(i + 1, total_pages)
                QApplication.processEvents()
    
    def get_selected_pages(self) -> List[int]:
        """
        """
        selected_items = self.selectedItems()
        pages = [item.data(Qt.ItemDataRole.UserRole) for item in selected_items]
        return sorted(pages)
    
    def get_page_order(self) -> List[int]:
        """
        """
        order = []
        for i in range(self.count()):
            item = self.item(i)
            order.append(item.data(Qt.ItemDataRole.UserRole))
        return order
    
    def _on_item_clicked(self, item: QListWidgetItem):
        page_num = item.data(Qt.ItemDataRole.UserRole)
        self.page_selected.emit(page_num)
    
    def dropEvent(self, event):
        """
        """
        super().dropEvent(event)
        self.pages_reordered.emit(self.get_page_order())
    
    def _show_context_menu(self, position):
        """
        """
        selected_pages = self.get_selected_pages()
        if not selected_pages:
            return
            
        menu = QMenu(self)
        menu.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        
        # Delete action
        del_text = "Delete Page" if len(selected_pages) == 1 else "Delete Selected Pages"
        del_action = menu.addAction(del_text)
        del_action.triggered.connect(lambda checked=False, p=selected_pages: self.pages_delete_requested.emit(p))
        
        menu.addSeparator()
        
        # Rotate actions
        rot_right_action = menu.addAction("Rotate 90° Right")
        rot_right_action.triggered.connect(lambda checked=False, p=selected_pages: self.pages_rotate_requested.emit(p, 90))
        
        rot_left_action = menu.addAction("Rotate 90° Left")
        rot_left_action.triggered.connect(lambda checked=False, p=selected_pages: self.pages_rotate_requested.emit(p, 270))
        
        rot_180_action = menu.addAction("Rotate 180°")
        rot_180_action.triggered.connect(lambda checked=False, p=selected_pages: self.pages_rotate_requested.emit(p, 180))
        
        menu.addSeparator()
        
        # Extract actions
        extract_pdf_action = menu.addAction("Extract as PDF")
        extract_pdf_action.triggered.connect(lambda checked=False, p=selected_pages: self.pages_extract_requested.emit(p))
        
        extract_text_action = menu.addAction("Extract Text")
        extract_text_action.triggered.connect(lambda checked=False, p=selected_pages: self.text_extract_requested.emit(p))
        
        menu.exec(self.mapToGlobal(position))
    
    def update_thumbnail(self, index: int, pixmap: QPixmap):
        """
        """
        if 0 <= index < self.count():
            item = self.item(index)
            item.setIcon(page_icon(pixmap))
    
    def remove_pages(self, page_numbers: List[int]):
        """
        """
        
        
        
        # Find visual indices corresponding to these original page numbers
        visual_indices_to_remove = []
        for i in range(self.count()):
            item = self.item(i)
            page_num = item.data(Qt.ItemDataRole.UserRole)
            if page_num in page_numbers:
                visual_indices_to_remove.append(i)
                
        # Sort in reverse to delete from bottom to top
        visual_indices_to_remove.sort(reverse=True)
        for i in visual_indices_to_remove:
            self.takeItem(i)
            
        # After removal, we need to update the text and internal page numbers 
        # to reflect the new continuous 0-indexed order
        for i in range(self.count()):
            item = self.item(i)
            item.setData(Qt.ItemDataRole.UserRole, i)
            item.setText(f"Page {i + 1}")
