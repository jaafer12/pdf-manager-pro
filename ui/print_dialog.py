import fitz
import math
from datetime import datetime
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QWidget, QLabel, QComboBox, 
    QPushButton, QSpinBox, QCheckBox, QGroupBox, QRadioButton, 
    QLineEdit, QScrollArea, QFrame, QSizePolicy, QButtonGroup,
    QMessageBox, QGraphicsDropShadowEffect, QGridLayout
)
from PyQt6.QtCore import Qt, QSize, pyqtSlot, QRect, QRectF, QThread, pyqtSignal

from ui.print_layout import PrintLayoutMixin

from ui.print_preview import PrintPreviewMixin
from ui.print_session import PrintSessionMixin
from ui.print_driver import PrintDriverMixin

class PrinterLoaderThread(QThread):
    """Enumerates printers off the UI thread so a slow spooler cannot block it."""

    printers_ready = pyqtSignal(list)

    def run(self):
        from PyQt6.QtPrintSupport import QPrinterInfo

        # Windows print APIs are COM based and COM is per-thread. Qt sets it up
        # on the main thread only, so a worker touching the spooler without
        # doing this is in undefined territory.
        uninit = self._init_com()
        try:
            names = [p.printerName() for p in QPrinterInfo.availablePrinters()]
            self.printers_ready.emit(names)
        except Exception as e:
            print(f'Error listing printers: {e}')
            self.printers_ready.emit([])
        finally:
            if uninit:
                self._uninit_com()

    @staticmethod
    def _init_com():
        import sys
        if sys.platform != "win32":
            return False
        try:
            import ctypes
            ole32 = ctypes.WinDLL("ole32")
            COINIT_APARTMENTTHREADED = 0x2
            hr = ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
            # S_OK or S_FALSE mean this thread now owns an initialisation.
            return hr in (0, 1)
        except Exception:
            return False

    @staticmethod
    def _uninit_com():
        try:
            import ctypes
            ctypes.WinDLL("ole32").CoUninitialize()
        except Exception:
            pass

from PyQt6.QtGui import QPixmap, QImage, QIcon, QColor, QFont, QPainter, QPen
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo, QPrintDialog
from PyQt6.QtGui import QPageLayout, QPageSize

from core import duplex
from core import paper_sizes
from core import printer_settings
from core import win_paper
from core.printer import PDFPrinter
from utils import parse_page_range, points_to_inches

# Whether each printer has a duplex unit, asked once per printer for the same
# reason the paper sizes are: every query loads the driver.
_DUPLEX_SUPPORT_CACHE = {}

# The settings the dialog remembers and the paper it has already asked about
# live in print_state, so that anything assembled alongside this file can share
# them without importing the dialog itself. The two names here are aliases kept
# for everything that reached for them before.
from ui.icons import make_icon
from ui.theme import get_current_theme

from ui.print_state import (PAPER_SIZE_CACHE as _PAPER_SIZE_CACHE,
                            SESSION_PRINT_SETTINGS as _SESSION_PRINT_SETTINGS,
                            preferred_printer, reset_print_session,
                            set_preferred_printer)


class PrintDialog(PrintDriverMixin, PrintLayoutMixin, PrintPreviewMixin,
                  PrintSessionMixin, QDialog):
    """
    Modern Print Dialog mimicking Acrobat but with highly polished UI.
    """

    # Defaults on the class, not only in __init__.
    #
    # Qt keeps delivering events to a widget whose Python __init__ never
    # finished, and resizeEvent here goes on to draw the preview. If the
    # window failed while it was being built, that repaint used to raise
    # "'PrintDialog' object has no attribute 'pages_to_print'" on top of
    # whatever had actually gone wrong, hiding the real fault. With the names
    # defined on the class there is nothing left to raise: a half-built
    # window simply draws nothing.
    pages_to_print = ()
    _no_pages_reason = ""
    total_sheets = 1
    total_pages = 0

    # False until __init__ has finished. Qt delivers events to a window while
    # it is still being built -- the resize this class does on its first line
    # is enough to schedule a repaint -- and the preview then draws with half
    # its widgets missing. That is what raised, first about the page list and
    # then, one line further on, about the preview label itself.
    _ui_ready = False

    
    def __init__(self, pdf_doc, current_page=0, parent=None):
        super().__init__(parent)
        from PyQt6.QtPrintSupport import QPrinter
        # HighResolution, not the default.
        #
        # A bare QPrinter() runs in ScreenResolution mode, and on Windows that
        # mode reports a paint area far smaller than the sheet: for A4 on a
        # 600 dpi device it says 373 x 660 dots where the page is 992 x 1403.
        # Everything drawn then lands at about a third of its proper size in
        # the top-left corner of the paper, whatever printer is chosen and
        # whatever paper size is selected. That is the document that kept
        # coming out of the printer shrunk into one corner.
        #
        # The preview never showed it, because the preview measures the paper
        # itself and never asks the device. Neither did any test, because
        # every test built its own QPrinter in HighResolution mode instead of
        # using the one this window actually prints with.
        self.printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        self.pdf_doc = pdf_doc
        self.active_page = current_page
        self.current_preview_sheet = 0
        # How large the sheet is drawn on screen. "Fit" recomputes it from the
        # window; a chosen percentage holds until Fit is pressed again. Neither
        # has any bearing on what the printer is sent.
        self._preview_zoom = 100
        self._preview_fit = True
        self.total_pages = self.pdf_doc.page_count
        self.pages_to_print = list(range(self.total_pages))
        self.total_sheets = self.total_pages

        # True while the printer list is being populated, so the combo's
        # currentTextChanged does not read as "the user picked another printer".
        self._loading_printers = True
        self._restoring = False
        # A printer driver can put up its own modal window and spin an event
        # loop inside our call. While that runs the user can click anything,
        # including this dialog's close button, and tearing the dialog down
        # underneath an active QPainter takes the whole process with it.
        self._printing = False

        # Whether the printer chosen can turn the paper over on its own, and
        # a guard so the Sides buttons and the value they write to do not
        # chase each other round in circles.
        self._printer_can_duplex = True
        self._syncing_sides = False

        self._init_ui()
        self._setup_connections()
        # Every widget exists from here on, so the preview is free to draw.
        # Anything Qt scheduled while the window was being built -- the resize
        # on the first line of _init_ui is enough -- was refused until now.
        self._ui_ready = True

        # _update_pages settles the page set, the sheet count and the summary,
        # then draws the preview, so the window opens fully described.
        self._update_pages()

        self.printer_loader = PrinterLoaderThread(self)
        self.printer_loader.printers_ready.connect(self._on_printers_loaded)
        self.printer_loader.start()

    def _on_printers_loaded(self, names):
        self._loading_printers = True
        current = self.printer_combo.currentText()
        self.printer_combo.clear()
        self.printer_combo.addItems(names)

        # Whose choice wins, and why in this order:
        #
        #   1. the printer chosen in this program, if it is still installed.
        #      It was named deliberately and it is the whole point of having
        #      the setting: the window opens there every time, even after a
        #      one-off job somewhere else.
        #   2. otherwise the printer last used this session.
        #   3. otherwise whatever Windows hands us.
        #
        # The Windows default is last because it is the one nobody in this
        # program chose. A photo printer set as the system default is what
        # sent A4 documents to a postcard-sized sheet.
        remembered = _SESSION_PRINT_SETTINGS.get("printer")
        chosen = preferred_printer()
        if chosen in names:
            target = chosen
        elif remembered in names:
            target = remembered
        else:
            target = current
        idx = self.printer_combo.findText(target)
        if idx >= 0:
            self.printer_combo.setCurrentIndex(idx)
        self._fit_printer_popup()
        name = self.printer_combo.currentText()
        if remembered and name == remembered and self._prefs_changed_since(
                name, _SESSION_PRINT_SETTINGS.get("prefs")):
            # The printer's preferences were changed in Windows since the last
            # job here. The window follows them instead of the last job.
            reset_print_session()
            remembered = None
        self._refresh_paper_sizes()
        self._show_default_printer()
        self._loading_printers = False

        if remembered and name == remembered:
            self._restore_session_settings()
            self._restore_driver_state()
        else:
            self._defaults_from_printer(name)
        self._check_duplex_support()

    @staticmethod
    def _paper_label(size):
        """A readable name for one paper size: A4  ·  210 × 297 mm.

        The same words the preview puts under the sheet. The box used to show
        the driver's own name, "A4 (8.2 x 11.7 in; 210 x 297 mm)", while the
        caption beside it said "A4 · 210 × 297 mm", so one sheet was named two
        ways on one screen. The driver's name is kept as the item's tooltip.
        """
        name = size.name().split(" (")[0].split(" / ")[0].strip() or "Paper"
        mm = size.size(QPageSize.Unit.Millimeter)
        width, height = round(mm.width()), round(mm.height())
        if not width or not height:
            return name
        return "%s  ·  %d × %d mm" % (name, width, height)

    def _paper_sizes_for(self, name):
        """The sizes a printer supports, asked for once per printer.

        Every QPrinterInfo query loads the driver, and it is inside that load
        that some drivers raise a COM error Windows handles rather than Python,
        which no except clause here can catch. Asking once and remembering the
        answer is the only real defence, and it is also what stops the paper
        list from stuttering each time the dialog reopens.
        """
        if name in _PAPER_SIZE_CACHE:
            return _PAPER_SIZE_CACHE[name]

        from PyQt6.QtPrintSupport import QPrinterInfo
        result = (None, None)
        try:
            info = QPrinterInfo.printerInfo(name)
            if info is not None and not info.isNull():
                supported = info.supportedPageSizes()
                if supported:
                    result = (supported, info.defaultPageSize())
        except Exception as e:
            from core import crash_guard
            crash_guard.note("reading paper sizes for %r" % name, e)

        _PAPER_SIZE_CACHE[name] = result
        return result

    def _refresh_paper_sizes(self):
        """List what this printer supports and select the size it defaults to."""
        name = self.printer_combo.currentText()
        if not name:
            return

        # Point the QPrinter at this device first. Without it the page size
        # below is applied to whichever printer the QPrinter still held, and a
        # size the old device does not support is quietly rejected.
        #
        # Each call loads the driver, and some drivers raise a COM error from
        # inside that load. It is handled by Windows rather than by Python, so
        # the only real defence is not to call it when nothing has changed.
        try:
            if self.printer.printerName() != name:
                self.printer.setPrinterName(name)
        except Exception as e:
            from core import crash_guard
            crash_guard.note("selecting printer %r" % name, e)

        supported, default = self._paper_sizes_for(name)
        if not supported:
            return

        # What the driver lists, and then the common sizes it left out. An
        # A3 machine installed with a generic driver reports no A3 at all, so
        # without this there is no way to ask for it.
        extra = paper_sizes.missing_sizes(supported)
        self._paper_sizes = list(supported) + extra
        self._paper_from_driver = len(supported)

        self.combo_paper.blockSignals(True)
        self.combo_paper.clear()
        for i, size in enumerate(self._paper_sizes):
            label = self._paper_label(size)
            if i >= self._paper_from_driver:
                label += "   (not listed by this printer)"
            self.combo_paper.addItem(label)
            self.combo_paper.setItemData(i, size.name(),
                                         Qt.ItemDataRole.ToolTipRole)

        index = 0
        for i, size in enumerate(supported):
            if size.id() == default.id() and size.id() != QPageSize.PageSizeId.Custom:
                index = i
                break
            if size.name() == default.name():
                index = i
                break
        # The paper in the printer's preferences as they are now. The default
        # above is asked once per run and kept, so a change made in Windows
        # while the program was open never showed here.
        now = self._prefs_paper_index(name, supported)
        if now is not None:
            index = now

        # The sheet last chosen on this printer, over the driver's default.
        # Without this every job started on A4 again, however many times A5
        # had just been chosen and printed.
        mine = self._remembered_paper_index(name)
        if mine is not None:
            index = mine
        self.combo_paper.setCurrentIndex(index)
        self.combo_paper.blockSignals(False)

        self._apply_paper_size(index)

    def _apply_paper_size(self, index):
        """Push the chosen size onto the QPrinter that will do the printing."""
        sizes = getattr(self, "_paper_sizes", None)
        if not sizes or not (0 <= index < len(sizes)):
            return
        try:
            previous = self.printer.pageLayout().pageSize()
        except Exception:
            previous = None
        try:
            # setPageSize() rather than mutating the whole layout: the margins
            # carried over from the previous printer can make that layout
            # invalid for the new sheet, and setPageLayout() then fails
            # silently, leaving the old paper size in place.
            if not PDFPrinter.set_paper(self.printer, sizes[index]):
                layout = self.printer.pageLayout()
                layout.setPageSize(sizes[index])
                self.printer.setPageLayout(layout)
                PDFPrinter.refresh_area(self.printer)
        except Exception:
            return

        if not self._paper_fits_the_printer(index):
            self._refuse_paper(index, previous)
            return

        self._say_about_paper(self._where_the_paper_comes_from())
        self.update_preview()

    def _where_the_paper_comes_from(self) -> str:
        """What to say when the sheet will not come from the usual tray."""
        try:
            if self._tray_for_paper() is None:
                return ""
            name = QPageSize(self.printer.pageLayout().pageSize().id()).name()
        except Exception:
            return ""       # only a hint; the job itself asks again
        return ("The printer will look for the tray that holds %s. Load %s, "
                "and set that tray to %s on the printer itself."
                % (name, name, name))

    def _paper_fits_the_printer(self, index) -> bool:
        """Ask the driver what it will really do with this sheet.

        Setting the size on the QPrinter and reading it back only says what Qt
        recorded. Two of the printers here answer differently when Windows is
        asked properly: an HP PageWide Pro 452dw handed A3 means to print A4,
        and a PageWide Pro 577 handed A3 means to print Letter, while Qt goes
        on reporting A3 up to the moment the job is handed over. That is why
        choosing A3 could leave A4 coming out of the machine with nothing
        anywhere saying so.

        The measurement of the printable area is kept for the cases Windows
        will not answer -- an unusual size, or some day another platform.
        """
        try:
            size = self._paper_sizes[index]
        except Exception:
            return True

        answer = win_paper.driver_keeps(self.printer_combo.currentText(), size)
        if answer is False:
            return False
        # Keeping the number is not the same as printing on the sheet: an HP
        # PageWide P57750, an A4 machine, answers "A3" to A3 and then gives
        # 8 mm of it to print on. That job came out as white paper. So a size
        # the driver never listed has to have room to print on as well.
        if index < getattr(self, "_paper_from_driver", 1 << 30):
            return True
        try:
            return paper_sizes.printable_area_is_usable(
                self.printer.pageLayout(), self.printer.resolution(), size,
                least=0.25 if answer else 0.5)
        except Exception:
            return True

    def _refuse_paper(self, index, previous):
        """Say so in the window, and put the size back to the one that worked."""
        try:
            name = self._paper_sizes[index].name()
        except Exception:
            name = "That size"
        instead = self._what_the_printer_would_use(index)
        if instead:
            self._say_about_paper(
                "This printer will not print on %s -- it would use %s "
                "instead. The paper has been left as it was." % (name, instead))
        else:
            self._say_about_paper(
                "%s is not one this printer offers, and it reports no room to "
                "print on a sheet that size. The paper has been left as it was."
                % name)
        if previous is None:
            return
        try:
            PDFPrinter.set_paper(self.printer, previous)
        except Exception:
            pass
        back = self._index_of_paper(previous)
        if back is None:
            return
        self.combo_paper.blockSignals(True)
        self.combo_paper.setCurrentIndex(back)
        self.combo_paper.blockSignals(False)

    def _what_the_printer_would_use(self, index):
        """The sheet the driver would substitute, in words, when it will say."""
        try:
            wanted = win_paper.paper_number(self._paper_sizes[index])
            if wanted is None:
                return ""
            from PyQt6.QtGui import QPageSize
            would = win_paper._ask(self.printer_combo.currentText(), wanted)
            for size_id, number in win_paper.DMPAPER_FOR.items():
                if number == would and number != wanted:
                    return QPageSize(size_id).name()
        except Exception:
            pass    # only used to word a message; silence costs the caller nothing
        return ""

    def _index_of_paper(self, size):
        """Where a size sits in the list, found by measurement not by name."""
        for i, listed in enumerate(getattr(self, "_paper_sizes", ()) or ()):
            try:
                if paper_sizes.same_size(listed, size):
                    return i
            except Exception:
                continue
        return None

    def _say_about_paper(self, text):
        note = getattr(self, "note_paper", None)
        if note is None:
            return
        note.setText(text)
        note.setVisible(bool(text))

    def _on_paper_changed(self, index):
        """A size picked by hand, which is the only kind worth remembering."""
        self._apply_paper_size(index)
        if self.combo_paper.currentIndex() != index:
            return                      # refused, and put back
        try:
            from ui.print_state import remember_paper
            name = self.printer_combo.currentText()
            remember_paper(name, self._paper_sizes[index],
                           self._prefs_paper_code(name))
        except (IndexError, AttributeError, TypeError):
            pass    # no list yet: nothing was chosen, so nothing to keep

    def _remembered_paper_index(self, printer_name):
        """Where the sheet last used on this printer sits in its list, if at all."""
        from ui.print_state import remembered_paper, remembered_prefs_paper
        kept = remembered_paper(printer_name)
        if kept is None:
            return None
        # Chosen here against preferences that have since been changed in
        # Windows: the change made there is the newer word on the matter.
        then = remembered_prefs_paper(printer_name)
        now = self._prefs_paper_code(printer_name)
        if then is not None and now is not None and then != now:
            return None
        from PyQt6.QtCore import QSizeF
        wanted = QPageSize(QSizeF(*kept), QPageSize.Unit.Millimeter, "kept")
        index = self._index_of_paper(wanted)
        if index is None:
            return None
        if win_paper.driver_keeps(printer_name,
                                  self._paper_sizes[index]) is False:
            return None                 # the driver would swap it now
        return index

    def _current_paper_inches(self):
        """Portrait dimensions of the sheet, in inches."""
        try:
            size = self.printer.pageLayout().pageSize().size(QPageSize.Unit.Inch)
            if size.width() > 0 and size.height() > 0:
                return size.width(), size.height()
        except Exception:
            pass
        return 8.5, 11.0        # only if the printer tells us nothing

    def _current_paper_name(self):
        try:
            return self.printer.pageLayout().pageSize().name()
        except Exception:
            return ""

    def _fit_printer_popup(self):
        """Size the dropdown to the longest printer name so nothing is elided."""
        fm = self.printer_combo.fontMetrics()
        widest = 0
        for i in range(self.printer_combo.count()):
            widest = max(widest, fm.horizontalAdvance(self.printer_combo.itemText(i)))
        if widest:
            self.printer_combo.view().setMinimumWidth(widest + 46)
        name = self.printer_combo.currentText()
        self.printer_combo.setToolTip(name or "Select the printer")
        

    def _setup_connections(self):
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_print.clicked.connect(self._print_document)
        
        self.radio_pages.toggled.connect(lambda c: self.line_pages.setEnabled(c))
        self.radio_custom.toggled.connect(lambda c: self.spin_scale.setEnabled(c))
        
        self.btn_size_tab.toggled.connect(self._toggle_tabs)
        self.btn_multi_tab.toggled.connect(self._toggle_tabs)
        
        # Update preview triggers
        self.radio_all.toggled.connect(self._update_pages)
        self.radio_current.toggled.connect(self._update_pages)
        self.line_pages.textChanged.connect(self._update_pages)
        self.combo_odd_even.currentIndexChanged.connect(self._update_pages)
        
        self.radio_fit.toggled.connect(self.update_preview)
        self.radio_actual.toggled.connect(self.update_preview)
        self.radio_shrink.toggled.connect(self.update_preview)
        self.radio_custom.toggled.connect(self.update_preview)
        self.spin_scale.valueChanged.connect(self.update_preview)
        self.combo_pps.currentIndexChanged.connect(self._update_pages)
        self.combo_direction.currentIndexChanged.connect(self.update_preview) # updates total sheets
        self.chk_page_border.toggled.connect(self.update_preview)
        
        self.radio_auto_orient.toggled.connect(self.update_preview)
        self.radio_portrait.toggled.connect(self.update_preview)
        self.radio_landscape.toggled.connect(self.update_preview)
        self.chk_grayscale.toggled.connect(self.update_preview)
        
        self.btn_prev.clicked.connect(self._prev_page)
        self.btn_next.clicked.connect(self._next_page)
        
        self.btn_prop.clicked.connect(self._open_prop)
        self.btn_page_setup.clicked.connect(self._open_setup)
        self.note_driver.linkActivated.connect(self._forget_driver_settings)
        self.printer_combo.currentTextChanged.connect(self._on_printer_changed)
        self.btn_default_printer.toggled.connect(self._toggle_default_printer)

        # Two pairs of buttons on screen, one value underneath. Either can be
        # the one that moves: the buttons when the user presses them, the
        # value when settings are restored from the last document or read back
        # from the driver's own sheet.
        for button in (self.btn_one_side, self.btn_both_sides,
                       self.btn_long_edge, self.btn_short_edge):
            button.toggled.connect(self._sides_chosen)
        self.combo_duplex.currentIndexChanged.connect(self._sides_restored)
        self.combo_paper.currentIndexChanged.connect(self._on_paper_changed)

    # ==================================================================
    # Session-persistent settings
    # ==================================================================


    def _on_printer_changed(self, name):
        """Switching printers drops the remembered settings, as requested.

        The paper is re-derived whichever printer is chosen, including the one
        the remembered settings belong to. That case used to leave this method
        on the first line, and the QPrinter then kept the page size of the
        device it had just been on. Opening the window while a photo printer
        was the default and then picking an A4 printer sent it a postcard: a
        3.9 x 5.8 in page, printed into one corner of the sheet.
        """
        if self._loading_printers or self._restoring or not name:
            return
        if _SESSION_PRINT_SETTINGS.get("printer") != name:
            # A different device: its duplex, scale and paper rarely match.
            reset_print_session()
            self._reset_controls_to_defaults()
            self._driver_devmode = None
            self._defaults_from_printer(name)
        self._fit_printer_popup()
        # Whatever else is kept, the sheet always follows the printer.
        self._refresh_paper_sizes()
        self._show_default_printer()
        self._check_duplex_support()
        self._readopt_driver_settings()

    # ------------------------------------------------------------------
    # One side or both
    # ------------------------------------------------------------------
    def wants_both_sides(self) -> bool:
        return self.combo_duplex.currentIndex() > 0

    def prints_by_hand(self) -> bool:
        """Both sides asked for, on a printer that cannot turn the paper."""
        return self.wants_both_sides() and not self._printer_can_duplex

    def _sides_chosen(self, _checked=False):
        """The buttons moved: write the one value the rest of the program reads."""
        if self._syncing_sides:
            return
        self._syncing_sides = True
        try:
            if not self.btn_both_sides.isChecked():
                index = 0
            elif self.btn_short_edge.isChecked():
                index = 2
            else:
                index = 1
            self.combo_duplex.setCurrentIndex(index)
        finally:
            self._syncing_sides = False
        self._show_sides()
        # One side or two decides how Reverse pages orders the sheets.
        self._update_pages()

    def _sides_restored(self, _index=0):
        """The value moved: put the buttons back in step with it."""
        if self._syncing_sides:
            return
        self._syncing_sides = True
        try:
            index = self.combo_duplex.currentIndex()
            self.btn_both_sides.setChecked(index > 0)
            self.btn_one_side.setChecked(index == 0)
            self.btn_short_edge.setChecked(index == 2)
            self.btn_long_edge.setChecked(index != 2)
        finally:
            self._syncing_sides = False
        self._show_sides()
        if getattr(self, "chk_reverse", None) is not None and \
                self.chk_reverse.isChecked():
            self._update_pages()

    def _show_sides(self):
        """Say what the choice means, and only ask what still needs asking."""
        both = self.wants_both_sides()
        self.sides_extra.setVisible(both)
        self._name_print_button()
        # Two sides, half the paper: the sentence beside Print says so.
        self._update_job_summary()
        self._show_sheet_number()
        if not both:
            return
        if self.btn_short_edge.isChecked():
            turn = "Turns like a notepad."
        else:
            turn = "Turns like a book."
        if self._printer_can_duplex:
            self.lbl_sides_hint.setText(
                "%s  The printer does both sides itself." % turn)
        else:
            self.lbl_sides_hint.setText(turn)
        self.note_manual_duplex.setVisible(not self._printer_can_duplex)

    def _name_print_button(self):
        """The button says one side or both, and is teal for both: it is the
        last thing looked at before the paper moves, and is always in view."""
        if self._printing:
            return
        both = self.wants_both_sides()
        button = self.btn_print
        button.setText("Print both sides" if both else "Print one side")
        if bool(button.property("both")) != both:
            button.setProperty("both", both)
            button.style().unpolish(button)
            button.style().polish(button)

    def _check_duplex_support(self):
        """Ask the chosen printer whether it can turn the paper over."""
        name = self.printer_combo.currentText()
        self._printer_can_duplex = duplex.printer_turns_paper_itself(
            name, _DUPLEX_SUPPORT_CACHE)
        self._show_sides()

    def _reverse_key(self, printer_name):
        return "duplex_reverse/%s" % printer_name

    def _remembered_reverse(self, printer_name) -> bool:
        """Which way round the second pass went last time on this printer.

        Whether a hand-turned stack needs the backs sent in reverse depends on
        how the paper leaves the printer and how the tray feeds it back, which
        no program can work out. It is asked once and kept.
        """
        try:
            from core import app_settings
            value = app_settings.settings().value(
                self._reverse_key(printer_name), True)
            if isinstance(value, str):
                return value.lower() not in ("false", "0")
            return bool(value)
        except Exception:
            return True

    def _remember_reverse(self, printer_name, reverse):
        try:
            from core import app_settings
            store = app_settings.settings()
            store.setValue(self._reverse_key(printer_name), bool(reverse))
            store.sync()
        except Exception as e:
            from core import crash_guard
            crash_guard.note("remembering the second-pass order", e)

    # ------------------------------------------------------------------
    # The printer this program opens on
    # ------------------------------------------------------------------
    def _show_default_printer(self):
        """Put the button in step with the printer now selected."""
        button = getattr(self, "btn_default_printer", None)
        if button is None:
            return
        name = self.printer_combo.currentText()
        is_default = bool(name) and preferred_printer() == name
        button.blockSignals(True)
        button.setChecked(is_default)
        button.blockSignals(False)
        button.setEnabled(bool(name))
        button.setText("  This is your default printer" if is_default
                       else "  Make this your default printer")
        accent = get_current_theme()["PRIMARY_COLOR" if is_default
                                     else "TEXT_MUTED"]
        button.setIcon(make_icon("star", accent, 15))

    def _toggle_default_printer(self, wanted):
        """Name this printer as the one to open on, or stop doing so."""
        name = self.printer_combo.currentText()
        if not name:
            return
        set_preferred_printer(name if wanted else "")
        self._show_default_printer()

    def _sync_collate_enabled(self, copies: int = None) -> None:
        """Kept for the copies signal; the box is always available.

        It used to grey out at a single copy, on the reasoning that collating
        one copy means nothing. That took the switch away from the user, so it
        now stays live at every copy count and for every printer.
        """
        self.chk_collate.setEnabled(True)


    def _toggle_tabs(self):
        self.size_widget.setVisible(self.btn_size_tab.isChecked())
        self.multi_widget.setVisible(self.btn_multi_tab.isChecked())
        self._update_pages() # Might change total sheets

    def _update_pages(self):
        """Work out which pages the job covers, and say so when it covers none.

        An empty answer used to be replaced by page one. Typing 99 on a
        five-page document, or asking for the even pages of page 2, printed
        page 1 instead -- a page nobody had asked for, once per copy. An empty
        answer now stays empty: the Print button goes quiet and the summary
        says why.
        """
        self._no_pages_reason = ""
        if self.radio_all.isChecked():
            base_pages = list(range(self.total_pages))
        elif self.radio_current.isChecked():
            base_pages = [self.active_page] if getattr(self, 'active_page', 0) < self.total_pages else [0]
        elif self.radio_pages.isChecked():
            typed = self.line_pages.text()
            try:
                base_pages = parse_page_range(typed, self.total_pages)
            except (ValueError, TypeError):
                base_pages = []
                if not typed.strip():
                    self._no_pages_reason = "Type which pages to print."
                else:
                    self._no_pages_reason = (
                        "%s is not in this document, which has %d %s."
                        % (typed.strip(), self.total_pages,
                           "page" if self.total_pages == 1 else "pages"))
        else:
            base_pages = list(range(self.total_pages))

        # Odd / Even filtering
        odd_even_idx = self.combo_odd_even.currentIndex()
        if odd_even_idx in (1, 2):
            wanted = 0 if odd_even_idx == 1 else 1
            kept = [p for p in base_pages if p % 2 == wanted]
            if base_pages and not kept:
                self._no_pages_reason = (
                    "There are no %s pages in the range chosen."
                    % ("odd" if odd_even_idx == 1 else "even"))
            base_pages = kept

        pps = 1
        if self.btn_multi_tab.isChecked():
            pps = int(self.combo_pps.currentText())

        # The pages in their own order; a job turned over by hand is split
        # into its two sides from this.
        self.chosen_pages = list(base_pages)

        # Reversing last: whatever set of pages was chosen, this decides only
        # the order they go out in. Printers that stack face up leave a job
        # upside down, and this is the fix for that. It is the sheets that go
        # last first, each keeping its own pages (see duplex.last_sheet_first).
        if getattr(self, "chk_reverse", None) is not None and \
                self.chk_reverse.isChecked():
            both = getattr(self, "combo_duplex", None) is not None and \
                self.wants_both_sides()
            base_pages = duplex.last_sheet_first(base_pages,
                                                 pps * (2 if both else 1))

        self.pages_to_print = base_pages

        self.total_sheets = max(1, math.ceil(len(self.pages_to_print) / pps))
        
        if self.current_preview_sheet >= self.total_sheets:
            self.current_preview_sheet = max(0, self.total_sheets - 1)

        # Everything the summary describes has just been settled.
        self._update_job_summary()
        self._sync_print_button()
            
        self.update_preview()

    # ------------------------------------------------------------------
    # Preview navigation and scale
    # ------------------------------------------------------------------


    def _sync_print_button(self):
        """Nothing to print means nothing to press."""
        button = getattr(self, "btn_print", None)
        if button is None or self._printing:
            return
        button.setEnabled(bool(self.pages_to_print))

    def _wait_for_threads(self):
        loader = getattr(self, 'printer_loader', None)
        if loader is not None and loader.isRunning():
            loader.quit()
            loader.wait(2000)

    def reject(self):
        if self._printing:
            return          # the job owns the dialog until it finishes
        self._wait_for_threads()
        super().reject()

    def accept(self):
        self._wait_for_threads()
        super().accept()

    def closeEvent(self, event):
        if self._printing:
            event.ignore()
            return
        self._wait_for_threads()
        super().closeEvent(event)

    def _open_setup(self):
        """Windows' Page Setup, and what was chosen in it kept.

        Landscape chosen there used to be undone at the moment of printing:
        the job takes its orientation from the Auto / Portrait / Landscape
        buttons here, which Page Setup never moved, so on Auto an upright
        document went out upright. A paper chosen there also skipped the
        check that the printer really takes it, and was not remembered.
        """
        name = self.printer_combo.currentText()
        if name and self.printer.printerName() != name:
            self.printer.setPrinterName(name)
        from PyQt6 import QtPrintSupport
        try:
            before = self.printer.pageLayout().orientation()
        except Exception:
            before = None
        dialog = QtPrintSupport.QPageSetupDialog(self.printer, self)
        if dialog.exec():
            layout = self.printer.pageLayout()
            if layout.orientation() != before:
                if layout.orientation() == QPageLayout.Orientation.Landscape:
                    self.radio_landscape.setChecked(True)
                else:
                    self.radio_portrait.setChecked(True)
            index = self._index_of_paper(layout.pageSize())
            if index is not None and index != self.combo_paper.currentIndex():
                self.combo_paper.setCurrentIndex(index)   # checked and kept
        self.update_preview()

    def _select_current_paper_in_combo(self):
        """Keep the picker in step after Page Setup changed the sheet."""
        sizes = getattr(self, "_paper_sizes", None)
        if not sizes:
            return
        try:
            current = self.printer.pageLayout().pageSize()
        except Exception:
            return
        i = self._index_of_paper(current)
        if i is not None:
            self.combo_paper.blockSignals(True)
            self.combo_paper.setCurrentIndex(i)
            self.combo_paper.blockSignals(False)

    def _print_document(self):
        # _job_sent: this window closes once its job has gone, so a second
        # press can only be the tail of the first. One reached the printer on
        # 16 December: six copies, and the same six again a second later.
        if self._printing or getattr(self, "_job_sent", False):
            return
        if self.total_pages == 0 or not self.pages_to_print:
            QMessageBox.warning(self, "Warning", "No pages to print.")
            return

        self._begin_printing()
        try:
            p_name = self.printer_combo.currentText()
            if p_name and self.printer.printerName() != p_name:
                self.printer.setPrinterName(p_name)
            self.printer.setCopyCount(self.spin_copies.value())
            self.printer.setCollateCopies(self.chk_collate.isChecked())
            
            dup_idx = self.combo_duplex.currentIndex()
            if dup_idx == 1:
                self.printer.setDuplex(QPrinter.DuplexMode.DuplexLongSide)
            elif dup_idx == 2:
                self.printer.setDuplex(QPrinter.DuplexMode.DuplexShortSide)
            else:
                self.printer.setDuplex(QPrinter.DuplexMode.DuplexNone)
                
            orientation = 'auto'
            if self.radio_landscape.isChecked():
                orientation = 'landscape'
            elif self.radio_portrait.isChecked():
                orientation = 'portrait'
                
            grayscale = self.chk_grayscale.isChecked()
            
            pages_per_sheet = 1
            if self.btn_multi_tab.isChecked():
                pages_per_sheet = int(self.combo_pps.currentText())
                
            scale_mode = 'fit'
            if self.btn_size_tab.isChecked():
                if self.radio_actual.isChecked():
                    scale_mode = 'actual'
                elif self.radio_shrink.isChecked():
                    scale_mode = 'shrink'
                elif self.radio_custom.isChecked():
                    scale_mode = 'custom'
                
            if grayscale:
                self.printer.setColorMode(QPrinter.ColorMode.GrayScale)
            else:
                self.printer.setColorMode(QPrinter.ColorMode.Color)
                
            by_hand = self.prints_by_hand()
            if by_hand:
                # The printer has no duplex unit, so it is told nothing about
                # two sides. The turning is done by the person at the tray.
                self.printer.setDuplex(QPrinter.DuplexMode.DuplexNone)

            tray = self._use_the_right_tray()
            self._record_job(scale_mode, orientation, pages_per_sheet,
                             grayscale, by_hand, tray)
            pdf_printer = PDFPrinter(self.pdf_doc)

            def send(page_numbers, mark_first):
                return pdf_printer.print_document(
                    printer=self.printer,
                    page_numbers=page_numbers,
                    grayscale=grayscale,
                    scale_mode=scale_mode,
                    custom_scale=self.spin_scale.value(),
                    orientation=orientation,
                    pages_per_sheet=pages_per_sheet,
                    layout_direction=self.combo_direction.currentText().lower(),
                    draw_border=(pages_per_sheet > 1 and self.chk_page_border.isChecked()),
                    mark_first_sheet=mark_first,
                    on_sheet=self._printing_sheet
                )

            if by_hand:
                success = self._print_both_sides_by_hand(
                    send, p_name, pages_per_sheet)
            else:
                success = send(self.pages_to_print,
                               self.chk_first_mark.isChecked())
            
            if success:
                self._job_sent = True
                self._save_session_settings()
                self._end_printing()
                self.accept()
                return
            QMessageBox.warning(self, "Warning", "No pages were printed.")
        except Exception as e:
            from core import crash_guard
            path = crash_guard.note("printing", e)
            QMessageBox.critical(
                self, "Could not print",
                f"{e}\n\nIf the printer is switched off or not connected, turn "
                f"it on and try again.\n\nDetails were written to:\n{path}")
        finally:
            self._end_printing()

    def _print_both_sides_by_hand(self, send, printer_name, pages_per_sheet):
        """One pass, a pause while the paper is turned over, then the other.

        Stopping at the turn-over window is not a failure: one side of the job
        has printed and the paper is in the user's hand. It returns True so
        the window closes on a job done rather than an error nobody caused.
        """
        # Split from the pages in their own order. Split from the reversed
        # list, page 6 went on the back of page 7 and page 1 had no back.
        pages = list(getattr(self, "chosen_pages", None) or self.pages_to_print)
        fronts, backs = duplex.split_sides(pages, pages_per_sheet)
        stack_reversed = self.chk_reverse.isChecked()
        first_pass = (duplex.last_sheet_first(fronts, pages_per_sheet)
                      if stack_reversed else fronts)
        if not send(first_pass, self.chk_first_mark.isChecked()):
            return False
        if not backs:
            return True                     # an odd page count: nothing to turn

        sheets = duplex.sheet_count(pages, pages_per_sheet)
        reverse = self._remembered_reverse(printer_name)

        # Let go of the wait cursor and the disabled buttons while a window is
        # waiting on a person; the job resumes when they answer.
        self._end_printing()
        from ui.turn_paper_dialog import TurnPaperDialog
        turn = TurnPaperDialog(sheets, self.spin_copies.value(), reverse, self)
        answered = turn.exec()
        self._remember_reverse(printer_name, turn.reverse)
        if answered != QDialog.DialogCode.Accepted:
            return True                     # stopped after one side, on purpose

        self._begin_printing()
        front_sheets = len(duplex.sheets_of(fronts, pages_per_sheet))
        # With the fronts sent last sheet first, the sheet printed last is
        # sheet one, so the feeding order the person chose is turned round.
        feed_reverse = turn.reverse != stack_reversed
        return send(duplex.backs_in_feed_order(backs, feed_reverse,
                                               pages_per_sheet, front_sheets),
                    False)                  # the mark belongs to sheet one only

    def _record_job(self, scale_mode, orientation, pages_per_sheet, grayscale,
                    by_hand=False, tray=None):
        """Write down exactly what is being sent, before it is sent.

        A job that came out wrong used to leave nothing behind, so working out
        why meant guessing from a photograph of the paper. Every job now
        appends one line to the log, and that line names the setting that
        decides how large the page lands on the sheet.
        """
        try:
            from core import crash_guard
            sheets = max(1, math.ceil(len(self.pages_to_print) /
                                      max(1, pages_per_sheet)))
            crash_guard.write_entry(chr(10).join([
                "",
                "-" * 72,
                "print job  %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "-" * 72,
                "  file        : %s" % getattr(self.pdf_doc, "filepath", "?"),
                "  printer     : %s" % self.printer.printerName(),
                "  paper       : %s   tray %s" % (
                    self._current_paper_name() or "?",
                    "chosen by the printer for this paper" if tray else
                    printer_settings.describe(
                        self._driver_devmode or self._printer_prefs(
                            self.printer_combo.currentText())).get("tray", "?")),
                "  pages       : %d of %d  ->  %d sheet(s)" % (
                    len([p for p in self.pages_to_print if p is not None]),
                    self.total_pages, sheets),
                "  copies      : %d   collate %s   reverse %s" % (
                    self.spin_copies.value(),
                    "on" if self.chk_collate.isChecked() else "off",
                    "on" if self.chk_reverse.isChecked() else "off"),
                "  PAGES/SHEET : %d%s" % (
                    pages_per_sheet,
                    "   <-- this is what shrinks the page"
                    if pages_per_sheet > 1 else ""),
                "  scaling     : %s%s" % (
                    scale_mode,
                    "  %d%%" % self.spin_scale.value()
                    if scale_mode == "custom" else ""),
                "  orientation : %s   duplex %s%s" % (
                    orientation, self.combo_duplex.currentText(),
                    "   (turned over by hand, in two passes)"
                    if by_hand else ""),
                "  grayscale   : %s   red 1 %s" % (
                    "on" if grayscale else "off",
                    "on" if self.chk_first_mark.isChecked() else "off"),
                "",
            ]))
        except Exception as e:
            from core import crash_guard
            crash_guard.note("recording a print job", e)

    def _printing_sheet(self, number, total):
        """Count the sheets out loud on the button while the job is drawn.

        The job is drawn on this thread, so the window cannot repaint by
        itself. One processEvents a sheet is enough to keep the count moving
        without letting the dialog be torn down mid-job -- closeEvent refuses
        while _printing is set, which is why that guard exists.
        """
        if total > 1:
            self.btn_print.setText("Printing %d / %d" % (number, total))
        from PyQt6.QtWidgets import QApplication
        QApplication.processEvents()

    def _begin_printing(self):
        """Lock the dialog down for the duration of the job."""
        self._printing = True
        self.btn_print.setEnabled(False)
        self.btn_cancel.setEnabled(False)
        self.btn_print.setText("Printing...")
        from PyQt6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()

    def _end_printing(self):
        if not self._printing:
            return
        self._printing = False
        self.btn_cancel.setEnabled(True)
        self._name_print_button()
        self._sync_print_button()
        from PyQt6.QtWidgets import QApplication
        QApplication.restoreOverrideCursor()

