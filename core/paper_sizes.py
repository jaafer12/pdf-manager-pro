# -*- coding: utf-8 -*-
"""
The sizes a printer's driver does not list.

The paper list in the print window is whatever Windows says the printer takes,
which is right for a printer installed with its maker's own driver. It is not
right for one installed with a generic driver: an EPSON AM-C550 -- an A3
machine -- installed through the Microsoft IPP Class Driver reports fourteen
sizes, and A3 is not among them, so A3 could not be asked for at all. Windows
itself reports the same fourteen, so this is not Qt losing anything.

Setting A3 on that printer works: it reports a printable area of 3437 x 4891
dots at 300 dpi, which is A3 less its margins. So the size is added to the
list, marked as one the driver did not offer, and what happens when it is
chosen is checked before anything is printed -- an HP PageWide P57750, which
really is an A4 machine, answers A3 with a printable area 196 dots tall, and
that is caught in the window rather than on paper.

Design & development: Jaafer Sabah
"""
from PyQt6.QtGui import QPageSize

# The sizes worth offering when a driver does not mention them. Office paper
# only: an exotic size that is genuinely absent is absent for a reason, and a
# long list of sizes nobody has is worse than a short one.
COMMON_SIZE_IDS = (
    QPageSize.PageSizeId.A3,
    QPageSize.PageSizeId.A4,
    QPageSize.PageSizeId.A5,
    QPageSize.PageSizeId.A6,
    QPageSize.PageSizeId.B4,
    QPageSize.PageSizeId.B5,
    QPageSize.PageSizeId.Letter,
    QPageSize.PageSizeId.Legal,
    QPageSize.PageSizeId.Tabloid,
)

TOLERANCE_MM = 2.0


def _millimetres(size):
    mm = size.size(QPageSize.Unit.Millimeter)
    return mm.width(), mm.height()


def same_size(one, other, tolerance=TOLERANCE_MM) -> bool:
    """Whether two sizes are the same sheet, by measurement rather than name.

    Names cannot be compared: the same A3 is called "A3", "A3 297 x 420 mm"
    and "A3 (11.7 x 16.5 in)" by three of the printers on this machine.
    """
    a_w, a_h = _millimetres(one)
    b_w, b_h = _millimetres(other)
    return abs(a_w - b_w) <= tolerance and abs(a_h - b_h) <= tolerance


def missing_sizes(supported):
    """The common sizes this printer's driver did not list, in order.

    Pure arithmetic on Qt's own table -- no driver is loaded, because loading
    one costs between a fifth of a second and, on a sleeping network printer,
    the best part of a minute.
    """
    have = list(supported or ())
    found = []
    for size_id in COMMON_SIZE_IDS:
        size = QPageSize(size_id)
        if any(same_size(size, existing) for existing in have):
            continue
        if any(same_size(size, already) for already in found):
            continue
        found.append(size)
    return found


def printable_area_is_usable(layout, dpi, size, least=0.5) -> bool:
    """Whether the printer says it can actually put ink on this sheet.

    A driver asked for a sheet its machine cannot hold answers with margins
    larger than the paper, which comes back as a printable area with no height
    at all. Anything under half the sheet (or `least` of it) is treated the
    same way: whatever it would print, it would not be the page.
    """
    rect = layout.paintRectPixels(dpi)
    if rect.width() <= 0 or rect.height() <= 0:
        return False
    width_mm, height_mm = _millimetres(size)
    if width_mm <= 0 or height_mm <= 0:
        return False
    wide_enough = rect.width() / (width_mm / 25.4 * dpi) > least
    tall_enough = rect.height() / (height_mm / 25.4 * dpi) > least
    return wide_enough and tall_enough
