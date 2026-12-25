# -*- coding: utf-8 -*-
"""
Asking the printer driver whether it will really use a paper size.

Setting a page size on a QPrinter records the size and lets Qt work out a page
layout from its own tables. That says what Qt thinks, not what the driver will
do, and the two can differ without a word: an HP PageWide Pro 452dw handed A3
prints A4, and a PageWide Pro 577 handed A3 prints Letter. Qt reports A3 all
the way to the moment the job is handed over.

Windows will answer the question properly. DocumentProperties takes a DEVMODE
asking for a paper and returns the DEVMODE the driver intends to use, so if the
driver means to substitute something else it says so here, before any paper
moves:

    HPA6A970 (HP PageWide Pro 452dw)  asked for A3 -> driver says A4
    HP PageWide Pro 577 MFP PCL-6     asked for A3 -> driver says Letter
    EPSON AM-C550 / Brother / Epson   asked for A3 -> driver says A3

Each question costs between 20 and 100 ms, because it loads the driver, so the
answers are kept.

Design & development: Jaafer Sabah
"""
import ctypes
import sys
from ctypes import wintypes
from typing import Optional

from PyQt6.QtGui import QPageSize

# The Windows paper numbers, for the sizes worth asking about. A size that is
# not here cannot be asked about this way and is left to the driver's own list.
DMPAPER_FOR = {
    QPageSize.PageSizeId.Letter: 1,
    QPageSize.PageSizeId.Tabloid: 3,
    QPageSize.PageSizeId.Legal: 5,
    QPageSize.PageSizeId.A3: 8,
    QPageSize.PageSizeId.A4: 9,
    QPageSize.PageSizeId.A5: 11,
    QPageSize.PageSizeId.B4: 12,
    QPageSize.PageSizeId.B5: 13,
    QPageSize.PageSizeId.A6: 70,
}

DM_OUT_BUFFER = 2
DM_IN_BUFFER = 8
DM_PAPERSIZE = 0x00000002
DM_DEFAULTSOURCE = 0x00000200

# The two ways of saying "whichever tray holds this paper". Not every driver
# takes both: an HP PageWide Pro 452dw ignores 7 and keeps the tray it had,
# an HP PageWide P57750 turns 15 into 7.
TRAY_AUTO = 7
TRAY_BY_PAPER = 15

_ANSWERS = {}


class _DEVMODE(ctypes.Structure):
    """Only as far as dmPaperSize is needed, but it must be laid out in full."""
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmOrientation", ctypes.c_short),
        ("dmPaperSize", ctypes.c_short),
        ("dmPaperLength", ctypes.c_short),
        ("dmPaperWidth", ctypes.c_short),
        ("dmScale", ctypes.c_short),
        ("dmCopies", ctypes.c_short),
        ("dmDefaultSource", ctypes.c_short),
        ("dmPrintQuality", ctypes.c_short),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


def is_available() -> bool:
    return sys.platform == "win32"


def paper_number(size) -> Optional[int]:
    """The Windows number for a size, or None if it has no ordinary one."""
    try:
        return DMPAPER_FOR.get(size.id())
    except Exception:
        return None


def _ask(printer_name: str, wanted: int) -> Optional[int]:
    """The paper number the driver intends to use, or None if it will not say."""
    answer = _ask_both(printer_name, wanted)
    return None if answer is None else answer[0]


def _ask_both(printer_name: str, wanted: int, tray: int = None):
    """(paper, tray) the driver intends to use for a paper, or None."""
    try:
        winspool = ctypes.WinDLL("winspool.drv")
    except Exception:
        return None

    handle = wintypes.HANDLE()
    try:
        if not winspool.OpenPrinterW(printer_name, ctypes.byref(handle), None):
            return None
    except Exception:
        return None

    try:
        needed = winspool.DocumentPropertiesW(0, handle, printer_name,
                                              None, None, 0)
        if needed <= 0:
            return None
        buffer = ctypes.create_string_buffer(needed)
        as_devmode = ctypes.cast(buffer, ctypes.POINTER(_DEVMODE))

        # The driver's own settings first, so everything else in the DEVMODE
        # stays as it is and only the paper is being asked about.
        if winspool.DocumentPropertiesW(0, handle, printer_name, as_devmode,
                                        None, DM_OUT_BUFFER) < 0:
            return None

        mode = as_devmode.contents
        mode.dmFields |= DM_PAPERSIZE
        mode.dmPaperSize = wanted
        if tray is not None:
            mode.dmFields |= DM_DEFAULTSOURCE
            mode.dmDefaultSource = tray
        if winspool.DocumentPropertiesW(0, handle, printer_name, as_devmode,
                                        as_devmode,
                                        DM_IN_BUFFER | DM_OUT_BUFFER) < 0:
            return None
        return (int(as_devmode.contents.dmPaperSize),
                int(as_devmode.contents.dmDefaultSource))
    except Exception:
        return None
    finally:
        try:
            winspool.ClosePrinter(handle)
        except Exception:
            pass    # the answer is already in hand; a stuck handle is Windows' own


def driver_keeps(printer_name: str, size, cache=None) -> Optional[bool]:
    """Whether this printer will print on this paper, as the driver sees it.

    True   the driver says it will use it
    False  the driver answered with a different paper: it would substitute
    None   nothing could be established -- an unusual size, or not Windows
    """
    if not printer_name or not is_available():
        return None
    wanted = paper_number(size)
    if wanted is None:
        return None

    if cache is None:
        cache = _ANSWERS
    key = (printer_name, wanted)
    if key in cache:
        return cache[key]

    answer = _ask(printer_name, wanted)
    verdict = None if answer is None else (answer == wanted)
    cache[key] = verdict
    return verdict


def automatic_tray(printer_name: str, paper: int) -> Optional[int]:
    """How to tell this printer to find the tray that holds a paper.

    One of the two numbers above, whichever its driver keeps, or None when it
    keeps neither and the tray has to be left alone.
    """
    if not printer_name or not paper or not is_available():
        return None
    for tray in (TRAY_AUTO, TRAY_BY_PAPER):
        answer = _ask_both(printer_name, paper, tray)
        if answer is not None and answer[1] == tray:
            return tray
    return None


def forget(printer_name: str = None) -> None:
    """Drop what was remembered, for a printer or for all of them."""
    if printer_name is None:
        _ANSWERS.clear()
        return
    for key in [k for k in _ANSWERS if k[0] == printer_name]:
        del _ANSWERS[key]
