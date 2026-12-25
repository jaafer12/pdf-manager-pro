from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo
from PyQt6.QtGui import (QPainter, QImage, QPixmap, QPageLayout, QFont, QColor,
                         QPen)
from PyQt6.QtCore import QRectF, Qt
from typing import List, Optional

from core.pdf_operations import PDFDocument

# A small red mark at the top of the first sheet, so a printed file can be
# found in a stack and stapled without reading any of it.
FIRST_SHEET_MARK = "1"
MARK_COLOR = QColor(214, 26, 26)
MARK_STRIP_INCHES = 0.22        # band reserved above the page
MARK_TEXT_INCHES = 0.15         # cap height of the digit


# What a printed page is judged at. Above this the raster gets larger and
# slower with nothing to show for it on paper. See PDFPrinter.render_dpi_for.
RENDER_DPI_CAP = 300


def mark_sheet_for(chunks):
    """Which sheet (by position in the job) holds the job's first page."""
    pages = [page for chunk in chunks for page in chunk if page is not None]
    if not pages:
        return None
    first = min(pages)
    for index, chunk in enumerate(chunks):
        if first in chunk:
            return index
    return None


class PDFPrinter:
    def __init__(self, pdf_doc: PDFDocument):
        self.pdf_doc = pdf_doc

    def get_available_printers(self) -> List[str]:
        return [p.printerName() for p in QPrinterInfo.availablePrinters()]

    def _get_grid_for_nup(self, n: int, direction: str = 'horizontal'):
        if direction == 'horizontal':
            if n == 2: return 2, 1, 'landscape'
            if n == 4: return 2, 2, 'portrait'
            if n == 6: return 3, 2, 'landscape'
            if n == 9: return 3, 3, 'portrait'
            if n == 16: return 4, 4, 'portrait'
        else:
            if n == 2: return 1, 2, 'portrait'
            if n == 4: return 2, 2, 'portrait'
            if n == 6: return 2, 3, 'portrait'
            if n == 9: return 3, 3, 'portrait'
            if n == 16: return 4, 4, 'portrait'
        return 1, 1, 'portrait'

    @staticmethod
    def mark_strip_height(dpi: float) -> float:
        """The band kept clear at the top of the sheet for the mark.

        The page is shifted down by this much rather than being drawn over, so
        the mark can never land on top of the document's own content.
        """
        return max(6.0, dpi * MARK_STRIP_INCHES)

    @staticmethod
    def draw_first_sheet_mark(painter: QPainter, left: float, top: float,
                              width: float, dpi: float,
                              text: str = FIRST_SHEET_MARK) -> None:
        """Draw the mark centred in its band. Deliberately small."""
        font = QFont("Arial")
        font.setBold(True)
        font.setPixelSize(max(6, int(round(dpi * MARK_TEXT_INCHES))))
        painter.save()
        try:
            painter.setFont(font)
            painter.setPen(QPen(MARK_COLOR))
            painter.drawText(
                QRectF(left, top, width, PDFPrinter.mark_strip_height(dpi)),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                text)
        finally:
            painter.restore()

    @staticmethod
    def render_dpi_for(printer: QPrinter) -> int:
        """How finely to rasterise a page for this device.

        Not the device's own resolution. A page is drawn into the sheet by
        scaling, so the raster only has to be fine enough to look right on
        paper, and 300 dpi is what a printed page is judged at. Asking for the
        device's full figure costs everything and buys nothing:

            120 dpi     992 x 1404      5.6 MB    0.016 s a page
            300 dpi    2480 x 3509     34.8 MB    0.032 s
            600 dpi    4959 x 7017    139.2 MB    0.113 s
           1200 dpi    9917 x 14034   556.7 MB    0.468 s

        A 23-page job took 13 seconds at 600 dpi and 3.3 at 300, with the
        window frozen for the whole of it. On a 1200 dpi device it would have
        been the best part of a minute.

        The printer itself stays at its own resolution -- that is what decides
        how large the page lands on the sheet, and lowering it is what printed
        documents into a corner. This caps the picture, not the page.
        """
        device = printer.resolution()
        if device <= 0:
            return RENDER_DPI_CAP
        return min(device, RENDER_DPI_CAP)

    def print_document(self, printer: QPrinter, page_numbers: List[int],
                       grayscale: bool = False, scale_mode: str = 'fit',
                       custom_scale: float = 100.0, orientation: str = 'auto',
                       pages_per_sheet: int = 1, layout_direction: str = 'horizontal',
                       draw_border: bool = False,
                       mark_first_sheet: bool = False,
                       on_sheet=None) -> bool:
        painter = QPainter()
        try:
            # None in the list is a place left blank: the empty back of a
            # sheet in a job turned over by hand (see duplex.backs_in_feed_order).
            first = next((p for p in page_numbers if p is not None), None)
            if first is None:
                return False

            first_page_pixmap = self.pdf_doc.get_page_thumbnail(first,
                                                                max_size=500)
            img_w, img_h = first_page_pixmap.width(), first_page_pixmap.height()

            cols, rows, auto_orient = self._get_grid_for_nup(pages_per_sheet,
                                                             layout_direction)

            # Ask for the orientation that suits the content.
            if pages_per_sheet > 1:
                wanted = (QPageLayout.Orientation.Landscape
                          if auto_orient == 'landscape'
                          else QPageLayout.Orientation.Portrait)
            elif orientation == 'landscape' or (orientation == 'auto' and img_w > img_h):
                wanted = QPageLayout.Orientation.Landscape
            else:
                wanted = QPageLayout.Orientation.Portrait

            self.refresh_area(printer)
            turned = self.turn_sheet(printer, wanted)

            if not painter.begin(printer):
                # Usually the printer is off, unreachable, or the user cancelled
                # the driver's own connection dialog.
                raise RuntimeError(
                    "The printer did not accept the job. It may be switched "
                    "off, disconnected, or the connection was cancelled.")

            # Only the painter knows the area the device really gave us. Using
            # the requested page rect instead is what caused the clipping.
            sheet = painter.viewport()

            chunks = [page_numbers[i:i + pages_per_sheet]
                      for i in range(0, len(page_numbers), pages_per_sheet)]
            # The mark is for finding where the file starts in a printed
            # stack, so it goes on the sheet with the first page on it. That
            # was always the first sheet sent, which with Reverse pages on is
            # the one holding the last page.
            marked = mark_sheet_for(chunks) if mark_first_sheet else None

            for sheet_idx, chunk in enumerate(chunks):
                if sheet_idx > 0:
                    printer.newPage()
                    sheet = painter.viewport()

                # A long job is several seconds of drawing with the window
                # unable to repaint. Say which sheet is being drawn, so the
                # wait is a job in progress rather than a program that stopped.
                if on_sheet is not None:
                    try:
                        on_sheet(sheet_idx + 1, len(chunks))
                    except Exception:
                        pass

                sheet_dpi = self.true_dpi(printer)

                # Only the first sheet carries the mark, and only when asked.
                strip = (self.mark_strip_height(sheet_dpi)
                         if sheet_idx == marked else 0.0)
                if strip:
                    self.draw_first_sheet_mark(painter, 0.0, 0.0,
                                               sheet.width(), sheet_dpi)

                sub_rects = self.cell_rects(sheet.width(), sheet.height(),
                                            cols, rows, layout_direction, strip)

                for i, page_num in enumerate(chunk):
                    if page_num is None:
                        continue            # left blank on purpose
                    zoom = self.render_dpi_for(printer) / 72.0
                    pixmap = self.pdf_doc.get_page_pixmap(page_num, zoom)
                    image = pixmap.toImage()

                    if grayscale:
                        image = image.convertToFormat(QImage.Format.Format_Grayscale8)

                    target_bounds = sub_rects[i]
                    margin = 10 if pages_per_sheet > 1 else 0
                    avail_w = max(1.0, target_bounds.width() - margin * 2)
                    avail_h = max(1.0, target_bounds.height() - margin * 2)

                    # Turn the page when the sheet could not be turned, or
                    # when the choice was left to us. Without the first of
                    # these, a landscape page asked for on a printer that
                    # refuses landscape came out upright and small on a tall
                    # sheet -- which is what asking for landscape was meant to
                    # avoid.
                    if orientation == 'auto' or not turned:
                        image = self._orient_to_fit(image, avail_w, avail_h)

                    img_w, img_h = image.width(), image.height()

                    # The scale at which this image is its true physical
                    # size on this device. It used to be 1.0, because the page
                    # was rasterised at the device's own resolution; now that
                    # the raster is capped, "actual size" is no longer one
                    # image pixel per device dot. Getting this wrong printed
                    # the page at half size in Actual and Shrink.
                    natural = (self.true_dpi(printer) /
                               self.render_dpi_for(printer))

                    if scale_mode == 'fit' or pages_per_sheet > 1:
                        ratio = min(avail_w / img_w, avail_h / img_h)
                    elif scale_mode == 'shrink':
                        ratio = min(natural, min(avail_w / img_w,
                                                 avail_h / img_h))
                    elif scale_mode == 'custom':
                        ratio = natural * custom_scale / 100.0
                    else:                       # 'actual' and anything unknown
                        ratio = natural

                    new_w = img_w * ratio
                    new_h = img_h * ratio

                    # Centre it, and never let it start off the sheet.
                    x_offset = target_bounds.left() + margin + (avail_w - new_w) / 2
                    y_offset = target_bounds.top() + margin + (avail_h - new_h) / 2
                    target_rect = QRectF(x_offset, y_offset, new_w, new_h)

                    painter.drawImage(target_rect, image)

                    if draw_border:
                        painter.setPen(Qt.GlobalColor.gray)
                        painter.drawRect(target_rect)

            return True
        except Exception as e:
            raise RuntimeError(f"Error occurred while printing: {str(e)}")
        finally:
            if painter.isActive():
                painter.end()

    @staticmethod
    def cell_rects(sheet_w, sheet_h, cols, rows, direction, top=0.0):
        """Where each page of a sheet goes, in order: across then down, or
        down then across. The preview asks this too, so the two agree."""
        cell_w = sheet_w / cols
        cell_h = (sheet_h - top) / rows
        if direction == 'vertical':
            places = [(c, r) for c in range(cols) for r in range(rows)]
        else:
            places = [(c, r) for r in range(rows) for c in range(cols)]
        return [QRectF(c * cell_w, top + r * cell_h, cell_w, cell_h)
                for c, r in places]

    @staticmethod
    def set_paper(printer, size) -> bool:
        """Put a paper size on the printer, area to draw in and all.

        On Windows the area a printer hands the painter lags one paper behind:
        right after A3 is set, the Brother MFC-T4500DW still offers the 206 x
        293 mm of A4, so the page came out A4-sized in the middle of the A3
        sheet; after A5, the EPSON AM-C550 and the Brother both still offer
        A4's 201 x 289 mm, so the page ran off the A5 sheet. The paper itself
        was right all along, and so was the preview, which measures the paper.
        Setting the same size a second time brings the area up to date: 291 x
        414 for A3 and 142 x 204 for A5, what the drivers report.
        """
        if not printer.setPageSize(size):
            return False
        printer.setPageSize(size)
        return True

    @classmethod
    def refresh_area(cls, printer) -> None:
        """Bring the area to draw in up to date with the paper, however the
        paper was set -- Page Setup included."""
        try:
            cls.set_paper(printer, printer.pageLayout().pageSize())
        except Exception:
            pass    # the area stays as it was; the job is still worth sending

    @staticmethod
    def true_dpi(printer) -> int:
        """Dots to the inch on the paper now set.

        resolution() is the figure for the printer's usual paper. Both EPSONs
        here go from 600 to 420 on A3, and Actual size, reckoned at 600, came
        out nearly half as large again.
        """
        dpi = printer.resolution()
        # Only a real printer answers this; writing a PDF, Qt always says 1200.
        if printer.outputFormat() == QPrinter.OutputFormat.NativeFormat:
            dpi = printer.physicalDpiX() or dpi
        return dpi if dpi > 0 else 300

    @staticmethod
    def turn_sheet(printer, wanted) -> bool:
        """Turn the paper, and say whether it really turned.

        setPageLayout() is refused by four of the nine printers on this
        machine -- an HP PageWide Pro 452dw and 577, OneNote and a Canon
        SELPHY all answer False and stay upright -- while setPageOrientation()
        is accepted by every one of them. It is the same lesson the paper size
        taught: hand the driver the one thing that changed, not a whole layout
        it then has to validate.

        The answer matters beyond tidiness. Nothing else in this method knows
        the sheet stayed upright, so a page asked for in landscape would be
        drawn upright on it and come out small.
        """
        try:
            if printer.pageLayout().orientation() == wanted:
                return True
        except Exception:
            pass
        try:
            if printer.setPageOrientation(wanted):
                return printer.pageLayout().orientation() == wanted
        except Exception:
            pass
        try:
            layout = printer.pageLayout()
            layout.setOrientation(wanted)
            printer.setPageLayout(layout)
            return printer.pageLayout().orientation() == wanted
        except Exception:
            return False

    @staticmethod
    def _orient_to_fit(image, avail_w, avail_h):
        """Rotate the page a quarter turn when that fits the sheet better.

        Compares how large the page can be drawn either way and only turns it
        when the gain is real, so a page that already fits is left alone.
        """
        w, h = image.width(), image.height()
        if not w or not h:
            return image
        upright = min(avail_w / w, avail_h / h)
        turned = min(avail_w / h, avail_h / w)
        if turned > upright * 1.02:
            from PyQt6.QtGui import QTransform
            return image.transformed(QTransform().rotate(90),
                                     Qt.TransformationMode.SmoothTransformation)
        return image
