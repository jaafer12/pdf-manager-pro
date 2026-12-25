# -*- coding: utf-8 -*-
"""
A printer's own settings (its DEVMODE): read them, show the driver's sheet for
them, and make the print job use what was chosen there.

Qt has no API for the driver's property pages, and none for handing a DEVMODE
to a QPrinter either. It prints with whatever this user's printer preferences
say at the moment it opens the printer. The choices made in the sheet -- paper
size, paper type, quality, tray, and every setting private to the driver --
used to be read back into a buffer of our own and then dropped: only copies,
colour, orientation and sides were copied across, and the job went out on the
old paper type with the old everything else.

adopt() closes that gap: it puts the chosen DEVMODE in as this user's
preferences for a moment, has Qt open the printer again so it takes it, and
puts the preferences back exactly as they were. Windows keeps its settings;
only this job carries the new ones. Should the program die inside that
moment, the old preferences are on disk and recover() restores them at the
next start.

Design & development: Jaafer Sabah
"""

import base64
import sys

IS_WINDOWS = sys.platform == "win32"

# DEVMODE field flags
DM_ORIENTATION = 0x00000001
DM_PAPERSIZE = 0x00000002
DM_PAPERLENGTH = 0x00000004
DM_PAPERWIDTH = 0x00000008
DM_COPIES = 0x00000100
DM_DEFAULTSOURCE = 0x00000200
DM_PRINTQUALITY = 0x00000400
DM_COLOR = 0x00000800
DM_DUPLEX = 0x00001000
DM_COLLATE = 0x00008000
DM_FORMNAME = 0x00010000
DM_MEDIATYPE = 0x02000000

# DocumentProperties fMode flags
DMCOLLATE_FALSE = 0
DMCOLLATE_TRUE = 1

DM_OUT_BUFFER = 2
DM_IN_PROMPT = 4
DM_IN_BUFFER = 8

IDOK = 1
PRINTER_ACCESS_USE = 0x00000008

DMORIENT_PORTRAIT = 1
DMORIENT_LANDSCAPE = 2
DMCOLOR_MONOCHROME = 1
DMCOLOR_COLOR = 2
DMDUP_SIMPLEX = 1
DMDUP_VERTICAL = 2      # long edge
DMDUP_HORIZONTAL = 3    # short edge

_DUPLEX_NAMES = {DMDUP_SIMPLEX: "none", DMDUP_VERTICAL: "long",
                 DMDUP_HORIZONTAL: "short"}
_DUPLEX_CODES = {name: code for code, name in _DUPLEX_NAMES.items()}

# Where the preferences a swap has put aside wait until they are back.
_PENDING_GROUP = "printer_swap"


if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    CCHDEVICENAME = 32
    CCHFORMNAME = 32

    class _DUMMYSTRUCT(ctypes.Structure):
        _fields_ = [
            ("dmOrientation", ctypes.c_short),
            ("dmPaperSize", ctypes.c_short),
            ("dmPaperLength", ctypes.c_short),
            ("dmPaperWidth", ctypes.c_short),
            ("dmScale", ctypes.c_short),
            ("dmCopies", ctypes.c_short),
            ("dmDefaultSource", ctypes.c_short),
            ("dmPrintQuality", ctypes.c_short),
        ]

    class _DUMMYUNION(ctypes.Union):
        # Flatten the inner struct too, so dm.dmOrientation resolves directly.
        _anonymous_ = ("s",)
        _fields_ = [("s", _DUMMYSTRUCT), ("_pad", ctypes.c_byte * 16)]

    class DEVMODEW(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [
            ("dmDeviceName", wintypes.WCHAR * CCHDEVICENAME),
            ("dmSpecVersion", wintypes.WORD),
            ("dmDriverVersion", wintypes.WORD),
            ("dmSize", wintypes.WORD),
            ("dmDriverExtra", wintypes.WORD),
            ("dmFields", wintypes.DWORD),
            ("u", _DUMMYUNION),
            ("dmColor", ctypes.c_short),
            ("dmDuplex", ctypes.c_short),
            ("dmYResolution", ctypes.c_short),
            ("dmTTOption", ctypes.c_short),
            ("dmCollate", ctypes.c_short),
            ("dmFormName", wintypes.WCHAR * CCHFORMNAME),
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

    class _PRINTER_DEFAULTS(ctypes.Structure):
        _fields_ = [("pDatatype", wintypes.LPWSTR),
                    ("pDevMode", ctypes.c_void_p),
                    ("DesiredAccess", wintypes.DWORD)]


def is_supported() -> bool:
    return IS_WINDOWS


def _winspool():
    ws = ctypes.WinDLL("winspool.drv", use_last_error=True)
    ws.OpenPrinterW.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.HANDLE),
                                ctypes.c_void_p]
    ws.OpenPrinterW.restype = wintypes.BOOL
    ws.ClosePrinter.argtypes = [wintypes.HANDLE]
    ws.ClosePrinter.restype = wintypes.BOOL
    ws.DocumentPropertiesW.argtypes = [
        wintypes.HWND, wintypes.HANDLE, wintypes.LPWSTR,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
    ]
    ws.DocumentPropertiesW.restype = ctypes.c_long
    ws.GetPrinterW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p,
                               wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    ws.GetPrinterW.restype = wintypes.BOOL
    ws.SetPrinterW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p,
                               wintypes.DWORD]
    ws.SetPrinterW.restype = wintypes.BOOL
    return ws


def _open(ws, printer_name):
    """A handle good enough for this user's own settings, or None."""
    handle = wintypes.HANDLE()
    defaults = _PRINTER_DEFAULTS(None, None, PRINTER_ACCESS_USE)
    if not ws.OpenPrinterW(printer_name, ctypes.byref(handle),
                           ctypes.byref(defaults)):
        return None
    return handle


def _length(buffer_or_bytes):
    """dmSize + dmDriverExtra: the whole DEVMODE, private part included."""
    dm = DEVMODEW.from_buffer_copy(bytes(buffer_or_bytes[:ctypes.sizeof(DEVMODEW)]))
    return dm.dmSize + dm.dmDriverExtra


# ----------------------------------------------------------------- reading
def read_devmode(printer_name):
    """This user's current settings for a printer, as bytes; None if unknown.

    The same settings Qt prints with: this user's preferences where there are
    any, the printer's own defaults otherwise.
    """
    if not IS_WINDOWS or not printer_name:
        return None
    try:
        ws = _winspool()
        handle = _open(ws, printer_name)
        if handle is None:
            return None
        try:
            needed = ws.DocumentPropertiesW(None, handle, printer_name,
                                            None, None, 0)
            if needed <= 0:
                return None
            buffer = ctypes.create_string_buffer(needed)
            if ws.DocumentPropertiesW(None, handle, printer_name, buffer,
                                      None, DM_OUT_BUFFER) != IDOK:
                return None
            return buffer.raw[:min(needed, _length(buffer.raw))]
        finally:
            ws.ClosePrinter(handle)
    except Exception as e:
        from core import crash_guard
        crash_guard.note("reading the settings of printer %r" % printer_name, e)
        return None


def describe(devmode):
    """What a DEVMODE says, in the terms this program uses."""
    if not IS_WINDOWS or not devmode:
        return {}
    dm = DEVMODEW.from_buffer_copy(bytes(devmode[:ctypes.sizeof(DEVMODEW)]))
    fields = dm.dmFields
    chosen = {}
    if fields & DM_ORIENTATION:
        chosen["landscape"] = (dm.dmOrientation == DMORIENT_LANDSCAPE)
    if fields & DM_COPIES and dm.dmCopies > 0:
        chosen["copies"] = int(dm.dmCopies)
    if fields & DM_COLLATE:
        chosen["collate"] = (dm.dmCollate == DMCOLLATE_TRUE)
    if fields & DM_COLOR:
        chosen["grayscale"] = (dm.dmColor == DMCOLOR_MONOCHROME)
    if fields & DM_DUPLEX:
        chosen["duplex"] = _DUPLEX_NAMES.get(dm.dmDuplex, "none")
    if fields & DM_PAPERSIZE:
        chosen["paper_size"] = int(dm.dmPaperSize)
    if fields & DM_PAPERWIDTH and fields & DM_PAPERLENGTH \
            and dm.dmPaperWidth > 0 and dm.dmPaperLength > 0:
        # tenths of a millimetre
        chosen["paper_mm"] = (dm.dmPaperWidth / 10.0, dm.dmPaperLength / 10.0)
    if fields & DM_MEDIATYPE:
        chosen["media_type"] = int(dm.dmMediaType)
    if fields & DM_PRINTQUALITY:
        chosen["quality"] = int(dm.dmPrintQuality)
    if fields & DM_DEFAULTSOURCE:
        chosen["tray"] = int(dm.dmDefaultSource)
    chosen["form_name"] = dm.dmFormName
    return chosen


def fingerprint(devmode):
    """The part of a printer's settings a person changes, for comparison."""
    seen = describe(devmode)
    return "|".join(str(seen.get(key, "")) for key in (
        "paper_size", "paper_mm", "landscape", "grayscale", "duplex",
        "media_type", "quality", "tray"))


def with_choices(devmode, paper_size=None, landscape=None, copies=None,
                 duplex=None, grayscale=None):
    """A copy of a DEVMODE with the program's own choices written into it.

    So the driver's sheet opens on what this window has chosen -- A5 when A5
    is selected here -- rather than on the printer's defaults.
    """
    if not IS_WINDOWS or not devmode:
        return devmode
    data = bytearray(devmode)
    dm = DEVMODEW.from_buffer(data)
    if paper_size:
        dm.dmPaperSize = int(paper_size)
        dm.dmFields |= DM_PAPERSIZE
        # A form name or a size of its own would override the paper number.
        dm.dmFields &= ~(DM_FORMNAME | DM_PAPERLENGTH | DM_PAPERWIDTH)
    if landscape is not None:
        dm.dmOrientation = DMORIENT_LANDSCAPE if landscape else DMORIENT_PORTRAIT
        dm.dmFields |= DM_ORIENTATION
    if copies:
        dm.dmCopies = max(1, min(999, int(copies)))
        dm.dmFields |= DM_COPIES
    if duplex in _DUPLEX_CODES:
        dm.dmDuplex = _DUPLEX_CODES[duplex]
        dm.dmFields |= DM_DUPLEX
    if grayscale is not None:
        dm.dmColor = DMCOLOR_MONOCHROME if grayscale else DMCOLOR_COLOR
        dm.dmFields |= DM_COLOR
    del dm
    return bytes(data)


# ------------------------------------------------------- the driver's sheet
def edit(printer_name, hwnd=0, devmode=None):
    """Show the driver's own settings sheet, opened on `devmode`.

    Returns:
        bytes - the whole DEVMODE the user accepted, driver's own part too
        False - the user cancelled the sheet
        None  - the sheet could not be shown (caller should fall back)
    """
    if not IS_WINDOWS or not printer_name:
        return None
    ws = _winspool()
    handle = _open(ws, printer_name)
    if handle is None:
        return None
    try:
        needed = ws.DocumentPropertiesW(wintypes.HWND(hwnd), handle,
                                        printer_name, None, None, 0)
        if needed <= 0:
            return None
        buffer = ctypes.create_string_buffer(needed)
        if devmode:
            ctypes.memmove(buffer, bytes(devmode), min(needed, len(devmode)))
            mode = DM_IN_PROMPT | DM_IN_BUFFER | DM_OUT_BUFFER
        else:
            ws.DocumentPropertiesW(wintypes.HWND(hwnd), handle, printer_name,
                                   buffer, None, DM_OUT_BUFFER)
            mode = DM_IN_PROMPT | DM_IN_BUFFER | DM_OUT_BUFFER
        result = ws.DocumentPropertiesW(wintypes.HWND(hwnd), handle,
                                        printer_name, buffer, buffer, mode)
        if result != IDOK:
            return False            # cancelled, not a failure
        return buffer.raw[:min(needed, _length(buffer.raw))]
    finally:
        ws.ClosePrinter(handle)


def open_printer_settings(printer_name: str, hwnd: int = 0):
    """The sheet on the printer's current settings, described (kept for callers
    that only want the summary)."""
    chosen = edit(printer_name, hwnd, read_devmode(printer_name))
    if isinstance(chosen, bytes):
        return describe(chosen)
    return chosen


# ------------------------------------------------ making the job use them
def _user_devmode(ws, handle):
    """This user's saved preferences for the printer (bytes), or None."""
    need = wintypes.DWORD()
    ws.GetPrinterW(handle, 9, None, 0, ctypes.byref(need))
    if not need.value:
        return None
    buffer = ctypes.create_string_buffer(need.value)
    if not ws.GetPrinterW(handle, 9, buffer, need, ctypes.byref(need)):
        return None
    address = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p))[0]
    if not address:
        return None
    dm = ctypes.cast(address, ctypes.POINTER(DEVMODEW)).contents
    return ctypes.string_at(address, dm.dmSize + dm.dmDriverExtra)


def _set_user_devmode(ws, handle, devmode):
    """Save this user's preferences; None removes them. True if it took."""
    if devmode is None:
        info = (ctypes.c_void_p * 1)(None)
        return bool(ws.SetPrinterW(handle, 9, info, 0))
    blob = ctypes.create_string_buffer(bytes(devmode), len(devmode))
    info = (ctypes.c_void_p * 1)(ctypes.addressof(blob))
    return bool(ws.SetPrinterW(handle, 9, info, 0))


def _pending_key(printer_name):
    from urllib.parse import quote
    return _PENDING_GROUP + "/" + quote(printer_name, safe="")


def _note_pending(printer_name, original):
    from core import app_settings
    store = app_settings.settings()
    store.setValue(_pending_key(printer_name),
                   "none" if original is None
                   else base64.b64encode(original).decode("ascii"))
    store.sync()


def _clear_pending(printer_name):
    from core import app_settings
    store = app_settings.settings()
    store.remove(_pending_key(printer_name))
    store.sync()


def adopt(printer, printer_name, devmode):
    """Make `printer` print with `devmode`. True if it did.

    This user's preferences are swapped for it only while Qt opens the
    printer again, and are back, byte for byte, before this returns.
    """
    if not IS_WINDOWS or not printer_name or not devmode:
        return False
    from PyQt6.QtPrintSupport import QPrintEngine
    ws = _winspool()
    handle = _open(ws, printer_name)
    if handle is None:
        return False
    taken = False
    try:
        original = _user_devmode(ws, handle)
        _note_pending(printer_name, original)
        try:
            if _set_user_devmode(ws, handle, devmode):
                # Straight to the engine: QPrinter.setPrinterName does nothing
                # when the name is the one it already has.
                printer.printEngine().setProperty(
                    QPrintEngine.PrintEnginePropertyKey.PPK_PrinterName,
                    printer_name)
                taken = True
        finally:
            if _set_user_devmode(ws, handle, original):
                _clear_pending(printer_name)
    except Exception as e:
        from core import crash_guard
        crash_guard.note("using the chosen settings of %r" % printer_name, e)
    finally:
        ws.ClosePrinter(handle)
    return taken


def forget(printer, printer_name):
    """Go back to the printer's saved preferences for this job."""
    if not IS_WINDOWS or not printer_name:
        return
    from PyQt6.QtPrintSupport import QPrintEngine
    try:
        printer.printEngine().setProperty(
            QPrintEngine.PrintEnginePropertyKey.PPK_PrinterName, printer_name)
    except Exception as e:
        from core import crash_guard
        crash_guard.note("reloading the settings of %r" % printer_name, e)


def recover():
    """Put back any preferences a swap left behind. Returns how many."""
    if not IS_WINDOWS:
        return 0
    from urllib.parse import unquote
    from core import app_settings
    store = app_settings.settings()
    store.beginGroup(_PENDING_GROUP)
    keys = store.childKeys()
    store.endGroup()
    restored = 0
    for key in keys:
        name = unquote(key)
        value = store.value(_PENDING_GROUP + "/" + key, "")
        try:
            original = None if value == "none" else base64.b64decode(value)
            ws = _winspool()
            handle = _open(ws, name)
            if handle is None:
                continue        # printer gone; nothing left to restore
            try:
                if _set_user_devmode(ws, handle, original):
                    restored += 1
                    _clear_pending(name)
            finally:
                ws.ClosePrinter(handle)
        except Exception as e:
            from core import crash_guard
            crash_guard.note("restoring the preferences of %r" % name, e)
    return restored
