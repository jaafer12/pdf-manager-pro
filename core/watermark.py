import os
import fitz
import tempfile

from core import locked
from typing import List, Tuple
from PyQt6.QtGui import QImage, QPainter, QFont, QColor
from PyQt6.QtCore import Qt, QRect

# Pixels in the picture of the text for every point of the page. It was one,
# which is 72 dpi: the letters printed soft, with steps along every curve.
# Four is 288 dpi, sharper than most printers print; the picture is almost all
# transparent, so the file grows by little.
SHARPNESS = 4


def text_watermark_image(text: str, font_size: int, color: Tuple[int, int, int],
                         opacity: float, angle: float = 0.0,
                         width: int = 595, height: int = 842,
                         sharpness: float = 1.0) -> QImage:
    """The text watermark for one page size, as a transparent picture.

    The file and the watermark window's preview are both drawn from this, so
    what the preview shows is what the page gets. `sharpness` draws the same
    picture with that many pixels to each point.
    """
    width = max(100, int(width))
    height = max(100, int(height))
    sharpness = max(1.0, float(sharpness))

    img = QImage(int(round(width * sharpness)), int(round(height * sharpness)),
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.scale(sharpness, sharpness)

    font = QFont("Arial", font_size, QFont.Weight.Bold)
    painter.setFont(font)

    qcolor = QColor(*color)
    qcolor.setAlphaF(opacity)
    painter.setPen(qcolor)

    painter.translate(width / 2.0, height / 2.0)
    painter.rotate(-angle)

    draw_rect = QRect(-width, -height, width * 2, height * 2)
    painter.drawText(draw_rect, Qt.AlignmentFlag.AlignCenter, text)
    painter.end()
    return img


def _render_text_to_image(text: str, font_size: int, color: Tuple[int, int, int],
                          opacity: float, angle: float = 0.0,
                          width: int = 595, height: int = 842,
                          sharpness: float = SHARPNESS) -> str:
    img = text_watermark_image(text, font_size, color, opacity, angle,
                               width, height, sharpness)
    fd, temp_path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    img.save(temp_path, "PNG")
    return temp_path


def _put_upright(page, shown_rect, image_path: str) -> None:
    """Put a picture where it is seen at shown_rect, the right way up.

    page.rect is the page as it is shown, turned or not, but a picture is
    placed in the page's own unturned coordinates. On a page turned a quarter
    the text came out reading up the page and off to one side, a quarter of
    the way from where the preview put it, and "Top Left" landed top right
    on its side.
    """
    page.insert_image(shown_rect * page.derotation_matrix,
                      filename=image_path, rotate=page.rotation)


def image_watermark_rect(page_width: float, page_height: float,
                         image_width: int, image_height: int,
                         position: str = 'center', scale: float = 0.5):
    """Where an image watermark goes on a page: (x0, y0, width, height).

    Shared by the file and the preview for the same reason as the text.
    """
    img_w = page_width * scale
    img_h = img_w * (image_height / max(1, image_width))

    if position == 'top-left' or position == 'Top Left':
        x0, y0 = 20, 20
    elif position == 'top-right' or position == 'Top Right':
        x0, y0 = page_width - img_w - 20, 20
    elif position == 'bottom-left' or position == 'Bottom Left':
        x0, y0 = 20, page_height - img_h - 20
    elif position == 'bottom-right' or position == 'Bottom Right':
        x0, y0 = page_width - img_w - 20, page_height - img_h - 20
    else:
        x0 = (page_width - img_w) / 2
        y0 = (page_height - img_h) / 2
    return x0, y0, img_w, img_h


def add_text_watermark(input_path: str, output_path: str, text: str,
                       font_size: int = 48, opacity: float = 0.3,
                       angle: float = 45, color: Tuple[int, int, int] = (128, 128, 128),
                       pages: List[int] = None) -> None:
    if os.path.abspath(input_path) == os.path.abspath(output_path):
        raise ValueError("Input and output paths cannot be the same.")

    doc = locked.open_pdf(input_path)
    lock = locked.lock_of(doc)
    temp_images = {}
    try:
        for i in range(len(doc)):
            if pages is not None and i not in pages:
                continue
                
            page = doc[i]
            rect = page.rect
            w = int(rect.width)
            h = int(rect.height)
            
            if (w, h) not in temp_images:
                temp_images[(w, h)] = _render_text_to_image(
                    text, font_size, color, opacity, angle=angle, width=w, height=h
                )
            
            temp_img = temp_images[(w, h)]
            _put_upright(page, fitz.Rect(0, 0, rect.width, rect.height), temp_img)

        # A locked file comes out locked, with its own password.
        locked.save(doc, output_path, lock, locked.password_for(input_path),
                    garbage=4, deflate=True)
    except Exception as e:
        raise RuntimeError(f"Failed to add text watermark: {str(e)}")
    finally:
        doc.close()
        for temp_path in temp_images.values():
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass    # a leftover temp file is not worth failing over

def add_image_watermark(input_path: str, output_path: str, image_path: str,
                        opacity: float = 0.3, position: str = 'center',
                        scale: float = 0.5, pages: List[int] = None) -> None:
    if os.path.abspath(input_path) == os.path.abspath(output_path):
        raise ValueError("Input and output paths cannot be the same.")

    doc = locked.open_pdf(input_path)
    lock = locked.lock_of(doc)
    temp_img = None
    try:
        img = QImage(image_path)
        if img.isNull():
            raise ValueError("Failed to load watermark images.")
            
        out_img = QImage(img.size(), QImage.Format.Format_ARGB32_Premultiplied)
        out_img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(out_img)
        painter.setOpacity(opacity)
        painter.drawImage(0, 0, img)
        painter.end()
        
        fd, temp_img = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        out_img.save(temp_img, "PNG")
        
        for i in range(len(doc)):
            if pages is not None and i not in pages:
                continue
                
            page = doc[i]
            rect = page.rect
            
            x0, y0, img_w, img_h = image_watermark_rect(
                rect.width, rect.height, img.width(), img.height(),
                position, scale)
                
            _put_upright(page, fitz.Rect(x0, y0, x0 + img_w, y0 + img_h), temp_img)

        locked.save(doc, output_path, lock, locked.password_for(input_path),
                    garbage=4, deflate=True)
    except Exception as e:
        raise RuntimeError(f"Failed to add watermark Images: {str(e)}")
    finally:
        doc.close()
        if temp_img and os.path.exists(temp_img):
            try:
                os.remove(temp_img)
            except OSError:
                pass        # a leftover temp file is not worth failing over
